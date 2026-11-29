"""LEDs WS2812B en cadena (un solo GPIO): modo activo, metrónomo visual, estado, encendido de las funciones, pistas y teclas."""
import logging
import threading
import time

log = logging.getLogger("leds")

GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
RED = (255, 0, 0)
ORANGE = (255, 110, 0)
WHITE = (255, 255, 255)
OFF = (0, 0, 0)


class FakeStrip:
    """Sustituto para pruebas y para la PC: guarda el último cuadro."""
    def __init__(self, count):
        self.frame = [OFF] * count
        self.shows = 0

    def set(self, i, rgb):
        self.frame[i] = rgb

    def show(self):
        self.shows += 1


class Ws281xStrip:
    def __init__(self, count, pin):
        from rpi_ws281x import PixelStrip, Color
        self._color = Color
        channel = 1 if pin in (13, 19) else 0      # GPIO13 = PWM1
        self.strip = PixelStrip(count, pin, 800000, 10, False, 255, channel)
        self.strip.begin()

    def set(self, i, rgb):
        self.strip.setPixelColor(i, self._color(*rgb))

    def show(self):
        self.strip.show()


class Leds:
    def __init__(self, cfg, strip=None):
        self.cfg = cfg                       # dict panel.leds
        self.count = int(cfg["count"])
        self.strip = strip
        self.mode_index = 0
        self.mode_blink = False              # pantalla de elegir modo: los 5 parpadean
        self.mode_pending = None             # botón MODO: el LED de este modo parpadea hasta pulsar ENTER
        self.shift = "off"                   # off | blink
        self.metro = None                    # None o (índice 0..n-1, n) del paso encendido
        self.metro_n = 8
        self.ring = None                     # None o (fracción 0..1, color)
        self.flashes = {}                    # LED de estado → (hasta, color)
        self.ring_dot = None                 # None o (posición 0..1, color): un punto que gira con cola
        self.ring_cells = None               # None o lista de colores (uno por LED del anillo)
        self.button_state = []               # por botón f1..f11: None | (rgb, parpadea)
        self.pre_render = None               # función que calcula button_state antes de cada cuadro
        self.track_state = []                # por pista: None | dict(color, frac, pulse, accent, blink): sus 2 LEDs
        self.matrix_down = set()             # teclas del panel apretadas ahora (se iluminan en la matriz)
        self.onoff_state = [True] * 4        # miniatura, zumbador, LEDs principales, pantalla
        self.link_state = None               # None o 0 = solo Pico 1, 1 = solo Pico 2, 2 = unidas (los 2 LED junto a UNIFICAR)
        self.pre_onoff = None                # función que da el estado de los 4 LED de encendido antes de cada cuadro
        self.pre_tracks = None               # función que calcula track_state antes de cada cuadro
        self.error = False
        self.frame = [OFF] * self.count
        self._last = None
        self.lock = threading.Lock()
        self._stop = False

    def start(self, pin):
        if self.strip is None:
            try:
                self.strip = Ws281xStrip(self.count, pin)
            except Exception as e:
                log.warning("LEDs WS2812B no disponibles: %s", e)
                self.strip = None
        threading.Thread(target=self._run, daemon=True, name="leds").start()

    def flash(self, slot, color, secs=0.18):
        """Destello en uno de los LED de estado (0 = acción, 1 = aprender / conexión)."""
        self.flashes[slot] = (time.monotonic() + secs, color)

    # --- composición del cuadro --------------------------------------
    def scale(self, rgb, k=None):
        k = self.cfg["brightness"] if k is None else k
        return tuple(int(round(c * k)) for c in rgb)

    def compose(self, now=None):
        now = time.monotonic() if now is None else now
        blink_on = int(now * 3) % 2 == 0           # ~1,5 parpadeos por segundo
        f = [OFF] * self.count

        def put(i, rgb):
            if isinstance(i, int) and 0 <= i < self.count:
                f[i] = rgb
        for n, i in enumerate(self.cfg["modes"]):
            if self.mode_blink:
                put(i, self.scale(GREEN) if blink_on else OFF)
            elif self.mode_pending is not None and n == self.mode_pending:
                put(i, self.scale(GREEN) if blink_on else OFF)      # candidato: parpadea hasta ENTER
            elif n == self.mode_index:
                put(i, self.scale(GREEN))
        if self.shift == "blink" and blink_on:
            put(self.cfg.get("shift"), self.scale(BLUE))
        if self.metro is not None and self.cfg.get("metro_visual", True):
            idx, n = self.metro
            leds = self.cfg["metro"][:n]
            colors = self.cfg.get("metro_colors") or []
            for k, i in enumerate(leds):
                if k == idx:
                    if k < len(colors):
                        put(i, self.scale(tuple(colors[k]), 0.5))
                    else:
                        put(i, self.scale(RED if k == 0 else GREEN, 0.5))
                elif n == 8 and k % 2 == 0:
                    put(i, self.scale(BLUE, 0.04))      # guía tenue en cada pulso
        if self.ring is not None and self.cfg["ring"]:
            frac, color = self.ring
            ring = self.cfg["ring"]
            lit = int(round(frac * len(ring)))
            for k, i in enumerate(ring):
                put(i, self.scale(color, 0.4) if k < lit else self.scale(color, 0.03))
        for n, item in enumerate(self.button_state):
            pos = self.cfg.get("buttons", [])
            if item and n < len(pos) and (not item[1] or blink_on):
                put(pos[n], self.scale(item[0], 0.6))
        for n, item in enumerate(self.track_state):
            pos = self.cfg.get("tracks", [])
            if not item or n >= len(pos) or (item.get("blink") and not blink_on):
                continue
            # Un LED por pista: el color es el estado; el brillo de fondo sube poco a poco a lo largo del bucle (hasta 8 compases)
            # y late con cada tiempo del metrónomo visual (más fuerte en el primer tiempo del compás, blanco al empezar el bucle).
            k = 0.08 + 0.22 * item["frac"] + item["pulse"] * (0.7 if item.get("accent") else 0.4)
            put(pos[n], self.scale((255, 255, 255) if item.get("start") else item["color"], min(k, 0.8)))
        lk = self.cfg.get("link", [])
        if self.link_state is not None and len(lk) == 2:
            if self.link_state in (0, 2):
                put(lk[0], self.scale((0, 220, 255), 0.6))
            if self.link_state in (1, 2):
                put(lk[1], self.scale((255, 0, 200), 0.6))
        st = self.cfg.get("status", [])
        for slot, (until, color) in list(self.flashes.items()):
            if now < until and st:
                put(st[min(slot, len(st) - 1)], self.scale(color, 0.6))
            elif now >= until:
                self.flashes.pop(slot, None)
        if self.ring_cells is not None and self.cfg["ring"]:
            ring = self.cfg["ring"]
            for k, i in enumerate(ring):
                put(i, self.scale(self.ring_cells[k], 0.5) if k < len(self.ring_cells) and self.ring_cells[k] else OFF)
        if self.ring_dot is not None and self.cfg["ring"]:
            pos, color = self.ring_dot
            ring = self.cfg["ring"]
            n = len(ring)
            head = int(pos * n) % n
            for k, i in enumerate(ring):
                put(i, self.scale(color, 0.03))
            for t, kk in enumerate((0, 1, 2)):
                put(ring[(head - kk) % n], self.scale(color, (0.5, 0.2, 0.08)[t]))
        if not self.cfg.get("main_on", True):
            f = [OFF] * self.count                       # LEDs principales apagados desde el botón o la web
        if self.cfg.get("matrix_on", True):
            for g, (i, rgb) in enumerate(zip(self.cfg.get("matrix", []), self.cfg.get("matrix_colors", []))):
                put(i, self.scale(tuple(rgb), 0.9 if g in self.matrix_down else 0.2))
        # Encendido de las funciones: siempre se ven, aunque los LEDs principales estén apagados
        for on, i in zip(self.onoff_state, self.cfg.get("onoff", [])):
            put(i, self.scale(GREEN, 0.5) if on else self.scale(RED, 0.08))
        return f

    def _run(self):
        while not self._stop:
            self.render()
            time.sleep(0.05)

    def render(self, now=None):
        if self.pre_render and self.cfg.get("buttons"):
            try:
                self.button_state = self.pre_render()
            except Exception as e:
                log.debug("LEDs de botones: %s", e)
                self.button_state = []
        if self.pre_tracks and self.cfg.get("tracks"):
            try:
                self.track_state = self.pre_tracks()
            except Exception as e:
                log.debug("LEDs de pistas: %s", e)
                self.track_state = []
        if self.pre_onoff:
            try:
                self.onoff_state = self.pre_onoff()
            except Exception as e:
                log.debug("LEDs de encendido: %s", e)
        with self.lock:
            f = self.compose(now)
            self.frame = f
            if f != self._last and self.strip:
                for i, rgb in enumerate(f):
                    self.strip.set(i, rgb)
                self.strip.show()
                self._last = f

    def stop(self):
        self._stop = True
