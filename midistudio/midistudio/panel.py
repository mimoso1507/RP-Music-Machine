"""Panel físico: botones fijos de la RP, joystick y las 30 teclas de las Pico.

Con las Pico, ALT y CTRL (de la Pico 1) convierten las teclas en funciones: ALT + teclas 0 a 10 = f1 a f11 del modo,
CTRL + teclas 0 a 10 = su segunda capa, y ALT + otras teclas abren pantallas, cambian CONFIG / LIVE, etc.
Con los 13 botones directos opcionales, SHIFT + botón abre pantallas; SHIFT + CTRL sostenidos cambian CONFIG / LIVE.
El apagado seguro se pide con ALT + CTRL + UNIFICAR 5 s y se confirma dos veces con MODO.
"""
import logging
import threading

log = logging.getLogger("panel")

PICO_PREFIX = "RP-PICO"
PICO_NOTE_BASE = 36                  # nota 36 = botón 1 de la Pico, 37 = botón 2, ...
SHUTDOWN_MS = 10000                  # sin confirmar en este tiempo, se cancela el apagado


def parse_action(text):
    """'preset:3' -> ('preset', 3)."""
    name, _, arg = (text or "").partition(":")
    try:
        return name, int(arg or 0)
    except ValueError:
        return name, 0


class Panel:
    def __init__(self, studio):
        self.s = studio
        self.shift = False
        self.ctrl = False
        self.shift_used = False
        self.timers = {}
        self.mode_long = False
        self.dir = {"x": 0, "y": 0}
        self.repeat = {}
        self.bend = 8192
        self.down = {}                   # botón → acción que disparó (para soltar)
        self.p_alt = False               # ALT y CTRL de la Pico 1
        self.p_ctrl = False
        self.shutdown_stage = 0          # 0 = nada, 1 = primera alerta, 2 = segunda alerta
        self.lock = threading.RLock()

    @property
    def cfg(self):
        return self.s.cfg["panel"]

    # --- botones ---------------------------------------------------------
    def _timer(self, key, ms, fn):
        self._cancel(key)
        t = threading.Timer(ms / 1000.0, fn)
        t.daemon = True
        self.timers[key] = t
        t.start()

    def _cancel(self, key):
        t = self.timers.pop(key, None)
        if t:
            t.cancel()

    def button(self, name, pressed):
        with self.lock:
            if self.shutdown_stage and name != "mode_btn":
                if pressed:
                    self._shutdown_cancel()
                return
            if name == "shift":
                self._shift(pressed)
            elif name == "ctrl":
                self._ctrl(pressed)
            elif name == "sustain":
                self.s.set_sustain(pressed)
            elif name == "mode_btn":
                self._mode_press(pressed)
            elif name == "enter_btn":
                if pressed:
                    self._enter_btn()
            elif name in ("matrix_btn", "buzzer_btn", "leds_btn", "screen_btn"):
                if pressed:
                    self._toggle(name)
            elif pressed:
                self._function(name)
            else:
                act = self.down.pop(name, None)
                if act:
                    self.s.do_release(*act)

    # --- botones MODO y ENTER (sin pantalla) -----------------------------
    def _toggle(self, name):
        """Botones fijos de la RP: miniatura, zumbador, LEDs principales y pantalla (encender o apagar)."""
        s = self.s
        lc = self.cfg["leds"]
        if name == "matrix_btn":
            lc["matrix_on"] = not lc.get("matrix_on", True)
            s.toast_toggle("Miniatura", lc["matrix_on"])
        elif name == "leds_btn":
            lc["main_on"] = not lc.get("main_on", True)
            s.toast_toggle("LEDs principales", lc["main_on"])
        elif name == "buzzer_btn":
            on = not s.buzzer.enabled
            self.cfg["buzzer"]["enabled"] = s.buzzer.enabled = on
            if on:
                s.buzzer.play("click")
            s.toast_toggle("Zumbador", on)
        elif name == "screen_btn":
            on = not getattr(s.display, "bl_on", True)
            s.display.set_backlight(on)
            s.toast_toggle("Pantalla", on)
        s.cfg.save()

    def _mode_press(self, pressed):
        """Un solo botón: toque = siguiente modo (su LED parpadea); mantenido 2,5 s = entrar a ese modo."""
        if self.shutdown_stage:                  # con el apagado pedido, MODO confirma
            if pressed:
                self._shutdown_confirm()
            return
        if pressed:
            self.mode_long = False
            self._timer("modehold", self.cfg.get("mode_hold_ms", 2500), self._mode_hold)
        else:
            self._cancel("modehold")
            if not self.mode_long:
                self._mode_btn()
            self.mode_long = False

    def _mode_hold(self):
        with self.lock:
            self.mode_long = True
            if self.s.leds.mode_pending is None:
                self.s.buzzer.play("click")      # nada que confirmar: sigue en el modo actual
            self._enter_btn()

    def _mode_btn(self):
        """Cada toque pasa al modo siguiente; su LED parpadea hasta que se confirme (mantener 2,5 s)."""
        from .ui import MODES
        s = self.s
        keys = [k for k, _ in MODES]
        cur = s.leds.mode_pending if s.leds.mode_pending is not None else keys.index(s.pmode)
        nxt = (cur + 1) % len(keys)
        s.leds.mode_pending = nxt
        s.buzzer.play("pick", nxt + 1)
        s.ui.toast("Modo: " + dict(MODES)[keys[nxt]] + "  (mantén 2,5 s para entrar)")
        self._timer("modepick", self.cfg.get("mode_pick_ms", 6000), self._mode_cancel)

    def _mode_cancel(self):
        with self.lock:
            self.s.leds.mode_pending = None

    def _enter_btn(self):
        from .ui import MODES
        s = self.s
        pend = s.leds.mode_pending
        if pend is not None:
            self._cancel("modepick")
            s.leds.mode_pending = None
            keys = [k for k, _ in MODES]
            s.set_panel_mode(keys[pend])
        elif s.ui.captures_joystick():
            s.ui.ok()
            s.buzzer.play("click")

    def _shift(self, pressed):
        ui = self.s.ui
        if pressed:
            self.shift = True
            self.shift_used = False
            self._timer("nav", self.cfg["nav_hold_ms"], self._nav_hold)
            if self.ctrl:
                self._timer("wifi", self.cfg["wifi_hold_ms"], self._wifi_hold)
        else:
            self.shift = False
            self._cancel("nav")
            self._cancel("wifi")
            if not self.shift_used and (ui.screen != "home" or ui.nav):
                ui.back()                 # SHIFT corto = volver / salir de la navegación

    def _ctrl(self, pressed):
        ui = self.s.ui
        if pressed:
            self.ctrl = True
            if self.shift:
                self._timer("wifi", self.cfg["wifi_hold_ms"], self._wifi_hold)
            elif ui.captures_joystick():
                ui.ok()                   # CTRL = aceptar mientras se navega la pantalla
                self.s.buzzer.play("click")
        else:
            self.ctrl = False
            self._cancel("wifi")

    def _nav_hold(self):
        with self.lock:
            if self.shift and not self.shift_used and not self.ctrl:
                self.shift_used = True
                ui = self.s.ui
                if ui.screen == "home":
                    ui.nav = not ui.nav
                    ui.dirty = True
                    self.s.buzzer.play("mode")

    def _wifi_hold(self):
        with self.lock:
            if self.shift and self.ctrl:
                self.shift_used = True
                self.s.do("mode_toggle")
                self.s.buzzer.play("ok")

    def _function(self, name):
        s, ui = self.s, self.s.ui
        action = None
        if ui.screen == "calib" and not self.shift:
            ui.back()                      # cualquier botón cancela la calibración del táctil
            return
        if self.shift:
            self.shift_used = True
            action = self.cfg["shift_map"].get(name)
        elif ui.screen != "home":
            return                         # con una pantalla abierta, solo SHIFT, CTRL y el joystick
        elif self.ctrl:
            maps = self.cfg["ctrl_buttons"]
            action = maps.get(s.pmode, {}).get(name) or maps.get("*", {}).get(name)
        else:
            maps = self.cfg["buttons"]
            action = maps.get(s.pmode, {}).get(name) or maps.get("*", {}).get(name)
        if not action or action == "none":
            return
        s.buzzer.play("click")
        act, arg = parse_action(action)
        self.down[name] = (act, arg)
        s.do(act, arg)

    # --- teclas de las Pico con ALT o CTRL --------------------------------
    def pico_mods(self, bits):
        """Estado de ALT (bit 1) y CTRL (bit 2) de la Pico 1. CTRL acepta mientras se navega la pantalla; ALT corto vuelve."""
        alt, ctrl = bool(bits & 1), bool(bits & 2)
        with self.lock:
            ui = self.s.ui
            was_alt, was_ctrl = self.p_alt, self.p_ctrl
            self.p_alt, self.p_ctrl = alt, ctrl
            if self.shutdown_stage:
                return
            if ctrl and not was_ctrl and not alt and ui.captures_joystick():
                ui.ok()
                self.s.buzzer.play("click")
            if was_alt and not alt and not ctrl and not was_ctrl and (ui.screen != "home" or ui.nav):
                ui.back()

    def fn_key(self, g, down, bits):
        """Tecla g (0 a 29) apretada o soltada con ALT (bit 1) o CTRL (bit 2): funciones de la RP."""
        with self.lock:
            s, ui = self.s, self.s.ui
            if self.shutdown_stage:
                if down:
                    self._shutdown_cancel()
                return
            if not down:
                act = self.down.pop(("k", g), None)
                if act:
                    s.do_release(*act)
                return
            alt, ctrl = bool(bits & 1), bool(bits & 2)
            if alt == ctrl:
                return
            action = None
            if g <= 10:
                if ui.screen == "calib":
                    ui.back()
                    return
                if ui.screen != "home":
                    return                         # con una pantalla abierta, solo las teclas de pantalla
                maps = self.cfg["ctrl_buttons" if ctrl else "buttons"]
                name = f"f{g + 1}"
                action = maps.get(s.pmode, {}).get(name) or maps.get("*", {}).get(name)
            elif alt:
                action = self.cfg.get("alt_keys", {}).get(str(g))
            if not action or action == "none":
                return
            s.buzzer.play("click")
            if action == "nav_toggle":
                if ui.screen == "home":
                    ui.nav = not ui.nav
                    ui.dirty = True
                    s.buzzer.play("mode")
                return
            act, arg = parse_action(action)
            self.down[("k", g)] = (act, arg)
            s.do(act, arg)

    # --- apagado seguro ---------------------------------------------------
    def shutdown_request(self):
        """ALT + CTRL + UNIFICAR sostenidos 5 s en la Pico 1: primera alerta; hay que confirmar dos veces con MODO."""
        with self.lock:
            if self.shutdown_stage:
                return
            self.shutdown_stage = 1
            if not getattr(self.s.display, "bl_on", True):
                self.s.display.set_backlight(True)      # la alerta tiene que verse
            self._shutdown_show()
            self.s.buzzer.play("error")

    def _shutdown_show(self):
        ui = self.s.ui
        if self.shutdown_stage == 1:
            ui.alert = ("¿Apagar la RP?", ["Pulsa MODO para continuar", "Otra tecla o 10 s cancela"])
        else:
            ui.alert = ("Confirma el apagado", ["Pulsa MODO otra vez para apagar", "Otra tecla o 10 s cancela"])
        ui.dirty = True
        self._timer("shutdown", SHUTDOWN_MS, self._shutdown_cancel)

    def _shutdown_confirm(self):
        if self.shutdown_stage == 1:
            self.shutdown_stage = 2
            self.s.buzzer.play("pick", 2)
            self._shutdown_show()
        elif self.shutdown_stage == 2:
            self._cancel("shutdown")
            self.shutdown_stage = 0
            self.s.ui.alert = ("Apagando…", ["Espera a que se apague la luz verde", "de la RP antes de quitar la corriente"])
            self.s.ui.dirty = True
            self.s.buzzer.play("ok")
            self.s.power_off()

    def _shutdown_cancel(self):
        with self.lock:
            if not self.shutdown_stage:
                return
            self._cancel("shutdown")
            self.shutdown_stage = 0
            self.s.ui.alert = None
            self.s.ui.dirty = True
            self.s.buzzer.play("click")
            self.s.ui.toast("Apagado cancelado")

    # --- joystick --------------------------------------------------------
    def joystick(self, axis, value):
        """axis: 'x' o 'y'; value 0..127 (centro 64)."""
        j = self.s.cfg["joystick"]
        n = max(-1.0, min(1.0, (int(value) - j["center"]) / 63.0))
        if j.get(f"invert_{axis}"):
            n = -n
        dead = j["dead"] / 63.0
        d = 1 if n > dead else (-1 if n < -dead else 0)
        ui = self.s.ui
        if not ui.captures_joystick() and self.s.pmode in ("synth", "sampler"):
            self._analog(axis, n if d else 0.0)
        with self.lock:
            if d == self.dir[axis]:
                return
            self.dir[axis] = d
            self._stop_repeat(axis)
            if d == 0:
                return
            self._step(axis, d)
            gen = object()
            self.repeat[axis] = gen
            self._timer("rep" + axis, j["repeat_first_ms"], lambda: self._repeat(axis, gen))

    def _stop_repeat(self, axis):
        self.repeat.pop(axis, None)
        self._cancel("rep" + axis)

    def _repeat(self, axis, gen):
        with self.lock:
            if self.repeat.get(axis) is not gen or self.dir[axis] == 0:
                return
            self._step(axis, self.dir[axis])
            self._timer("rep" + axis, self.s.cfg["joystick"]["repeat_ms"], lambda: self._repeat(axis, gen))

    def _step(self, axis, d):
        s, ui = self.s, self.s.ui
        if ui.captures_joystick():
            ui.move(d if axis == "x" else 0, d if axis == "y" else 0)
        elif s.pmode == "styles":
            if axis == "y":
                s.style.set_tempo(s.style.tempo + d)
                s.cfg.data["styles"]["tempo"] = s.style.tempo
            else:
                s.style.set_key(s.style.key + d)
                s.cfg.data["styles"]["key"] = s.style.key
            s.cfg.save()
        elif s.pmode == "looper":
            if axis == "x":
                s.loop_sel = (s.loop_sel + d) % 8
            else:
                t = s.looper.tracks[s.loop_sel]
                s.looper.set_volume(s.loop_sel, t.vol + 0.05 * d)
            ui.dirty = True

    def _analog(self, axis, n):
        """Sintetizador: eje Y = pitch bend, eje X = wah-wah. Sampler: Y = altura, X = filtro."""
        if self.s.pmode == "sampler":
            if axis == "y":
                val = 8192 + int(max(-1.0, min(1.0, n)) * 8191)
                if val != self.bend:
                    self.bend = val
                    self.s.sampler.set_bend(val)
            else:
                self.s.sampler.set_filter(max(0.0, min(1.0, abs(n))))
            return
        if axis == "y":
            val = 8192 + int(max(-1.0, min(1.0, n)) * 8191)
            if val != self.bend:
                self.bend = val
                self.s.set_bend(val)
        else:
            self.s.set_wah(max(0.0, min(1.0, abs(n))))

    # --- Pico ------------------------------------------------------------
    def pico_event(self, dev, ev):
        """Evento MIDI de una Pico: sliders y joystick por CC, botones por nota."""
        s = self.s
        if ev["type"] == "cc":
            j = s.cfg["joystick"]
            if ev["num"] == j["x_cc"]:
                self.joystick("x", ev["val"])
                return
            if ev["num"] == j["y_cc"]:
                self.joystick("y", ev["val"])
                return
            target = s.cfg["sliders"].get(f"{dev}:{ev['num']}")
            if target and target != "none":
                s.set_fx(target, ev["val"])
        elif ev["type"] in ("note_on", "note_off"):
            n = ev["num"] - PICO_NOTE_BASE
            if n < 0:
                return
            letter = "a" if dev.upper().endswith("A") else "b"
            self.button(f"p{letter}{n + 1}", ev["type"] == "note_on")
