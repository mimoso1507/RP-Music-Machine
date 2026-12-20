"""Pantalla de 320x240: modelo de pantallas, navegación (táctil, joystick, botones) y dibujo.

El mismo dibujo sirve para el TFT y para la vista previa en la web (/api/screen.png).
"""
import io
import logging
import os
import threading

from PIL import Image, ImageDraw, ImageFont

from . import ui_looper, ui_modes, ui_multi, ui_v21
from .styles import LABELS, QUANTIZE_LABELS

log = logging.getLogger("ui")

W, H = 320, 240
MODES = [("synth", "Sintetizador"), ("styles", "Estilos"), ("looper", "Looper"),
         ("sampler", "Sampler"), ("recorder", "Multipistas")]
MODE_LABEL = dict(MODES)
FX = [("reverb", "Reverb"), ("chorus", "Chorus"), ("release", "Release"), ("volume", "Volumen")]
KEYS = ["ABCDEFGHIJ", "KLMNOPQRST", "UVWXYZ0123", "456789_-<>"]   # "_" espacio, "<" borrar, ">" aceptar

BG = (10, 12, 18)
PANEL = (28, 32, 44)
TEXT = (235, 238, 245)
DIM = (130, 138, 155)
GREEN = (60, 210, 110)
BLUE = (70, 140, 255)
RED = (235, 70, 70)
AMBER = (240, 180, 50)

_FONTS = {}
FONT_PATHS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(size, bold=False):
    key = (size, bold)
    if key not in _FONTS:
        f = None
        for path in (FONT_PATHS[1], FONT_PATHS[0]) if bold else FONT_PATHS:
            if os.path.exists(path):
                f = ImageFont.truetype(path, size)
                break
        if f is None:
            try:
                f = ImageFont.load_default(size)
            except TypeError:
                f = ImageFont.load_default()
        _FONTS[key] = f
    return _FONTS[key]


def inside(r, x, y):
    return r[0] <= x < r[2] and r[1] <= y < r[3]


def fit(text, n):
    text = str(text)
    return text if len(text) <= n else text[:n - 1] + "…"


class Ui:
    def __init__(self, studio):
        self.s = studio
        self.lock = threading.RLock()
        self.screen = "home"
        self.cursor = 0
        self.nav = False              # SHIFT 1,5 s: el joystick maneja la pantalla de inicio
        self.phase = "slot"           # en "save": slot -> name
        self.slot = 0
        self.name = ""
        self.msg = ""                 # aviso corto abajo (se borra solo a los MSG_SECONDS)
        self._msg_seen = ("", 0.0)    # (aviso, cuándo apareció)
        self.alert = None             # None o (título, [líneas]): cuadro que tapa la pantalla (apagado seguro)
        self.calib = None             # lista de toques crudos durante la calibración
        self.page = 0                 # inicio del sintetizador: 0 = resumen, 1 = teclado y sistema
        self.items = []               # lista del navegador de estilos
        self.offset = 0
        self.search = ""
        self.dirty = True
        self.music_folder = None      # pantalla de música: None = lista de carpetas
        self.music_offset = 0
        self.stage_off_until = 0.0    # tocar la vista de escenario la quita un rato
        self.hold = None              # casilla del looper presionada (para «dejar presionado»)
        self.confirm_clear = False    # «Borrar todo» del looper pide un segundo toque

    @property
    def U(self):
        import sys
        return sys.modules[__name__]

    def extra_screens(self):
        """Módulos con pantalla propia (no son modos del panel): caja de ritmos y música."""
        out = [("mix14", "Mezcla 1–4")]
        if self.s.module_on("drums"):
            out.append(("drums", "Caja de ritmos"))
        if self.s.module_on("player"):
            out.append(("music", "Música"))
        return out

    def stage_view(self):
        import time
        return (self.screen == "home" and self.s.cfg["screen"].get("split_view", True) and self.s.web_active()
                and time.time() > self.stage_off_until)

    # --- estado ----------------------------------------------------------
    def captures_joystick(self):
        return self.screen != "home" or self.nav

    def _set_screen(self, name):
        self.screen = name
        self.cursor = 0
        self.phase = "slot"
        self.dirty = True
        leds = getattr(self.s, "leds", None)
        if leds:
            leds.mode_blink = name == "mode"

    def open(self, name):
        with self.lock:
            if name == "calib":
                self.calib = []
            self._set_screen(name)
            if name == "save":
                self.slot = 0
            if name == "mode":
                ids = [w["id"] for w in self.widgets()]
                self.cursor = ids.index("mode:" + self.s.pmode) if "mode:" + self.s.pmode in ids else 0
            if name == "styles":
                self.items = self.s.style_files()
                favs = self.s.cfg["styles"]["favorites"]
                self.items.sort(key=lambda n: (n not in favs, n.lower()))
                cur = self.s.cfg["styles"].get("file")
                self.cursor = self.items.index(cur) if cur in self.items else 0
                self.offset = max(0, self.cursor - 2)

    # Pantallas que se cierran tocando el título de arriba
    BACK_SCREENS = ("save", "load", "mode", "styles", "mixer", "effects", "info", "looptrack", "loopset", "botones",
                    "mpplato", "mpmas", "mpinst", "mix14")

    def back(self):
        with self.lock:
            if self.screen == "save" and self.phase == "name":
                self.phase = "slot"
                self.cursor = self.slot
            elif self.screen == "mpinst":
                self._set_screen("mpplato")
            elif self.screen == "music" and self.music_folder is not None:
                self.music_folder, self.music_offset = None, 0
            elif self.screen != "home":
                self._set_screen("home")
            else:
                self.nav = False
            self.dirty = True

    def back_to(self, name):
        with self.lock:
            self._set_screen(name)

    def toast(self, text):
        self.msg = text
        self.dirty = True

    MSG_SECONDS = 4

    def _expire_msg(self, now=None):
        """El aviso de abajo tapa la fila de botones: se quita solo a los pocos segundos.
        Los de una instalación en curso («no apagues») se quedan hasta que cambian."""
        import time
        now = time.time() if now is None else now
        if self.msg != self._msg_seen[0]:
            self._msg_seen = (self.msg, now)
        elif self.msg and "no apagues" not in self.msg and now - self._msg_seen[1] > self.MSG_SECONDS:
            self.msg = ""
            self._msg_seen = ("", now)

    # --- diseño ----------------------------------------------------------
    def widgets(self):
        """Lista de elementos: r (rectángulo), kind, id, label, nav."""
        ws = []
        sc = self.screen
        if sc == "home":
            labels = [("save", "Guardar"), ("load", "Cargar"), ("mode", "Modo"),
                      ("effects", "Efectos"), ("calib", "Táctil")]
            for i, (k, t) in enumerate(labels):
                ws.append(dict(r=(i * 64 + 1, 204, i * 64 + 63, 238), kind="button", id="menu:" + k,
                               label=t, nav=True))
        elif sc == "save" and self.phase == "slot" or sc == "load":
            presets = self.s.cfg["presets"]
            if sc == "save":
                for n in range(16):
                    x, y = (n % 4) * 80, 34 + (n // 4) * 50
                    p = presets[n] if n < len(presets) else None
                    ws.append(dict(r=(x + 2, y + 2, x + 78, y + 48), kind="slot", id=f"slot:{n}",
                                   label=str(n + 1), sub=p["name"] if p else "", nav=True))
            else:
                for n in range(16):
                    x, y = (n // 8) * 160, 34 + (n % 8) * 25
                    p = presets[n] if n < len(presets) else None
                    ws.append(dict(r=(x + 2, y + 1, x + 158, y + 24), kind="slot", id=f"slot:{n}",
                                   label=f"{n + 1:02d}", sub=p["name"] if p else "— vacío —", nav=True,
                                   empty=not p))
        elif sc == "save":
            # Arriba, junto al nombre (fácil de tocar): Cancelar y OK. La fila de abajo queda pegada al borde.
            ws.append(dict(r=(196, 40, 252, 80), kind="key", id="k:cancel", label="×", nav=True))
            ws.append(dict(r=(256, 40, 312, 80), kind="key", id="k:>", label="OK", nav=True))
            for r, row in enumerate(KEYS):
                for c, ch in enumerate(row):
                    ws.append(dict(r=(c * 32 + 1, 92 + r * 36, c * 32 + 31, 92 + r * 36 + 34), kind="key",
                                   id="k:" + ch, label={"_": "␣", "<": "←", ">": "OK"}.get(ch, ch), nav=True))
        elif sc == "mode":
            entries = [("mode:" + k, t, k == self.s.pmode) for k, t in MODES if self.s.mode_allowed(k)]
            entries += [("menu:" + k, t, False) for k, t in self.extra_screens()]
            for i, (cid, t, on) in enumerate(entries[:8]):
                c, r = i // 4, i % 4
                ws.append(dict(r=(4 + c * 158, 36 + r * 42, 158 + c * 158, 74 + r * 42), kind="button", id=cid,
                               label=t, nav=True, on=on))
        elif sc == "styles":
            favs = self.s.cfg["styles"]["favorites"]
            for k in range(self.ROWS):
                n = self.offset + k
                if n >= len(self.items):
                    break
                name = self.items[n]
                ws.append(dict(r=(2, 34 + k * 26, 318, 34 + k * 26 + 24), kind="row", id=f"style:{n}",
                               label=os.path.splitext(os.path.basename(name))[0], fav=name in favs, nav=True))
        elif sc == "mixer":
            for k, ch in enumerate(range(8, 16)):
                ws.append(dict(r=(k * 40 + 2, 40, k * 40 + 38, 190), kind="strip", id=f"mix:{ch}", nav=True))
        elif sc == "mix14":
            for k in range(4):
                ws.append(dict(r=(k * 80 + 3, 34, k * 80 + 77, 214), kind="strip4", id=f"m4:{k}", nav=True))
        elif sc == "info":
            ws.append(dict(r=(196, 36, 316, 62), kind="button", id="sys:restart_audio", label="Reiniciar sonido",
                           nav=True))
            ws.append(dict(r=(196, 68, 316, 94), kind="button", id="menu:botones", label="Probar botones",
                           nav=True))
        elif sc == "looptrack":
            ws = ui_looper.track_widgets(self.s)
        elif sc == "loopset":
            ws = ui_looper.settings_widgets(self.s)
        elif sc == "mpplato":
            ws = ui_multi.plato_widgets(self.s, self)
        elif sc == "mpmas":
            ws = ui_multi.more_widgets(self.s, self)
        elif sc == "mpinst":
            ws = ui_multi.inst_widgets(self.s, self)
        elif sc == "effects":
            fx = self.s.get_fx()
            for i, (k, t) in enumerate(FX):
                y = 40 + i * 48
                ws.append(dict(r=(20, y, 300, y + 40), kind="slider", id="fx:" + k, label=t,
                               value=fx.get(k, 0), nav=True))
        return ws

    def nav_widgets(self):
        return [w for w in self.widgets() if w.get("nav")]

    ROWS = 6

    # --- entrada ---------------------------------------------------------
    def move(self, dx, dy):
        with self.lock:
            if self.screen == "styles":
                if dy:
                    n = len(self.items)
                    if n:
                        self.cursor = (self.cursor - dy) % n
                        if self.cursor < self.offset:
                            self.offset = self.cursor
                        elif self.cursor >= self.offset + self.ROWS:
                            self.offset = self.cursor - self.ROWS + 1
                        if self.cursor == 0:
                            self.offset = 0
                self.dirty = True
                return
            if self.screen == "mix14":
                if dx:
                    self.cursor = (min(self.cursor, 3) + dx) % 4
                elif dy:
                    self.set_ch_vol(self.cursor, self.s.cfg["channels"][self.cursor]["vol"] + 8 * dy)
                self.dirty = True
                return
            if self.screen == "mixer":
                ws = self.nav_widgets()
                self.cursor = min(self.cursor, len(ws) - 1)
                if dx:
                    self.cursor = (self.cursor + dx) % len(ws)
                elif dy:
                    ch = 8 + self.cursor
                    self.s.player.set_volume(ch, self.s.player.volume[ch] + 0.05 * dy)
                self.dirty = True
                return
            ws = self.nav_widgets()
            if not ws:
                return
            self.cursor = min(self.cursor, len(ws) - 1)
            cur = ws[self.cursor]
            if cur["kind"] == "slider" and dx:
                self._slide(cur, dx * 4)
                return
            cx, cy = (cur["r"][0] + cur["r"][2]) / 2, (cur["r"][1] + cur["r"][3]) / 2
            best, best_score = None, None
            for i, w in enumerate(ws):
                if i == self.cursor:
                    continue
                x, y = (w["r"][0] + w["r"][2]) / 2, (w["r"][1] + w["r"][3]) / 2
                along = (x - cx) * dx + (y - cy) * -dy      # dy positivo = arriba
                across = abs((x - cx) * dy) + abs((y - cy) * dx)
                if along <= 1:
                    continue
                score = along + 2 * across
                if best_score is None or score < best_score:
                    best, best_score = i, score
            if best is not None:
                self.cursor = best
            self.dirty = True

    def _slide(self, w, delta):
        k = w["id"][3:]
        self.s.set_fx(k, max(0, min(127, int(w["value"]) + delta)))
        self.dirty = True

    def ok(self):
        with self.lock:
            if self.screen == "calib":
                return
            ws = self.nav_widgets()
            if not ws:
                return
            if self.screen == "styles":
                self._activate(dict(id=f"style:{self.cursor}"))
                return
            self._activate(ws[min(self.cursor, len(ws) - 1)])

    def _activate(self, w):
        i = w["id"]
        if i.startswith(("lt:", "ls:")):
            ui_looper.activate(self, i)
            return
        if i.startswith(("mpp:", "mpm:", "mpi:")):
            ui_multi.activate(self, i)
            return
        if i == "sys:restart_audio":
            self.s.restart_wanted = True
            self.s.note("Reiniciando el sonido")
            self.toast("Reiniciando el sonido…")
            return
        if i.startswith("menu:"):
            self.open(i[5:])
        elif i.startswith("slot:"):
            n = int(i[5:])
            if self.screen == "save":
                self.slot = n
                p = self.s.cfg["presets"][n]
                self.name = (p["name"] if p else f"PRESET {n + 1}").upper()[:16]
                self.phase = "name"
                self.cursor = 0
            elif w.get("empty"):
                self.s.buzzer.play("error")
                self.toast("Ese espacio está vacío")
            else:
                self.s.load_preset(n)
                self.s.buzzer.play("ok")
                self._set_screen("home")
        elif i.startswith("k:"):
            ch = i[2:]
            if ch == "cancel":
                self.toast("Sin guardar")
                self._set_screen("home")
            elif ch == "<":
                self.name = self.name[:-1]
            elif ch == ">":
                self.s.save_preset(self.slot, self.name.strip() or f"PRESET {self.slot + 1}")
                self.s.buzzer.play("ok")
                self.toast(f"Guardado en {self.slot + 1}")
                self._set_screen("home")
            elif len(self.name) < 16:
                self.name += " " if ch == "_" else ch
        elif i.startswith("mode:"):
            self.s.set_panel_mode(i[5:])
            self._set_screen("home")
        elif i.startswith("fx:"):
            self._set_screen("home")
        elif i.startswith("style:"):
            n = int(i[6:])
            self.cursor = n
            if self.s.load_style(self.items[n]):
                self._set_screen("home")
        elif i.startswith("mix:"):
            ch = int(i[4:])
            self.s.player.set_mute(ch, ch not in self.s.player.muted)
            self.s.cfg.data["styles"]["mutes"] = sorted(self.s.player.muted)
        self.dirty = True

    def tap(self, x, y):
        with self.lock:
            if self.screen == "calib":
                return
            if self.stage_view():
                import time
                self.stage_off_until = time.time() + 120
                self.dirty = True
                return
            if y < 30 and self.screen in self.BACK_SCREENS:
                self.back()                    # el título «‹ …» de arriba = Volver (ya no hay botones físicos)
                return
            if self.screen == "sistemas":
                from . import encendido
                key = encendido.hit(encendido.ITEMS, x, y)
                if key == "__cancelar":
                    self.screen = "home"
                elif key:
                    self.alert = ("Apagando…" if key == "__apagar" else "Reiniciando…", ["Espera unos segundos"])
                    self.s.cfg.save_now()
                    encendido.run_choice(key)
                self.dirty = True
                return
            if self.screen == "drums":
                ui_v21.tap_drums(self, x, y)
                self.dirty = True
                return
            if self.screen == "music":
                ui_v21.tap_music(self, x, y)
                self.dirty = True
                return
            if self.screen == "home":
                for rect, cid in ui_modes.cells(self.s.pmode, self):
                    if inside(rect, x, y):
                        self._tap_cell(cid)
                        return
            if self.screen == "styles":
                for k, rect in enumerate((2, 34 + k * 26, 318, 58 + k * 26) for k in range(self.ROWS)):
                    if inside(rect, x, y) and self.offset + k < len(self.items):
                        self._activate(dict(id=f"style:{self.offset + k}"))
                        return
                if y >= 192:                           # franja de letras: salta al primer estilo con esa letra
                    letter = chr(ord("A") + min(25, int(x / 320 * 26)))
                    for n, name in enumerate(self.items):
                        if os.path.basename(name).upper().startswith(letter):
                            self.cursor = n
                            self.offset = max(0, min(n, len(self.items) - self.ROWS))
                            break
                    self.dirty = True
                return
            for n, w in enumerate(self.nav_widgets()):
                if inside(w["r"], x, y):
                    self.cursor = n
                    if w["kind"] == "slider":
                        self._slider_x(w, x)
                    elif w["kind"] == "strip4":
                        self._strip4_y(n, y)
                    elif w["kind"] == "strip" and 55 <= y <= 165:      # tocar la barra = poner el volumen ahí
                        ch = int(w["id"][4:])
                        self.s.player.set_volume(ch, 1.27 * max(0, min(100, 160 - y)) / 100)
                        self.dirty = True
                    else:
                        self._activate(w)
                    return

    def _tap_cell(self, cid):
        s = self.s
        kind, _, arg = cid.partition(":")
        if kind == "pad":
            i = int(arg)
            s.pad_sel = i
            s.sampler.trigger(i)
            threading.Timer(0.15, lambda: s.sampler.trigger(i, release=True)).start()
        elif kind == "loop":
            # Tocar = grabar / reproducir (al soltar); dejar presionado = abrir la pantalla de la pista
            i = int(arg)
            s.loop_sel = i
            self._cancel_hold()
            self.hold = {"i": i, "fired": False}
            self.hold["timer"] = threading.Timer(ui_looper.HOLD_S, self._hold_fire, args=(self.hold,))
            self.hold["timer"].daemon = True
            self.hold["timer"].start()
        elif kind == "mp":
            # Tocar = grabar / esperar / parar (al soltar); dejar presionado 2 s = opciones del plato
            i = int(arg)
            self._cancel_hold()
            self.hold = {"i": i, "fired": False, "kind": "mp"}
            self.hold["timer"] = threading.Timer(ui_multi.HOLD_S, self._hold_fire, args=(self.hold,))
            self.hold["timer"].daemon = True
            self.hold["timer"].start()
        elif kind == "mpc":
            ui_multi.tap_control(self, arg)
        elif kind == "lbtn":
            if arg == "stop":
                s.do("loop_stop_all")
            elif arg == "resume":
                n = ui_looper.resume_all(s)
                self.toast(f"Siguen {n} pista(s)" if n else "No hay pistas en pausa")
            elif arg == "track":
                self.open("looptrack")
            elif arg == "set":
                self.confirm_clear = False
                self.open("loopset")
        elif kind == "part":
            s.do("style_" + arg)
        elif kind == "screen":
            self.open(arg)
        elif kind == "page":
            self.page ^= 1
        self.dirty = True

    def _hold_fire(self, hold):
        with self.lock:
            if self.hold is hold and not hold["fired"]:
                hold["fired"] = True
                self.hold = None
                if hold.get("kind") == "mp":
                    mp = self.s.multi
                    if not mp.active:
                        mp.sel = hold["i"]
                        mp.on_state()
                    self.confirm_clear = False
                    self.open("mpplato")
                else:
                    self.s.loop_sel = hold["i"]
                    self.open("looptrack")
                self.s.buzzer.play("ok")

    def _cancel_hold(self):
        h = getattr(self, "hold", None)
        if h and h.get("timer"):
            h["timer"].cancel()
        self.hold = None

    def release(self):
        """Se soltó el táctil: una casilla del looper tocada corto = grabar / reproducir."""
        with self.lock:
            h = getattr(self, "hold", None)
            if not h:
                return
            self._cancel_hold()
            if not h["fired"]:
                self.s.do(("mp_" if h.get("kind") == "mp" else "loop_") + str(h["i"] + 1))
                self.dirty = True

    def drag(self, x, y):
        with self.lock:
            if self.screen == "mix14":
                for n, w in enumerate(self.nav_widgets()):
                    if inside(w["r"], x, y):
                        self.cursor = n
                        self._strip4_y(n, y)
                        return
                return
            if self.screen != "effects":
                return
            for w in self.nav_widgets():
                if inside(w["r"], x, y):
                    self._slider_x(w, x)
                    return

    # Mezcla 1–4 (0.30.0): volumen de los canales 1 a 4 del teclado. Abajo del todo = silenciado (MUTE).
    STRIP4_TOP, STRIP4_BOT = 62, 186

    def _strip4_y(self, i, y):
        t, b = self.STRIP4_TOP, self.STRIP4_BOT
        v = (b - y) / (b - t) * 127
        self.set_ch_vol(i, 0 if v < 4 else v)            # un poco antes del fondo ya cuenta como MUTE

    def set_ch_vol(self, i, v):
        v = int(round(max(0, min(127, v))))
        self.s.cfg["channels"][i]["vol"] = v
        if not self.s.silent(i):
            self.s.synth.cmds([f"cc {i} 7 {v}"])
        self.s.cfg.save()
        self.dirty = True

    def _slider_x(self, w, x):
        x0, x1 = w["r"][0] + 4, w["r"][2] - 4
        v = int(round((x - x0) / (x1 - x0) * 127))
        self.s.set_fx(w["id"][3:], max(0, min(127, v)))
        self.dirty = True

    # --- calibración del táctil -----------------------------------------
    CAL_POINTS = [(20, 20), (300, 20), (20, 220)]

    def calib_raw(self, rx, ry):
        """Un toque crudo del sensor durante la calibración. Devuelve True al terminar."""
        with self.lock:
            if self.screen != "calib" or self.calib is None:
                return False
            self.calib.append((rx, ry))
            self.dirty = True
            if len(self.calib) < 3:
                self.s.buzzer.play("click")
                return False
            res = solve_calibration(*self.calib)
            self.calib = None
            if res:
                self.s.set_touch_calibration(res)
                self.s.buzzer.play("ok")
                self.toast("Táctil calibrado")
            else:
                self.s.buzzer.play("error")
                self.toast("Toques no válidos: repite")
            self._set_screen("home")
            return True

    # --- dibujo ----------------------------------------------------------
    def render(self):
        with self.lock:
            self.dirty = False
            ui_v21.apply_theme(self.U, self.s.cfg["screen"].get("theme", "azul"))
            img = Image.new("RGB", (W, H), self.U.BG)
            d = ImageDraw.Draw(img)
            info = self.s.screen_info()
            if self.stage_view():
                ui_v21.draw_stage(self, d, info)
            else:
                getattr(self, "_draw_" + self.screen)(d, info)
            self._expire_msg()
            if self.msg:
                d.rectangle((0, 218, W, H), fill=PANEL)
                d.text((8, 222), fit(self.msg, 38), font=font(13), fill=AMBER)
            if self.alert:
                title, lines = self.alert
                d.rounded_rectangle((16, 50, W - 16, 190), 14, fill=(60, 20, 20), outline=RED, width=3)
                d.text((W // 2, 80), title, font=font(20, True), fill=TEXT, anchor="mm")
                for k, ln in enumerate(lines):
                    d.text((W // 2, 120 + 24 * k), fit(ln, 34), font=font(14), fill=AMBER, anchor="mm")
            return img

    def png(self):
        buf = io.BytesIO()
        self.render().save(buf, "PNG")
        return buf.getvalue()

    def _header(self, d, title, info=None, right=None):
        d.rectangle((0, 0, W, 28), fill=PANEL)
        if self.screen in self.BACK_SCREENS:
            title = "‹ " + title               # tocarlo = Volver
        d.text((8, 4), title, font=font(16, True), fill=TEXT)
        if info:
            tag = "CONFIG" if info["wifi"] == "config" else "LIVE"
            d.text((W - 8, 6), ("● " if info["rec"] else "") + tag, font=font(12, True),
                   fill=RED if info["rec"] else (BLUE if tag == "CONFIG" else GREEN), anchor="ra")
            if not info["audio_ok"] and title in MODE_LABEL.values():
                d.text((W - 90, 6), "sin audio", font=font(12), fill=AMBER, anchor="ra")
        if right:
            d.text((W - (78 if info else 8), 6), right, font=font(12), fill=DIM, anchor="ra")

    def _bar(self, d, x, y, w, h, v, color):
        d.rounded_rectangle((x, y, x + w, y + h), 3, fill=(40, 44, 58))
        if v > 0:
            d.rounded_rectangle((x, y, x + max(4, int(w * v / 127)), y + h), 3, fill=color)

    def _draw_home(self, d, info):
        self._header(d, MODE_LABEL[info["mode"]], info)
        ui_modes.DRAW[info["mode"]](self, d, info)
        for w in self.widgets():
            sel = self.nav and w is not None and self.nav_widgets()[self.cursor]["id"] == w["id"]
            d.rounded_rectangle(w["r"], 5, fill=(50, 70, 120) if sel else PANEL,
                                outline=BLUE if sel else None, width=2)
            d.text(((w["r"][0] + w["r"][2]) // 2, (w["r"][1] + w["r"][3]) // 2), w["label"],
                   font=font(12, True), fill=TEXT, anchor="mm")
        if self.nav:
            d.text((W - 8, 36), "NAVEGAR", font=font(11, True), fill=BLUE, anchor="ra")

    def _cell(self, d, w, selected, big=False):
        fill = (50, 70, 120) if selected else PANEL
        d.rounded_rectangle(w["r"], 5, fill=fill, outline=BLUE if selected else None, width=2)

    def _draw_save(self, d, info):
        if self.phase == "slot":
            self._header(d, "Guardar preset", info)
            for n, w in enumerate(self.widgets()):
                self._cell(d, w, n == self.cursor)
                d.text((w["r"][0] + 6, w["r"][1] + 3), w["label"], font=font(14, True),
                       fill=TEXT if w["sub"] else DIM)
                d.text((w["r"][0] + 6, w["r"][1] + 26), fit(w["sub"], 10), font=font(11), fill=GREEN)
        else:
            self._header(d, f"Nombre (espacio {self.slot + 1})", info)
            d.rounded_rectangle((8, 40, 192, 80), 5, fill=PANEL)
            d.text((14, 50), self.name[-11:] + "_", font=font(18, True), fill=TEXT)
            for n, w in enumerate(self.widgets()):
                self._cell(d, w, n == self.cursor)
                color = GREEN if w["id"] == "k:>" else RED if w["id"] == "k:cancel" else TEXT
                d.text(((w["r"][0] + w["r"][2]) // 2, (w["r"][1] + w["r"][3]) // 2), w["label"],
                       font=font(15, True), fill=color, anchor="mm")

    def _draw_load(self, d, info):
        self._header(d, "Cargar preset", info)
        for n, w in enumerate(self.widgets()):
            self._cell(d, w, n == self.cursor)
            d.text((w["r"][0] + 6, w["r"][1] + 4), w["label"], font=font(12, True), fill=DIM)
            d.text((w["r"][0] + 32, w["r"][1] + 4), fit(w["sub"], 15), font=font(12),
                   fill=DIM if w.get("empty") else TEXT)

    def _draw_mode(self, d, info):
        self._header(d, "Elegir modo", info)
        for n, w in enumerate(self.widgets()):
            self._cell(d, w, n == self.cursor)
            d.text((w["r"][0] + 30, (w["r"][1] + w["r"][3]) // 2), w["label"], font=font(14, True),
                   fill=self.U.GREEN if w.get("on") else self.U.TEXT, anchor="lm")
            d.ellipse((w["r"][0] + 8, w["r"][1] + 12, w["r"][0] + 22, w["r"][1] + 26),
                      fill=self.U.GREEN if w.get("on") else (40, 44, 58))

    def open_system_menu(self):
        """Botón de encendido con la RP ya prendida: menú Apagar / Reiniciar / Cancelar."""
        self.stage_off_until = __import__("time").time() + 120
        self.screen = "sistemas"
        self.dirty = True

    def _draw_sistemas(self, d, info):
        from . import encendido
        d._image.paste(encendido.draw_menu(), (0, 0))

    def _draw_drums(self, d, info):
        ui_v21.draw_drums(self, d, info)

    def _draw_music(self, d, info):
        ui_v21.draw_music(self, d, info)

    def _draw_looptrack(self, d, info):
        ui_looper.draw_track(self, d, info)

    def _draw_loopset(self, d, info):
        ui_looper.draw_settings(self, d, info)

    def _draw_mpplato(self, d, info):
        ui_multi.draw_plato(self, d, info)

    def _draw_mpmas(self, d, info):
        ui_multi.draw_more(self, d, info)

    def _draw_mpinst(self, d, info):
        ui_multi.draw_inst(self, d, info)

    def _draw_effects(self, d, info):
        self._header(d, "Efectos", info)
        for n, w in enumerate(self.widgets()):
            self._cell(d, w, n == self.cursor)
            d.text((w["r"][0] + 8, w["r"][1] + 4), w["label"], font=font(13, True), fill=TEXT)
            d.text((w["r"][2] - 8, w["r"][1] + 4), str(int(w["value"])), font=font(13), fill=DIM, anchor="ra")
            self._bar(d, w["r"][0] + 4, w["r"][1] + 24, w["r"][2] - w["r"][0] - 8, 10, w["value"], GREEN)

    def _draw_styles(self, d, info):
        self._header(d, "Estilos", info, right=f"{len(self.items)} archivos")
        if not self.items:
            d.text((160, 110), "Sube archivos .sty desde la web", font=font(13), fill=AMBER, anchor="mm")
        cur = self.s.cfg["styles"].get("file")
        for k, w in enumerate(self.widgets()):
            n = self.offset + k
            sel = n == self.cursor
            d.rounded_rectangle(w["r"], 4, fill=(50, 70, 120) if sel else PANEL, outline=BLUE if sel else None, width=2)
            d.text((w["r"][0] + 8, w["r"][1] + 4), ("★ " if w["fav"] else "") + fit(w["label"], 34), font=font(14),
                   fill=GREEN if self.items[n] == cur else TEXT)
        for i in range(26):
            d.text((6 + i * 12.2, 192), chr(65 + i), font=font(10), fill=DIM)

    def _draw_mixer(self, d, info):
        from .styleplayer import CH_NAMES
        self._header(d, "Mezcla del estilo", info)
        pl = self.s.player
        for k, w in enumerate(self.widgets()):
            ch = 8 + k
            sel = k == self.cursor
            d.rounded_rectangle(w["r"], 4, fill=(40, 52, 80) if sel else PANEL, outline=BLUE if sel else None, width=2)
            muted = ch in pl.muted
            h = int(100 * min(1.27, pl.volume[ch]) / 1.27)
            x0 = w["r"][0] + 10
            d.rectangle((x0, 60, x0 + 14, 160), fill=(20, 24, 34))
            d.rectangle((x0, 160 - h, x0 + 14, 160), fill=(90, 90, 100) if muted else GREEN)
            d.text((w["r"][0] + 18, 46), str(ch + 1), font=font(11, True), fill=DIM if muted else TEXT, anchor="mm")
            d.text((w["r"][0] + 18, 172), CH_NAMES[ch][:6], font=font(9), fill=DIM, anchor="mm")
        d.text((8, 196), "Toca la barra = volumen · el número = silenciar", font=font(10), fill=DIM)

    def _draw_mix14(self, d, info):
        self._header(d, "Mezcla 1–4", info)
        t, b = self.STRIP4_TOP, self.STRIP4_BOT
        for k, w in enumerate(self.widgets()):
            ch = self.s.cfg["channels"][k]
            vol = int(ch["vol"])
            mute = vol == 0
            sel = k == self.cursor
            x0, y0, x1, y1 = w["r"]
            cx = (x0 + x1) // 2
            d.rounded_rectangle(w["r"], 6, fill=(40, 52, 80) if sel else PANEL, outline=BLUE if sel else None, width=2)
            d.text((cx, 46), f"Canal {k + 1}", font=font(13, True), fill=DIM if mute else TEXT, anchor="mm")
            d.rounded_rectangle((cx - 14, t, cx + 14, b), 4, fill=(20, 24, 34))
            h = int((b - t) * vol / 127)
            if h:
                d.rounded_rectangle((cx - 14, b - h, cx + 14, b), 4, fill=GREEN)
            if mute:
                d.text((cx, 196), "MUTE", font=font(14, True), fill=RED, anchor="mm")
            else:
                d.text((cx, 196), f"{round(vol * 100 / 127)} %", font=font(14, True), fill=TEXT, anchor="mm")
            d.text((cx, 208), fit(self._ch_inst(ch), 11), font=font(9), fill=DIM, anchor="mm")

    def _ch_inst(self, ch):
        try:
            for x in self.s.instruments(ch["sf"]):
                if x["bank"] == ch["bank"] and x["prog"] == ch["prog"]:
                    return x["name"]
        except Exception:
            pass
        return f"{ch['bank']}:{ch['prog']}"

    def _draw_info(self, d, info):
        self._header(d, "Sistema", info)
        sysi = info.get("system", {})
        lines = [f"Temperatura  {sysi.get('temp') or '—'} °C", f"Carga  {sysi.get('load') or '—'}",
                 f"RAM libre  {sysi.get('mem_free_mb') or '—'} MB", f"SD libre  {sysi.get('disk_free_mb') or '—'} MB",
                 f"Voces  {info.get('voices', 0)}", f"Dispositivos MIDI  {info['devices']}",
                 f"Tempo  {info['bpm']:.0f}  ·  Modo {'CONFIG' if info['wifi'] == 'config' else 'LIVE'}",
                 f"IP  {sysi.get('ip') or '—'}"]
        if sysi.get("throttled"):
            lines.append("⚠ Fuente de poder débil")
        for k, t in enumerate(lines):
            d.text((12, 40 + k * 22), t, font=font(14), fill=AMBER if t.startswith("⚠") else TEXT)
        for w in self.widgets():
            d.rounded_rectangle(w["r"], 5, fill=PANEL, outline=BLUE, width=1)
            d.text(((w["r"][0] + w["r"][2]) // 2, (w["r"][1] + w["r"][3]) // 2), w["label"], font=font(12, True),
                   fill=TEXT, anchor="mm")

    def _draw_botones(self, d, info):
        """Probar botones (0.29.0): estado en vivo de cada botón físico de la RP."""
        self._header(d, "Probar botones", info)
        d.text((12, 36), "Aprieta cada botón: debe ponerse verde.", font=font(13), fill=DIM)
        for k, b in enumerate(self.s.buttons_live()):
            y = 62 + k * 66
            on = bool(b.get("pressed"))
            d.rounded_rectangle((8, y, W - 8, y + 58), 8, fill=self.U.GREEN if on else PANEL, outline=BLUE, width=1)
            col = (0, 0, 0) if on else TEXT
            d.text((18, y + 6), b["name"], font=font(15, True), fill=col)
            if not b["found"]:
                st = "no disponible"
            elif b.get("pressed") is None:
                st = "sin lectura"
            else:
                st = "APRETADO" if on else "suelto"
            d.text((18, y + 30), f"{b['pin']} · {st} · {b['count']} veces", font=font(13), fill=col)
        self.dirty = True                      # se vuelve a dibujar sola mientras estés en esta pantalla

    def _draw_calib(self, d, info):
        self._header(d, "Calibrar táctil", info)
        n = len(self.calib or [])
        x, y = self.CAL_POINTS[min(n, 2)]
        d.line((x - 14, y, x + 14, y), fill=RED, width=2)
        d.line((x, y - 14, x, y + 14), fill=RED, width=2)
        d.text((160, 120), f"Toca la cruz roja ({n + 1}/3)", font=font(14), fill=TEXT, anchor="mm")


def solve_calibration(tl, tr, bl, screen=(W, H), pts=Ui.CAL_POINTS):
    """Con tres toques crudos (arriba-izquierda, arriba-derecha, abajo-izquierda) averigua si el
    sensor tiene los ejes cruzados o invertidos y cuánto vale cada extremo."""
    (x0, y0), (x1, _), (_, y2) = pts
    dx_x, dx_y = tr[0] - tl[0], tr[1] - tl[1]        # al mover la pantalla en X
    swap = abs(dx_y) > abs(dx_x)
    if swap:
        sx_t, sx_d = tl[1], dx_y                      # el eje X de pantalla lee el Y crudo
        sy_t, sy_d = tl[0], bl[0] - tl[0]
    else:
        sx_t, sx_d = tl[0], dx_x
        sy_t, sy_d = tl[1], bl[1] - tl[1]
    if abs(sx_d) < 400 or abs(sy_d) < 400:
        return None
    # valor crudo por píxel -> extremos del panel completo
    px = sx_d / (x1 - x0)
    py = sy_d / (y2 - y0)
    x_at0, x_at_w = sx_t - px * x0, sx_t + px * (screen[0] - x0)
    y_at0, y_at_h = sy_t - py * y0, sy_t + py * (screen[1] - y0)
    return {"calibrated": True, "swap_xy": swap, "inv_x": px < 0, "inv_y": py < 0,
            "x_min": max(0, int(min(x_at0, x_at_w))), "x_max": min(4095, int(max(x_at0, x_at_w))),
            "y_min": max(0, int(min(y_at0, y_at_h))), "y_max": min(4095, int(max(y_at0, y_at_h)))}
