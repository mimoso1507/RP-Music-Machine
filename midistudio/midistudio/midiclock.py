"""Seguir el reloj MIDI (MIDI Clock) de la Yamaha u otro aparato (0.29.0).

Si el teclado manda reloj (24 pulsos por tiempo, más Start/Stop/Continue), el transporte de la RP toma su tempo y su
fase: el metrónomo de 4 LEDs, el clic y los estilos quedan en el mismo tiempo que la Yamaha. Sin reloj, la RP
sigue con su propio BPM exacto.

Solo se leen las marcas de tiempo (las líneas de aseqdump); ningún sonido pasa por aquí.
"""
import time

from .transport import SUBS

PPQ_CLOCK = 24
TIMEOUT_S = 0.5                       # sin pulsos este tiempo = el aparato dejó de mandar reloj


class ClockFollower:
    def __init__(self, transport, clock=time.monotonic):
        self.transport = transport
        self.clock = clock
        self.enabled = True
        self.times = []               # marcas de tiempo de los últimos pulsos
        self.ticks = 0                # pulsos desde el último Start (o desde que llegó reloj)
        self.playing = False          # el aparato mandó Start/Continue y no Stop
        self.started_transport = False
        self.pending = False          # llegó Start: el transporte arranca con el próximo pulso
        self.last = 0.0
        self.bpm = 0.0
        self.on_bpm = lambda bpm: None
        self.on_start = lambda: None
        self.on_stop = lambda: None

    @property
    def active(self):
        return self.enabled and self.clock() - self.last < TIMEOUT_S

    def event(self, kind, t=None):
        """kind: clock | start | continue | stop."""
        if not self.enabled:
            return
        t = self.clock() if t is None else t
        if kind == "clock":
            self._tick(t)
        elif kind in ("start", "continue"):
            if kind == "start":
                self.ticks = 0                 # el primer pulso después de Start es el tiempo 1
            self.playing = True
            self.pending = True
            self.on_start()
        elif kind == "stop":
            self.playing = False
            self.pending = False
            self.on_stop()
            self.started_transport = False

    def _tick(self, t):
        self.last = t
        self.times.append(t)
        if len(self.times) > PPQ_CLOCK + 1:
            del self.times[0]
        if len(self.times) == PPQ_CLOCK + 1:
            beat_s = self.times[-1] - self.times[0]
            if beat_s > 0 and 20 <= 60.0 / beat_s <= 400:
                self.bpm = 60.0 / beat_s
        n = self.ticks
        self.ticks += 1
        if n % PPQ_CLOCK:
            return
        beat = n / PPQ_CLOCK                   # este pulso empieza un tiempo
        tr = self.transport
        if self.bpm and abs(tr.bpm - self.bpm) > 0.3:
            tr.bpm = round(self.bpm, 1)
            self.on_bpm(tr.bpm)
        if self.playing:
            if getattr(self, "pending", False):
                self.pending = False
                if not tr.running:
                    tr.start(beat)
                    self.started_transport = True
            if tr.running:
                self._align(t, beat)

    def _align(self, t, beat):
        """Pone el transporte en el mismo tiempo que el aparato (sin saltarse ni repetir corcheas)."""
        tr = self.transport
        with tr.cv:
            tr.anchor_t = t
            tr.anchor_b = beat
            want = int(-(-beat * SUBS // 1))
            if abs(tr.next_sub - want) > 1:
                tr.next_sub = want
            tr.cv.notify_all()

    def view(self):
        return {"active": self.active, "playing": self.playing, "bpm": round(self.bpm, 1)}
