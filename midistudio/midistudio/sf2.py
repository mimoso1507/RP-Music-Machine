"""Escritor mínimo de SoundFont 2 (para reproducir audio del looper y del sampler).

FluidSynth carga el archivo con `load ruta 0` y el audio suena como cualquier
instrumento, con latencia mínima y sin pasar por Python.
"""
import os
import struct

from .lazynp import np

# Generadores SF2
G_FILTER_FC, G_PAN, G_ATTACK, G_HOLD, G_DECAY, G_SUSTAIN, G_RELEASE = 8, 17, 34, 35, 36, 37, 38
G_KEYRANGE, G_VELRANGE, G_COARSE, G_FINE, G_SAMPLEID, G_SAMPLEMODES = 43, 44, 51, 52, 53, 54
G_EXCLUSIVE, G_ROOT, G_INSTRUMENT = 57, 58, 41

SAMPLE_MONO, SAMPLE_RIGHT, SAMPLE_LEFT = 1, 2, 4


def _s(text, n=20):
    b = text.encode("ascii", "replace")[:n - 1]
    return b + b"\0" * (n - len(b))


def _chunk(tag, data):
    if len(data) % 2:
        data += b"\0"
    return tag + struct.pack("<I", len(data)) + data


def _list(tag, *chunks):
    return _chunk(b"LIST", tag + b"".join(chunks))


def timecents(seconds):
    """Segundos → timecents (1200·log2). Mínimo -12000 (casi instantáneo)."""
    import math
    if seconds <= 0.001:
        return -12000
    return max(-12000, min(8000, int(round(1200 * math.log2(seconds)))))


def abs_cents(hz):
    import math
    return max(1500, min(13500, int(round(6900 + 1200 * math.log2(max(hz, 8.2) / 440.0)))))


def to_int16(a):
    a = np.asarray(a)
    if a.dtype != np.int16:
        a = np.clip(a, -1.0, 1.0)
        a = (a * 32767).astype(np.int16)
    return a


def build_sf2(path, presets):
    """presets: lista de dicts {name, program, bank=0, zones:[zona]}.

    zona: {name, data (mono float/int16), rate, root=60, tune=0 (cents),
           loop=(ini, fin) o None, key=(lo, hi), vel=(lo, hi), pan=0 (-500..500),
           attack, release (s), filter_hz, exclusive, gain_cb (atenuación cB)}
    Los datos estéreo se pasan como zonas separadas L/R con pan ±500.
    """
    smpl = bytearray()
    shdr = bytearray()
    sample_ids = {}

    def add_sample(z):
        key = id(z["data"]), z.get("name")
        if key in sample_ids:
            return sample_ids[key]
        d = to_int16(z["data"])
        start = len(smpl) // 2
        smpl.extend(d.tobytes())
        end = start + len(d)
        smpl.extend(b"\0\0" * 46)
        ls, le = z.get("loop") or (0, 0)
        if z.get("loop"):
            ls = min(max(ls, 0), len(d) - 2)
            le = min(max(le, ls + 1), len(d) - 1)
        root = int(z.get("root", 60))
        shdr.extend(_s(z.get("name", "s"))
                    + struct.pack("<IIIII", start, end, start + ls, start + le, int(z.get("rate", 48000)))
                    + struct.pack("<BbHH", root, 0, 0, SAMPLE_MONO))
        idx = len(sample_ids)
        sample_ids[key] = idx
        return idx

    phdr, pbag, pgen = bytearray(), bytearray(), bytearray()
    inst, ibag, igen = bytearray(), bytearray(), bytearray()
    n_pbag = n_pgen = n_ibag = n_igen = 0

    for i, p in enumerate(presets):
        phdr.extend(_s(p.get("name", f"P{i}")) + struct.pack("<HHHIII", p.get("program", i), p.get("bank", 0), n_pbag, 0, 0, 0))
        pbag.extend(struct.pack("<HH", n_pgen, 0))
        n_pbag += 1
        pgen.extend(struct.pack("<Hh", G_INSTRUMENT, i))
        n_pgen += 1
        inst.extend(_s(p.get("name", f"I{i}")) + struct.pack("<H", n_ibag))
        for z in p["zones"]:
            gens = []
            lo, hi = z.get("key", (0, 127))
            gens.append((G_KEYRANGE, lo | (hi << 8)))
            vlo, vhi = z.get("vel", (0, 127))
            if (vlo, vhi) != (0, 127):
                gens.append((G_VELRANGE, vlo | (vhi << 8)))
            if z.get("pan"):
                gens.append((G_PAN, int(z["pan"])))
            if z.get("filter_hz"):
                gens.append((G_FILTER_FC, abs_cents(z["filter_hz"])))
            gens.append((G_ATTACK, timecents(z.get("attack", 0.0))))
            gens.append((G_RELEASE, timecents(z.get("release", 0.05))))
            if z.get("gain_cb"):
                gens.append((48, int(z["gain_cb"])))        # initialAttenuation
            tune = int(z.get("tune", 0))
            if tune:
                gens.append((G_COARSE, int(tune / 100)))
                gens.append((G_FINE, tune - int(tune / 100) * 100))
            if z.get("loop"):
                gens.append((G_SAMPLEMODES, 1))
            if z.get("exclusive"):
                gens.append((G_EXCLUSIVE, int(z["exclusive"])))
            gens.append((G_ROOT, int(z.get("root", 60))))
            gens.append((G_SAMPLEID, add_sample(z)))
            ibag.extend(struct.pack("<HH", n_igen, 0))
            n_ibag += 1
            for g, v in gens:
                igen.extend(struct.pack("<Hh", g, v))
                n_igen += 1
    # terminadores
    phdr.extend(_s("EOP") + struct.pack("<HHHIII", 0, 0, n_pbag, 0, 0, 0))
    pbag.extend(struct.pack("<HH", n_pgen, 0))
    pgen.extend(struct.pack("<Hh", 0, 0))
    inst.extend(_s("EOI") + struct.pack("<H", n_ibag))
    ibag.extend(struct.pack("<HH", n_igen, 0))
    igen.extend(struct.pack("<Hh", 0, 0))
    shdr.extend(_s("EOS") + struct.pack("<IIIII", 0, 0, 0, 0, 0) + struct.pack("<BbHH", 0, 0, 0, 0))

    pmod = b"\0" * 10
    imod = b"\0" * 10
    info = _list(b"INFO",
                 _chunk(b"ifil", struct.pack("<HH", 2, 1)),
                 _chunk(b"isng", _s("EMU8000", 8)),
                 _chunk(b"INAM", _s("RP MIDI Studio", 16)))
    sdta = _list(b"sdta", _chunk(b"smpl", bytes(smpl)))
    pdta = _list(b"pdta", _chunk(b"phdr", bytes(phdr)), _chunk(b"pbag", bytes(pbag)),
                 _chunk(b"pmod", pmod), _chunk(b"pgen", bytes(pgen)),
                 _chunk(b"inst", bytes(inst)), _chunk(b"ibag", bytes(ibag)),
                 _chunk(b"imod", imod), _chunk(b"igen", bytes(igen)),
                 _chunk(b"shdr", bytes(shdr)))
    body = b"sfbk" + info + sdta + pdta
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(body)) + body)
    os.replace(tmp, path)
    return path
