"""Archivos MIDI estándar (SMF tipo 1): escribir y leer, y nombres de archivo seguros.

Lo usan el Multipistas, el Looper y el Sampler (antes estaba dentro del Grabador viejo).
"""
import logging
import os


log = logging.getLogger("midifile")

PPQ = 480
TEMPO_US = 500000
CLICK_ACCENT, CLICK_NORMAL = 76, 77        # bloques de madera del canal de percusión
MIN_FREE_MB = 80
GRIDS = {"1/4": 1.0, "1/8": 0.5, "1/16": 0.25, "1/32": 0.125}


def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def event_bytes(ev):
    ch = ev["ch"] & 0x0F
    t = ev["type"]
    if t == "note_on":
        return bytes([0x90 | ch, ev["num"] & 0x7F, ev["val"] & 0x7F])
    if t == "note_off":
        return bytes([0x80 | ch, ev["num"] & 0x7F, 0])
    if t == "cc":
        return bytes([0xB0 | ch, ev["num"] & 0x7F, ev["val"] & 0x7F])
    if t == "pc":
        return bytes([0xC0 | ch, ev["num"] & 0x7F])
    if t == "bend":
        v = ev["val"] + 8192
        return bytes([0xE0 | ch, v & 0x7F, (v >> 7) & 0x7F])
    return None


def _meta(tick_delta, ty, data):
    return vlq(tick_delta) + bytes([0xFF, ty]) + vlq(len(data)) + data


def write_smf(path, tracks, bpm=120.0, markers=(), tempo_map=(), beats=4, den=4):
    """tracks: lista de (nombre, [(pulso, bytes)]). Escribe SMF tipo 1 (o 0 si hay una sola pista)."""
    chunks = []
    t0 = bytearray()
    t0 += _meta(0, 0x51, int(60_000_000 / bpm).to_bytes(3, "big"))
    t0 += _meta(0, 0x58, bytes([beats, {1: 0, 2: 1, 4: 2, 8: 3, 16: 4}.get(den, 2), 24, 8]))
    items = [(b, 0, _meta(0, 0x51, int(60_000_000 / v).to_bytes(3, "big"))[1:]) for b, v in tempo_map]
    items += [(b, 1, bytes([0xFF, 0x06]) + vlq(len(n.encode())) + n.encode("latin-1", "replace")) for b, n in markers]
    last = 0
    for b, _, data in sorted(items, key=lambda x: (x[0], x[1])):
        tick = int(round(b * PPQ))
        t0 += vlq(max(0, tick - last)) + data
        last = max(last, tick)
    t0 += b"\x00\xff\x2f\x00"
    chunks.append(bytes(t0))
    for name, evs in tracks:
        tr = bytearray()
        tr += _meta(0, 0x03, name.encode("latin-1", "replace"))
        last = 0
        for b, data in sorted(evs, key=lambda e: e[0]):
            tick = int(round(max(0.0, b) * PPQ))
            tr += vlq(max(0, tick - last)) + data
            last = max(last, tick)
        tr += b"\x00\xff\x2f\x00"
        chunks.append(bytes(tr))
    fmt = 1 if len(chunks) > 1 else 0
    head = b"MThd" + (6).to_bytes(4, "big") + fmt.to_bytes(2, "big") + len(chunks).to_bytes(2, "big") + PPQ.to_bytes(2, "big")
    body = b"".join(b"MTrk" + len(c).to_bytes(4, "big") + c for c in chunks)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(head + body)
    os.replace(tmp, path)


def read_smf(path):
    """→ dict(bpm, beats, den, markers [(pulso, texto)], tracks [(nombre, [(pulso, bytes)])])."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:4] != b"MThd":
        raise ValueError("No es MIDI")
    ntrk = int.from_bytes(d[10:12], "big")
    div = int.from_bytes(d[12:14], "big") or PPQ
    pos = 8 + int.from_bytes(d[4:8], "big")
    out = {"bpm": 120.0, "beats": 4, "den": 4, "markers": [], "tracks": [], "tempo_map": []}
    first_tempo = True
    for _ in range(ntrk):
        if d[pos:pos + 4] != b"MTrk":
            break
        ln = int.from_bytes(d[pos + 4:pos + 8], "big")
        tr = d[pos + 8:pos + 8 + ln]
        pos += 8 + ln
        i = t = 0
        status = 0
        name = ""
        evs = []
        while i < len(tr):
            v = 0
            while True:
                b = tr[i]
                i += 1
                v = (v << 7) | (b & 0x7F)
                if not b & 0x80:
                    break
            t += v
            b = tr[i]
            if b == 0xFF:
                ty = tr[i + 1]
                l = 0
                j = i + 2
                while True:
                    c = tr[j]
                    j += 1
                    l = (l << 7) | (c & 0x7F)
                    if not c & 0x80:
                        break
                data = tr[j:j + l]
                i = j + l
                if ty == 0x03 and not name:
                    name = data.decode("latin-1")
                elif ty == 0x06:
                    out["markers"].append((t / div, data.decode("latin-1")))
                elif ty == 0x51 and l == 3:
                    bpm = 60_000_000 / int.from_bytes(data, "big")
                    if first_tempo:
                        out["bpm"] = bpm
                        first_tempo = False
                    else:
                        out["tempo_map"].append((t / div, bpm))
                elif ty == 0x58 and l >= 2 and t == 0:
                    out["beats"], out["den"] = data[0], 1 << data[1]
            elif b in (0xF0, 0xF7):
                l = 0
                j = i + 1
                while True:
                    c = tr[j]
                    j += 1
                    l = (l << 7) | (c & 0x7F)
                    if not c & 0x80:
                        break
                i = j + l
            else:
                if b & 0x80:
                    status = b
                    i += 1
                n = 1 if (status >> 4) in (0xC, 0xD) else 2
                data = bytes([status]) + tr[i:i + n]
                i += n
                if (status >> 4) == 0x9 and data[2] == 0:
                    data = bytes([0x80 | (status & 15), data[1], 0])
                evs.append((t / div, data))
        if evs:
            out["tracks"].append((name or f"Pista {len(out['tracks']) + 1}", evs))
    return out


def safe_base(name):
    name = os.path.basename(str(name))
    for suf in (".in.wav", ".mid", ".wav"):
        if name.endswith(suf):
            name = name[:-len(suf)]
    keep = "".join(c if (c.isalnum() or c in "-_ ()") else "_" for c in name).strip()
    return keep[:80]
