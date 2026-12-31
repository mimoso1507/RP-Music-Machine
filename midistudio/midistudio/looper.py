"""Looper de 8 pistas (audio y MIDI) sincronizado con el transporte.

Audio: cada pista grabada se convierte en un SoundFont con una muestra en bucle que FluidSynth
toca (canales 16-31, una pareja por pista para poder cambiar la muestra al sobregrabar).
La muestra se rota para que entre en fase aunque se prepare con retraso. El tempo se sigue
cambiando la altura (varispeed) con el pitch bend.
MIDI: los eventos de cada compás se programan en el transporte en cada vuelta.
"""
import json
import logging
import math
import os
import threading
import time

from .lazynp import np

from . import audioio, midifile as recmod, sf2

log = logging.getLogger("looper")

N_TRACKS = 8
BASE_CH = 16
BEND_RANGE = 24
STATES = ("empty", "armed", "rec", "play", "over", "paused")
MAX_UNDO = 4
FADE_S = 0.003


class LTrack:
    def __init__(self, i):
        self.i = i
        self.reset()
        self.vol = 0.8
        self.muted = False
        self.kind = None

    def reset(self):
        self.state = "empty"
        self.kind = getattr(self, "kind", None)
        self.beats = 0.0           # duración del bucle en pulsos
        self.audio = None          # float32 (n,) o (n,2)
        self.events = []           # MIDI: (pulso, bytes)
        self.rec_bpm = 120.0
        self.flip = 0              # canal A/B de la pareja
        self.sf_path = None
        self.hist = []
        self.redo = []
        self.wave = None
        self.start_beat = 0.0      # pulso en que arrancó el bucle (fase)
        self.gen = 0
        self.rec_events = []
        self.out = 0               # canal de salida de las pistas MIDI

    @property
    def ch(self):
        return BASE_CH + self.i + 8 * self.flip

    def nbytes(self):
        n = self.audio.nbytes if self.audio is not None else 0
        return n + sum(a.nbytes for a in self.hist if a is not None) + len(self.events) * 40

    def info(self):
        return {"i": self.i, "state": self.state, "kind": self.kind, "beats": self.beats,
                "vol": round(self.vol, 2), "muted": self.muted, "events": len(self.events),
                "audio_s": round(len(self.audio) / audioio.RATE, 1) if self.audio is not None else 0,
                "undo": len(self.hist), "redo": len(self.redo)}


class Looper:
    def __init__(self, directory, transport, synth, capture=None):
        self.dir = directory
        self.transport = transport
        self.synth = synth
        self.capture = capture
        self.tracks = [LTrack(i) for i in range(N_TRACKS)]
        self.lock = threading.RLock()
        self.loop_beats = 0.0          # largo base (primera pista); las demás van en múltiplos
        self.bars = 0                  # 0 = largo libre (lo marca el segundo toque)
        self.count_in = 0
        self.default_kind = "audio"
        self.start_quant = "bar"
        self.latency_s = 0.012
        self.mem_limit = 100 * 2 ** 20
        self.proc_s = 0.25             # estimación del tiempo de preparar una muestra
        self.rev = 0
        self.solo = None
        self.on_state = lambda: None
        self.on_click = lambda accent: None
        self.warning = ""
        self.input_level = lambda: 0.0
        transport.on_bpm.append(self.on_tempo)

    # --- utilidades -----------------------------------------------------------
    def used_bytes(self):
        return sum(t.nbytes() for t in self.tracks)

    def any_playing(self):
        return any(t.state in ("play", "over", "rec", "armed") for t in self.tracks)

    def _bar(self):
        return self.transport.bar_beats

    def _ensure_transport(self):
        if not self.transport.running:
            self.transport.start(0.0)

    def position(self):
        """Fracción 0-1 dentro del bucle base (para el anillo de LEDs)."""
        if not self.loop_beats or not self.transport.running:
            return 0.0
        return (self.transport.now_beat() % self.loop_beats) / self.loop_beats

    def pos_of(self, t):
        if t.beats <= 0 or not self.transport.running:
            return 0.0
        return ((self.transport.now_beat() - t.start_beat) % t.beats) / t.beats

    # --- pulsaciones -------------------------------------------------------------
    def press(self, i):
        """Un toque en la pista: vacía → graba → reproduce → sobregraba → reproduce."""
        t = self.tracks[i]
        with self.lock:
            if t.state == "empty":
                if t.kind is None:
                    t.kind = self.default_kind
                self._arm(t, overdub=False)
            elif t.state == "armed":
                t.gen += 1
                t.state = "empty"
            elif t.state == "rec":
                self._request_stop(t)
            elif t.state == "play":
                self._arm(t, overdub=True)
            elif t.state == "over":
                self._request_stop(t)
            elif t.state == "paused":
                self._resume(t)
        self.on_state()

    def set_kind(self, i, kind):
        t = self.tracks[i]
        if t.state == "empty" and kind in ("audio", "midi"):
            t.kind = kind

    # --- grabar -------------------------------------------------------------------
    def _arm(self, t, overdub):
        if t.kind == "audio":
            if not self.capture or not (self.capture.running or self.capture.start()):
                self.warning = "Sin entrada de audio"
                t.state = "play" if overdub else "empty"
                return
            if self.used_bytes() > self.mem_limit:
                self.warning = "Memoria llena"
                return
        self.warning = ""
        tr = self.transport
        fresh = not tr.running
        self._ensure_transport()
        begin = tr.now_beat() if fresh else tr.quantize(self.start_quant)
        bar = self._bar()
        origin = begin + self.count_in * bar
        t.gen += 1
        gen = t.gen
        t.state = "armed" if not overdub else "armed"
        t.overdub = overdub
        t.rec_start = origin
        for k in range(int(round(origin - begin))):
            tr.at(begin + k, lambda a=(k % max(1, int(bar)) == 0): self.on_click(a))
        if origin <= tr.now_beat() + 0.005 * tr.bpm / 60.0:
            self._begin_rec(t, gen)
        else:
            tr.at(origin, lambda: self._begin_rec(t, gen))

    def _begin_rec(self, t, gen):
        with self.lock:
            if gen != t.gen or t.state != "armed":
                return
            t.state = "over" if t.overdub else "rec"
            t.rec_t0 = self.transport.time_of(t.rec_start)
            t.rec_bpm_now = self.transport.bpm
            t.rec_events = []
            if t.kind == "audio":
                self.capture.begin(from_preroll=False)
            # fin automático: cuando se conoce el largo
            length = None
            if t.overdub:
                length = t.beats
            elif self.loop_beats:
                length = self.loop_beats
            elif self.bars:
                length = self.bars * self._bar()
            if length:
                self.transport.at(t.rec_start + length, lambda: self._finish(t, gen, length))
        self.on_state()

    def _request_stop(self, t):
        """Segundo toque durante la grabación: termina en el siguiente compás (largo libre)."""
        if t.state == "rec" and not self.loop_beats:
            tr = self.transport
            end = tr.quantize("bar")
            if end - t.rec_start < self._bar() - 1e-6:
                end = t.rec_start + self._bar()
            gen = t.gen
            tr.at(end, lambda: self._finish(t, gen, end - t.rec_start))
        else:
            # ya termina sola al completar el largo; pasar a reproducción pone fin a la sobregrabación
            t.gen += 0

    def add(self, ev):
        """Evento MIDI de entrada: lo toma la pista MIDI que está grabando."""
        data = recmod.event_bytes(ev)
        if not data:
            return
        with self.lock:
            for t in self.tracks:
                if t.kind == "midi" and t.state in ("rec", "over"):
                    beat = self.transport.now_beat() - t.rec_start
                    if t.beats and t.state == "over":
                        beat %= t.beats
                    t.rec_events.append((beat, data))

    def _finish(self, t, gen, length):
        with self.lock:
            if gen != t.gen or t.state not in ("rec", "over"):
                return
            overdub = t.state == "over"
            end_beat = t.rec_start + length
            t0 = time.monotonic()
            if t.kind == "audio":
                data, ts = self.capture.end()
                seg = self._cut(data, ts, t.rec_t0, self.transport.time_of(end_beat))
                if overdub:
                    self._push_hist(t)
                    base = t.audio
                    seg = self._match_len(seg, len(base))
                    seg = audioio.fade(seg, FADE_S, FADE_S)
                    t.audio = np.clip(self._to_shape(base, seg) + self._to_shape(seg, base), -1.0, 1.0)
                else:
                    t.audio = audioio.fade(seg, FADE_S, FADE_S)
                    t.beats = length
                    t.rec_bpm = t.rec_bpm_now
                    t.start_beat = t.rec_start
                    if not self.loop_beats:
                        self.loop_beats = length
                t.wave = None
                self._launch_audio(t, end_beat)
            else:
                evs = self._close_notes(t.rec_events, length)
                if overdub:
                    self._push_hist(t)
                    t.events = sorted(t.events + evs, key=lambda e: e[0])
                else:
                    t.events = evs
                    t.beats = length
                    t.start_beat = t.rec_start
                    if not self.loop_beats:
                        self.loop_beats = length
                t.state = "play"
                if not overdub:
                    t.gen += 1
                    self._cycle_midi(t, t.gen, end_beat)
            self.proc_s = 0.7 * self.proc_s + 0.3 * (time.monotonic() - t0)
        self.on_state()

    def _close_notes(self, evs, length):
        open_ = {}
        out = []
        for b, d in sorted(evs, key=lambda e: e[0]):
            if b < 0 or b >= length:
                continue
            k = (d[0] & 15, d[1])
            if d[0] & 0xF0 == 0x90:
                open_[k] = True
                out.append((b, d))
            elif d[0] & 0xF0 == 0x80:
                if open_.pop(k, None):
                    out.append((b, d))
            else:
                out.append((b, d))
        for (ch, n) in open_:
            out.append((length - 0.01, bytes([0x80 | ch, n, 0])))
        return out

    def _cut(self, data, t_start, t_from, t_to):
        rate = audioio.RATE
        a = int(round((t_from - t_start) * rate))
        n = int(round((t_to - t_from) * rate))
        shape = (n,) + data.shape[1:]
        out = np.zeros(shape, dtype=np.float32)
        lo = max(a, 0)
        hi = min(a + n, len(data))
        if hi > lo:
            out[lo - a:hi - a] = data[lo:hi]
        return out

    @staticmethod
    def _match_len(seg, n):
        return audioio.fit_length(seg, n)

    @staticmethod
    def _to_shape(a, like):
        if a.ndim == like.ndim:
            return a
        if a.ndim == 1:
            return np.stack([a, a], axis=1)
        return a.mean(axis=1)

    def _push_hist(self, t):
        t.hist.append(t.audio if t.kind == "audio" else list(t.events))
        t.hist = t.hist[-MAX_UNDO:]
        t.redo = []

    # --- reproducción de audio --------------------------------------------------------
    def _ratio(self, t):
        return self.transport.bpm / max(1.0, t.rec_bpm)

    def _bend_value(self, t):
        semis = 12 * math.log2(max(0.1, self._ratio(t)))
        return int(max(0, min(16383, round(8192 + semis / BEND_RANGE * 8191))))

    def _launch_audio(self, t, ref_beat):
        """Prepara la muestra y arranca el bucle en fase con el transporte."""
        tr = self.transport
        d = max(0.12, self.proc_s * 1.6 + 0.05)           # retraso previsto de preparación (s)
        n = len(t.audio)
        rot = int(round(d * audioio.RATE * self._ratio(t)))        # muestras que avanza el bucle en ese tiempo
        old_ch, old_path = t.ch, t.sf_path
        t.flip ^= 1
        path = self._write_sf2(t, rot % n if n else 0)
        t.sf_path = path
        sfid = self.synth.load_sf(path)
        t.gen += 1
        gen = t.gen
        if sfid is None:
            t.state = "play" if old_path else "empty"
            self.warning = "No se pudo cargar la muestra"
            return
        t_ready = time.monotonic()
        t_go = tr.time_of(ref_beat) + d
        loop_s = (t.beats * 60.0 / tr.bpm)
        if t_go < t_ready + 0.005:
            # llegó tarde: se entra en fase en la vuelta siguiente
            k = math.ceil((t_ready + 0.005 - t_go) / loop_s)
            t_go += k * loop_s
        go_beat = tr.beat_at(t_go)
        t.state = "play" if t.state != "paused" else "paused"
        t.state = "play"
        tr.at(go_beat, lambda: self._go_audio(t, gen, old_ch, old_path, sfid))
        self._rec_done_state(t)

    def _rec_done_state(self, t):
        t.state = "play"

    def _go_audio(self, t, gen, old_ch, old_path, sfid):
        if gen != t.gen:
            return
        s = self.synth
        lines = []
        if old_path:
            lines.append(f"noteoff {old_ch} 60")
        ch = t.ch
        lines += [f"select {ch} {sfid} 0 0", f"cc {ch} 101 0", f"cc {ch} 100 0", f"cc {ch} 6 {BEND_RANGE}",
                  f"cc {ch} 38 0", f"cc {ch} 101 127", f"cc {ch} 100 127",
                  f"pitch_bend {ch} {self._bend_value(t)}", self._vol_cmd(t)]
        if not t.muted:
            lines.append(f"noteon {ch} 60 127")
        s.send(lines)
        if old_path:
            threading.Timer(1.0, self._drop_font, args=(old_path,)).start()

    def _drop_font(self, path):
        try:
            self.synth.unload_sf(path)
            os.remove(path)
        except OSError:
            pass

    def _vol_cmd(self, t):
        v = 0 if (t.muted or (self.solo is not None and self.solo != t.i)) else int(max(0, min(127, t.vol * 127)))
        return f"cc {t.ch} 7 {v}"

    def _write_sf2(self, t, rot):
        os.makedirs(os.path.join(self.dir, "live"), exist_ok=True)
        self.rev += 1
        path = os.path.join(self.dir, "live", f"t{t.i}-{self.rev}.sf2")
        a = np.roll(t.audio, -rot, axis=0) if rot else t.audio
        n = len(a)
        if a.ndim == 2:
            zones = [dict(name="L", data=a[:, 0], pan=-500), dict(name="R", data=a[:, 1], pan=500)]
        else:
            zones = [dict(name="M", data=a)]
        for z in zones:
            z.update(rate=audioio.RATE, root=60, loop=(0, n - 1), attack=0.002, release=0.02)
        sf2.build_sf2(path, [{"name": f"Loop{t.i + 1}", "program": 0, "zones": zones}])
        return path

    # --- reproducción MIDI -------------------------------------------------------------
    def _cycle_midi(self, t, gen, beat):
        with self.lock:
            if gen != t.gen or t.state not in ("play", "over") or t.beats <= 0:
                return
            tr = self.transport
            for b, d in t.events:
                if t.muted:
                    break
                tr.at(beat + b, lambda dd=d: self._emit(gen, t, dd))
            tr.at(beat + t.beats, lambda: self._cycle_midi(t, gen, beat + t.beats))

    def _emit(self, gen, t, d):
        if gen != t.gen:
            return
        ch = t.out if t.out else d[0] & 15
        k = d[0] & 0xF0
        if k == 0x90:
            self.synth.send(f"noteon {ch} {d[1]} {d[2]}")
        elif k == 0x80:
            self.synth.send(f"noteoff {ch} {d[1]}")
        elif k == 0xB0:
            self.synth.send(f"cc {ch} {d[1]} {d[2]}")
        elif k == 0xE0:
            self.synth.send(f"pitch_bend {ch} {d[1] | (d[2] << 7)}")

    # --- tempo y mezcla -------------------------------------------------------------------
    def on_tempo(self, bpm):
        for t in self.tracks:
            if t.kind == "audio" and t.audio is not None and t.state in ("play", "over"):
                self.synth.send(f"pitch_bend {t.ch} {self._bend_value(t)}")

    def set_volume(self, i, v):
        t = self.tracks[i]
        t.vol = max(0.0, min(1.0, v))
        if t.kind == "audio":
            self.synth.send(self._vol_cmd(t))

    def mute(self, i, on=None):
        t = self.tracks[i]
        t.muted = (not t.muted) if on is None else bool(on)
        if t.kind == "audio" and t.state in ("play", "over"):
            self.synth.send(self._vol_cmd(t))
        elif t.kind == "midi":
            self.synth.send([f"cc {c} 123 0" for c in {d[0] & 15 for _, d in t.events}])
            if not t.muted and t.state in ("play", "over"):
                t.gen += 1
                nb = self.transport.now_beat()
                phase = (nb - t.start_beat) % t.beats
                self._cycle_midi_from(t, t.gen, nb - phase, nb)
        self.on_state()

    def _cycle_midi_from(self, t, gen, beat, from_beat):
        tr = self.transport
        for b, d in t.events:
            if beat + b >= from_beat:
                tr.at(beat + b, lambda dd=d: self._emit(gen, t, dd))
        tr.at(beat + t.beats, lambda: self._cycle_midi(t, gen, beat + t.beats))

    def solo_track(self, i):
        self.solo = None if self.solo == i else i
        for t in self.tracks:
            if t.kind == "audio" and t.state in ("play", "over"):
                self.synth.send(self._vol_cmd(t))
            elif t.kind == "midi" and t.i != self.solo and self.solo is not None:
                self.synth.send([f"cc {c} 123 0" for c in {d[0] & 15 for _, d in t.events}])
        self.on_state()

    def pause(self, i):
        t = self.tracks[i]
        if t.state in ("play", "over"):
            t.gen += 1
            t.state = "paused"
            self.synth.send(f"noteoff {t.ch} 60") if t.kind == "audio" else \
                self.synth.send([f"cc {c} 123 0" for c in {d[0] & 15 for _, d in t.events}])
        self.on_state()

    def _resume(self, t):
        self._ensure_transport()
        tr = self.transport
        t.gen += 1
        gen = t.gen
        t.state = "play"
        nxt = tr.quantize("bar")
        if t.kind == "midi":
            tr.at(nxt, lambda: self._cycle_midi(t, gen, nxt))
        else:
            # la muestra vuelve a empezar en fase con el compás
            phase = (nxt - t.start_beat) % t.beats
            rot_beats = phase
            n = len(t.audio)
            rot = int(round(rot_beats * 60.0 / t.rec_bpm * audioio.RATE))
            old_ch, old_path = t.ch, None
            t.flip ^= 1
            path = self._write_sf2(t, rot % n)
            t.sf_path = path
            sfid = self.synth.load_sf(path)
            if sfid is not None:
                tr.at(max(nxt, tr.now_beat() + 0.01), lambda: self._go_audio(t, gen, old_ch, old_path, sfid))

    def undo(self, i):
        t = self.tracks[i]
        with self.lock:
            if not t.hist or t.state not in ("play", "paused"):
                return False
            cur = t.audio if t.kind == "audio" else list(t.events)
            prev = t.hist.pop()
            t.redo.append(cur)
            self._restore(t, prev)
        self.on_state()
        return True

    def redo(self, i):
        t = self.tracks[i]
        with self.lock:
            if not t.redo or t.state not in ("play", "paused"):
                return False
            cur = t.audio if t.kind == "audio" else list(t.events)
            nxt = t.redo.pop()
            t.hist.append(cur)
            self._restore(t, nxt)
        self.on_state()
        return True

    def _restore(self, t, data):
        if t.kind == "audio":
            t.audio = data
            t.wave = None
            if t.state == "play":
                self._launch_audio(t, self.transport.quantize("bar"))
        else:
            t.events = data
            if t.state == "play":
                t.gen += 1
                nb = self.transport.now_beat()
                phase = (nb - t.start_beat) % t.beats
                self.synth.send([f"cc {c} 123 0" for c in range(16)])
                self._cycle_midi_from(t, t.gen, nb - phase, nb)

    def clear(self, i):
        t = self.tracks[i]
        with self.lock:
            t.gen += 1
            if t.kind == "audio":
                self.synth.send(f"noteoff {t.ch} 60")
                if t.sf_path:
                    threading.Timer(1.0, self._drop_font, args=(t.sf_path,)).start()
            else:
                self.synth.send([f"cc {c} 123 0" for c in {d[0] & 15 for _, d in t.events}])
            kind = t.kind
            t.reset()
            t.kind = None
            if not any(x.state != "empty" for x in self.tracks):
                self.loop_beats = 0.0
            _ = kind
        self.on_state()

    def clear_all(self):
        for i in range(N_TRACKS):
            self.clear(i)
        self.loop_beats = 0.0
        self.solo = None

    def double(self, i):
        """Repite el contenido: el bucle dura el doble (útil para añadir variación en la 2ª vuelta)."""
        t = self.tracks[i]
        with self.lock:
            if t.state not in ("play", "paused") or t.beats <= 0:
                return False
            self._push_hist(t)
            if t.kind == "audio":
                t.audio = np.concatenate([t.audio, t.audio])
                t.beats *= 2
                if t.state == "play":
                    self._launch_audio(t, self.transport.quantize("bar"))
            else:
                t.events = t.events + [(b + t.beats, d) for b, d in t.events]
                t.beats *= 2
        self.on_state()
        return True

    def transpose(self, i, semis):
        t = self.tracks[i]
        if t.kind != "midi":
            return False
        ev = []
        for b, d in t.events:
            if d[0] & 0xF0 in (0x80, 0x90) and (d[0] & 15) != 9:
                d = bytes([d[0], max(0, min(127, d[1] + semis)), d[2]])
            ev.append((b, d))
        self._push_hist(t)
        t.events = ev
        return True

    def quantize(self, i, grid="1/16"):
        t = self.tracks[i]
        if t.kind != "midi":
            return False
        step = recmod.GRIDS.get(grid, 0.25)
        new = []
        pend = {}
        for b, d in sorted(t.events, key=lambda e: e[0]):
            k = (d[0] & 15, d[1])
            if d[0] & 0xF0 == 0x90:
                nb = (round(b / step) * step) % t.beats
                pend[k] = nb - b
                new.append((nb, d))
            elif d[0] & 0xF0 == 0x80 and k in pend:
                new.append(((b + pend.pop(k)) % t.beats, d))
            else:
                new.append((b, d))
        self._push_hist(t)
        t.events = sorted(new, key=lambda e: e[0])
        return True

    def bounce(self, dest=None):
        """Mezcla todas las pistas de audio en una sola y libera las demás."""
        with self.lock:
            src = [t for t in self.tracks if t.kind == "audio" and t.audio is not None and t.state in ("play", "paused")]
            if len(src) < 2:
                return False
            n = max(len(t.audio) for t in src)
            mix = np.zeros((n, 2), dtype=np.float32)
            for t in src:
                a = audioio.fit_length(t.audio, n) if len(t.audio) == n else np.tile(
                    t.audio, (math.ceil(n / len(t.audio)),) + (1,) * (t.audio.ndim - 1))[:n]
                a = a * (0 if t.muted else t.vol) * self._ratio_scale(t)
                mix += a[:, None] if a.ndim == 1 else a
            mix = np.clip(mix, -1.0, 1.0)
            keep = src[0] if dest is None else self.tracks[dest]
            beats = max(t.beats for t in src)
            for t in src:
                if t is not keep:
                    self.clear(t.i)
            keep.audio = mix
            keep.beats = beats
            keep.vol = 0.8
            keep.muted = False
            keep.hist, keep.redo = [], []
            keep.wave = None
            self._launch_audio(keep, self.transport.quantize("bar"))
        self.on_state()
        return True

    @staticmethod
    def _ratio_scale(t):
        return 1.0

    # --- vista -------------------------------------------------------------------------------
    def waveform(self, i, width=150):
        t = self.tracks[i]
        if t.audio is None:
            return []
        if t.wave is None or len(t.wave) != width:
            t.wave = audioio.waveform(t.audio, width)
        return t.wave

    def view(self):
        return {"tracks": [t.info() for t in self.tracks], "loop_beats": self.loop_beats,
                "pos": round(self.position(), 3), "mem_mb": round(self.used_bytes() / 2 ** 20, 1),
                "mem_max_mb": round(self.mem_limit / 2 ** 20), "bars": self.bars, "count_in": self.count_in,
                "quant": self.start_quant, "kind": self.default_kind, "warning": self.warning,
                "solo": self.solo, "level": round(self.input_level(), 2)}

    # --- guardar y exportar -------------------------------------------------------------------
    def save(self, slot):
        d = os.path.join(self.dir, f"slot{int(slot)}")
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        meta = {"loop_beats": self.loop_beats, "bpm": self.transport.bpm, "tracks": []}
        for t in self.tracks:
            m = {"i": t.i, "kind": t.kind, "beats": t.beats, "vol": t.vol, "muted": t.muted, "rec_bpm": t.rec_bpm,
                 "state": t.state if t.state != "empty" else "empty"}
            if t.kind == "audio" and t.audio is not None:
                audioio.write_wav(os.path.join(d, f"t{t.i}.wav"), t.audio)
            elif t.kind == "midi":
                m["events"] = [(b, d_.hex()) for b, d_ in t.events]
            meta["tracks"].append(m)
        with open(os.path.join(d, "loops.json"), "w") as f:
            json.dump(meta, f)
        return True

    def load(self, slot):
        d = os.path.join(self.dir, f"slot{int(slot)}")
        p = os.path.join(d, "loops.json")
        if not os.path.isfile(p):
            return False
        meta = json.load(open(p))
        self.clear_all()
        self._ensure_transport()
        with self.lock:
            self.loop_beats = meta.get("loop_beats", 0.0)
            start = self.transport.quantize("bar")
            for m in meta["tracks"]:
                t = self.tracks[m["i"]]
                if not m.get("kind") or m.get("state") == "empty":
                    continue
                t.kind, t.beats, t.vol, t.muted, t.rec_bpm = m["kind"], m["beats"], m["vol"], m["muted"], m["rec_bpm"]
                t.start_beat = start
                if t.kind == "audio":
                    wp = os.path.join(d, f"t{t.i}.wav")
                    if os.path.isfile(wp):
                        t.audio = audioio.read_wav(wp)[0]
                        t.state = "play"
                        self._launch_audio(t, start)
                else:
                    t.events = [(b, bytes.fromhex(h)) for b, h in m.get("events", [])]
                    t.state = "play"
                    t.gen += 1
                    self._cycle_midi(t, t.gen, start)
        self.on_state()
        return True

    def export(self, i, name):
        t = self.tracks[i]
        os.makedirs(self.dir, exist_ok=True)
        base = recmod.safe_base(name) or f"loop{i + 1}"
        if t.kind == "audio" and t.audio is not None:
            p = os.path.join(self.dir, base + ".wav")
            audioio.write_wav(p, t.audio)
            return p
        if t.kind == "midi" and t.events:
            p = os.path.join(self.dir, base + ".mid")
            recmod.write_smf(p, [(f"Loop {i + 1}", t.events)], bpm=self.transport.bpm)
            return p
        return None
