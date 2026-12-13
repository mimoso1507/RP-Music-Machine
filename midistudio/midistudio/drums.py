"""Caja de ritmos: 8 instrumentos x 16 pasos (semicorcheas), patrones A y B, relleno automático.

Suena por el canal 10 (batería del SoundFont) y sigue el mismo transporte que los estilos y el looper.
"""
import copy
import logging

log = logging.getLogger("drums")

CH = 9                       # canal 10
STEPS = 16
VOICES = [                   # (nombre, nota GM) de abajo hacia arriba en la cuadrícula
    ("Bombo", 36), ("Tarola", 38), ("Aro", 37), ("Hi-hat cerrado", 42),
    ("Hi-hat abierto", 46), ("Tom", 45), ("Conga", 63), ("Crash", 49),
]
VEL = {1: 90, 2: 120}        # 0 = nada, 1 = normal, 2 = acento


def _row(steps):
    r = [0] * STEPS
    for s in steps:
        r[abs(s)] = 2 if s < 0 else 1
    return r


def default_patterns():
    """Patrón A: rock sencillo. Patrón B: cumbia."""
    a = [_row([0, 8]), _row([4, 12]), _row([]), _row(range(0, 16, 2)), _row([]), _row([]), _row([]), _row([])]
    a[0][0] = 2
    b = [_row([0, 4, 8, 12]), _row([]), _row([6, 14]), _row([]), _row([2, 6, 10, 14]), _row([]),
         _row([3, 7, 11, 15]), _row([])]
    return {"A": a, "B": b}


def fill_pattern():
    f = [_row([0]), _row([8, 10]), _row([]), _row([0, 2, 4, 6]), _row([]), _row([12, 13, 14, 15]),
         _row([]), _row([])]
    f[1][10] = 2
    return f


class Drums:
    def __init__(self, synth, transport):
        self.synth = synth
        self.transport = transport
        self.patterns = default_patterns()
        self.voices = list(VOICES)
        self.current = "A"
        self.queued = None           # patrón que entra en el próximo compás
        self.fill_next = False
        self.playing = False
        self.volume = 100
        self.step = -1               # paso que suena (para la pantalla y la web)
        self.gen = 0
        self.on_state = None

    # --- configuración ---------------------------------------------------
    def load(self, cfg):
        pats = cfg.get("patterns") or {}
        for k in ("A", "B"):
            p = pats.get(k)
            if isinstance(p, list) and len(p) == len(VOICES) and all(len(r) == STEPS for r in p):
                self.patterns[k] = [[int(v) % 3 for v in r] for r in p]
        self.volume = int(cfg.get("volume", 100))
        if cfg.get("pattern") in ("A", "B"):
            self.current = cfg["pattern"]

    def dump(self):
        return {"patterns": copy.deepcopy(self.patterns), "pattern": self.current, "volume": self.volume}

    def toggle_cell(self, pat, voice, step):
        row = self.patterns[pat][voice]
        row[step] = (row[step] + 1) % 3
        return row[step]

    def clear(self, pat):
        self.patterns[pat] = [[0] * STEPS for _ in VOICES]

    # --- transporte --------------------------------------------------------
    def start(self):
        if self.playing:
            return
        self.playing = True
        self.gen += 1
        if not self.transport.running:
            self.transport.start(0.0)
            self._schedule_bar(0.0)
        else:
            bb = self.transport.bar_beats
            nxt = (-(-self.transport.now_beat() // bb)) * bb
            self._schedule_bar(nxt)
        self._changed()

    def stop(self):
        self.playing = False
        self.gen += 1
        self.step = -1
        self._changed()

    def select(self, pat):
        if pat in ("A", "B"):
            if self.playing:
                self.queued = pat
            else:
                self.current = pat
            self._changed()

    def fill(self):
        if self.playing:
            self.fill_next = True

    def _schedule_bar(self, start_beat):
        gen = self.gen
        self.transport.at(start_beat, lambda: self._bar(gen, start_beat))

    def _bar(self, gen, start_beat):
        if gen != self.gen or not self.playing:
            return
        if self.queued:
            self.current, self.queued = self.queued, None
        pat = fill_pattern() if self.fill_next else self.patterns[self.current]
        crash_after = self.fill_next
        self.fill_next = False
        bar = self.transport.bar_beats
        steps = int(round(bar * 4))
        for s in range(min(steps, STEPS)):
            hits = [(self.voices[v][1], pat[v][s]) for v in range(len(VOICES)) if pat[v][s]]
            self.transport.at(start_beat + s * 0.25, lambda h=hits, s=s: self._play(gen, s, h))
        nxt = start_beat + bar
        if crash_after:
            self.transport.at(nxt, lambda: self._play(gen, -1, [(49, 2)]))
        self._schedule_bar(nxt)

    def _play(self, gen, step, hits):
        if gen != self.gen or not self.playing:
            return
        if step >= 0:
            self.step = step
        scale = max(0, min(127, self.volume)) / 100.0
        for note, lvl in hits:
            self.synth.noteon(CH, note, max(1, min(127, int(VEL[lvl] * scale))))
        if step % 4 == 0 and self.on_state:
            self._changed()

    def _changed(self):
        if self.on_state:
            try:
                self.on_state()
            except Exception:
                log.exception("Error al avisar del estado de la caja de ritmos")

    def view(self):
        return {"playing": self.playing, "pattern": self.current, "queued": self.queued, "step": self.step,
                "volume": self.volume, "voices": [n for n, _ in self.voices], "patterns": self.patterns}
