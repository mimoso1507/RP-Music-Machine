"""Sampler: kits de 11 pads con muestras propias (grabadas o importadas).

Cada kit se convierte en un SoundFont (canal 32 de FluidSynth). Las notas 36-46 tocan los pads;
los modos once/hold/loop/toggle, los grupos de corte y la envolvente quedan en el SoundFont,
así todo suena con la latencia mínima de FluidSynth.
"""
import json
import logging
import math
import os
import shutil
import threading
import time

from .lazynp import np

from . import audioio, sf2
from .midifile import safe_base

log = logging.getLogger("sampler")

N_PADS = 11
FIRST_NOTE = 36
CH = 32
MODES = ("once", "hold", "loop", "toggle")
MODE_LABELS = {"once": "Una vez", "hold": "Mientras", "loop": "Bucle", "toggle": "Alternar"}
MAX_SECONDS = 20
CHROMATIC_PROG = 1


class Pad:
    def __init__(self, i):
        self.i = i
        self.name = f"Pad {i + 1}"
        self.audio = None
        self.mode = "once"
        self.group = 0
        self.tune = 0               # centésimas
        self.root = 60
        self.attack = 0.0
        self.release = 0.04
        self.filter = 0             # Hz, 0 = abierto
        self.gain_db = 0.0
        self.loop = None            # (ini, fin) en muestras
        self.wave = None

    def info(self):
        return {"i": self.i, "name": self.name, "mode": self.mode, "group": self.group, "tune": self.tune,
                "root": self.root, "has": self.audio is not None, "gain_db": self.gain_db,
                "secs": round(len(self.audio) / audioio.RATE, 2) if self.audio is not None else 0,
                "attack": self.attack, "release": self.release, "filter": self.filter,
                "loop": bool(self.loop)}


class Sampler:
    def __init__(self, directory, transport, synth, capture=None):
        self.dir = directory
        self.transport = transport
        self.synth = synth
        self.capture = capture
        self.pads = [Pad(i) for i in range(N_PADS)]
        self.kit = "Kit nuevo"
        self.lock = threading.RLock()
        self.sf_path = None
        self.rev = 0
        self.quant = "instant"
        self.chromatic = None       # pad cuya muestra se toca en todo el teclado
        self.playing = set()        # pads sonando (para los LEDs)
        self.cap_state = "idle"     # idle | armed | rec
        self.cap_pad = None
        self.cap_thread = None
        self.threshold = 0.08
        self.auto_trim = True
        self.auto_norm = True
        self.warning = ""
        self.on_state = lambda: None
        self.busy = False
        self._dirty = False
        self.undo_stack = {}
        self.latch = set()

    # --- kit y SoundFont ---------------------------------------------------------
    def _zones(self, p, key, root_note, rng):
        a = p.audio
        n = len(a)
        zones = []
        chans = [("M", a)] if a.ndim == 1 else [("L", a[:, 0]), ("R", a[:, 1])]
        loopable = p.mode in ("loop", "toggle")
        loop = p.loop or ((0, n - 1) if loopable else None)
        for nm, data in chans:
            z = dict(name=f"{p.name[:12]}{nm}", data=data, rate=audioio.RATE, root=root_note,
                     tune=p.tune, key=rng, attack=p.attack, release=p.release,
                     gain_cb=int(max(0, min(960, -p.gain_db * 10))))
            if p.filter:
                z["filter_hz"] = p.filter
            if loopable and loop:
                z["loop"] = loop
            if p.group:
                z["exclusive"] = p.group
            if a.ndim == 2:
                z["pan"] = -500 if nm == "L" else 500
            zones.append(z)
        return zones

    def rebuild(self, load=True):
        """Escribe el SoundFont del kit y lo carga en el canal del sampler."""
        with self.lock:
            zones = []
            for p in self.pads:
                if p.audio is not None and len(p.audio) > 8:
                    note = FIRST_NOTE + p.i
                    zones += self._zones(p, p.i, note, (note, note))
            presets = [{"name": self.kit[:18] or "Kit", "program": 0, "zones": zones or [self._silent()]}]
            if self.chromatic is not None and self.pads[self.chromatic].audio is not None:
                p = self.pads[self.chromatic]
                presets.append({"name": "Cromatico", "program": CHROMATIC_PROG,
                                "zones": self._zones(p, 0, p.root, (0, 127))})
            os.makedirs(os.path.join(self.dir, "live"), exist_ok=True)
            self.rev += 1
            path = os.path.join(self.dir, "live", f"kit-{self.rev}.sf2")
            sf2.build_sf2(path, presets)
            old = self.sf_path
            self.sf_path = path
        if load:
            sfid = self.synth.load_sf(path)
            if sfid is not None:
                prog = CHROMATIC_PROG if self.chromatic is not None and len(presets) > 1 else 0
                self.synth.send([f"select {CH} {sfid} 0 {prog}", f"cc {CH} 101 0", f"cc {CH} 100 0",
                                 f"cc {CH} 6 12", f"cc {CH} 38 0", f"cc {CH} 101 127", f"cc {CH} 100 127"])
            if old:
                threading.Timer(1.5, self._drop, args=(old,)).start()
        return path

    @staticmethod
    def _silent():
        return dict(name="vacio", data=np.zeros(64, dtype=np.float32), rate=audioio.RATE, root=60, key=(0, 0))

    def _drop(self, path):
        try:
            self.synth.unload_sf(path)
            os.remove(path)
        except OSError:
            pass

    def rebuild_async(self):
        """Reconstruye el SoundFont en segundo plano; varias peticiones seguidas se juntan en una."""
        with self.lock:
            self._dirty = True
            if self.busy:
                return
            self.busy = True

        def run():
            while True:
                with self.lock:
                    if not self._dirty:
                        self.busy = False
                        break
                    self._dirty = False
                try:
                    self.rebuild()
                except Exception:
                    log.exception("No se pudo construir el kit")
            self.on_state()
        threading.Thread(target=run, daemon=True, name="kit").start()

    # --- tocar ----------------------------------------------------------------------------
    def trigger(self, i, vel=110, release=False):
        """Pulsa o suelta un pad (la cuantización solo se aplica al pulsar)."""
        p = self.pads[i]
        if p.audio is None:
            return False
        if release:
            if p.mode in ("hold", "loop") and i in self.playing:
                self.synth.send(f"noteoff {CH} {FIRST_NOTE + i}")
                self.playing.discard(i)
                self.on_state()
            return True
        if p.mode == "toggle" and i in self.playing:
            self._stop_pad(i)
            return True
        tr = self.transport
        if self.quant != "instant" and tr and tr.running:
            tr.at_quantized(self.quant, lambda: self._start_pad(i, vel))
        else:
            self._start_pad(i, vel)
        return True

    def _start_pad(self, i, vel):
        p = self.pads[i]
        if p.group:
            for j, q in enumerate(self.pads):
                if q.group == p.group and j != i:
                    self.playing.discard(j)
        if i in self.playing:
            self.synth.send(f"noteoff {CH} {FIRST_NOTE + i}")
        self.synth.send(f"noteon {CH} {FIRST_NOTE + i} {max(1, min(127, int(vel)))}")
        self.playing.add(i)
        if p.mode == "once":
            dur = len(p.audio) / audioio.RATE
            threading.Timer(dur + 0.05, lambda: (self.playing.discard(i), self.on_state())).start()
        self.on_state()

    def _stop_pad(self, i):
        self.synth.send(f"noteoff {CH} {FIRST_NOTE + i}")
        self.playing.discard(i)
        self.on_state()

    def stop_all(self):
        self.synth.send([f"cc {CH} 123 0", f"cc {CH} 120 0"])
        self.playing.clear()
        self.on_state()

    def set_bend(self, v):
        self.synth.send(f"pitch_bend {CH} {int(v)}")

    def set_filter(self, x):
        """x 0-1: corte del filtro (CC74) del sampler."""
        self.synth.send(f"cc {CH} 74 {int(64 + x * 63)}")

    def set_env(self, attack=None, release=None):
        if attack is not None:
            self.synth.send(f"cc {CH} 73 {int(max(0, min(127, attack)))}")
        if release is not None:
            self.synth.send(f"cc {CH} 72 {int(max(0, min(127, release)))}")

    # --- captura -----------------------------------------------------------------------------
    def capture_start(self, pad, level=False):
        if self.cap_state != "idle":
            return False
        if not self.capture or not (self.capture.running or self.capture.start()):
            self.warning = "Sin entrada de audio"
            return False
        self.warning = ""
        self.cap_pad = pad
        if level:
            self.cap_state = "armed"
            self.cap_thread = threading.Thread(target=self._watch, daemon=True, name="sample-level")
            self.cap_thread.start()
        else:
            self.cap_state = "rec"
            self.capture.begin(from_preroll=False)
        self.on_state()
        return True

    def _watch(self):
        cap = self.capture
        t_end = time.time() + 120
        quiet_since = None
        while self.cap_state in ("armed", "rec") and time.time() < t_end:
            lv = cap.level
            if self.cap_state == "armed" and lv >= self.threshold:
                cap.begin(from_preroll=True)
                self.cap_state = "rec"
                self.on_state()
            elif self.cap_state == "rec":
                if lv < self.threshold * 0.5:
                    quiet_since = quiet_since or time.time()
                    if time.time() - quiet_since > 1.0 or cap.elapsed() > MAX_SECONDS:
                        break
                else:
                    quiet_since = None
                if cap.elapsed() > MAX_SECONDS:
                    break
            time.sleep(0.02)
        if self.cap_state == "rec":
            self.capture_stop()
        else:
            self.cap_state = "idle"
            self.on_state()

    def capture_stop(self):
        if self.cap_state == "idle":
            return None
        if self.cap_state == "armed":
            self.cap_state = "idle"
            self.on_state()
            return None
        self.cap_state = "idle"
        data, _ = self.capture.end()
        if len(data) < 480:
            self.on_state()
            return None
        pad = self.cap_pad
        self.set_audio(pad, data, audioio.RATE, process=True)
        return pad

    def set_audio(self, i, data, rate=audioio.RATE, process=False, name=None):
        data = np.asarray(data, dtype=np.float32)
        if rate != audioio.RATE:
            data = audioio.resample(data, rate, audioio.RATE)
        if len(data) > MAX_SECONDS * audioio.RATE:
            data = data[:MAX_SECONDS * audioio.RATE]
        if process:
            if self.auto_trim:
                data = audioio.trim_silence(data, 0.01, int(0.01 * audioio.RATE))
            if self.auto_norm:
                data = audioio.normalize(data)
        data = audioio.fade(data, 0.002, 0.004)
        p = self.pads[i]
        self._remember(i)
        p.audio = data
        p.loop = None
        p.wave = None
        if name:
            p.name = name[:20]
        det = audioio.detect_pitch(data)
        if det is not None and 24 <= det <= 96:
            p.root = det
        self.rebuild_async()
        return True

    def import_wav(self, i, path, name=None):
        a, rate = audioio.read_wav(path)
        base = name or os.path.splitext(os.path.basename(path))[0]
        return self.set_audio(i, a, rate, process=False, name=base)

    def from_looper(self, i, looper, track):
        t = looper.tracks[track]
        if t.audio is None:
            return False
        return self.set_audio(i, t.audio, audioio.RATE, process=False, name=f"Loop {track + 1}")

    # --- edición -----------------------------------------------------------------------------
    def _remember(self, i):
        p = self.pads[i]
        if p.audio is not None:
            self.undo_stack.setdefault(i, []).append(p.audio)
            self.undo_stack[i] = self.undo_stack[i][-3:]

    def undo(self, i):
        st = self.undo_stack.get(i)
        if not st:
            return False
        self.pads[i].audio = st.pop()
        self.pads[i].wave = None
        self.pads[i].loop = None
        self.rebuild_async()
        return True

    def edit(self, i, op, **kw):
        """op: trim, normalize, fade, reverse, loop_xfade, silence_trim, gain, clear, duplicate."""
        p = self.pads[i]
        if op == "clear":
            self._remember(i)
            p.audio = None
            p.loop = None
        elif p.audio is None:
            return False
        else:
            a = p.audio
            rate = audioio.RATE
            if op == "trim":
                s, e = float(kw.get("start", 0)), float(kw.get("end", len(a) / rate))
                self._remember(i)
                p.audio = audioio.trim(a, s * rate, e * rate)
                if len(p.audio) < 16:
                    p.audio = a
            elif op == "normalize":
                self._remember(i)
                p.audio = audioio.normalize(a)
            elif op == "fade":
                self._remember(i)
                p.audio = audioio.fade(a, float(kw.get("fade_in", 0.01)), float(kw.get("fade_out", 0.05)))
            elif op == "reverse":
                self._remember(i)
                p.audio = audioio.reverse(a)
            elif op == "silence_trim":
                self._remember(i)
                p.audio = audioio.trim_silence(a, 0.01, int(0.005 * rate))
            elif op == "loop_xfade":
                self._remember(i)
                out, ls, le = audioio.loop_crossfade(a, float(kw.get("xfade", 0.02)))
                p.audio, p.loop = out, (ls, le)
            elif op == "gain":
                p.gain_db = max(-60.0, min(12.0, float(kw.get("db", 0))))
            elif op == "duplicate":
                dst = self.pads[int(kw["to"])]
                dst.audio = a.copy()
                dst.mode, dst.group, dst.tune, dst.root = p.mode, p.group, p.tune, p.root
            else:
                return False
        p.wave = None
        self.rebuild_async()
        return True

    def set_param(self, i, **kw):
        p = self.pads[i]
        if "mode" in kw and kw["mode"] in MODES:
            p.mode = kw["mode"]
            if p.mode in ("loop", "toggle") and not p.loop and p.audio is not None:
                p.loop = None
        if "group" in kw:
            p.group = max(0, min(127, int(kw["group"])))
        if "tune" in kw:
            p.tune = max(-1200, min(1200, int(kw["tune"])))
        if "root" in kw:
            p.root = max(0, min(127, int(kw["root"])))
        if "attack" in kw:
            p.attack = max(0.0, min(5.0, float(kw["attack"])))
        if "release" in kw:
            p.release = max(0.0, min(10.0, float(kw["release"])))
        if "filter" in kw:
            p.filter = max(0, min(20000, int(kw["filter"])))
        if "name" in kw:
            p.name = str(kw["name"])[:20]
        if "gain_db" in kw:
            p.gain_db = max(-60.0, min(12.0, float(kw["gain_db"])))
        self.rebuild_async()

    def set_chromatic(self, i):
        self.chromatic = None if i is None or self.chromatic == i else i
        self.rebuild_async()
        return self.chromatic

    def waveform(self, i, width=150):
        p = self.pads[i]
        if p.audio is None:
            return []
        if p.wave is None or len(p.wave) != width:
            p.wave = audioio.waveform(p.audio, width)
        return p.wave

    # --- kits ---------------------------------------------------------------------------------
    def kits(self):
        out = []
        if os.path.isdir(self.dir):
            for n in sorted(os.listdir(self.dir)):
                if os.path.isfile(os.path.join(self.dir, n, "kit.json")):
                    out.append(n)
        return out

    def save_kit(self, name=None):
        name = safe_base(name or self.kit) or "Kit"
        d = os.path.join(self.dir, name)
        os.makedirs(d, exist_ok=True)
        meta = {"pads": [], "chromatic": self.chromatic, "quant": self.quant}
        for p in self.pads:
            m = p.info()
            m["loop_pts"] = list(p.loop) if p.loop else None
            meta["pads"].append(m)
            wp = os.path.join(d, f"pad{p.i}.wav")
            if p.audio is not None:
                audioio.write_wav(wp, p.audio)
            elif os.path.isfile(wp):
                os.remove(wp)
        with open(os.path.join(d, "kit.json"), "w") as f:
            json.dump(meta, f)
        self.kit = name
        return name

    def load_kit(self, name, rebuild=True):
        name = safe_base(name)
        d = os.path.join(self.dir, name)
        p = os.path.join(d, "kit.json")
        if not os.path.isfile(p):
            return False
        meta = json.load(open(p))
        with self.lock:
            self.pads = [Pad(i) for i in range(N_PADS)]
            for m in meta["pads"]:
                pad = self.pads[m["i"]]
                pad.name, pad.mode, pad.group, pad.tune, pad.root = m["name"], m["mode"], m["group"], m["tune"], m["root"]
                pad.attack, pad.release, pad.filter, pad.gain_db = m["attack"], m["release"], m["filter"], m.get("gain_db", 0.0)
                pad.loop = tuple(m["loop_pts"]) if m.get("loop_pts") else None
                wp = os.path.join(d, f"pad{pad.i}.wav")
                if os.path.isfile(wp):
                    pad.audio = audioio.read_wav(wp)[0]
            self.chromatic = meta.get("chromatic")
            self.quant = meta.get("quant", self.quant)
            self.kit = name
        if rebuild:
            self.rebuild_async()
        return True

    def delete_kit(self, name):
        d = os.path.join(self.dir, safe_base(name))
        if os.path.isdir(d):
            shutil.rmtree(d)
            return True
        return False

    def export_sf2(self):
        path = self.rebuild(load=False)
        out = os.path.join(self.dir, safe_base(self.kit) + ".sf2")
        shutil.copyfile(path, out)
        os.remove(path)
        return out

    def view(self):
        return {"kit": self.kit, "pads": [p.info() for p in self.pads], "playing": sorted(self.playing),
                "cap": self.cap_state, "cap_pad": self.cap_pad, "quant": self.quant, "chromatic": self.chromatic,
                "warning": self.warning, "busy": self.busy, "level": round(self.capture.level, 2) if self.capture else 0,
                "threshold": self.threshold, "kits": self.kits()}
