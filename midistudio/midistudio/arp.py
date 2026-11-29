"""Arpegiador: toca las notas sostenidas una por una al ritmo del transporte.

Con el arpegiador encendido, las notas del teclado dejan de ir directo a FluidSynth (el router
las descarta) y pasan por aquí; el resto de mensajes (pedal, bend, CC) siguen directos.
"""
import random
import threading

PATTERNS = ("up", "down", "updown", "random", "played", "chord")
PATTERN_LABELS = {"up": "Arriba", "down": "Abajo", "updown": "Sube y baja", "random": "Azar",
                  "played": "Como se tocó", "chord": "Acorde"}
RATES = {"1/4": 1.0, "1/8": 0.5, "1/16": 0.25, "1/8T": 1 / 3.0, "1/16T": 1 / 6.0}


def sequence(notes, pattern, octaves, rng=random):
    """Lista de alturas para un ciclo del patrón (notas ya ordenadas por el orden en que se tocaron)."""
    if not notes:
        return []
    base = sorted(notes)
    ext = [n + 12 * o for o in range(max(1, octaves)) for n in base if n + 12 * o <= 127]
    if pattern == "down":
        return ext[::-1]
    if pattern == "updown":
        return ext + ext[-2:0:-1] if len(ext) > 2 else ext
    if pattern == "played":
        return [n + 12 * o for o in range(max(1, octaves)) for n in notes if n + 12 * o <= 127]
    if pattern == "random":
        out = ext[:]
        rng.shuffle(out)
        return out
    return ext


class Arp:
    def __init__(self, synth, transport):
        self.synth = synth
        self.transport = transport
        self.on = False
        self.pattern = "up"
        self.rate = "1/8"
        self.octaves = 1
        self.gate = 0.6
        self.hold = False
        self.ch = 0
        self.transpose = 0
        self.lock = threading.RLock()
        self.held = []               # notas en el orden en que se tocaron
        self.latched = []            # con hold: notas que se quedan
        self.vel = 100
        self.gen = 0
        self.step = 0
        self.sounding = None
        self.running = False
        self.on_change = lambda: None

    def configure(self, d):
        self.pattern = d.get("pattern", self.pattern) if d.get("pattern") in PATTERNS else self.pattern
        self.rate = d.get("rate", self.rate) if d.get("rate") in RATES else self.rate
        self.octaves = max(1, min(4, int(d.get("octaves", self.octaves))))
        self.gate = max(0.1, min(1.0, float(d.get("gate", self.gate))))
        self.hold = bool(d.get("hold", self.hold))
        self.ch = max(0, min(15, int(d.get("ch", self.ch))))

    def set_on(self, on):
        with self.lock:
            self.on = bool(on)
            if not self.on:
                self._silence()
                self.held, self.latched = [], []
                self.gen += 1
                self.running = False
        self.on_change()

    def notes(self):
        return self.latched if self.hold and self.latched else self.held

    def note(self, n, vel, down):
        """Nota del teclado (ya con el filtro de zona aplicado por quien llama)."""
        if not self.on:
            return
        with self.lock:
            if down:
                if self.hold and self.latched and not self.held:
                    self.latched = []          # primera nota nueva: el acorde anterior se suelta
                if n not in self.held:
                    self.held.append(n)
                self.vel = vel or self.vel
                if self.hold:
                    self.latched = list(self.held)
                self._ensure_running()
            else:
                if n in self.held:
                    self.held.remove(n)
                if not self.notes():
                    self._silence()
                    self.gen += 1
                    self.running = False
                    self.step = 0

    def _ensure_running(self):
        if self.running:
            return
        tr = self.transport
        if not tr.running:
            tr.start(0.0)
        self.running = True
        self.gen += 1
        gen = self.gen
        step = RATES[self.rate]
        beat = tr.now_beat()
        nxt = (int(beat / step + 1e-6) + 1) * step if abs(beat / step - round(beat / step)) > 1e-3 else beat
        self.step = 0
        tr.at(max(nxt, beat), lambda: self._tick(gen, max(nxt, beat)))

    def _silence(self):
        if self.sounding is not None:
            ch, n = self.sounding
            self.synth.send(f"noteoff {ch} {n}")
            self.sounding = None

    def _tick(self, gen, beat):
        with self.lock:
            if gen != self.gen or not self.on:
                return
            notes = self.notes()
            if not notes:
                self.running = False
                return
            self._silence()
            step = RATES[self.rate]
            if self.pattern == "chord":
                seq = [notes]
                pitches = [n + self.transpose for n in sorted(notes)]
                self.synth.send([f"noteon {self.ch} {max(0, min(127, p))} {self.vel}" for p in pitches])
                off = beat + step * self.gate
                self.transport.at(off, lambda: self._chord_off(gen, pitches))
                self.sounding = None
            else:
                seq = sequence(notes, self.pattern, self.octaves)
                p = max(0, min(127, seq[self.step % len(seq)] + self.transpose))
                self.step += 1
                self.synth.send(f"noteon {self.ch} {p} {self.vel}")
                self.sounding = (self.ch, p)
                self.transport.at(beat + step * self.gate, lambda: self._off(gen, p))
            self.transport.at(beat + step, lambda: self._tick(gen, beat + step))

    def _off(self, gen, p):
        with self.lock:
            if self.sounding == (self.ch, p):
                self.synth.send(f"noteoff {self.ch} {p}")
                self.sounding = None

    def _chord_off(self, gen, pitches):
        self.synth.send([f"noteoff {self.ch} {p}" for p in pitches])

    def view(self):
        return {"on": self.on, "pattern": self.pattern, "rate": self.rate, "octaves": self.octaves,
                "gate": self.gate, "hold": self.hold, "ch": self.ch}
