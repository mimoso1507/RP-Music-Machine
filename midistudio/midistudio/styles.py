"""Máquina de estados del modo Estilos (partes, relleno y cuantización).

Con un estilo .sty cargado, las partes suenan por el StylePlayer y la duración de cada una sale
del archivo. Sin estilo, la máquina funciona igual pero en silencio (un compás por relleno,
intro y final), útil para probar los botones.
Cuantización: "instant" (ya), "beat" (siguiente pulso) y "bar" (siguiente compás).
"""
import threading

MAINS = ("main_a", "main_b", "main_c", "main_d")
INTROS = ("intro_a", "intro_b", "intro_c")
ENDINGS = ("end_a", "end_b", "end_c")
PARTS = MAINS + INTROS + ENDINGS + ("break",)
LABELS = {"main_a": "Main A", "main_b": "Main B", "main_c": "Main C", "main_d": "Main D",
          "intro_a": "Intro A", "intro_b": "Intro B", "intro_c": "Intro C",
          "end_a": "Ending A", "end_b": "Ending B", "end_c": "Ending C", "fill": "Fill",
          "break": "Break", "stopped": "Detenido"}
QUANTIZE = ("instant", "beat", "bar")
QUANTIZE_LABELS = {"instant": "Instantáneo", "beat": "Siguiente beat", "bar": "Siguiente compás"}
TEMPO_MIN, TEMPO_MAX = 30, 300
DEFAULT_PARTS = {"main_a", "main_b", "main_c", "intro_a", "intro_b", "end_a", "end_b"}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class StyleState:
    def __init__(self, tempo=120, key=0, quantize="beat", beats=4, transport=None, player=None):
        self.lock = threading.RLock()
        self.transport = transport
        self.player = player
        self.file = None
        self.tempo = tempo
        self.key = key                    # transposición en semitonos
        self.quantize = quantize
        self.beats = beats
        self.available = set(DEFAULT_PARTS)
        self.name = "(sin estilo)"
        self.playing = False
        self.waiting_sync = False         # Sync Start: espera el primer acorde
        self.section = "stopped"          # parte que suena (o "fill")
        self.main = "main_a"              # main actual / destino tras relleno
        self.pending = None               # ("main", ..) | ("end", ..) | ("break", ..)
        self.fill_to = None               # main al que se llega cuando termina el relleno
        self.fill_left = 0                # (sin archivo) corcheas que faltan para terminar la parte
        self.cur_key = None               # parte del archivo que suena (fill_ab, main_a...)
        self.chord = ""
        self.on_change = lambda: None
        self.on_start = lambda: None
        self.on_stop = lambda: None
        if player:
            player.on_end = self._section_ended

    # --- datos ---------------------------------------------------------
    def snapshot(self):
        return {"tempo": self.tempo, "key": self.key, "quantize": self.quantize}

    def restore(self, d):
        if not d:
            return
        self.tempo = clamp(int(d.get("tempo", self.tempo)), TEMPO_MIN, TEMPO_MAX)
        self.key = clamp(int(d.get("key", self.key)), -12, 12)
        if d.get("quantize") in QUANTIZE:
            self.quantize = d["quantize"]
        if self.player:
            self.player.set_key(self.key)
        self.on_change()

    def set_tempo(self, bpm):
        with self.lock:
            self.tempo = clamp(int(bpm), TEMPO_MIN, TEMPO_MAX)
            if self.transport:
                self.transport.bpm = self.tempo
        self.on_change()

    def set_key(self, k):
        with self.lock:
            self.key = clamp(int(k), -12, 12)
            if self.player:
                self.player.set_key(self.key)
        self.on_change()

    def set_file(self, sf, name, sf_path=None, keep_tempo=False):
        """Carga un estilo (StyleFile). Si está sonando, se detiene."""
        with self.lock:
            if self.playing:
                self._stop()
            self.file = sf
            self.name = name
            self.available = {p for p in PARTS if p in sf.sections or
                              (p == "break" and "break_a" in sf.sections)}
            self.beats = int(round(sf.beats * 4 / sf.den)) if sf.den else sf.beats
            if not keep_tempo:
                self.tempo = clamp(int(round(sf.tempo)), TEMPO_MIN, TEMPO_MAX)
            if self.main not in self.available:
                self.main = next((m for m in MAINS if m in self.available), "main_a")
            if self.player:
                self.player.load(sf, sf_path)
                self.player.set_key(self.key)
            if self.transport and not self.transport.running:
                self.transport.bar_beats = float(sf.beats * 4 / sf.den)
                self.transport.bpm = self.tempo
        self.on_change()

    def clear_file(self):
        with self.lock:
            if self.playing:
                self._stop()
            self.file = None
            self.name = "(sin estilo)"
            self.available = set(DEFAULT_PARTS)
            if self.player:
                self.player.load(None)
        self.on_change()

    # --- partes del archivo ------------------------------------------------
    def _fill_key(self, frm, to):
        if not self.file:
            return None
        s = self.file.sections
        a, b = frm[-1], to[-1]
        for k in (f"fill_{a}{b}", f"fill_{b}{b}", f"fill_{a}{a}"):
            if k in s:
                return k
        return next((k for k in sorted(s) if k.startswith("fill_")), None)

    def _beats_of(self, key):
        return self.file.section_beats(key)

    # --- botones ---------------------------------------------------------
    def press(self, part):
        """Devuelve True si el botón tuvo efecto. Un botón sin parte en el estilo no hace nada."""
        with self.lock:
            if part == "play":
                return self._play()
            if part == "sync":
                if self.playing:
                    return False
                self.waiting_sync = not self.waiting_sync
                self.on_change()
                return True
            if part == "stop":
                if self.playing:
                    self._stop()
                return True
            if part not in self.available:
                return False
            if part in MAINS:
                if not self.playing:
                    self.main = part
                    self.on_change()
                    return True
                if self.section in INTROS or self.section == "fill" or self.section == "break":
                    self.fill_to = part               # cambia el destino sin otro relleno
                    self.main = part
                    self.on_change()
                    return True
                if self.section in ENDINGS:
                    return False
                self.pending = ("main", part)
            elif part in INTROS:
                if self.playing:
                    return False
                self.main = {"intro_a": "main_a", "intro_b": "main_b", "intro_c": "main_c"}[part]
                if self.main not in self.available:
                    self.main = next((m for m in MAINS if m in self.available), "main_a")
                self._begin(part, until=self.main)
                return True
            elif part in ENDINGS:
                if not self.playing:
                    return False
                self.pending = ("end", part)
            elif part == "break":
                if not self.playing or self.section in ENDINGS:
                    return False
                self.pending = ("break", part)
            if self.quantize == "instant":
                self._apply_pending(self._now(), exact=True)
            self.on_change()
            return True

    def _play(self):
        if self.playing:
            self._stop()
        else:
            self._begin(self.main)
        return True

    def _now(self):
        return self.transport.now_beat() if self.transport else 0.0

    def _begin(self, key, until=None):
        """Arranca el estilo con la parte `key` (en silencio si no hay archivo)."""
        self.playing = True
        self.waiting_sync = False
        self.fill_to = until
        self.section = key
        start = 0.0
        if self.transport:
            if self.transport.running:
                start = self.transport.quantize("bar")
            else:
                self.transport.bar_beats = float(self.file.beats * 4 / self.file.den) if self.file else self.beats
                self.transport.bpm = self.tempo
        self.on_start()
        if self.file and self.player:
            self.player.start_init()
            self._enter(key, start, 0.0)
        else:
            self.fill_left = self.beats * 2
        self.on_change()

    def _enter(self, key, start_beat, offset):
        """Hace sonar una parte del archivo; key es la del botón (main_a, intro_a, end_a, break...)."""
        fkey = "break_a" if key == "break" else key
        self.cur_key = fkey
        if fkey not in self.file.sections:
            return False
        return self.player.play(fkey, start_beat, offset)

    def _stop(self):
        self.playing = False
        self.section = "stopped"
        self.pending = self.fill_to = None
        self.fill_left = 0
        self.cur_key = None
        if self.player:
            self.player.silence()
        self.on_stop()
        self.on_change()

    def chord_in(self, name, root=None, ctype=0):
        """Llega un acorde: arranca si estaba esperando Sync Start."""
        with self.lock:
            self.chord = name or ""
            if name and self.player and root is not None:
                self.player.set_chord(root, ctype)
            if name and self.waiting_sync and not self.playing:
                self._begin(self.main)
            else:
                self.on_change()

    # --- tiempo ----------------------------------------------------------
    def tick(self, pos, bar_start):
        """Se llama cada corchea (pos = corchea dentro del compás) mientras suena."""
        with self.lock:
            if not self.playing:
                return
            if self.pending:
                due = (self.quantize == "bar" and bar_start) or \
                      (self.quantize == "beat" and pos % 2 == 0) or self.quantize == "instant"
                if due:
                    b = round(self._now() * 2) / 2
                    self._apply_pending(b, exact=False)
            if not self.file and self.fill_left > 0:
                self.fill_left -= 1
                if self.fill_left == 0:
                    self._section_ended_silent()
            self.on_change()

    def _bar_offset(self, beat):
        bb = self.transport.bar_beats if self.transport else float(self.beats)
        return beat % bb

    def _apply_pending(self, beat, exact):
        kind, part = self.pending
        self.pending = None
        off = self._bar_offset(beat) if self.transport else 0.0
        if kind == "main":
            fk = self._fill_key(self.main if self.section in MAINS else self.main, part)
            self.fill_to = part
            if self.file and fk:
                self.section = "fill"
                self._enter(fk, beat, min(off, max(0.0, self._beats_of(fk) - 0.25)))
            elif self.file:
                self.main = part
                self.section = part
                self.fill_to = None
                self._enter(part, beat, 0.0)
            else:
                self.section = "fill"
                self.fill_left = self.beats * 2 - (int(off * 2) if off else 0)
                if self.fill_left <= 0:
                    self.fill_left = self.beats * 2
        elif kind == "end":
            self.section = part
            self.fill_to = None
            if self.file:
                self._enter(part, beat, 0.0)
            else:
                self.fill_left = self.beats * 2
        elif kind == "break":
            self.fill_to = self.main
            self.section = "break"
            if self.file:
                self._enter("break", beat, 0.0)
            else:
                self.fill_left = self.beats * 2

    # --- fin de parte --------------------------------------------------------
    def _section_ended(self, fkey):
        """El reproductor llegó al final de una parte del archivo."""
        with self.lock:
            if not self.playing:
                return
            end_beat = self.player.sec_end
            sec = self.section
            if sec in ENDINGS:
                self._stop()
                return
            if self.pending and (sec in MAINS):
                self._apply_pending(end_beat, exact=False)
            elif sec in MAINS:
                self._enter(sec, end_beat, 0.0)          # el main sigue en bucle
            else:                                         # intro, relleno o break → main
                self.main = self.fill_to or self.main
                self.fill_to = None
                self.section = self.main
                self._enter(self.main, end_beat, 0.0)
            self.on_change()

    def _section_ended_silent(self):
        if self.section in ENDINGS:
            self._stop()
            return
        if self.section in MAINS:
            self.fill_left = self.beats * 2
            return
        self.main = self.fill_to or self.main
        self.section = self.main
        self.fill_to = None
        self.fill_left = self.beats * 2

    def view(self):
        with self.lock:
            return {"playing": self.playing, "section": self.section, "main": self.main,
                    "pending": self.pending[1] if self.pending else None, "tempo": self.tempo,
                    "key": self.key, "quantize": self.quantize, "sync": self.waiting_sync,
                    "chord": self.chord, "name": self.name, "loaded": self.file is not None,
                    "parts": sorted(self.available)}
