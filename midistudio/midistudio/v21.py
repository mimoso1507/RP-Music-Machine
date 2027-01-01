"""0.21.0: módulos por perfil, caja de ritmos, reproductor, metrónomo de 4 LEDs, panel de 30 teclas y
Estilos «solo acordes» (todo el teclado da acordes al estilo y las teclas no suenan)."""
import logging
import os
import threading

from . import hardware, panel30
from .buzzer import Buzzer
from .chord import detect_chord
from .config import MODULE_DEFAULTS, MODULE_PROFILES, MODULES
from .drums import Drums
from .hdmi import Hdmi
from .metro4 import Metro4
from .player import MUSIC_DIR, Player

log = logging.getLogger("v21")

# Tipo de acorde (como se guarda) -> sufijo de los estilos Yamaha
CHORD_TYPES = {"M": "", "m": "m", "7": "7", "m7": "m7", "maj7": "M7", "sus4": "sus4", "sus2": "sus2",
               "dim": "dim", "aug": "aug", "6": "6", "m6": "m6", "9": "9", "add9": "add9", "m7b5": "m7b5"}
NOTE_NAMES = ["Do", "Do#", "Re", "Mi♭", "Mi", "Fa", "Fa#", "Sol", "La♭", "La", "Si♭", "Si"]
MODE_MODULE = {"styles": "styles", "looper": "looper", "sampler": "sampler", "recorder": "recorder"}

ACTIONS_V21 = {
    "drums_toggle": "Caja de ritmos: play / stop",
    "drums_a": "Caja de ritmos: patrón A",
    "drums_b": "Caja de ritmos: patrón B",
    "drums_fill": "Caja de ritmos: relleno",
    "player_toggle": "Reproductor: play / pausa",
    "player_next": "Reproductor: siguiente",
    "player_prev": "Reproductor: anterior",
    "player_stop": "Reproductor: parar",
    "metro4_cycle": "Metrónomo de 4 LEDs: brillo",
}


def chord_name(root, ctype):
    return NOTE_NAMES[int(root) % 12] + CHORD_TYPES.get(ctype, "")


class V21Mixin:
    def init_v21(self):
        cfg = self.cfg
        self.drums = Drums(self.synth, self.transport)
        self.drums.load(cfg["drums"])
        self.drums.on_state = self._drums_changed
        self.music = Player(self.player_device)
        pc = cfg["player"]
        self.music.mode, self.music.folder, self.music.volume = pc["mode"], pc["folder"], pc["volume"]
        self.music.on_state = lambda: setattr(self.ui, "dirty", True)
        self.metro4 = Metro4(cfg["metro4"])
        self.panel30 = panel30.Panel30(self)
        self.hdmi = Hdmi(self)
        from .actualizar import Updater
        self.updater = Updater()
        self.transport.listeners.append(self._metro4_tick)
        rb = cfg["rp_buzzer"]
        if rb.get("enabled") and not self.buzzer.enabled:
            self.buzzer = Buzzer(int(rb.get("pin", 27)), True)
        self.web_seen = 0.0               # última vez que la web pidió el estado (vista dividida)

    def start_v21(self):
        self._safe("salida HDMI", self.hdmi.start)
        import threading
        threading.Thread(target=self._power_button_loop, daemon=True, name="boton-encendido").start()
        if self.cfg["metro4"].get("enabled"):
            self._safe("metrónomo de 4 LEDs", self.metro4.start, self.metro4_cycle)
        try:
            os.makedirs(MUSIC_DIR, exist_ok=True)
        except OSError:
            pass

    def _power_button_loop(self):
        """Botón de GPIO3 con la RP encendida: menú en la pantallita (apagar, reiniciar).
        Sin pantallita apaga como siempre. El apagado directo de systemd queda desactivado (HandlePowerKey=ignore)."""
        import time
        from . import encendido
        try:
            import evdev
        except ImportError:
            return
        while True:
            dev = encendido.power_button_device()
            self.power_button_found = dev is not None
            self.power_dev = dev
            if dev is None:
                time.sleep(30)
                continue
            try:
                for ev in dev.read_loop():
                    if ev.type == evdev.ecodes.EV_KEY and ev.code == evdev.ecodes.KEY_POWER and ev.value == 1:
                        self.power_presses = getattr(self, "power_presses", 0) + 1
                        if getattr(self.display, "ok", False):
                            self.ui.open_system_menu()
                        else:
                            self.note("Botón de encendido: apagando")
                            hardware.power("poweroff")
            except OSError:
                time.sleep(5)

    def buttons_live(self):
        """Estado en vivo de los botones físicos de la RP (pantalla «Probar botones»): si el pin está apretado
        ahora y cuántas veces se contó desde que arrancó el programa."""
        out = []
        dev = getattr(self, "power_dev", None)
        p3 = None
        if dev is not None:
            try:
                import evdev
                p3 = evdev.ecodes.KEY_POWER in dev.active_keys()
            except Exception:
                p3 = None
        out.append({"name": "Encendido / apagado", "pin": "GPIO3 (pin 5)", "found": dev is not None,
                    "pressed": p3, "count": getattr(self, "power_presses", 0)})
        b = getattr(self.metro4, "button", None)
        p16 = None
        if b is not None:
            try:
                p16 = bool(b.is_pressed)
            except Exception:
                p16 = None
        out.append({"name": "Brillo de los LEDs", "pin": "GPIO16 (pin 36)", "found": b is not None,
                    "pressed": p16, "count": getattr(self.metro4, "presses", 0),
                    "error": getattr(self.metro4, "button_error", "")})
        return out

    # --- módulos -----------------------------------------------------------
    def _drums_changed(self):
        self._engine_changed()
        # 0.33.1: los LEDs de modo del panel muestran «Caja de ritmos» (1+4) mientras suena en el Sintetizador
        # (la caja avisa cada 4 pasos: solo se manda cuando arranca o para)
        p, on = getattr(self, "panel30", None), bool(self.drums.playing)
        if p and on != getattr(self, "_drums_was", None):
            self._drums_was = on
            threading.Thread(target=p.sync, daemon=True).start()

    def module_on(self, name):
        return bool(self.cfg["modules"].get(name, MODULE_DEFAULTS.get(name, True)))

    def mode_allowed(self, mode):
        mod = MODE_MODULE.get(mode)
        return mod is None or self.module_on(mod)

    def set_modules(self, mods, name=None):
        old_player = self.module_on("player")
        m = self.cfg.data["modules"]
        for k in MODULES:
            if k in mods:
                m[k] = bool(mods[k])
        if name:
            self.cfg.data["module_profile"] = name
        if not self.module_on("drums") and self.drums.playing:
            self.drums.stop()
        if not self.module_on("player") and self.music.playing:
            self.music.stop()
        if not self.mode_allowed(self.pmode):
            self.set_panel_mode("synth")
        if old_player != self.module_on("player"):
            self.restart_wanted = True        # FluidSynth pasa a compartir (o deja de compartir) la tarjeta
            # El servidor DLNA (VLC) solo corre con el reproductor de música encendido (0.29.0)
            on = self.module_on("player")
            threading.Thread(target=hardware.run, daemon=True,
                             args=("systemctl", "enable" if on else "disable", "--now", "minidlna.service")).start()
        self.apply_router()
        self.cfg.save()
        self.ui.dirty = True

    def module_profiles(self):
        return MODULE_PROFILES + list(self.cfg["module_profiles"])

    # --- Estilos «solo acordes» -------------------------------------------------
    def chord_only_active(self):
        return (self.pmode == "styles" and self.module_on("styles")
                and bool(self.cfg["styles"].get("chord_only", True)))

    def set_style_chord(self, root, ctype):
        from . import stylefile
        name = chord_name(root, ctype)
        if name == self.chord_last:
            return
        self.chord_last = name
        self.style.chord_in(name, int(root) % 12, stylefile.SUFFIX_TYPE.get(CHORD_TYPES.get(ctype, ""), 0))
        self.ui.dirty = True

    def panel_chord(self, idx):
        """Tecla idx (0-29) del panel de 30 en Estilos: pone el acorde que tiene asignado."""
        if not self.chord_only_active():
            return False
        chords = self.cfg["styles"].get("panel_chords") or []
        if 0 <= idx < len(chords) and chords[idx]:
            root, ctype = chords[idx]
            self.set_style_chord(root, ctype)
            return True
        return False

    def key_chord(self, key):
        """Tecla de un teclado HID con un acorde asignado (como One Man Band)."""
        if not self.chord_only_active():
            return False
        c = self.cfg["styles"].get("key_chords", {}).get(key)
        if c:
            self.set_style_chord(c[0], c[1])
            return True
        return False

    def chord_from_notes(self, notes):
        """Acorde de todas las notas apretadas (sin división). Queda retenido hasta el siguiente."""
        if len(notes) >= 2:
            return detect_chord(notes)
        return None

    # --- caja de ritmos y reproductor ----------------------------------------------
    def player_device(self):
        if self.cfg["player"].get("output", "bt") == "bt":
            dev = hardware.bt_audio_sink()
            if dev:
                return dev
        return f"dmix:CARD={self.card['id']},DEV=0" if self.card else None

    def do_v21(self, action, arg):
        if action.startswith("drums_"):
            if not self.module_on("drums"):
                self.buzzer.play("error")
                return True
            d = self.drums
            if action == "drums_toggle":
                d.stop() if d.playing else d.start()
                if not d.playing:
                    self._maybe_stop_transport()
            elif action in ("drums_a", "drums_b"):
                d.select(action[-1].upper())
            elif action == "drums_fill":
                d.fill()
            self.cfg.data["drums"].update(d.dump())
            self.cfg.save()
            return True
        if action.startswith("player_"):
            if not self.module_on("player"):
                self.buzzer.play("error")
                return True
            p = self.music
            if action == "player_toggle":
                p.pause() if p.playing else p.play()
            elif action == "player_next":
                p.next(1)
            elif action == "player_prev":
                p.next(-1)
            elif action == "player_stop":
                p.stop()
            return True
        if action == "metro4_cycle":
            self.metro4_cycle()
            return True
        return False

    def metro4_cycle(self):
        from .metro4 import LEVEL_NAMES
        lvl = self.metro4.cycle()
        self.cfg.save()
        self.note("Metrónomo de 4 LEDs: brillo " + LEVEL_NAMES[lvl])

    def _metro4_tick(self, pos, bar_start):
        if self.cfg["metro4"].get("enabled"):
            self.metro4.tick(pos)

    # --- vista dividida -------------------------------------------------------------
    def web_active(self):
        import time
        return time.time() - self.web_seen < 6

    def v21_status(self):
        return {"modules": dict(self.cfg["modules"]), "module_profile": self.cfg["module_profile"],
                "drums": self.drums.view(), "player": self.music.view(), "chord": self.chord_last,
                "metro4": {"level": self.cfg["metro4"].get("level", 0), "enabled": self.cfg["metro4"].get("enabled")}}
