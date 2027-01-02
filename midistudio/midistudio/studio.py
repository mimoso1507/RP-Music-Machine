"""Núcleo de MIDI Studio: une sintetizador, MIDI, Bluetooth, teclados, GPIO y modos."""
import collections
import copy
import logging
import os
import threading
import time

from . import alsaseq, hardware
from .bluetooth import Bluetooth
from .buzzer import Buzzer
from .chord import detect_chord
from .config import CHANNEL_FX, DEFAULT_SF, PRESET_SLOTS, REC_DIR, SF_DIR
from .hid import HidKeys
from .leds import Leds
from .panel import PICO_PREFIX, Panel
from .modes import ACTIONS_MODES, ModesMixin
from .v21 import ACTIONS_V21, V21Mixin
from . import panel30 as panel30mod
from .tft import Display
from .ui import MODES, Ui
from .apagado import PowerShortcut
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
    "channel_solo": "Solo del canal",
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
    "panel_mode": "Elegir modo (1 Sintetizador ... 5 Multipistas)",
    "rec_toggle": "Multipistas: grabar / parar el plato elegido",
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
ACTIONS.update(ACTIONS_V21)
DRUM_CH_INDEX = 9               # canal 10: la batería no lleva sustain
SLIDER_TARGETS = {"none": "Nada", "reverb": "Reverb", "chorus": "Chorus", "release": "Release",
                  "volume": "Volumen general", "style_volume": "Volumen del estilo", "tempo": "Tempo",
                  "sampler_filter": "Sampler: filtro", "sampler_attack": "Sampler: ataque",
                  "sampler_release": "Sampler: release", "sampler_bend": "Sampler: pitch",
                  **{f"loop_vol_{i}": f"Looper: volumen pista {i}" for i in range(1, 9)},
                  **{f"style_vol_{c}": f"Estilo: volumen {n}" for c, n in
                     ((8, "ritmo 1"), (9, "ritmo 2"), (10, "bajo"), (11, "acorde 1"), (12, "acorde 2"),
                      (13, "pad"), (14, "frase 1"), (15, "frase 2"))}}
ACTIONS_WITH_CHANNEL = ("prog_next", "prog_prev", "channel_mute", "channel_solo")


# Generadores SF2 que FluidSynth deja cambiar por canal con NRPN (SoundFont 2.01, NRPN MSB 120)
GEN_FILTER_FC, GEN_FILTER_Q, GEN_ATTACK, GEN_DECAY, GEN_RELEASE = 8, 9, 34, 36, 38


def _nrpn_gen(i, gen, units, scale):
    """Desplaza el generador «gen» del canal i en «units» (centésimas, centibelios o timecents).
    FluidSynth multiplica el dato (centrado en 8192) por «scale» según el generador."""
    # Solo el byte alto (CC 6), sin CC 38: FluidSynth 2.4 aplica el NRPN también al llegar el CC 38, con el byte
    # alto todavía en 0, y eso cerraba el filtro del todo (canal mudo). 7 bits alcanzan (pasos de 128 × scale).
    msb = max(0, min(127, int(round((8192 + units / scale) / 128))))
    return [f"cc {i} 99 120", f"cc {i} 98 {gen}", f"cc {i} 6 {msb}"]


def _rpn(i, num, msb, lsb=0):
    return [f"cc {i} 101 0", f"cc {i} 100 {num}", f"cc {i} 38 {lsb}", f"cc {i} 6 {msb}"]


def channel_fx_cmds(i, ch):
    """Comandos de consola de los efectos por canal (expresión, filtro, envolvente, vibrato, pitch bend, afinación)."""
    g = lambda k: ch.get(k, CHANNEL_FX[k])           # noqa: E731
    fine = 8192 + round(clamp(g("fine"), -100, 100) * 8191 / 100)
    cmds = [f"cc {i} 11 {g('expr')}", f"cc {i} 1 {g('mod')}"]
    cmds += _nrpn_gen(i, GEN_FILTER_FC, (g("bright") - 64) * 75, 2)       # ±4800 centésimas
    cmds += _nrpn_gen(i, GEN_FILTER_Q, g("reso") * 1.5, 1)                # hasta +19 dB
    cmds += _nrpn_gen(i, GEN_ATTACK, (g("atk") - 64) * 56, 2)             # ±3600 timecents (×8 o ÷8 el tiempo)
    cmds += _nrpn_gen(i, GEN_DECAY, (g("dec") - 64) * 56, 2)
    cmds += _nrpn_gen(i, GEN_RELEASE, (g("rel") - 64) * 56, 2)
    cmds += _rpn(i, 0, clamp(g("pbr"), 0, 24))
    cmds += _rpn(i, 1, fine >> 7, fine & 127)
    cmds += _rpn(i, 2, 64 + clamp(g("coarse"), -24, 24))
    cmds += [f"cc {i} 101 127", f"cc {i} 100 127"]                       # nada seleccionado: el teclado no los cambia
    return cmds


def boot_seconds(path="/proc/uptime"):
    """Segundos desde que se encendió la RP."""
    try:
        with open(path) as f:
            return float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class Studio(V21Mixin, ModesMixin):
    def __init__(self, cfg, sf_dir=SF_DIR):
        self.cfg = cfg
        self.sf_dir = sf_dir
        self.boot_times = {}               # 0.33.1: segundos desde el encendido en que pasó cada tramo del arranque
        self.mode = "config"
        self.events = collections.deque(maxlen=60)
        self.synth = Synth(lambda: self.cfg["audio"])
        self.live = {}                     # canal -> {nota: hora}: qué canales suenan (luz de la Mezcla)
        self.synth.on_note = self.note_activity
        self.card = None
        self.audio_ok = False
        self.restart_wanted = False
        self.synth_sig = None
        self.bt_state = {"using": "none", "name": "", "adapters": []}
        self._as_keys = set()              # teclas apretadas (sustain automático)
        self._as_down = False              # el pedal automático está apretado
        self._as_real = False              # el pedal real del teclado está apretado
        self._as_timer = None
        self._as_lock = threading.RLock()
        self._as_fade = None               # desvanecimiento en curso: threading.Event para cortarlo
        self._as_ins = set()               # canales de entrada tocados mientras el pedal automático está apretado
        self.midi_devices = []
        self.activity = {}                 # nombre del dispositivo -> hora del último evento
        self.held = {}                     # nota -> hora (para la combinación de teclas)
        self.combo_timer = None
        self.combo_fired = False
        self.cc_last = {}
        self.learn = None
        self.preset_index = 0
        self.muted = set()
        self.midi_log = collections.deque(maxlen=80)
        self.solo = set()
        self.led = hardware.Led(int((cfg.data.get("led_afuera") or {}).get("brillo", 100)))
        t = threading.Timer(40.0, self._revisar_led_afuera)   # 0.39.0: si el brillo por PWM no cargó, volver a normal
        t.daemon = True
        t.start()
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
        self.init_v21()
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
        self.power_sc = PowerShortcut(self)
        self.lock = threading.RLock()

    # --- registro --------------------------------------------------------
    def _revisar_led_afuera(self):
        """0.39.0: con el brillo del LED de afuera bajado, config.txt carga el overlay rp-led-brillo. Si en este
        arranque el kernel no creó el LED «afuera», el LED vuelve a como venía de fábrica (al siguiente arranque) y
        el GPIO24 se prende ya mismo."""
        try:
            if self.led.redetectar():
                return
            if not hardware.led_config_pwm():
                return
            cambio, err = hardware.led_config_poner(False)
            hardware.run("pinctrl", "set", "24", "op", "dh", timeout=5)
            self.note("LED de afuera: el brillo por software no cargó en este arranque; queda encendido normal"
                      + ("" if cambio else f" ({err or 'config.txt sin cambios'})") + ".")
        except Exception as e:                    # nunca debe tumbar el programa
            log.warning("Revisión del LED de afuera: %s", e)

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
        # Primero el sonido (0.29.0): FluidSynth arranca en cuanto aparece la tarjeta, sin esperar al Wi-Fi, la
        # pantallita ni el Bluetooth.
        self.started_at = time.time()
        threading.Thread(target=self._synth_loop, daemon=True, name="synth").start()
        threading.Thread(target=self._router_loop, daemon=True, name="router").start()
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
        self._safe("Bluetooth interno y DAC", self.setup_boot_hw)
        self._safe("0.21.0", self.start_v21)
        threading.Thread(target=lambda: self._safe("Multipistas", self.start_multi), daemon=True, name="mp-inicio").start()
        self._safe("conexión USB con la app", self.setup_usb_app)
        threading.Thread(target=self._bt_start_late, daemon=True, name="bt-inicio").start()
        threading.Thread(target=self._boot_tweaks, daemon=True, name="arranque-rapido").start()
        self._safe("teclado HID", self.hid.start)
        self._safe("monitor MIDI", self.monitor.start)
        threading.Thread(target=self._wifi_watch, daemon=True, name="wifi").start()
        threading.Thread(target=self._bt_watch, daemon=True, name="btusb").start()
        threading.Thread(target=self._panel_rec_loop, daemon=True, name="panel-graba").start()

    def _panel_rec_loop(self):
        """0.33.1: avisa al panel (CC 117) si se está grabando o reproduciendo, para sus LEDs del metrónomo."""
        while True:
            time.sleep(0.25)
            try:
                if self.panel30.present():
                    self.panel30.send_rec_state()
                    self.mp_teclas.enviar_rol()     # 0.36.0: platos / teclas del Multipistas (CC 120)
            except Exception:
                log.exception("Estado de grabación al panel")
                time.sleep(5)

    def _bt_start_late(self):
        """El Bluetooth ya no retrasa el sonido (0.29.0): se espera a que bluetoothd esté listo y luego se abre."""
        for _ in range(40):
            code, out = hardware.run("systemctl", "is-active", "bluetooth", timeout=3)
            if out.strip() == "active":
                break
            time.sleep(0.5)
        self._safe("Bluetooth", self.bt.start)

    BOOT_TWEAKS = "/usr/local/sbin/rp-arranque-rapido"

    def _boot_tweaks(self):
        """Una vez por versión: quita el multiarranque y aligera el arranque (lo nota al encender la próxima vez)."""
        from . import __version__
        mark = os.path.join(os.path.dirname(SF_DIR), f".arranque-rapido-{__version__}")
        if os.path.exists(mark) or not os.path.exists(self.BOOT_TWEAKS):
            return
        dlna = "on" if self.module_on("player") else "off"
        code, out = hardware.run(self.BOOT_TWEAKS, "--dlna", dlna, timeout=300)   # 0.32.0: puede agrandar la raíz
        log.info("Arranque rápido: %s", out.strip())
        if code == 0:
            try:
                open(mark, "w").close()
            except OSError:
                pass

    def setup_boot_hw(self):
        """config.txt: Bluetooth interno siempre apagado y el DAC I2S solo si está marcado (Panel → hardware)."""
        self.boot_reboot = hardware.set_boot_hw(bool(self.cfg["audio"].get("dac")))
        return self.boot_reboot

    boot_reboot = False
    usb_app_reboot = False

    def setup_usb_app(self):
        """Conexión USB con la app (Ajustes): cambia config.txt y pide reiniciar la RP."""
        self.usb_app_reboot = hardware.set_usb_gadget(bool(self.cfg["usb_app"].get("on")))
        return self.usb_app_reboot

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
        threading.Thread(target=self.apply_wifi, daemon=True).start()
        self.buzzer.play("config_on" if mode == "config" else "config_off")
        self.note("Modo CONFIG: Wi-Fi encendido" if mode == "config"
                  else "Modo LIVE: Wi-Fi apagado, prioridad a Bluetooth")

    KNOWN_MAX = 20                 # recuerda todas las redes a las que se conectó (hasta 20)

    def known_networks(self):
        """0.38.1: redes guardadas [{ssid, password}], la elegida primero. Antes solo se guardaba una y al pasar a la
        zona Wi-Fi del celular se perdía la de la casa."""
        w = self.cfg.data["wifi"]
        known = [n for n in w.get("known") or [] if isinstance(n, dict) and n.get("ssid")]
        cur = w.get("client_ssid")
        if cur and not any(n["ssid"] == cur for n in known):
            known.insert(0, {"ssid": cur, "password": w.get("client_password", "")})
        known.sort(key=lambda n: n["ssid"] != cur)
        w["known"] = known[:self.KNOWN_MAX]
        return w["known"]

    def remember_network(self, ssid, password):
        w = self.cfg.data["wifi"]
        known = [n for n in self.known_networks() if n["ssid"] != ssid]
        w["known"] = ([{"ssid": ssid, "password": password}] + known)[:self.KNOWN_MAX]

    def apply_wifi(self, quick=False):
        """Enciende el Wi-Fi como se haya elegido: red propia o conectada a la tuya. Si tu red falla, prueba las otras
        redes guardadas que vea; si ninguna funciona vuelve a la propia para que nunca te quedes sin acceso, y luego la
        sigue buscando sola (ver _wifi_watch)."""
        if not hasattr(self, "_wifi_lock"):
            self._wifi_lock = threading.Lock()
        with self._wifi_lock:
            w = self.cfg["wifi"]
            self.wifi_fallback = False
            self.wifi_net = None
            if self.mode != "config":
                hardware.wifi_ap(False)
                return
            if w.get("mode") == "client" and w.get("client_ssid"):
                known = self.known_networks()
                first = known[0]
                if not quick:
                    self.note(f"Conectando a la red «{first['ssid']}»…")
                tried = [first]
                ok = hardware.wifi_client(first["ssid"], first.get("password", ""), attempts=1 if quick else 3)
                if not ok:
                    self.wifi_error = {"ssid": first["ssid"], "why": hardware.wifi_last_error, "t": time.time()}
                    if len(known) > 1:
                        seen = hardware.wifi_visible()
                        for n in known[1:]:
                            if n["ssid"] in seen:
                                tried.append(n)
                                if hardware.wifi_client(n["ssid"], n.get("password", ""), attempts=1):
                                    ok = True
                                    break
                if ok:
                    net = tried[-1]["ssid"]
                    self.wifi_lost = 0
                    self.wifi_error = None
                    self.wifi_net = net
                    self.note(f"Conectada a «{net}»"
                              + (" (otra red guardada)" if net != first["ssid"] else "") + ": web en " + ", ".join(
                                  f"http://{ip}:{self.cfg['web']['port']}" for ip in hardware.ip_addresses()))
                    return
                if not quick or getattr(self, "_wifi_err_said", None) != self.wifi_error.get("why"):
                    self._wifi_err_said = self.wifi_error.get("why")
                    self.note(f"No se pudo conectar a «{first['ssid']}»: {self.wifi_error.get('why') or 'sin motivo'}."
                              " Se vuelve a la red propia de la RP y se seguirá buscando tu red sola")
                self.wifi_fallback = True
            hardware.wifi_ap(True, w["ssid"], w["password"])

    def _bt_watch(self):
        """Detecta el dongle Bluetooth USB al arrancar y al enchufarlo o quitarlo, y elige el adaptador."""
        last = None
        while True:
            try:
                st = hardware.prefer_usb_bluetooth()
                self.bt_state = st
                key = (st["using"], tuple(a["id"] for a in st["adapters"]))
                if key != last:
                    if st["using"] == "usb":
                        self.note(f"Bluetooth: dongle USB «{st['name']}» detectado; se usa en vez del interno "
                                  "(Wi-Fi y Bluetooth a la vez)")
                    elif st["using"] == "internal":
                        self.note("Bluetooth: se usa el interno de la RP (sin dongle USB)")
                    else:
                        self.note("Bluetooth: no hay ningún adaptador")
                    if last is not None:
                        self.bt.restart()
                    last = key
            except Exception:
                log.exception("Error revisando el adaptador Bluetooth")
            time.sleep(8)

    def _wifi_watch(self, sleep=time.sleep, forever=True):
        """Si la RP está conectada a tu red y la pierde por más de un minuto, vuelve a su red propia. Mientras esté en
        su red propia por no encontrar la tuya, la vuelve a buscar (cada minuto, luego cada 5), pero solo si nadie
        está conectado a la red propia, para no dejarte sin la web."""
        while True:
            sleep(20)
            try:
                w = self.cfg["wifi"]
                if self.mode == "config" and w.get("mode") == "client" and w.get("client_ssid"):
                    if getattr(self, "wifi_fallback", False):
                        self._wifi_wait = getattr(self, "_wifi_wait", 0) + 20
                        # 0.38.1: antes, si un aparato estaba conectado a la red propia (un celular se conecta solo),
                        # no volvía a buscar tu red nunca. Ahora solo espera mientras alguien use la web.
                        web_idle = time.time() - getattr(self, "web_seen", 0) > 300
                        if self._wifi_wait >= min(60 * (1 + getattr(self, "wifi_retries", 0)), 300) \
                                and (web_idle or not hardware.wifi_ap_clients()):
                            self._wifi_wait = 0
                            self.wifi_retries = getattr(self, "wifi_retries", 0) + 1
                            self.apply_wifi(quick=True)
                            if not self.wifi_fallback:
                                self.wifi_retries = 0
                    else:
                        self._wifi_wait = 0
                        self.wifi_lost = 0 if hardware.ip_addresses() else getattr(self, "wifi_lost", 0) + 1
                        if self.wifi_lost >= 3:
                            self.wifi_lost = 0
                            self.note("Se perdió la red Wi-Fi: se vuelve a la red propia de la RP")
                            self.wifi_fallback = True
                            hardware.wifi_ap(True, w["ssid"], w["password"])
            except Exception:
                log.exception("Error vigilando el Wi-Fi")
            if not forever:
                return

    # --- sintetizador ----------------------------------------------------
    def sf_path(self, name):
        path = os.path.join(self.sf_dir, os.path.basename(name or ""))
        if not os.path.isfile(path):
            path = os.path.join(self.sf_dir, DEFAULT_SF)
        return path

    # --- sustain automático ------------------------------------------------
    def _as_pedal(self, on):
        self._as_down = on
        self.synth.cmds([f"cc {i} 64 {127 if on else 0}" for i in range(16) if i != DRUM_CH_INDEX])

    def _as_cancel(self):
        if self._as_timer:
            self._as_timer.cancel()
            self._as_timer = None
        if self._as_fade:                   # una nota nueva corta el desvanecimiento y el volumen vuelve al instante
            self._as_fade.set()
            self._as_fade = None
            self._as_expr(1.0)

    def _as_out_channels(self):
        """Canales de salida a los que llega lo que tocaste (según el enrutado: zonas o «Todo junto»), sin la batería."""
        outs = set()
        for z in self.router_zones():
            if not z.get("on", True):
                continue
            src = int(z.get("in", 0))
            if src and src - 1 not in self._as_ins:
                continue
            o = int(z.get("out", 0))
            outs |= ({o - 1} if o else set(self._as_ins))
        return sorted(c for c in outs if 0 <= c < 16 and c != DRUM_CH_INDEX)

    def _as_expr(self, frac, chans=None):
        """Expresión (CC11) de los canales a una fracción de la suya (1.0 = la del canal)."""
        chans = self._as_fade_chans if chans is None else chans
        self.synth.cmds([f"cc {c} 11 {round(self.cfg['channels'][c].get('expr', 127) * frac)}" for c in chans])

    _as_fade_chans = ()

    def _as_arm(self):
        """Al soltar la última tecla: las notas siguen y se van desvaneciendo; a los «time» segundos ya no se oyen."""
        self._as_cancel()
        t = max(0.1, float(self.cfg["auto_sustain"]["time"]))
        stop = threading.Event()
        self._as_fade = stop
        self._as_fade_chans = self._as_out_channels()
        threading.Thread(target=self._as_fade_run, args=(t, stop), daemon=True, name="autosustain").start()

    def _as_fade_run(self, t, stop):
        steps = max(4, int(t / 0.05))
        t0 = time.monotonic()
        for k in range(1, steps + 1):
            # Contra el reloj: aunque mandar los comandos tarde, a los «t» segundos ya terminó
            if stop.wait(max(0.0, t0 + t * k / steps - time.monotonic())):
                return
            # Expresión de lineal a 0: el oído lo nota como un sustain que se apaga cada vez más rápido al final
            self._as_expr(1 - k / steps)
        with self._as_lock:
            if stop.is_set():
                return
            self._as_fade = None
            self._as_release()
        # Las colas de liberación terminan en silencio antes de devolver el volumen
        if not stop.wait(0.6):
            with self._as_lock:
                if not self._as_down:
                    self._as_expr(1.0)

    def _as_release(self):
        with self._as_lock:
            self._as_timer = None
            if self._as_down and not self._as_keys and not self._as_real and self.cfg["auto_sustain"]["on"]:
                self._as_pedal(False)
                self._as_ins.clear()

    def auto_sustain_set(self, on=None, time_s=None):
        a = self.cfg["auto_sustain"]
        with self._as_lock:
            if time_s is not None:
                a["time"] = round(max(0.2, min(15.0, float(time_s))), 1)
            if on is not None:
                a["on"] = bool(on)
            if not a["on"]:
                self._as_cancel()
                if self._as_down:
                    self._as_pedal(False)
            elif self._as_down and not self._as_keys:
                self._as_arm()                      # el tiempo nuevo vale desde ya

    def _auto_sustain(self, ev):
        if not self.cfg["auto_sustain"]["on"]:
            return
        t = ev["type"]
        with self._as_lock:
            if t == "note_on" and ev["val"] > 0:
                self._as_keys.add((ev["ch"], ev["num"]))
                self._as_ins.add(ev["ch"])
                self._as_cancel()
                if not self._as_down and not self._as_real:
                    self._as_pedal(True)
            elif t == "note_off" or (t == "note_on" and ev["val"] == 0):
                self._as_keys.discard((ev["ch"], ev["num"]))
                if self._as_down and not self._as_keys and not self._as_real:
                    self._as_arm()
            elif t == "cc" and ev["num"] == 64:
                self._as_real = ev["val"] >= 64
                if self._as_real:
                    self._as_cancel()
                else:
                    self._as_down = False           # el pedal real, al soltarse, suelta también el nuestro
                    if self._as_keys:
                        self._as_pedal(True)

    def note_activity(self, ch, n, on):
        """Apunta qué notas suenan en cada canal de salida (para la luz verde de la Mezcla)."""
        if not 0 <= ch < 16:
            return
        d = self.live.setdefault(ch, {})
        if on:
            d[n] = time.time()
        else:
            d.pop(n, None)

    def sounding_channels(self):
        now = time.time()
        out = []
        for ch, d in list(self.live.items()):
            for n, t in list(d.items()):
                if now - t > 20:
                    d.pop(n, None)         # una nota sin su «soltar» no deja la luz prendida para siempre
            if d:
                out.append(ch)
        return sorted(out)

    def _zone_outs(self, cin, note):
        """Canales de salida a los que llega una nota de entrada, según las zonas (split / layer)."""
        outs = set()
        for z in self.router_zones():
            if not z.get("on", True):
                continue
            zin = int(z.get("in", 0))
            if zin and zin - 1 != cin:
                continue
            if not int(z.get("lo", 0)) <= note <= int(z.get("hi", 127)):
                continue
            out = int(z.get("out", 0))
            outs.add(cin if out == 0 else out - 1)
        return outs

    def audio_device_for(self, card):
        """Con el reproductor de música encendido, FluidSynth y el reproductor comparten la tarjeta (dmix)."""
        if not card:
            return None
        if self.cfg["modules"].get("player"):
            return f"plug:'dmix:CARD={card['id']},DEV=0'"
        return f"plughw:CARD={card['id']},DEV=0"

    def _card_signature(self, card):
        """Huella del dispositivo de reproducción de la tarjeta: cambia cuando la tarjeta USB se reconecta."""
        try:
            st = os.stat(f"/dev/snd/pcmC{card['num']}D0p")
            return (st.st_ino, st.st_ctime_ns)
        except (OSError, TypeError, KeyError):
            return None

    def _synth_loop(self):
        while True:
            if getattr(self, "audio_hold", False):      # «Probar tarjeta» usa la tarjeta sin FluidSynth
                time.sleep(0.3)
                continue
            try:
                a = self.cfg["audio"]
                card = hardware.pick_card(a["device"], a.get("order") or ("organeta", "usb", "dac"))
                device = self.audio_device_for(card)
                sig = self._card_signature(card)
                # Si la organeta se apaga y enciende rápido, la tarjeta vuelve con el mismo nombre pero FluidSynth queda
                # pegado a la anterior: el cambio en el archivo del dispositivo lo delata.
                replugged = bool(device and self.synth.running() and sig and self.synth_sig and sig != self.synth_sig)
                if device and "tarjeta" not in self.boot_times:
                    self.boot_times["tarjeta"] = boot_seconds()
                need = self.restart_wanted or replugged or (
                    device and (device != self.synth.device or not self.synth.running()))
                if need and device:
                    self.restart_wanted = False
                    self.card = card
                    self._prepare_card(card)
                    self.note(f"Audio por: {card['name']}")
                    if self.synth.start(device):
                        if not getattr(self, "first_sound_s", None):
                            self.first_sound_s = round(boot_seconds(), 1)
                            self.note(f"Sonido listo a los {self.first_sound_s} s de encender la RP")
                        self.start_fails = 0
                        self.synth_sig = sig
                        self._remember_buffer(card)
                        self.apply_all()
                        self.boot_times.setdefault("sonidos", boot_seconds())
                        hardware.set_card_volume(card["num"], self.cfg["audio"]["card_volume"])
                    else:
                        # Al encender la organeta la tarjeta USB tarda unos segundos en estar lista: se reintenta con el
                        # mismo buffer y solo después de varios fallos se prueban buffers más grandes, sin tocar el
                        # que elegiste en Ajustes (el temporal se olvida al reconectar la tarjeta).
                        # 0.38.0: la RP ya NO cambia sola tu buffer ni tu frecuencia (Ilmer: «que no se ponga lo que le
                        # da la gana»). Reintenta siempre con lo que elegiste en Ajustes y dice claro por qué no abre.
                        self.start_fails = getattr(self, "start_fails", 0) + 1
                        a = self.cfg["audio"]
                        self.synth.buf_override = None
                        self.restart_wanted = True
                        n = self.start_fails
                        if n <= 6 or n % 10 == 0:
                            err = (getattr(self.synth, "last_error", "") or "").strip().splitlines()
                            self.note(f"La tarjeta no abre con tu audio ({a['period']} x {a['periods']} a {a['rate']} Hz); "
                                      f"reintento igual" + (f" (intento {n})" if n > 1 else "")
                                      + (f". FluidSynth dice: {err[-1][:160]}" if err else "")
                                      + (". Si sigue, sube el buffer en Ajustes → Audio." if n == 3 else ""))
                        # 0.31.2: antes reintentaba cada ~4 s para siempre y la RP se quedaba sin aire (carga 4, la web
                        # no cargaba). Después de 6 intentos se espera cada vez más, hasta 30 s.
                        time.sleep(1.5 if n <= 6 else min(30, 5 * (n - 6)))
                elif not device and self.synth.running():
                    self.synth.stop()
                    self.note("Tarjeta de audio desconectada")
                if not device:
                    self.start_fails = 0
                    self.synth.buf_override = None      # al volver la tarjeta se empieza otra vez con tu buffer
                if not device:
                    self.card = None
                ok = self.synth.running()
                if ok and self.card and self._audio_stuck(self.card):
                    self._stuck_times = [t for t in getattr(self, "_stuck_times", []) if time.time() - t < 90]
                    self._stuck_times.append(time.time())
                    if len(self._stuck_times) >= 2:
                        # 0.38.0: antes subía el buffer solo (y lo recordaba). Ahora se reinicia con el tuyo y se avisa.
                        self._stuck_times = []
                        a = self.cfg["audio"]
                        self.note(f"La salida de audio se traba con {a['period']} x {a['periods']}: reinicio el "
                                  "sintetizador con tu buffer. Si se repite, súbelo en Ajustes → Audio.")
                    else:
                        self.note("La salida de audio se trabó: reinicio el sintetizador solo")
                    self.restart_wanted = True
                if ok and self.pmode == "synth" and self.ui.screen == "home" and self.ui.page == 1:
                    self.voices_cache = self.synth.voice_count() or 0
                if ok != self.audio_ok:
                    self.audio_ok = ok
                    self.led.show(self.mode, ok)
            except Exception:
                log.exception("Error en el ciclo del sintetizador")
            # Al encender se mira más seguido: la tarjeta USB aparece unos segundos después
            time.sleep(0.5 if (not self.synth.running() and time.time() - getattr(self, "started_at", 0) < 90) else 2)

    BUFFER_STEPS = [(64, 3), (128, 3), (256, 3), (512, 4)]

    def _prepare_card(self, card):
        """Frecuencia y buffer para esta tarjeta: la que acepta (la Yamaha solo 44100) y el buffer que ya funcionó
        con ella la última vez, mientras no cambies el tuyo en Ajustes."""
        a = self.cfg["audio"]
        rate = self._card_rate(card)
        # 0.37.1: con plughw ALSA convierte la frecuencia, así que se abre con la que elegiste en Ajustes. Solo si la
        # tarjeta no abre con ella (o se comparte con dmix, que no convierte) se usa la que la tarjeta dice aceptar.
        shared = bool(self.cfg["modules"].get("player"))
        use = rate if shared else int(a["rate"])
        self.synth.rate_override = None if use == int(a["rate"]) else use
        self.synth.buf_override = None              # 0.38.0: siempre tu buffer (ya no se recuerda otro por tarjeta)

    def _card_rate(self, card):
        """Frecuencia que la tarjeta dice aceptar (la elegida si la acepta)."""
        return hardware.best_rate(int(self.cfg["audio"]["rate"]), hardware.card_rates(card["num"]))

    def _remember_buffer(self, card):
        """0.38.0: ya no se recuerda un buffer distinto por tarjeta; se borra el que hubieran dejado versiones viejas."""
        if self.cfg.data["audio"].get("card_buf"):
            self.cfg.data["audio"]["card_buf"] = {}
            self.cfg.save()

    def _bigger_buffer(self):
        a = self.cfg["audio"]
        per, pers = self.synth.buf_override or (a["period"], a["periods"])
        for p, ps in self.BUFFER_STEPS:
            if p * ps > per * pers:
                return p, ps
        return per, pers

    def _audio_stuck(self, card):
        """True si la salida de la tarjeta lleva ~4 s trabada (en XRUN o con el puntero quieto) con FluidSynth vivo.
        Pasaba con tarjetas USB al sobrecargar el sintetizador (por ejemplo «Todo junto»): quedaba muda hasta
        desconectarla."""
        try:
            st = hardware.pcm_state(card["num"])
        except (KeyError, TypeError):
            return False
        key = (st["state"], st["hw_ptr"])
        bad = st["state"] in ("XRUN", "SUSPENDED") or (st["state"] == "RUNNING" and key == getattr(self, "_pcm_last", None))
        self._pcm_last = key
        self._pcm_bad = getattr(self, "_pcm_bad", 0) + 1 if bad else 0
        if self._pcm_bad >= 2:
            self._pcm_bad = 0
            self._pcm_last = None
            return True
        return False

    def apply_all(self):
        c = self.cfg
        with self.synth.lock:
            for i, ch in enumerate(c["channels"]):
                self.apply_channel(i, ch)
            self.synth.gain(c["gain"])
            self.synth.reverb(c["reverb"])
            self.synth.chorus(c["chorus"])
            self.apply_router()
        try:
            self.multi.apply_instruments()           # los platos del Multipistas (canales 48-56)
        except Exception:
            log.exception("No se pudieron poner los instrumentos del Multipistas")

    def silent(self, i):
        """Un canal no suena si está silenciado (M) o si hay algún solo (S) y no es de los elegidos."""
        return i in self.muted or (bool(self.solo) and i not in self.solo)

    def refresh_mix(self):
        """Vuelve a poner el volumen de cada canal tras cambiar M o S y recalcula el «Todo junto»."""
        c = self.cfg
        self.synth.cmds([f"cc {i} 7 {0 if self.silent(i) else c['channels'][i]['vol']}" for i in range(16)])
        if c["layer_all"]["on"]:
            self.apply_router()

    def apply_channel(self, i, ch=None):
        ch = ch or self.cfg["channels"][i]
        self.synth.select(i, self.sf_path(ch["sf"]), ch["bank"], ch["prog"])
        vol = 0 if self.silent(i) else ch["vol"]
        self.synth.cmds([f"cc {i} 7 {vol}", f"cc {i} 10 {ch['pan']}",
                         f"cc {i} 91 {ch['rev']}", f"cc {i} 93 {ch['cho']}",
                         f"cc {i} 72 {self.cfg['release']}"] + channel_fx_cmds(i, ch))

    def apply_router(self):
        sampler = self.pmode == "sampler"
        self.synth.router(build_router_rules(self.router_zones(), self.cfg["channels"],
                                             0 if sampler else self.cfg["transpose"],
                                             notes=not self.arp.on and not self.chord_only_active(),
                                             lock_vol=self.cfg["layer_lock_vol"],
                                             skip=self.button_notes()))

    def button_notes(self):
        """Teclas de un teclado MIDI usadas como botón (apagado): no suenan. [(canal 0-15 o None, nota)]"""
        out = []
        if self.pmode == "recorder" and self.panel30.present():
            out += [(panel30mod.CH, n) for n in range(30)]   # 0.36.0: platos y órdenes del panel (canal 16) no suenan
        ps = self.cfg["power_shortcut"]
        if ps.get("kind") == "midi" and ps.get("type") == "note":
            ch = int(ps.get("ch", 0))
            out.append((ch - 1 if ch else None, int(ps.get("num", 0))))
        # Atajos por modo con teclas del teclado MIDI (0.29.0): en su modo esa tecla hace la función y no suena
        for m in self.cfg["direct"]:
            if m.get("kind") == "midi" and m.get("type") == "note" and m.get("mode") in ("*", "", None, self.pmode):
                ch = int(m.get("ch", 0) or 0)
                out.append((ch - 1 if ch else None, int(m.get("num", 0))))
        return out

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
            try:
                self.panel30.latido()           # 0.34.0: «lista para tocar» al panel por el UART
            except Exception:
                log.exception("Error avisando al panel")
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
                name = panel30mod.uart_alias(c["name"])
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
                    if panel30mod.is_panel(name):
                        threading.Thread(target=self.panel30.connected, daemon=True).start()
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
        if ev["type"] in ("clock", "start", "continue", "stop"):
            self.midi_clock.event(ev["type"])     # reloj MIDI: solo el tempo (no se anota en el monitor)
            return
        dev = self.device_name(ev["src"])
        self.activity[dev] = time.time()
        self.midi_log.append(self._monitor_line(dev, ev))
        if dev.upper().startswith(PICO_PREFIX):
            if self.cfg["panel"]["enabled"]:
                self.panel.pico_event(dev.upper().replace(" ", "-"), ev)
            return
        if panel30mod.is_panel(dev) and self.panel30.handle(ev):
            return
        if not self.learn and self.power_sc.midi(dev, ev):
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
        self._auto_sustain(ev)
        if ev["type"] in ("note_on", "note_off"):
            on = ev["type"] == "note_on" and ev.get("val", 1) > 0
            for out in self._zone_outs(ev["ch"], ev["num"]):
                self.note_activity(out, ev["num"], on)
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

    @staticmethod
    def _monitor_line(dev, ev):
        t, n, v, c = ev["type"], ev.get("num", 0), ev.get("val", 0), ev.get("ch", 0) + 1
        what = {"note_on": f"Nota {n} ON vel {v}" if v else f"Nota {n} OFF", "note_off": f"Nota {n} OFF",
                "cc": f"CC {n} = {v}", "pc": f"Programa {n}", "bend": f"Pitch bend {v}"}.get(t, t)
        return f"{time.strftime('%H:%M:%S')}  {dev} · canal {c} · {what}"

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
        if self.power_sc.key(devname, key, pressed):
            return
        if pressed and self.key_chord(key):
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
        if self.do_v21(action, arg):
            return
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
            self.note(f"Canal {i + 1} " + ("silenciado" if i in self.muted else "activo"))
            self.refresh_mix()
        elif action == "channel_solo":
            i = clamp(arg or 1, 1, 16) - 1
            self.solo ^= {i}
            self.note(f"Solo: {', '.join(str(x + 1) for x in sorted(self.solo)) or 'ninguno'}")
            self.refresh_mix()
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
        if mode not in keys or not self.mode_allowed(mode):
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
        self.apply_router()
        threading.Thread(target=self.panel30.sync, daemon=True).start()

    # 0.33.1: CONFIG + tecla 6 del panel (CC 105) recorre los modos. «Caja de ritmos» es el Sintetizador con la caja
    # sonando: al pasar al siguiente modo se apaga. Se saltan los modos con su módulo apagado.
    PANEL_STEPS = ["synth", "styles", "looper", "sampler", "recorder", "drums"]

    def drums_mode_on(self):
        d = getattr(self, "drums", None)
        return bool(d and d.playing and self.pmode == "synth")

    def panel_next_mode(self):
        cur = "drums" if self.drums_mode_on() else self.pmode
        i = self.PANEL_STEPS.index(cur) if cur in self.PANEL_STEPS else 0
        for k in range(1, len(self.PANEL_STEPS) + 1):
            step = self.PANEL_STEPS[(i + k) % len(self.PANEL_STEPS)]
            if step == "drums" and self.module_on("drums"):
                break
            if step != "drums" and self.mode_allowed(step):
                break
        else:
            return
        if cur == "drums" and step != "drums" and self.drums.playing:
            self.drums.stop()
            self._maybe_stop_transport()
        if step == "drums":
            self.set_panel_mode("synth", quiet=True)
            if not self.drums.playing:
                self.drums.start()
            self.note("Modo: Caja de ritmos (Sintetizador con la caja sonando)")
        else:
            self.set_panel_mode(step)
        threading.Thread(target=self.panel30.sync, daemon=True).start()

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
            mp = self.multi
            if self.pmode != "recorder" and self.mode_allowed("recorder"):
                self.set_panel_mode("recorder")
            if mp.state == "rec":
                saved = mp.stop_rec()
                self.buzzer.play("rec_stop")
                ui.toast("Toma guardada" if saved else "Nada que guardar")
            elif mp.state == "armed":
                mp.record_now()
                self.buzzer.play("rec")
            else:
                if mp.want_kind(mp.sel) == "voz":
                    self._ensure_capture()
                if mp.tap_plato(mp.sel) == "armed":
                    self.buzzer.play("rec")
                    ui.toast(f"Plato {mp.sel + 1}: graba al tocar la primera nota")
                else:
                    self.buzzer.play("error")
                    ui.toast(mp.warning or "No se pudo grabar")
            ui.dirty = True
        elif not self.do_mode_action(action, arg):
            log.warning("Acción desconocida: %s", action)

    # --- presets ---------------------------------------------------------
    PRESET_KEYS = ("channels", "zones", "reverb", "chorus", "gain", "transpose", "release", "arp",
                   "metronome", "sustain_latch", "auto_sustain", "layer_all", "layer_lock_vol")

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
                "rec": self.multi.state == "rec", "rec_s": self.multi.elapsed(),
                "last_rec": self.multi.project,
                "preset_name": p["name"] if p else "Sin preset", "instrument": inst,
                "transpose": c["transpose"], "fx": self.get_fx(), "style": self.style.view(),
                "devices": len([d for d in self.midi_devices if d["to_synth"]]),
                "multi": self.multi.view(), "looper": self.looper.view(), "sampler": self.sampler.view(),
                "arp": self.arp.view(), "metro": c["metronome"]["on"], "bpm": self.transport.bpm,
                "pad_sel": self.pad_sel, "loop_sel": self.loop_sel, "audio_in": bool(self.capture and self.capture.running),
                "favs": len(c["favorites"]), "split": c["styles"]["split"], "layer": len(c["zones"]) > 1,
                "held": sorted(self.held), "voices": self.voices_cache, "system": self._system(),
                "chord_mode": c["styles"]["chord_mode"], "chord_only": self.chord_only_active()}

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
            "bt_adapter": {"using": self.bt_state["using"], "name": self.bt_state["name"]},
            "scanning": self.bt.scanning,
            "events": list(self.events)[:25],
            "system": hardware.system_info(),
            "transpose": self.cfg["transpose"],
            "gain": self.cfg["gain"],
            "reverb_on": self.cfg["reverb"]["on"],
            "chorus_on": self.cfg["chorus"]["on"],
            "muted": sorted(self.muted),
            "net": {"mode": self.cfg["wifi"].get("mode", "ap"),
                    "ssid": getattr(self, "wifi_net", None) or self.cfg["wifi"].get("client_ssid", ""),
                    "fallback": bool(getattr(self, "wifi_fallback", False)),
                    "error": (getattr(self, "wifi_error", None) or {}).get("why", ""),
                    "ips": hardware.ip_addresses(), "port": self.cfg["web"]["port"]},
            "usb_app": {"on": bool(self.cfg["usb_app"].get("on")), "active": hardware.usb_gadget_active(),
                        "reboot": bool(self.usb_app_reboot), "ip": hardware.USB_GADGET_IP},
            "active": self.sounding_channels(),
            "solo": sorted(self.solo),
            "layer_all": self.cfg["layer_all"],
            "layer_lock_vol": self.cfg["layer_lock_vol"],
            "preset": self.preset_index,
            "panel": {"mode": self.pmode, "screen": self.ui.screen, "nav": self.ui.nav,
                      "display": self.display.ok, "leds": bool(self.leds.strip),
                      "buttons": sorted(self.pbuttons.buttons) if self.pbuttons else [],
                      "rec": self.multi.state == "rec", "rec_s": round(self.multi.elapsed()),
                      "style": self.style.view(), "looper": self.looper.view(), "sampler": self.sampler.view(),
                      "multi": self.multi.view(), "arp": self.arp.view(),
                      "metro": self.cfg["metronome"]["on"], "bpm": round(self.transport.bpm, 1)},
        }
