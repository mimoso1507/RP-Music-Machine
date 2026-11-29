"""Lector de estilos Yamaha (.sty / .prs, formatos SFF1 y SFF2).

Un estilo es un archivo MIDI (un solo track) con marcadores que dividen las partes
(Main A, Fill In AA, Intro B...) más un bloque CASM que dice, para cada canal de cada parte,
cómo se transpone con el acorde (NTR, NTT, tecla alta, límites, retrigger y silencios).
"""
import struct

SECTION_ALIASES = {"fill in aa": "fill_aa", "fill in ab": "fill_ab", "fill in ac": "fill_ac", "fill in ad": "fill_ad",
                   "fill in ba": "fill_ba", "fill in bb": "fill_bb", "fill in bc": "fill_bc", "fill in bd": "fill_bd",
                   "fill in ca": "fill_ca", "fill in cb": "fill_cb", "fill in cc": "fill_cc", "fill in cd": "fill_cd",
                   "fill in da": "fill_da", "fill in db": "fill_db", "fill in dc": "fill_dc", "fill in dd": "fill_dd",
                   "break aa": "break_a", "break fill": "break_a", "break bb": "break_b"}
for _l in "abcd":
    SECTION_ALIASES[f"main {_l}"] = f"main_{_l}"
    SECTION_ALIASES[f"intro {_l}"] = f"intro_{_l}"
    SECTION_ALIASES[f"ending {_l}"] = f"end_{_l}"
SECTION_ALIASES["intro a"] = "intro_a"

# Intervalos de los tipos de acorde de Yamaha (índice = número de tipo en el CASM)
CHORD_TYPES = [
    (0, 4, 7), (0, 4, 7, 9), (0, 4, 7, 11), (0, 4, 7, 11, 6), (0, 4, 7, 2), (0, 4, 7, 11, 2), (0, 4, 7, 9, 2),
    (0, 4, 8), (0, 3, 7), (0, 3, 7, 9), (0, 3, 7, 10), (0, 3, 6, 10), (0, 3, 7, 2), (0, 3, 7, 10, 2),
    (0, 3, 7, 10, 5), (0, 3, 7, 11), (0, 3, 7, 11, 2), (0, 3, 6), (0, 3, 6, 9), (0, 4, 7, 10), (0, 5, 7, 10),
    (0, 4, 6, 10), (0, 4, 7, 10, 2), (0, 4, 7, 10, 6), (0, 4, 7, 10, 9), (0, 4, 7, 10, 1), (0, 4, 7, 10, 8),
    (0, 4, 7, 10, 3), (0, 4, 8, 11), (0, 4, 8, 10), (0,), (0, 7), (0, 5, 7), (0, 2, 7),
]
# Sufijo de chord.detect_chord → tipo de Yamaha
SUFFIX_TYPE = {"": 0, "6": 1, "M7": 2, "add9": 4, "M9": 5, "aug": 7, "m": 8, "m6": 9, "m7": 10, "m7b5": 11,
               "m9": 12, "mM7": 15, "dim": 17, "dim7": 18, "7": 19, "9": 22, "5": 31, "sus4": 32, "sus2": 33,
               "add11": 0}


class Rule:
    """Reglas de un canal de origen en una parte (una entrada Ctab)."""
    __slots__ = ("src", "name", "dest", "note_mute", "chord_mute", "src_root", "src_type", "ntr", "ntt",
                 "hikey", "low", "high", "rtr")

    def __init__(self, b):
        self.src = b[0]
        self.name = b[1:9].decode("latin-1").strip()
        self.dest = b[9] & 15
        self.note_mute = (b[11] << 8) | b[12]
        self.chord_mute = int.from_bytes(b[13:18], "big")
        self.src_root, self.src_type = b[18], b[19]
        self.ntr, self.ntt, self.hikey = b[20], b[21], b[22]
        self.low, self.high, self.rtr = b[23], b[24], b[25]

    def active(self, root, ctype):
        return bool(self.note_mute >> (root % 12) & 1) and bool(self.chord_mute >> ctype & 1)


class Section:
    def __init__(self, name, start, end):
        self.name, self.start, self.end = name, start, end
        self.events = []            # (tick relativo, tipo, canal, a, b)
        self.rules = {}             # canal de origen → Rule

    @property
    def length(self):
        return self.end - self.start


class StyleFile:
    def __init__(self):
        self.name = ""
        self.division = 96
        self.tempo = 120.0
        self.beats = 4
        self.den = 4
        self.init = []              # eventos de canal antes de la primera parte
        self.sections = {}          # nombre normalizado → Section
        self.format = "SFF1"

    def bar_ticks(self):
        return int(self.division * self.beats * 4 / self.den)

    def parts(self):
        return set(self.sections)

    def section_beats(self, name):
        """Duración de la parte en pulsos (negras)."""
        return self.sections[name].length / self.division


def _vlq(buf, i):
    v = 0
    while True:
        b = buf[i]
        i += 1
        v = (v << 7) | (b & 0x7F)
        if not b & 0x80:
            return v, i


def parse(data):
    if data[:4] != b"MThd":
        raise ValueError("No es un archivo MIDI/SFF")
    _, ntrk, div = struct.unpack(">HHH", data[8:14])
    sf = StyleFile()
    sf.division = div if div and not div & 0x8000 else 96
    pos = 8 + struct.unpack(">I", data[4:8])[0]
    track = None
    casm = None
    while pos + 8 <= len(data):
        tag = data[pos:pos + 4]
        ln = struct.unpack(">I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + ln]
        if tag == b"MTrk" and track is None:
            track = body
        elif tag == b"CASM":
            casm = body
        pos += 8 + ln
    if track is None:
        raise ValueError("El archivo no tiene pista MIDI")
    _parse_track(sf, track)
    if casm:
        _parse_casm(sf, casm)
    return sf


def _parse_track(sf, tr):
    i = t = 0
    status = 0
    markers = []                 # (tick, nombre)
    evs = []                     # (tick, tipo, ch, a, b)
    end_tick = 0
    while i < len(tr):
        dt, i = _vlq(tr, i)
        t += dt
        if i >= len(tr):
            break
        b = tr[i]
        if b == 0xFF:
            ty = tr[i + 1]
            ln, j = _vlq(tr, i + 2)
            d = tr[j:j + ln]
            i = j + ln
            if ty == 0x06:
                markers.append((t, d.decode("latin-1").strip()))
            elif ty == 0x03 and not sf.name:
                sf.name = d.decode("latin-1").strip()
            elif ty == 0x51 and ln == 3 and t == 0:
                sf.tempo = 60_000_000 / int.from_bytes(d, "big")
            elif ty == 0x58 and ln >= 2 and t == 0:
                sf.beats, sf.den = d[0], 1 << d[1]
            elif ty == 0x2F:
                end_tick = t
            elif ty == 0x06 or ty == 0x01 and d[:3] == b"SFF":
                pass
            if ty == 0x06 and d[:3] == b"SFF":
                sf.format = d.decode("latin-1")
        elif b in (0xF0, 0xF7):
            ln, j = _vlq(tr, i + 1)
            i = j + ln
        else:
            if b & 0x80:
                status = b
                i += 1
            hi, ch = status >> 4, status & 15
            if hi in (0xC, 0xD):
                a, bb = tr[i], 0
                i += 1
            else:
                a, bb = tr[i], tr[i + 1]
                i += 2
            if hi == 0x9:
                evs.append((t, "on" if bb else "off", ch, a, bb))
            elif hi == 0x8:
                evs.append((t, "off", ch, a, 0))
            elif hi == 0xB:
                evs.append((t, "cc", ch, a, bb))
            elif hi == 0xC:
                evs.append((t, "pc", ch, a, 0))
            elif hi == 0xE:
                evs.append((t, "bend", ch, a, bb))
            elif hi == 0xD:
                evs.append((t, "pres", ch, a, 0))
    if not end_tick:
        end_tick = max([e[0] for e in evs] + [t])
    names = [(tk, n) for tk, n in markers if n.lower() not in ("sff1", "sff2", "sint")]
    sections = []
    for k, (tk, n) in enumerate(names):
        key = SECTION_ALIASES.get(n.lower())
        end = names[k + 1][0] if k + 1 < len(names) else end_tick
        if key and end > tk:
            sections.append(Section(key, tk, end))
    first = sections[0].start if sections else end_tick
    sf.init = [e for e in evs if e[0] < first and e[1] in ("cc", "pc", "bend")]
    for sec in sections:
        sec.events = [(e[0] - sec.start,) + e[1:] for e in evs if sec.start <= e[0] < sec.end]
        sf.sections[sec.name] = sec


def _parse_casm(sf, casm):
    q = 0
    while q + 8 <= len(casm):
        tg = casm[q:q + 4]
        ln = struct.unpack(">I", casm[q + 4:q + 8])[0]
        body = casm[q + 8:q + 8 + ln]
        q += 8 + ln
        if tg != b"CSEG":
            continue
        names, rules = [], []
        r = 0
        while r + 8 <= len(body):
            t2 = body[r:r + 4]
            l2 = struct.unpack(">I", body[r + 4:r + 8])[0]
            b2 = body[r + 8:r + 8 + l2]
            r += 8 + l2
            if t2 == b"Sdec":
                names = [SECTION_ALIASES.get(n.strip().lower()) for n in b2.decode("latin-1").split(",")]
            elif t2 in (b"Ctab", b"Ctb2") and len(b2) >= 26:
                try:
                    rules.append(Rule(b2))
                except (IndexError, ValueError):
                    pass
        for n in names:
            sec = sf.sections.get(n)
            if sec:
                for rule in rules:
                    sec.rules[rule.src] = rule


def load(path):
    with open(path, "rb") as f:
        return parse(f.read())
