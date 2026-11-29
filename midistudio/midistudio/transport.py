"""Transporte musical: tempo, compás y eventos programados en pulsos (negras).

Todo lo que suena con tiempo (estilos, loops MIDI, metrónomo, arpegiador, reproducción) se programa
aquí en pulsos, así un cambio de tempo en vivo ajusta todo a la vez sin perder el compás.
"""
import heapq
import itertools
import logging
import threading
import time

log = logging.getLogger("transport")

SUBS = 2                 # subdivisiones por pulso (corcheas): ticks del metrónomo y de los estilos


class Transport:
    def __init__(self, bpm=120.0, bar_beats=4.0, clock=time.monotonic):
        self.clock = clock
        self._bpm = float(bpm)
        self.bar_beats = float(bar_beats)
        self.running = False
        self.anchor_t = 0.0
        self.anchor_b = 0.0
        self.heap = []
        self.seq = itertools.count()
        self.cv = threading.Condition()
        self.listeners = []          # fn(pos_en_compas_en_corcheas, inicio_de_compas)
        self.next_sub = 0
        self.thread = None
        self.ticks = 0
        self.on_bpm = []             # fn(bpm) cuando cambia el tempo

    # --- tempo y posición ------------------------------------------------
    @property
    def bpm(self):
        return self._bpm

    @bpm.setter
    def bpm(self, v):
        with self.cv:
            now = self.clock()
            if self.running:
                self.anchor_b = self._beat_at(now)
                self.anchor_t = now
            self._bpm = max(20.0, min(400.0, float(v)))
            self.cv.notify_all()
        for fn in list(self.on_bpm):
            try:
                fn(self._bpm)
            except Exception:
                log.exception("Error al cambiar el tempo")

    def _beat_at(self, t):
        return self.anchor_b + (t - self.anchor_t) * self._bpm / 60.0

    def beat_at(self, t):
        with self.cv:
            return self._beat_at(t)

    def now_beat(self):
        with self.cv:
            return self._beat_at(self.clock()) if self.running else self.anchor_b

    def time_of(self, beat):
        return self.anchor_t + (beat - self.anchor_b) * 60.0 / self._bpm

    def bar_pos(self):
        """Posición dentro del compás en pulsos."""
        return self.now_beat() % self.bar_beats

    def eighths_per_bar(self):
        return max(1, int(round(self.bar_beats * SUBS)))

    # --- control ---------------------------------------------------------
    def start(self, at_beat=0.0):
        with self.cv:
            if self.running:
                return
            self.anchor_b = float(at_beat)
            self.anchor_t = self.clock()
            self.running = True
            self.next_sub = int(-(-self.anchor_b * SUBS // 1))      # primera corchea desde ahora
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._run, daemon=True, name="transport")
                self.thread.start()
            self.cv.notify_all()

    def stop(self):
        with self.cv:
            if self.running:
                self.anchor_b = self._beat_at(self.clock())
            self.running = False
            self.heap.clear()
            self.cv.notify_all()

    def at(self, beat, fn):
        """Programa fn() en ese pulso absoluto. Devuelve un identificador para cancelar."""
        with self.cv:
            n = next(self.seq)
            heapq.heappush(self.heap, (float(beat), n, fn))
            self.cv.notify_all()
            return n

    def after(self, beats, fn):
        return self.at(self.now_beat() + beats, fn)

    def cancel_all(self):
        with self.cv:
            self.heap.clear()

    # --- cuantización ------------------------------------------------------
    def quantize(self, kind):
        """Pulso al que se aplica algo pedido ahora: instant, beat o bar."""
        b = self.now_beat()
        if not self.running or kind == "instant":
            return b
        if kind == "bar":
            n = -(-b // self.bar_beats)
            if abs(n * self.bar_beats - b) < 1e-6:
                return b
            return n * self.bar_beats
        n = -(-b // 1.0)
        return b if abs(n - b) < 1e-6 else n

    def at_quantized(self, kind, fn):
        b = self.quantize(kind)
        if not self.running or b <= self.now_beat() + 1e-6:
            fn()
            return b
        self.at(b, fn)
        return b

    # --- hilo --------------------------------------------------------------
    def _run(self):
        while True:
            with self.cv:
                while not self.running:
                    self.cv.wait()
                now = self.clock()
                nb = self.next_sub / SUBS
                t_sub = self.time_of(nb)
                t_ev = self.time_of(self.heap[0][0]) if self.heap else None
                t_next = t_sub if t_ev is None else min(t_sub, t_ev)
                if t_next > now:
                    self.cv.wait(min(t_next - now, 0.02))
                    continue
                if t_ev is not None and t_ev <= t_sub:
                    _, _, fn = heapq.heappop(self.heap)
                    run = [fn]
                else:
                    pos = self.next_sub % self.eighths_per_bar()
                    self.next_sub += 1
                    run = [lambda p=pos: self._tick(p)]
            for fn in run:
                try:
                    fn()
                except Exception:
                    log.exception("Error en un evento del transporte")

    def _tick(self, pos):
        self.ticks += 1
        for fn in list(self.listeners):
            try:
                fn(pos, pos == 0)
            except Exception:
                log.exception("Error en un oyente del transporte")
