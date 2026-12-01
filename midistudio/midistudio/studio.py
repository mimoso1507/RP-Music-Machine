"""Núcleo de MIDI Studio: une sintetizador, MIDI, Bluetooth, teclados, GPIO y modos."""
import collections
import copy
import logging
import os
import threading
import time

from . import alsaseq, hardware, picolink
from .bluetooth import Bluetooth
from .buzzer import Buzzer
from .chord import detect_chord
from .config import DEFAULT_SF, PRESET_SLOTS, REC_DIR, SF_DIR
from .hid import HidKeys
from .leds import Leds
from .panel import PICO_PREFIX, Panel
from .modes import ACTIONS_MODES, ModesMixin
from .tft import Display
from .ui import MODES, Ui
from .synth import Synth, build_router_rules

log = logging.getLogger("studio")

# Acciones que se pueden asignar a botones BLE-MIDI, notas, teclas HID, GPIO o la combinación.
ACTIONS = {
    "none": "Nada",
    "mode_toggle": "Cambiar modo CONFIG / LIVE",
    "mode_config": "Ir a modo CONFIG (Wi-Fi encendido)",
    "mode_live": "Ir a modo LIVE (Wi-Fi apagado)",
    "reverb_toggle": "Reverb encender/apagar",
    "reverb_up": "Reverb más",
    "reverb_down": "Reverb menos",
    "chorus_toggle": "Chorus encender/apagar",
    "chorus_up": "Chorus más",
    "chorus_down": "Chorus menos",
    "gain_up": "Volumen general más",
    "gain_down": "Volumen general menos",
    "prog_next": "Siguiente instrumento",
    "prog_prev": "Instrumento anterior",
    "preset": "Cargar preset (número)",
    "preset_next": "Siguiente preset",
    "preset_prev": "Preset anterior",
    "transpose_up": "Transponer +1 semitono",
    "transpose_down": "Transponer -1 semitono",
    "transpose_reset": "Transposición a 0",
    "channel_mute": "Silenciar/activar",
    "panic": "Pánico (apagar todas las notas)",
    "test_note": "Nota de prueba",
}
ACTIONS.update({
    "screen_save": "Pantalla: guardar preset",
    "screen_load": "Pantalla: cargar preset",
    "screen_mode": "Pantalla: elegir modo",
    "screen_effects": "Pantalla: efectos",
    "screen_calib": "Pantalla: calibrar táctil",
    "nav_toggle": "Pantalla: navegar con el joystick",
    "metro_visual_toggle": "Metrónomo visual (LEDs) encender/apagar",
    "panel_mode": "Elegir modo (1 Sintetizador ... 5 Grabador)",
    "rec_toggle": "Grabar / parar (MIDI a archivo)",
    "style_play": "Estilo: Play / Stop",
    "style_sync": "Estilo: Sync Start",
    "style_main_a": "Estilo: Main A",
    "style_main_b": "Estilo: Main B",
    "style_main_c": "Estilo: Main C",
    "style_intro_a": "Estilo: Intro A",
    "style_intro_b": "Estilo: Intro B",
    "style_end_a": "Estilo: Ending A",
    "style_end_b": "Estilo: Ending B",
    "style_tempo_up": "Estilo: tempo +1",
    "style_tempo_down": "Estilo: tempo -1",
    "style_key_up": "Estilo: tono +1",
    "style_key_down": "Estilo: tono -1",
    "style_quantize": "Estilo: cambiar cuantización",
})
ACTIONS.update(ACTIONS_MODES)
SLIDER_TARGETS = {"none": "Nada", "reverb": "Reverb", "chorus": "Chorus", "release": "Release",
                  "volume": "Volumen general", "style_volume": "Volumen del estilo", "tempo": "Tempo",
                  "sampler_filter": "Sampler: filtro", "sampler_attack": "Sampler: ataque",
                  "sampler_release": "Sampler: release", "sampler_bend": "Sampler: pitch",
                  **{f"loop_vol_{i}": f"Looper: volumen pista {i}" for i in range(1, 9)},
                  **{f"style_vol_{c}": f"Estilo: volumen {n}" for c, n in
                     ((8, "ritmo 1"), (9, "ritmo 2"), (10, "bajo"), (11, "acorde 1"), (12, "acorde 2"),
                      (13, "pad"), (14, "frase 1"), (15, "frase 2"))}}
ACTIONS_WITH_CHANNEL = ("prog_next", "prog_prev", "channel_mute")


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class Studio(ModesMixin):
    def __init__(self, cfg, sf_dir=SF_DIR):
        self.cfg = cfg
        self.sf_dir = sf_dir
        self.mode = "config"
        self.events = collections.deque(maxlen=60)
        self.synth = Synth(lambda: self.cfg["audio"])
        self.card = None
        self.audio_ok = False
        self.restart_wanted = False
        self.midi_devices = []
        self.activity = {}                 # nombre del dispositivo -> hora del último evento
        self.held = {}                     # nota -> hora (para la combinación de teclas)
        self.combo_timer = None
        self.combo_fired = False
        self.cc_last = {}
        self.learn = None
        self.preset_index = 0
        self.muted = set()
        self.led = hardware.Led()
        self.gpio = None
        self.pbuttons = None
        pc = cfg["panel"]
        self.buzzer = Buzzer(pc["buzzer"]["pin"], pc["buzzer"]["enabled"])
        self.leds = Leds(pc["leds"])
        self.leds.pre_render = self.button_leds
        self.leds.pre_tracks = self.track_leds
        self.leds.pre_onoff = self.onoff_leds
        self.leds.metro_n = 4 if int(pc["metro_leds"]) == 4 else 8
        self.voices_cache = 0
        self._sys, self._sys_t = {}, 0
        self.init_modes()
        self.panel = Panel(self)
        self.ui = Ui(self)
        self.display = Display(self)
        self.chord_last = ""
        self.fx_last = {}
        self.wah_last = 0
        self.touch_debug = False
        self.bt = Bluetooth(cfg["bluetooth"]["devices"], self.note)
        self.hid = HidKeys(self.on_key, lambda: cfg["hid"]["enabled"])
        self.monitor = alsaseq.Monitor(self.on_midi)
        self.lock = threading.RLock()

    # --- registro --------------------------------------------------------
    def note(self, msg):
        log.info(msg)
        self.events.appendleft({"t": time.time(), "msg": msg})

    # --- arranque --------------------------------------------------------
    def _safe(self, name, fn, *a):
        """Un componente opcional (pantalla, LEDs, Bluetooth...) que falle no debe tumbar el Wi-Fi ni la web."""
        try:
            return fn(*a)
        except Exception:
            log.exception("Falló al iniciar: %s", name)
            return None

    def start(self):
        os.makedirs(self.sf_dir, exist_ok=True)
        self._safe("país Wi-Fi", hardware.set_country, self.cfg["wifi"]["country"])
        self._safe("GPIO", self.setup_gpio)
        boot = self.cfg["boot_mode"]
        mode = self.cfg["last_mode"] if boot == "last" else boot
        if (self.gpio and self.gpio.pressed()) or (self.pbuttons and self.pbuttons.pressed("shift")):
            mode = "config"           # botón apretado al encender = siempre CONFIG
        # Primero el Wi-Fi: lo demás puede fallar y aun así se podrá entrar a la web
        self._safe("modo", self.set_mode, mode if mode in ("config", "live") else "config")
        pc = self.cfg["panel"]
        if pc["enabled"]:
            if pc["hardware"]["leds"]:
                self._safe("LEDs", self.leds.start, pc["led_pin"])
            self._safe("modo del panel", self.set_panel_mode, pc["mode"], True)
            self._safe("pantalla", self.display.start)
            if self.display.ok and not self.cfg["display"]["touch"]["calibrated"] and self.display.tspi:
                self.ui.open("calib")
            self._safe("zumbador", self.buzzer.play, "boot")
        self._safe("enlace de las Pico", self.setup_picolink)
        self._safe("Bluetooth", self.bt.start)
        self._safe("teclado HID", self.hid.start)
        self._safe("monitor MIDI", self.monitor.start)
        threading.Thread(target=self._synth_loop, daemon=True, name="synth").start()
        threading.Thread(target=self._router_loop, daemon=True, name="router").start()

    picolink = None

    def setup_picolink(self):
        """Enlace UART con las Pico: se enciende en la web (Panel, hardware). Cambia config.txt y pide reiniciar la RP."""
        pc = self.cfg["panel"]
        if self.picolink:
            self.picolink.stop()
            self.picolink = None
        self.leds.link_state = None
        on = bool(pc["hardware"].get("picolink"))
        self.picolink_reboot = hardware.set_pico_uart(on)
        if on and pc["enabled"]:
            lk = pc.get("picolink", {})
            link = picolink.PicoLink(self, lk.get("port", "/dev/serial0"), int(lk.get("baud", picolink.BAUD_DEFAULT)))
            try:
                link.start()
                self.picolink = link
            except OSError as e:
                log.warning("UART de las Pico no disponible (¿falta reiniciar tras activarlo?): %s", e)
        return self.picolink_reboot

    picolink_reboot = False

    def onoff_leds(self):
        """Estado de los 4 LED de encendido: miniatura, zumbador, LEDs principales y pantalla."""
        lc = self.cfg["panel"]["leds"]
        return [lc.get("matrix_on", True), bool(self.buzzer.enabled), lc.get("main_on", True), getattr(self.display, "bl_on", True)]

    def power_off(self):
        """Apagado seguro: guarda lo pendiente y apaga la RP."""
        self.cfg.save_now()
        hardware.power("poweroff")

    def toast_toggle(self, name, on):
        self.ui.toast(f"{name}: {'encendido' if on else 'apagado'}")

    def setup_gpio(self):
        if self.gpio:
            self.gpio.close()
            self.gpio = None
        if self.pbuttons:
            self.pbuttons.close()
            self.pbuttons = None
        pc = self.cfg["panel"]
        if pc["enabled"]:
            # Con el panel, el botón único de la v0.1 se retira. Los botones soldados (v0.2) solo se
            # leen si se activan; por defecto el panel se maneja con teclado HID y MIDI USB.
            if pc["hardware"]["buttons"]:
                self.pbuttons = hardware.PanelButtons(pc["pins"], self.panel.button)
            elif pc["hardware"].get("mode_buttons"):
                self.pbuttons = hardware.PanelButtons(pc["mode_pins"], self.panel.button)
            return
        g = self.cfg["gpio"]
        if g["enabled"]:
            self.gpio = hardware.GpioButton(
                int(g["pin"]), int(g["long_ms"]),
                lambda: self.do(self.cfg["gpio"]["short_action"]),
                lambda: self.do(self.cfg["gpio"]["long_action"]))

    # --- modos -----------------------------------------------------------
    def set_mode(self, mode):
        if self.cfg.profile == "organeta":
            mode = "config"                 # la organeta se maneja desde el teléfono: el Wi-Fi nunca se apaga
        with self.lock:
            self.mode = mode
            self.cfg.data["last_mode"] = mode
            self.cfg.save()
            self.led.show(mode, self.audio_ok)
        w = self.cfg["wifi"]
        threading.Thread(target=hardware.wifi_ap, args=(mode == "config", w["ssid"], w["password"]),
                         daemon=True).start()
        self.buzzer.play("config_on" if mode == "config" else "config_off")
        self.note("Modo CONFIG: Wi-Fi encendido" if mode == "config"
                  else "Modo LIVE: Wi-Fi apagado, prioridad a Bluetooth")

    # --- sintetizador ----------------------------------------------------
    def sf_path(self, name):
        path = os.path.join(self.sf_dir, os.path.basename(name or ""))
        if not os.path.isfile(path):
            path = os.path.join(self.sf_dir, DEFAULT_SF)
        return path

    def _synth_loop(self):
        while True:
            try:
                card = hardware.pick_card(self.cfg["audio"]["device"])
                device = f"plughw:CARD={card['id']},DEV=0" if card else None
                need = self.restart_wanted or (device and (device != self.synth.device or not self.synth.running()))
                if need and device:
                    self.restart_wanted = False
                    self.card = card
                    self.note(f"Audio por: {card['name']}")
                    if self.synth.start(device):
                        self.start_fails = 0
                        self.apply_all()
                        hardware.set_card_volume(card["num"], self.cfg["audio"]["card_volume"])
                    else:
                        # Algunas tarjetas USB no aceptan buffers tan chicos: se prueban otros cada vez
                        self.start_fails = getattr(self, "start_fails", 0) + 1
                        steps = [(64, 3), (128, 3), (256, 3), (512, 4)]
                        per, pers = steps[min(self.start_fails, len(steps) - 1)]
                        self.cfg.data["audio"]["period"], self.cfg.data["audio"]["periods"] = per, pers
                        self.restart_wanted = True
                        self.note(f"FluidSynth no pudo abrir la tarjeta de audio; se prueba buffer {per} x {pers}")
                        time.sleep(3)
                elif not device and self.synth.running():
                    self.synth.stop()
                    self.note("Tarjeta de audio desconectada")
                if not device:
                    self.card = None
                ok = self.synth.running()
                if ok and self.pmode == "synth" and self.ui.screen == "home" and self.ui.page == 1:
                    self.voices_cache = self.synth.voice_count() or 0
                if ok != self.audio_ok:
                    self.audio_ok = ok
                    self.led.show(self.mode, ok)
            except Exception:
                log.exception("Error en el ciclo del sintetizador")
            time.sleep(2)

    def apply_all(self):
        c = self.cfg
        with self.synth.lock:
            for i, ch in enumerate(c["channels"]):
                self.apply_channel(i, ch)
            self.synth.gain(c["gain"])
            self.synth.reverb(c["reverb"])
            self.synth.chorus(c["chorus"])
            self.apply_router()

    def apply_channel(self, i, ch=None):
        ch = ch or self.cfg["channels"][i]
        self.synth.select(i, self.sf_path(ch["sf"]), ch["bank"], ch["prog"])
        vol = 0 if i in self.muted else ch["vol"]
        self.synth.cmds([f"cc {i} 7 {vol}", f"cc {i} 10 {ch['pan']}",
                         f"cc {i} 91 {ch['rev']}", f"cc {i} 93 {ch['cho']}",
                         f"cc {i} 72 {self.cfg['release']}"])

    def apply_router(self):
        sampler = self.pmode == "sampler"
        self.synth.router(build_router_rules(self.router_zones(), self.cfg["channels"],
                                             0 if sampler else self.cfg["transpose"], notes=not self.arp.on))

    def instruments(self, sf_name):
        if not self.synth.running():
            return []
        return self.synth.instruments(self.sf_path(sf_name))

    # --- enrutado MIDI automático ----------------------------------------
    def _router_loop(self):
        known = set()
        while True:
            try:
                known = self._route_once(known)
            except Exception:
                log.exception("Error enrutando MIDI")
            time.sleep(0.5)

    def _route_once(self, known):
        clients = alsaseq.read_clients()
        synth = alsaseq.find_client(clients, alsaseq.SYNTH_PREFIX)
        mon = alsaseq.find_client(clients, alsaseq.MONITOR_NAME)
        synth_addr = (synth["id"], 0) if synth else None
        mon_addr = (mon["id"], 0) if mon else None
        midi_cfg = self.cfg["midi"]
        bt_names = {d.get("name") for d in self.cfg["bluetooth"]["devices"].values()}
        devices, seen = [], set()
        for c in clients:
            for p in c["ports"]:
                if not alsaseq.is_source(c, p):
                    continue
                name = c["name"]
                ignored = name in midi_cfg["ignored"]
                ctrl_only = name in midi_cfg["controllers_only"] or name.upper().startswith(PICO_PREFIX)
                want_synth = not ignored and not ctrl_only
                src = (c["id"], p["id"])
                if synth_addr:
                    if want_synth and synth_addr not in p["to"]:
                        alsaseq.aconnect(src, synth_addr)
                    elif not want_synth and synth_addr in p["to"]:
                        alsaseq.aconnect(src, synth_addr, disconnect=True)
                if mon_addr:
                    if not ignored and mon_addr not in p["to"]:
                        alsaseq.aconnect(src, mon_addr)
                    elif ignored and mon_addr in p["to"]:
                        alsaseq.aconnect(src, mon_addr, disconnect=True)
                kind = "usb" if c["type"] == "Kernel" else ("ble" if name in bt_names or "Bluetooth" in p["name"] else "app")
                key = f"{name}|{p['name']}"
                seen.add(key)
                devices.append({"client": c["id"], "port": p["id"], "name": name, "port_name": p["name"],
                                "kind": kind, "ignored": ignored, "controller_only": ctrl_only,
                                "to_synth": want_synth and synth_addr is not None})
                if key not in known:
                    self.note(f"MIDI conectado: {name}")
                    self.leds.flash(1, (0, 120, 255), 0.5)
                    self.buzzer.play("connect")
        for key in known - seen:
            self.note(f"MIDI desconectado: {key.split('|')[0]}")
            self.leds.flash(1, (255, 140, 0), 0.5)
            self.buzzer.play("disconnect")
        self.midi_devices = devices
        return seen

    APP_SRC = (-1, -1)

    def device_name(self, src):
        if tuple(src) == self.APP_SRC:
            return self.app_device
        for d in self.midi_devices:
            if (d["client"], d["port"]) == tuple(src):
                return d["name"]
        return ""

    # --- eventos MIDI para atajos ----------------------------------------
    app_device = "App"

    def inject_midi(self, device, ev, play=True):
        """Evento MIDI que llega por la app (controlador Bluetooth del teléfono): se trata como uno de un dispositivo USB."""
        ch = ev["ch"] & 15
        self.app_device = ("App: " + device)[:80]
        ev = dict(ev, src=self.APP_SRC, ch=ch)
        if play and self.pmode in ("synth", "styles"):
            t, n, v = ev["type"], ev["num"], ev["val"]
            line = {"note_on": f"noteon {ch} {n} {v}", "note_off": f"noteoff {ch} {n}",
                    "cc": f"cc {ch} {n} {v}", "pc": f"prog {ch} {n}",
                    "bend": f"pitch_bend {ch} {v + 8192}"}[t]
            self.synth.send(line)
        self.on_midi(ev)

    def on_midi(self, ev):
        dev = self.device_name(ev["src"])
        self.activity[dev] = time.time()
        if dev.upper().startswith(PICO_PREFIX):
            if self.cfg["panel"]["enabled"]:
                self.panel.pico_event(dev.upper().replace(" ", "-"), ev)
            return
        self.modes_midi(ev)
        if self.cfg["inputs"]["midi"] and not self.learn:
            self._midi_inputs(ev, dev)
        if self.cfg["direct"] and not self.learn:
            self._direct_midi(ev, dev)
        if ev["type"] == "note_on":
            self.held[ev["num"]] = time.time()
        elif ev["type"] == "note_off":
            self.held.pop(ev["num"], None)
        if self.learn and self.learn["kind"] == "midi" and ev["type"] in ("note_on", "cc", "pc"):
            if ev["type"] != "cc" or ev["val"] >= 64:
                self.learn["result"] = {"device": dev, "type": ev["type"].replace("note_on", "note"),
                                        "ch": ev["ch"] + 1, "num": ev["num"]}
                self.learn["done"].set()
                return
        self._check_combo()
        if ev["type"] in ("note_on", "note_off") and self.pmode == "styles":
            self._chord_input()
        for m in self.cfg["mappings"]:
            if m.get("src", "midi") != "midi" or not self._match(m, ev, dev):
                continue
            self.do(m["action"], m.get("arg", 0))
        if ev["type"] == "cc":
            self.cc_last[(dev, ev["ch"], ev["num"])] = ev["val"]

    def _match(self, m, ev, dev):
        if m.get("device") and m["device"] != dev:
            return False
        if m.get("ch") and int(m["ch"]) != ev["ch"] + 1:
            return False
        if int(m.get("num", -1)) != ev["num"]:
            return False
        t = m.get("type")
        if t == "note":
            return ev["type"] == "note_on"
        if t == "pc":
            return ev["type"] == "pc"
        if t == "cc" and ev["type"] == "cc":
            # Un botón manda 127 al apretar y 0 al soltar: se dispara solo al apretar.
            return ev["val"] >= 64 and self.cc_last.get((dev, ev["ch"], ev["num"]), 0) < 64
        return False

    def _check_combo(self):
        combo = self.cfg["combo"]
        now = time.time()
        for n, t in list(self.held.items()):
            if now - t > 30:                # nota perdida sin note-off
                self.held.pop(n, None)
        notes = [int(n) for n in combo.get("notes", [])]
        all_held = combo["enabled"] and notes and all(n in self.held for n in notes)
        if not all_held:
            self.combo_fired = False
            if self.combo_timer:
                self.combo_timer.cancel()
                self.combo_timer = None
            return
        if self.combo_fired or self.combo_timer:
            return

        def fire():
            self.combo_timer = None
            if all(n in self.held for n in notes) and not self.combo_fired:
                self.combo_fired = True
                self.note("Combinación de teclas detectada")
                self.do(combo["action"])
        self.combo_timer = threading.Timer(int(combo["hold_ms"]) / 1000.0, fire)
        self.combo_timer.daemon = True
        self.combo_timer.start()

    # --- teclados HID ----------------------------------------------------
    def on_key(self, devname, key, pressed=True):
        if key is None:
            self.note(f"Teclado conectado: {devname}")
            self.leds.flash(1, (0, 120, 255), 0.5)
            return
        if self.learn and self.learn["kind"] == "key":
            if pressed:
                self.learn["result"] = {"key": key, "device": devname}
                self.learn["done"].set()
            return
        handled = self._direct("key", lambda m: m.get("key") == key, pressed)
        btn = self.cfg["inputs"]["keys"].get(key)
        if btn:
            self.virtual(btn, pressed)
            return
        m = self.cfg["hid"]["keys"].get(key)
        if m and pressed:
            self.do(m["action"], m.get("arg", 0))
        elif pressed and not handled and not m:
            self.leds.flash(0, (255, 0, 0), 0.12)        # tecla sin función en este modo

    JOY = {"joy_up": ("y", 127), "joy_down": ("y", 0), "joy_left": ("x", 0), "joy_right": ("x", 127)}

    def virtual(self, name, pressed):
        """Botón del panel que viene de un teclado HID, un dispositivo MIDI USB o la web."""
        if name in self.JOY:
            axis, val = self.JOY[name]
            self.panel.joystick(axis, val if pressed else 64)
        else:
            self.panel.button(name, pressed)

    def _direct(self, kind, match, pressed):
        """Asignaciones directas por modo. Devuelve True si alguna aplicó."""
        hit = False
        for m in self.cfg["direct"]:
            if m.get("kind") != kind or not match(m):
                continue
            if m.get("mode") not in ("*", "", None, self.pmode):
                continue
            hit = True
            act, arg = m["action"], m.get("arg", 0)
            if pressed:
                self.panel.down["d:" + m["id"]] = (act, arg)
                self.do(act, arg)
            else:
                a = self.panel.down.pop("d:" + m["id"], None)
                if a:
                    self.do_release(*a)
        return hit

    def _direct_midi(self, ev, dev):
        t, e = ev["type"], ev["type"]
        if e not in ("note_on", "note_off", "cc", "pc"):
            return

        def match(m):
            if m.get("device") and m["device"] != dev:
                return False
            if m.get("ch") and int(m["ch"]) != ev["ch"] + 1:
                return False
            if int(m.get("num", -1)) != ev["num"]:
                return False
            kind = m.get("type")
            return (kind == "note" and e in ("note_on", "note_off")) or (kind == "cc" and e == "cc") or \
                   (kind == "pc" and e == "pc")
        if e == "note_on" or (e == "cc" and ev["val"] >= 64 and self.cc_last.get((dev, ev["ch"], ev["num"]), 0) < 64) or e == "pc":
            self._direct("midi", match, True)
            if e == "pc":
                self._direct("midi", match, False)
        elif e == "note_off" or (e == "cc" and ev["val"] < 64 and self.cc_last.get((dev, ev["ch"], ev["num"]), 0) >= 64):
            self._direct("midi", match, False)

    def _midi_inputs(self, ev, dev):
        for m in self.cfg["inputs"]["midi"]:
            if m.get("device") and m["device"] != dev:
                continue
            if m.get("ch") and int(m["ch"]) != ev["ch"] + 1:
                continue
            if int(m.get("num", -1)) != ev["num"]:
                continue
            t, e = m.get("type"), ev["type"]
            if t == "note" and e in ("note_on", "note_off"):
                self.virtual(m["button"], e == "note_on")
            elif t == "cc" and e == "cc":
                self.virtual(m["button"], ev["val"] >= 64)
            elif t == "pc" and e == "pc":
                self.virtual(m["button"], True)
                self.virtual(m["button"], False)

    def learn_wait(self, kind, timeout=15):
        self.learn = {"kind": kind, "done": threading.Event(), "result": None}
        self.leds.flash(1, (0, 0, 255), timeout)
        try:
            self.learn["done"].wait(timeout)
            return self.learn["result"]
        finally:
            self.learn = None
            self.leds.flashes.pop(1, None)
            self.leds.flash(1, (0, 255, 0), 0.5)

    # --- acciones --------------------------------------------------------
    def do(self, action, arg=0):
        try:
            arg = int(arg or 0)
        except (TypeError, ValueError):
            arg = 0
        c = self.cfg.data
        s = self.synth
        if not action or action == "none":
            return
        log.info("Acción %s %s", action, arg)
        self.leds.flash(0, (0, 255, 0), 0.12)
        if action == "mode_toggle":
            self.set_mode("live" if self.mode == "config" else "config")
        elif action == "metro_visual_toggle":
            lc = self.cfg["panel"]["leds"]
            lc["metro_visual"] = not lc.get("metro_visual", True)
            self.cfg.save()
            self.toast_toggle("Metrónomo visual", lc["metro_visual"])
        elif action == "mode_config":
            self.set_mode("config")
        elif action == "mode_live":
            self.set_mode("live")
        elif action == "reverb_toggle":
            c["reverb"]["on"] = not c["reverb"]["on"]
            s.reverb(c["reverb"])
            self.note("Reverb " + ("encendido" if c["reverb"]["on"] else "apagado"))
        elif action in ("reverb_up", "reverb_down"):
            r = c["reverb"]
            r["level"] = round(clamp(r["level"] + (0.1 if action == "reverb_up" else -0.1), 0, 1), 2)
            r["on"] = True
            s.reverb(r)
        elif action == "chorus_toggle":
            c["chorus"]["on"] = not c["chorus"]["on"]
            s.chorus(c["chorus"])
            self.note("Chorus " + ("encendido" if c["chorus"]["on"] else "apagado"))
        elif action in ("chorus_up", "chorus_down"):
            ch = c["chorus"]
            ch["level"] = round(clamp(ch["level"] + (0.5 if action == "chorus_up" else -0.5), 0, 10), 2)
            ch["on"] = True
            s.chorus(ch)
        elif action in ("gain_up", "gain_down"):
            c["gain"] = round(clamp(c["gain"] + (0.05 if action == "gain_up" else -0.05), 0, 2), 2)
            s.gain(c["gain"])
        elif action in ("prog_next", "prog_prev"):
            self.step_program(clamp(arg or 1, 1, 16) - 1, 1 if action == "prog_next" else -1)
        elif action == "preset":
            self.load_preset(clamp(arg or 1, 1, PRESET_SLOTS) - 1)
        elif action in ("preset_next", "preset_prev"):
            slots = [i for i, p in enumerate(c["presets"]) if p]
            if slots:
                pos = slots.index(self.preset_index) if self.preset_index in slots else -1
                pos = (pos + (1 if action == "preset_next" else -1)) % len(slots)
                self.load_preset(slots[pos])
        elif action in ("transpose_up", "transpose_down", "transpose_reset"):
            t = 0 if action == "transpose_reset" else c["transpose"] + (1 if action == "transpose_up" else -1)
            self.set_transpose(t)
        elif action == "channel_mute":
            i = clamp(arg or 1, 1, 16) - 1
            self.muted ^= {i}
            s.cc(i, 7, 0 if i in self.muted else c["channels"][i]["vol"])
            self.note(f"Canal {i + 1} " + ("silenciado" if i in self.muted else "activo"))
        elif action == "panic":
            s.panic()
            self.buzzer.play("panic")
            self.held.clear()
            self.note("Pánico: todas las notas apagadas")
        elif action == "test_note":
            s.test_note(clamp(arg or 1, 1, 16) - 1)
        else:
            self.do_panel(action, arg)
        self.cfg.save()

    def set_transpose(self, t):
        self.cfg.data["transpose"] = clamp(int(t), -24, 24)
        self.synth.cmds([f"cc {i} 123 0" for i in range(16)])   # evita notas colgadas
        self.apply_router()
        self.note(f"Transposición: {self.cfg['transpose']:+d}")
        self.cfg.save()

    def step_program(self, i, step):
        ch = self.cfg["channels"][i]
        insts = [x for x in self.instruments(ch["sf"]) if x["bank"] == ch["bank"]]
        if insts:
            progs = [x["prog"] for x in insts]
            pos = progs.index(ch["prog"]) if ch["prog"] in progs else -1
            ch["prog"] = progs[(pos + step) % len(progs)]
            name = next(x["name"] for x in insts if x["prog"] == ch["prog"])
        else:
            ch["prog"] = (ch["prog"] + step) % 128
            name = str(ch["prog"])
        self.apply_channel(i)
        self.note(f"Canal {i + 1}: {name}")
        self.cfg.save()

    # --- panel: modos, efectos, joystick, estilos --------------------------
    @property
    def pmode(self):
        return self.cfg["panel"]["mode"]

    def set_panel_mode(self, mode, quiet=False):
        keys = [k for k, _ in MODES]
        if mode not in keys:
            return
        with self.lock:
            old = self.cfg.data["panel"]["mode"]
            self.cfg.data["panel"]["mode"] = mode
            self.leave_mode(old, mode)
            self.leds.mode_index = keys.index(mode)
            self.leds.mode_pending = None
            self.leds.mode_blink = self.ui.screen == "mode"
            self.leds.metro = None
        if not quiet:
            self.buzzer.play("mode", keys.index(mode) + 1)
            self.note("Modo: " + dict(MODES)[mode])
        self.ui.dirty = True
        self.cfg.save()

    def active_channels(self):
        """Canales de salida que usan las zonas (sin la batería): donde sonará el joystick."""
        out = set()
        for z in self.cfg["zones"]:
            if z.get("on", True):
                if int(z.get("out", 0)):
                    out.add(int(z["out"]) - 1)
                elif int(z.get("in", 0)):
                    out.add(int(z["in"]) - 1)
                else:
                    out.update(range(16))
        out.discard(9)
        return sorted(out)

    FX_SCALE = {"chorus": 5.0, "volume": 1.5}

    def get_fx(self):
        c = self.cfg
        return {"reverb": round(c["reverb"]["level"] * 127), "chorus": round(c["chorus"]["level"] / 5.0 * 127),
                "release": int(c["release"]), "volume": round(c["gain"] / 1.5 * 127)}

    def set_fx(self, name, v):
        """Sliders de efectos (0-127): reverb, chorus, release (CC72) y volumen general."""
        v = clamp(int(v), 0, 127)
        if self.fx_last.get(name) == v:
            return
        self.fx_last[name] = v
        c = self.cfg.data
        if name == "reverb":
            c["reverb"]["level"] = round(v / 127, 3)
            c["reverb"]["on"] = v > 0
            self.synth.reverb(c["reverb"])
        elif name == "chorus":
            c["chorus"]["level"] = round(v / 127 * 5.0, 3)
            c["chorus"]["on"] = v > 0
            self.synth.chorus(c["chorus"])
        elif name == "release":
            c["release"] = v
            self.synth.cmds([f"cc {i} 72 {v}" for i in range(16)])
        elif name == "volume":
            c["gain"] = round(v / 127 * 1.5, 3)
            self.synth.gain(c["gain"])
        elif name == "style_volume":
            self.cfg.data["styles"]["volume"] = round(v / 127 * 1.5, 3)
            self.player.set_master(self.cfg["styles"]["volume"])
        elif name == "tempo":
            self.style.set_tempo(60 + v * 2)
            self.cfg.data["styles"]["tempo"] = self.style.tempo
        elif name == "sampler_filter":
            self.sampler.set_filter(v / 127)
        elif name == "sampler_attack":
            self.sampler.set_env(attack=v)
        elif name == "sampler_release":
            self.sampler.set_env(release=v)
        elif name == "sampler_bend":
            self.sampler.set_bend(int(v / 127 * 16383))
        elif name.startswith("loop_vol_"):
            self.looper.set_volume(int(name[9:]) - 1, v / 127)
        elif name.startswith("style_vol_"):
            self.player.set_volume(int(name[10:]), v / 100)
        else:
            return
        self.ui.dirty = True
        self.cfg.save()

    def set_bend(self, val):
        self.synth.cmds([f"pitch_bend {ch} {val}" for ch in self.active_channels()])

    def set_wah(self, amount):
        """Wah-wah: sube el corte del filtro (CC74) y la resonancia (CC71) con el eje X."""
        v = int(amount * 63)
        if v == self.wah_last:
            return
        self.wah_last = v
        lines = []
        for ch in self.active_channels():
            lines += [f"cc {ch} 74 {64 + v}", f"cc {ch} 71 {64 + v // 2}"]
        self.synth.cmds(lines)

    def set_touch_calibration(self, res):
        self.cfg.data["display"]["touch"].update(res)
        self.cfg.save_now()
        self.note("Táctil calibrado")

    def do_panel(self, action, arg):
        ui = self.ui
        if action.startswith("screen_"):
            name = action[7:]
            if ui.screen == name:
                ui.back()
            else:
                ui.open(name)
        elif action == "panel_mode":
            self.set_panel_mode([k for k, _ in MODES][clamp(arg or 1, 1, 5) - 1])
        elif action == "rec_toggle":
            if self.recorder.active:
                path = self.recorder.stop()
                self.buzzer.play("rec_stop")
                self.note("Grabación guardada: " + os.path.basename(path) if path else "Grabación vacía: no se guardó")
                ui.toast("Guardado" if path else "Nada que guardar")
            else:
                if self.recorder.audio_in:
                    self._ensure_capture()
                if self.recorder.start():
                    self.buzzer.play("rec")
                    self.note("Grabando…")
                else:
                    self.buzzer.play("error")
                    ui.toast(self.recorder.warning or "No se pudo grabar")
            ui.dirty = True
        elif not self.do_mode_action(action, arg):
            log.warning("Acción desconocida: %s", action)

    # --- presets ---------------------------------------------------------
    PRESET_KEYS = ("channels", "zones", "reverb", "chorus", "gain", "transpose", "release", "arp",
                   "metronome", "sustain_latch")

    def save_preset(self, slot, name):
        snap = {k: copy.deepcopy(self.cfg[k]) for k in self.PRESET_KEYS}
        snap["name"] = name or f"Preset {slot + 1}"
        snap["style"] = dict(self.style.snapshot(), file=self.cfg["styles"].get("file", ""),
                             chord_mode=self.cfg["styles"].get("chord_mode", "fingered"))
        snap["pmode"] = self.pmode
        if any(p.audio is not None for p in self.sampler.pads):
            snap["kit"] = self.sampler.save_kit(self.sampler.kit if self.sampler.kit != "Kit nuevo" else f"Preset{slot + 1}")
        if self.pmode == "looper" and any(t.state != "empty" for t in self.looper.tracks):
            self.looper.save(slot + 1)
            snap["loops"] = slot + 1
        self.cfg.data["presets"][slot] = snap
        self.cfg.save_now()
        self.note(f"Preset {slot + 1} guardado: {snap['name']}")

    def load_preset(self, slot):
        p = self.cfg["presets"][slot]
        if not p:
            return
        for k in self.PRESET_KEYS:
            if k in p:
                self.cfg.data[k] = copy.deepcopy(p[k])
        self.preset_index = slot
        sty = p.get("style") or {}
        if sty.get("file") and (self.style.file is None
                                or self.style.name != os.path.splitext(os.path.basename(sty["file"]))[0]):
            self.load_style(sty["file"], quiet=True)
        if sty.get("chord_mode"):
            self.cfg.data["styles"]["chord_mode"] = sty["chord_mode"]
        self.style.restore(sty)
        self.transport.bpm = self.style.tempo
        self.cfg.data["styles"].update(tempo=self.style.tempo, key=self.style.key)
        self.apply_mode_config()
        if p.get("kit") and p["kit"] != self.sampler.kit:
            self.sampler.load_kit(p["kit"])
        if p.get("pmode") in dict(MODES) and p["pmode"] != self.pmode:
            self.set_panel_mode(p["pmode"], quiet=True)
        if p.get("loops") and self.pmode == "looper":
            self.looper.load(p["loops"])
        self.synth.cmds([f"cc {i} 123 0" for i in range(16)])
        self.apply_all()
        self.note(f"Preset {slot + 1}: {p.get('name', '')}")
        self.cfg.save()

    def screen_info(self):
        c = self.cfg
        p = c["presets"][self.preset_index] if 0 <= self.preset_index < len(c["presets"]) else None
        ch = c["channels"][0]
        inst = f"{ch['bank']}:{ch['prog']}"
        for x in self.synth.inst_cache.get(self.sf_path(ch["sf"]), []):
            if x["bank"] == ch["bank"] and x["prog"] == ch["prog"]:
                inst = x["name"]
        return {"mode": self.pmode, "wifi": self.mode, "audio_ok": self.audio_ok,
                "rec": self.recorder.active, "rec_s": self.recorder.elapsed(),
                "last_rec": self.recorder.last_file,
                "preset_name": p["name"] if p else "Sin preset", "instrument": inst,
                "transpose": c["transpose"], "fx": self.get_fx(), "style": self.style.view(),
                "devices": len([d for d in self.midi_devices if d["to_synth"]]),
                "recorder": self.recorder.view(), "looper": self.looper.view(), "sampler": self.sampler.view(),
                "arp": self.arp.view(), "metro": c["metronome"]["on"], "bpm": self.transport.bpm,
                "pad_sel": self.pad_sel, "loop_sel": self.loop_sel, "audio_in": bool(self.capture and self.capture.running),
                "favs": len(c["favorites"]), "split": c["styles"]["split"], "layer": len(c["zones"]) > 1,
                "held": sorted(self.held), "voices": self.voices_cache, "system": self._system(),
                "chord_mode": c["styles"]["chord_mode"]}

    def _system(self):
        now = time.time()
        if now - self._sys_t > 5:
            self._sys_t = now
            self._sys = hardware.system_info()
        return self._sys

    # --- estado para la web ----------------------------------------------
    def status(self):
        now = time.time()
        devs = [dict(d, active=now - self.activity.get(d["name"], 0) < 0.6) for d in self.midi_devices]
        return {
            "mode": self.mode,
            "audio_ok": self.audio_ok,
            "card": self.card["name"] if self.card else None,
            "midi": devs,
            "hid": self.hid.names(),
            "passkey": self.bt.passkey,
            "scanning": self.bt.scanning,
            "events": list(self.events)[:25],
            "system": hardware.system_info(),
            "transpose": self.cfg["transpose"],
            "gain": self.cfg["gain"],
            "reverb_on": self.cfg["reverb"]["on"],
            "chorus_on": self.cfg["chorus"]["on"],
            "muted": sorted(self.muted),
            "preset": self.preset_index,
            "panel": {"mode": self.pmode, "screen": self.ui.screen, "nav": self.ui.nav,
                      "display": self.display.ok, "leds": bool(self.leds.strip),
                      "buttons": sorted(self.pbuttons.buttons) if self.pbuttons else [],
                      "rec": self.recorder.active, "rec_s": round(self.recorder.elapsed()),
                      "style": self.style.view(), "looper": self.looper.view(), "sampler": self.sampler.view(),
                      "recorder": self.recorder.view(), "arp": self.arp.view(),
                      "metro": self.cfg["metronome"]["on"], "bpm": round(self.transport.bpm, 1)},
        }
