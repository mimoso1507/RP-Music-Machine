"""Reproductor de estilos: transpone los patrones según el acorde y los programa en el transporte.

Las notas se mandan a FluidSynth por la conexión rápida (synth.send), con los tiempos que da
el transporte. Cada nota que arranca se recuerda para que su note-off salga con la altura correcta
aunque el acorde haya cambiado entre medias.
"""
import logging
import threading

from . import stylefile as sfmod

log = logging.getLogger("styleplayer")

RHYTHM_CH = (8, 9)
CH_NAMES = {8: "Ritmo 1", 9: "Ritmo 2", 10: "Bajo", 11: "Acorde 1", 12: "Acorde 2", 13: "Pad",
            14: "Frase 1", 15: "Frase 2"}


def _roles(ivs):
    """Función de cada intervalo del acorde: R (tónica), 3, 5, 7. El resto son extensiones."""
    s = sorted({i % 12 for i in ivs})
    roles = {0: "R"}
    third = next((i for i in (4, 3) if i in s), None)
    if third is None:
        third = next((i for i in (5, 2) if i in s), None)
    if third is not None:
        roles[third] = "3"
    fifth = next((i for i in (7, 6, 8) if i in s and i not in roles), None)
    if fifth is not None:
        roles[fifth] = "5"
    seventh = next((i for i in (10, 11, 9) if i in s and i not in roles), None)
    if seventh is not None:
        roles[seventh] = "7"
    return roles


def map_rel(rel, src_type, tgt_type):
    """Mapea un intervalo respecto a la tónica del acorde de origen al acorde que se toca."""
    src = sfmod.CHORD_TYPES[src_type] if src_type < len(sfmod.CHORD_TYPES) else sfmod.CHORD_TYPES[0]
    tgt = sfmod.CHORD_TYPES[tgt_type] if tgt_type < len(sfmod.CHORD_TYPES) else sfmod.CHORD_TYPES[0]
    sr, tr = _roles(src), _roles(tgt)
    inv = {v: k for k, v in tr.items()}

    def tone(r):
        if r in inv:
            return inv[r]
        return 12 if r == "7" else inv.get("5", 7) if r == "3" else inv.get("3", 4)

    if rel in sr:
        return tone(sr[rel])
    # nota de paso: se mueve igual que la nota del acorde inmediatamente inferior
    lower = max((i for i in sr if i < rel), default=0)
    return rel + (tone(sr[lower]) - lower)


def transpose_note(n, rule, root, ctype, key=0):
    """Altura que suena para la nota n del patrón, o None si la regla la silencia."""
    if rule is None or rule.ntt == 0:
        return n
    root = (root + key) % 12
    rel = (n - rule.src_root) % 12
    mapped = map_rel(rel, rule.src_type, ctype)
    shift = (root - rule.src_root) % 12
    if shift > rule.hikey:
        shift -= 12
    out = n - rel + mapped + shift
    lo, hi = rule.low, rule.high
    if hi - lo >= 11:
        while out > hi:
            out -= 12
        while out < lo:
            out += 12
    return max(0, min(127, out))


class StylePlayer:
    def __init__(self, synth, transport):
        self.synth = synth
        self.transport = transport
        self.file = None
        self.sfid_path = None            # SoundFont de las voces del estilo
        self.lock = threading.RLock()
        self.gen = 0
        self.section = None              # nombre de la parte que suena
        self.sec_start = 0.0             # pulso de inicio (puede ser negativo si se entró a mitad)
        self.sec_end = 0.0
        self.chord = None                # (tónica, tipo) o None
        self.key = 0
        self.active = {}                 # (canal origen, nota) → (canal destino, nota que suena, regla)
        self.muted = set()
        self.volume = {c: 1.0 for c in range(16)}
        self.master = 1.0
        self.state = {c: {"bank": 0, "prog": 0, "vol": 100} for c in range(16)}
        self.on_end = lambda name: None  # se llama al terminar una parte (la máquina de estados decide)
        self.inst = None
        self.tap = None                  # fn(bytes) para grabar la salida del estilo

    # --- carga -------------------------------------------------------------
    def load(self, sf, sf_path=None):
        with self.lock:
            self.silence()
            self.file = sf
            self.sfid_path = sf_path
            self.inst = None
            self.active = {}
            self.state = {c: {"bank": 0, "prog": 0, "vol": 100} for c in range(16)}

    def _instruments(self):
        if self.inst is None:
            self.inst = {}
            if self.sfid_path:
                for i in self.synth.instruments(self.sfid_path):
                    self.inst.setdefault(i["bank"], set()).add(i["prog"])
        return self.inst

    def _select(self, ch):
        """Elige la voz del canal según banco/programa del estilo con los bancos que tenga el SoundFont."""
        if not self.sfid_path:
            return
        st = self.state[ch]
        inst = self._instruments()
        drums = st["bank"] in (126, 127) or (ch in RHYTHM_CH and st["bank"] >= 120)
        sfid = self.synth.sf_ids.get(self.sfid_path)
        if sfid is None:
            sfid = self.synth.load_sf(self.sfid_path)
        if sfid is None:
            return
        if drums:
            kits = sorted(inst.get(128, ()))
            prog = max([p for p in kits if p <= st["prog"]], default=(kits[0] if kits else 0))
            bank = 128
        else:
            bank = 0
            progs = inst.get(0, ())
            prog = st["prog"] if (not progs or st["prog"] in progs) else min(progs, key=lambda p: abs(p - st["prog"]))
        self.synth.send(f"select {ch} {sfid} {bank} {prog}")

    # --- acordes y mezcla -----------------------------------------------------
    def set_chord(self, root, ctype):
        with self.lock:
            old = self.chord
            self.chord = (root % 12, ctype)
            if self.section is None or old == self.chord:
                return
            self._retrigger()

    def set_key(self, k):
        with self.lock:
            self.key = k
            if self.chord and self.section:
                self._retrigger()

    def _retrigger(self):
        """Ajusta las notas que suenan al acorde nuevo según la regla de retrigger de su canal."""
        sec = self.file.sections.get(self.section) if self.file else None
        for k, (dest, out, rule) in list(self.active.items()):
            if rule is None or rule.ntt == 0:
                continue
            new = transpose_note(k[1], rule, self.chord[0], self.chord[1], self.key)
            if rule.rtr == 0 or not rule.active(self.chord[0], self.chord[1]):
                self._off(dest, out)
                self.active.pop(k, None)
            elif new != out:
                self._off(dest, out)
                self._on(dest, new, 90)
                self.active[k] = (dest, new, rule)

    def set_mute(self, ch, muted):
        with self.lock:
            (self.muted.add if muted else self.muted.discard)(ch)
            if muted:
                for k, (dest, out, _) in list(self.active.items()):
                    if dest == ch:
                        self._off(dest, out)
                        self.active.pop(k, None)
            self.apply_volume(ch)

    def set_volume(self, ch, v):
        with self.lock:
            self.volume[ch] = max(0.0, min(1.27, v))
            self.apply_volume(ch)

    def set_master(self, v):
        with self.lock:
            self.master = max(0.0, min(1.5, v))
            for c in range(8, 16):
                self.apply_volume(c)

    def apply_volume(self, ch):
        v = self.state[ch]["vol"] * self.volume[ch] * self.master
        self.synth.send(f"cc {ch} 7 {0 if ch in self.muted else max(0, min(127, int(v)))}")

    def solo(self, ch):
        with self.lock:
            used = {r.dest for sec in (self.file.sections.values() if self.file else []) for r in sec.rules.values()}
            others = {c for c in used if c != ch}
            if others <= self.muted:
                for c in list(others):
                    self.set_mute(c, False)
            else:
                for c in others:
                    self.set_mute(c, True)
                self.set_mute(ch, False)

    # --- salida de notas -----------------------------------------------------------
    def _on(self, ch, n, v):
        self.synth.send(f"noteon {ch} {n} {v}")
        if self.tap:
            self.tap(bytes([0x90 | ch, n, v]))

    def _off(self, ch, n):
        self.synth.send(f"noteoff {ch} {n}")
        if self.tap:
            self.tap(bytes([0x80 | ch, n, 0]))

    # --- reproducción ---------------------------------------------------------
    def silence(self):
        with self.lock:
            self.gen += 1
            self.section = None
            self._flush()

    def start_init(self):
        """Manda la configuración inicial del estilo (voces, volúmenes, paneos)."""
        if not self.file:
            return
        with self.lock:
            for _, kind, ch, a, b in self.file.init:
                self._apply_ctl(ch, kind, a, b, init=True)
            for c in range(8, 16):
                self._select(c)
                self.apply_volume(c)

    def play(self, name, start_beat, offset_beats=0.0):
        """Empieza la parte `name` en el pulso `start_beat`, saltando `offset_beats` del inicio."""
        with self.lock:
            sec = self.file.sections.get(name) if self.file else None
            if sec is None:
                return False
            self._flush()
            self.gen += 1
            gen = self.gen
            self.section = name
            div = self.file.division
            from_tick = int(round(offset_beats * div))
            beat0 = start_beat
            for ev in sec.events:
                if ev[0] < from_tick and ev[1] in ("on", "off"):
                    continue
                at = beat0 + max(0, ev[0] - from_tick) / div
                self.transport.at(at, lambda e=ev, g=gen, s=sec: self._fire(g, s, e))
            self.sec_start = beat0 - offset_beats
            self.sec_end = beat0 + (sec.length - from_tick) / div
            self.transport.at(self.sec_end, lambda g=gen, n=name: self._finished(g, n))
            return True

    def _flush(self):
        act, self.active = list(self.active.values()), {}
        for d, o, _ in act:
            self._off(d, o)

    def _finished(self, gen, name):
        if gen != self.gen:
            return
        self.on_end(name)

    def _fire(self, gen, sec, ev):
        with self.lock:
            if gen != self.gen:
                return
            _, kind, src, a, b = ev
            rule = sec.rules.get(src)
            dest = rule.dest if rule else src
            if kind == "on":
                if dest in self.muted:
                    return
                if rule is not None and rule.ntt != 0:
                    if self.chord is None or not rule.active(self.chord[0], self.chord[1]):
                        return
                    out = transpose_note(a, rule, self.chord[0], self.chord[1], self.key)
                else:
                    out = a
                prev = self.active.pop((src, a), None)
                if prev:
                    self._off(prev[0], prev[1])
                self.active[(src, a)] = (dest, out, rule)
                vel = max(1, min(127, int(b * (1.0 if dest not in RHYTHM_CH else 1.0))))
                self._on(dest, out, vel)
            elif kind == "off":
                cur = self.active.pop((src, a), None)
                if cur:
                    self._off(cur[0], cur[1])
            else:
                self._apply_ctl(dest, kind, a, b)

    def _apply_ctl(self, ch, kind, a, b, init=False):
        st = self.state[ch]
        if kind == "cc":
            if a == 0:
                st["bank"] = b
                return
            if a == 32:
                return
            if a == 7:
                st["vol"] = b
                self.apply_volume(ch)
                return
            self.synth.send(f"cc {ch} {a} {b}")
        elif kind == "pc":
            st["prog"] = a
            if not init:
                self._select(ch)
        elif kind == "bend":
            self.synth.send(f"pitch_bend {ch} {a | (b << 7)}")
