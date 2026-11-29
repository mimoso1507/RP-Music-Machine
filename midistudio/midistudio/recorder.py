"""Grabador multipista: MIDI (SMF tipo 1) y audio de la tarjeta de sonido.

Todo se mide en pulsos del transporte, así que grabar, reproducir, cuantizar y exportar
siguen el tempo. Las pistas se tocan por FluidSynth con la misma voz, o con otra voz si se
asigna una distinta a la pista ("reproducir con otro sonido").
"""
import collections
import logging
import os
import shutil
import threading
import time

from . import audioio

log = logging.getLogger("recorder")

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


class Track:
    def __init__(self, name, events, kind="midi"):
        self.name = name
        self.events = events          # [(pulso, bytes)]
        self.kind = kind
        self.muted = False
        self.out = None               # canal de salida distinto del original (0-15)
        self.voice = None             # (ruta sf, banco, programa) para out

    def info(self):
        n = sum(1 for _, d in self.events if d[0] & 0xF0 == 0x90)
        return {"name": self.name, "notes": n, "muted": self.muted, "out": self.out, "kind": self.kind}

    def channels(self):
        return sorted({d[0] & 15 for _, d in self.events})


class Recorder:
    """Estados: idle → (count) → rec; la reproducción es independiente."""

    def __init__(self, directory, transport=None, synth=None):
        self.dir = directory
        self.transport = transport
        self.synth = synth
        self.active = False           # grabando o en cuenta previa
        self.state = "idle"           # idle | count | rec
        self.lock = threading.RLock()
        self.events = []
        self.style_events = []
        self.tracks = []
        self.markers = []
        self.tempo_map = []
        self.project = None           # nombre del proyecto cargado/guardado
        self.start_t = 0.0
        self.origin_beat = 0.0
        self.origin_time = 0.0
        self.last_file = None
        self.last_bpm = 120.0
        self.bpm_rec = 120.0
        self.count_in = 0             # compases de cuenta previa (0-2)
        self.click = True
        self.start_quant = "instant"
        self.preroll_s = 0.0
        self.punch = None             # (pulso_entrada, pulso_salida)
        self.pre = collections.deque(maxlen=4000)
        self.capture = None           # audioio.Capture o None
        self.audio_in = False
        self.audio_data = None
        self.audio_level = 0.0
        self.auto_render = False
        self.sf_paths = lambda: []
        self.voice_of = lambda ch: None
        self.on_click = lambda accent: None
        self.on_state = lambda: None
        self.latency = 0.0
        self.warning = ""
        self.playing = False
        self.play_gen = 0
        self.play_start = 0.0
        self.play_loop_beats = 0.0
        self._started_transport = False
        self.style_rec = True
        self.last_render = ""

    # --- tiempo ----------------------------------------------------------
    def _now_beat(self):
        if self.transport and self.transport.running:
            return self.transport.now_beat()
        return (time.monotonic() - self.origin_time) * self.bpm_rec / 60.0 + self.origin_beat

    def elapsed(self):
        if not self.active or self.state != "rec":
            return 0.0
        return max(0.0, time.monotonic() - self.origin_time)

    def pos_beats(self):
        return max(0.0, self._now_beat() - self.origin_beat) if self.state == "rec" else 0.0

    # --- grabar --------------------------------------------------------------
    def start(self, overdub=False):
        with self.lock:
            if self.active:
                return False
            if self.audio_in and shutil.disk_usage(self._ensure_dir()).free < MIN_FREE_MB * 2 ** 20:
                self.warning = "Poco espacio libre"
                return False
            self.warning = ""
            if not overdub:
                self.tracks = []
                self.markers = []
                self.tempo_map = []
                self.project = None
            self.events = []
            self.audio_data = None
            tr = self.transport
            self.bpm_rec = tr.bpm if tr else 120.0
            self._started_transport = False
            if tr and not tr.running:
                tr.start(0.0)
                self._started_transport = True
            pre = None
            if self.preroll_s > 0 and not self.count_in and self.start_quant == "instant":
                cut = time.monotonic() - self.preroll_s
                pre = [(t, d) for t, d in self.pre if t >= cut]
            now_b = self._now_beat()
            begin = tr.quantize(self.start_quant) if tr else now_b
            bar = tr.bar_beats if tr else 4.0
            origin = begin + self.count_in * bar
            self.active = True
            self.start_t = time.time()
            now = time.monotonic()
            self.origin_beat = origin
            self.origin_time = now + max(0.0, (origin - now_b) * 60.0 / self.bpm_rec)
            self.style_events = []
            if pre:
                self.origin_time = pre[0][0]
                self.origin_beat = now_b - (now - pre[0][0]) * self.bpm_rec / 60.0
                self.events = [((t - pre[0][0]) * self.bpm_rec / 60.0, d) for t, d in pre]
            if tr and origin > now_b + 0.005 * self.bpm_rec / 60.0:
                self.state = "count"
                for k in range(int(round(origin - begin))):
                    tr.at(begin + k, lambda a=(k % max(1, int(bar)) == 0): self._click(a))
                tr.at(origin, self._begin_rec)
            else:
                self.state = "count"
                self._begin_rec()
            if overdub and self.tracks:
                self._schedule_play(origin)
            self.on_state()
            return True

    def _click(self, accent):
        if self.click and self.active:
            self.on_click(accent)
            if self.synth:
                self.synth.send(f"noteon 9 {CLICK_ACCENT if accent else CLICK_NORMAL} 100")

    def _begin_rec(self):
        with self.lock:
            if not self.active:
                return
            self.state = "rec"
            self.origin_time = time.monotonic() if not self.events else self.origin_time
            if self.capture and self.audio_in:
                if not self.capture.running:
                    self.capture.start()
                self.capture.begin(from_preroll=False)
            self.on_state()

    def _in_punch(self, beat):
        if not self.punch:
            return True
        return self.punch[0] <= beat < self.punch[1]

    def add(self, ev):
        """Evento MIDI de entrada (dict de alsaseq)."""
        data = event_bytes(ev)
        if not data:
            return
        now = time.monotonic()
        if not self.active:
            if data[0] & 0xF0 in (0x80, 0x90, 0xB0):
                self.pre.append((now, data))
            return
        if self.state != "rec":
            return
        with self.lock:
            beat = (now - self.origin_time) * self.bpm_rec / 60.0
            if self._in_punch(beat):
                self.events.append((beat, data))

    def tap(self, data):
        """Salida del reproductor de estilos (para grabarla en su propia pista)."""
        if not (self.active and self.state == "rec" and self.style_rec):
            return
        beat = self._now_beat() - self.origin_beat
        with self.lock:
            if self._in_punch(beat):
                self.style_events.append((beat, data))

    def add_marker(self, name=None):
        with self.lock:
            beat = self.pos_beats() if self.active else (self._now_beat() - self.play_start if self.playing else 0.0)
            self.markers.append((beat, name or f"M{len(self.markers) + 1}"))
        self.on_state()

    def stop(self):
        """Termina la grabación; devuelve la ruta del .mid o None si no se grabó nada."""
        with self.lock:
            if not self.active:
                return None
            was_rec = self.state == "rec"
            self.active = False
            self.state = "idle"
            events, self.events = self.events, []
            style, self.style_events = self.style_events, []
            audio = None
            if self.capture and self.audio_in and was_rec:
                data, t0 = self.capture.end()
                if len(data):
                    audio = self._align_audio(data, t0)
            if self._started_transport and self.transport and not self.playing:
                self.transport.stop()
        self.on_state()
        if self.playing:
            self.stop_play()
        if not was_rec or not (events or style or audio is not None):
            return None
        n = len(self.tracks)
        if events:
            self.tracks.append(Track(f"Pista {n + 1}", events))
        if style:
            self.tracks.append(Track("Estilo", style, kind="style"))
        if audio is not None:
            self.audio_data = audio
        return self.save()

    def _align_audio(self, data, t0):
        off = int(round((self.origin_time - t0) * audioio.RATE))
        if off > 0:
            data = data[off:]
        elif off < 0:
            pad = [(-off, data.shape[1])] if data.ndim == 2 else [(-off,)]
            import numpy as np
            data = np.concatenate([np.zeros(pad[0], dtype=data.dtype), data])
        return data

    # --- guardar ----------------------------------------------------------------
    def _ensure_dir(self):
        os.makedirs(self.dir, exist_ok=True)
        return self.dir

    def save(self, name=None):
        d = self._ensure_dir()
        name = safe_base(name or self.project or time.strftime("grabacion-%Y%m%d-%H%M%S"))
        path = os.path.join(d, name + ".mid")
        out = []
        for tr in self.tracks:
            evs = list(tr.events)
            init = []
            for ch in tr.channels():
                v = self.voice_of(ch)
                if v:
                    init += [(0.0, bytes([0xB0 | ch, 0, v[0] >> 7 & 0x7F])), (0.0, bytes([0xB0 | ch, 32, v[0] & 0x7F])),
                             (0.0, bytes([0xC0 | ch, v[1] & 0x7F]))]
            out.append((tr.name, init + evs))
        write_smf(path, out, bpm=self.bpm_rec, markers=self.markers, tempo_map=self.tempo_map)
        if self.audio_data is not None:
            audioio.write_wav(os.path.join(d, name + ".in.wav"), self.audio_data)
        self.project = name
        self.last_file = name + ".mid"
        if self.auto_render:
            threading.Thread(target=self.render, args=(name,), daemon=True, name="render").start()
        return path

    def render(self, name):
        """Convierte el .mid en .wav (no en tiempo real) y le suma el audio de entrada si hay."""
        from . import synth as synthmod
        d = self.dir
        mid = os.path.join(d, name + ".mid")
        wav = os.path.join(d, name + ".wav")
        sfs = [p for p in self.sf_paths() if os.path.isfile(p)]
        if not sfs:
            self.last_render = "sin SoundFont"
            return False
        ok = synthmod.render_offline(sfs, mid, wav)
        inw = os.path.join(d, name + ".in.wav")
        if ok and os.path.isfile(inw):
            import numpy as np
            a, ra = audioio.read_wav(wav)
            b, rb = audioio.read_wav(inw)
            b = audioio.resample(b, rb, ra)
            n = max(len(a), len(b))
            a = audioio.fit_length(a if a.ndim == 2 else np.stack([a, a], 1), n)
            b = audioio.fit_length(b if b.ndim == 2 else np.stack([b, b], 1), n)
            audioio.write_wav(wav, np.clip(a + b, -1, 1), ra)
        self.last_render = "listo" if ok else "falló"
        self.on_state()
        return ok

    # --- cargar y editar -----------------------------------------------------------
    def load(self, name):
        name = safe_base(name)
        path = os.path.join(self.dir, name + ".mid")
        smf = read_smf(path)
        with self.lock:
            self.tracks = [Track(n, e, "style" if n == "Estilo" else "midi") for n, e in smf["tracks"]]
            self.markers = list(smf["markers"])
            self.tempo_map = list(smf["tempo_map"])
            self.bpm_rec = smf["bpm"]
            self.project = name
            self.audio_data = None
            inw = os.path.join(self.dir, name + ".in.wav")
            if os.path.isfile(inw):
                self.audio_data = audioio.read_wav(inw)[0]
        self.on_state()
        return True

    def quantize(self, grid="1/16", track=None):
        step = GRIDS.get(grid, 0.25)
        with self.lock:
            for i, tr in enumerate(self.tracks):
                if track is not None and i != track:
                    continue
                pending = {}
                new = []
                for b, d in sorted(tr.events, key=lambda e: e[0]):
                    k = (d[0] & 15, d[1])
                    if d[0] & 0xF0 == 0x90:
                        nb = round(b / step) * step
                        pending[k] = nb - b
                        new.append((nb, d))
                    elif d[0] & 0xF0 == 0x80 and k in pending:
                        new.append((max(b + pending.pop(k), 0.0), d))
                    else:
                        new.append((b, d))
                tr.events = new

    def set_track(self, i, muted=None, out=None, voice=None, name=None):
        with self.lock:
            tr = self.tracks[i]
            if muted is not None:
                tr.muted = bool(muted)
            if out is not None:
                tr.out = None if out < 0 else int(out) & 15
            if voice is not None:
                tr.voice = voice
            if name:
                tr.name = name[:40]

    def delete_track(self, i):
        with self.lock:
            if 0 <= i < len(self.tracks):
                self.tracks.pop(i)

    def length_beats(self):
        return max([e[0] for t in self.tracks for e in t.events] + [0.0])

    # --- reproducción -----------------------------------------------------------------
    def play(self):
        if self.playing or not self.tracks or self.active:
            return False
        tr = self.transport
        if tr and not tr.running:
            tr.start(0.0)
            self._started_transport = True
        origin = tr.quantize(self.start_quant) if tr else 0.0
        self._schedule_play(origin)
        self.on_state()
        return True

    def _schedule_play(self, origin):
        tr = self.transport
        self.play_gen += 1
        gen = self.play_gen
        self.playing = True
        self.play_start = origin
        used = set()
        for t in self.tracks:
            if t.muted:
                continue
            if t.out is not None and t.voice and self.synth:
                path, bank, prog = t.voice
                sfid = self.synth.load_sf(path)
                if sfid is not None:
                    self.synth.send(f"select {t.out} {sfid} {bank} {prog}")
            for b, d in t.events:
                if t.out is not None:
                    d = bytes([(d[0] & 0xF0) | t.out]) + d[1:]
                used.add(d[0] & 15)
                tr.at(origin + b, lambda dd=d, g=gen: self._emit(g, dd))
        end = origin + self.length_beats() + 0.01
        tr.at(end, lambda g=gen: self._play_end(g))
        self._used = used

    def _emit(self, gen, d):
        if gen != self.play_gen or not self.synth:
            return
        k = d[0] & 0xF0
        ch = d[0] & 15
        if k == 0x90:
            self.synth.send(f"noteon {ch} {d[1]} {d[2]}")
        elif k == 0x80:
            self.synth.send(f"noteoff {ch} {d[1]}")
        elif k == 0xB0:
            self.synth.send(f"cc {ch} {d[1]} {d[2]}")
        elif k == 0xC0:
            self.synth.send(f"prog {ch} {d[1]}")
        elif k == 0xE0:
            self.synth.send(f"pitch_bend {ch} {d[1] | (d[2] << 7)}")

    def _play_end(self, gen):
        if gen == self.play_gen:
            self.stop_play()

    def stop_play(self):
        with self.lock:
            self.play_gen += 1
            was = self.playing
            self.playing = False
            if self.synth and was:
                lines = []
                for ch in getattr(self, "_used", ()):
                    lines += [f"cc {ch} 123 0"]
                self.synth.send(lines)
            if self._started_transport and self.transport and not self.active:
                self.transport.stop()
                self._started_transport = False
        self.on_state()

    def jump_marker(self, i):
        """Salta a un marcador durante la reproducción."""
        if not self.playing or not (0 <= i < len(self.markers)):
            return False
        pos = self.markers[i][0]
        origin = self.transport.now_beat() - pos
        self.play_gen += 1
        # se vuelven a programar solo los eventos desde el marcador
        gen = self.play_gen
        self.play_start = origin
        for t in self.tracks:
            if t.muted:
                continue
            for b, d in t.events:
                if b >= pos:
                    if t.out is not None:
                        d = bytes([(d[0] & 0xF0) | t.out]) + d[1:]
                    self.transport.at(origin + b, lambda dd=d, g=gen: self._emit(g, dd))
        self.transport.at(origin + self.length_beats() + 0.01, lambda g=gen: self._play_end(g))
        return True

    # --- archivos ---------------------------------------------------------------------
    def files(self):
        out = []
        if not os.path.isdir(self.dir):
            return out
        names = sorted(os.listdir(self.dir), reverse=True)
        for f in names:
            if not f.endswith(".mid"):
                continue
            base = f[:-4]
            p = os.path.join(self.dir, f)
            out.append({"name": f, "kb": round(os.path.getsize(p) / 1024, 1),
                        "wav": base + ".wav" in names, "in": base + ".in.wav" in names,
                        "mtime": int(os.path.getmtime(p))})
        return out

    def rename(self, old, new):
        old, new = safe_base(old), safe_base(new)
        if not new or new == old:
            return False
        for suf in (".mid", ".wav", ".in.wav"):
            a, b = os.path.join(self.dir, old + suf), os.path.join(self.dir, new + suf)
            if os.path.isfile(a) and not os.path.exists(b):
                os.replace(a, b)
        if self.project == old:
            self.project = new
        return True

    def delete(self, name):
        base = safe_base(name)
        n = 0
        for suf in (".mid", ".wav", ".in.wav"):
            p = os.path.join(self.dir, base + suf)
            if os.path.isfile(p):
                os.remove(p)
                n += 1
        if self.project == base:
            self.project = None
        return n > 0

    def view(self):
        return {"active": self.active, "state": self.state, "playing": self.playing,
                "tracks": [t.info() for t in self.tracks], "markers": self.markers,
                "project": self.project, "elapsed": round(self.elapsed(), 1),
                "level": round(self.capture.level, 2) if self.capture and self.capture.running else 0.0,
                "clip": bool(self.capture and self.capture.clipped), "audio_in": self.audio_in,
                "count_in": self.count_in, "click": self.click, "quant": self.start_quant,
                "warning": self.warning, "render": self.last_render, "punch": self.punch}


def safe_base(name):
    name = os.path.basename(str(name))
    for suf in (".in.wav", ".mid", ".wav"):
        if name.endswith(suf):
            name = name[:-len(suf)]
    keep = "".join(c if (c.isalnum() or c in "-_ ()") else "_" for c in name).strip()
    return keep[:80]
