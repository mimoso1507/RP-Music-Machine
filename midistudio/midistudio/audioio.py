"""Audio: captura por arecord, lectura/escritura de WAV y operaciones básicas (numpy)."""
import logging
import subprocess
import threading
import time
import wave

from .lazynp import np

log = logging.getLogger("audioio")

RATE = 48000
MAX_SECONDS = 60 * 8           # tope de una captura (memoria: 48000·2 B·8 min ≈ 46 MB)


def read_wav(path):
    """→ (datos float32 mono (n,) o estéreo (n,2), frecuencia)."""
    with wave.open(path, "rb") as w:
        ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if width == 2:
        a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:
        a = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128.0
    elif width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        v = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        a = v.astype(np.float32) / (1 << 23)
    elif width == 4:
        a = np.frombuffer(raw, dtype="<i4").astype(np.float32) / (1 << 31)
    else:
        raise ValueError("WAV no soportado")
    if ch > 1:
        a = a.reshape(-1, ch)[:, :2]
    return a, rate


def write_wav(path, data, rate=RATE):
    a = np.asarray(data, dtype=np.float32)
    pcm = (np.clip(a, -1.0, 1.0) * 32767).astype("<i2")
    ch = 1 if pcm.ndim == 1 else pcm.shape[1]
    with wave.open(path, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


def mono(a):
    return a if a.ndim == 1 else a.mean(axis=1)


def peak(a):
    return float(np.max(np.abs(a))) if len(a) else 0.0


def normalize(a, target=0.95):
    p = peak(a)
    return a if p < 1e-6 else a * (target / p)


def fade(a, fade_in=0.0, fade_out=0.0, rate=RATE):
    a = a.copy()
    n_in, n_out = min(int(fade_in * rate), len(a)), min(int(fade_out * rate), len(a))
    if n_in:
        ramp = np.linspace(0, 1, n_in, dtype=np.float32)
        a[:n_in] *= ramp if a.ndim == 1 else ramp[:, None]
    if n_out:
        ramp = np.linspace(1, 0, n_out, dtype=np.float32)
        a[-n_out:] *= ramp if a.ndim == 1 else ramp[:, None]
    return a


def trim(a, start, end):
    return a[max(0, int(start)):max(0, int(end))]


def trim_silence(a, thresh=0.01, pad=64):
    m = np.abs(mono(a)) > thresh
    if not m.any():
        return a
    idx = np.flatnonzero(m)
    return a[max(0, idx[0] - pad):idx[-1] + pad]


def reverse(a):
    return a[::-1].copy()


def resample(a, src_rate, dst_rate):
    if src_rate == dst_rate or len(a) < 2:
        return a
    n = int(round(len(a) * dst_rate / src_rate))
    x = np.linspace(0, len(a) - 1, n)
    if a.ndim == 1:
        return np.interp(x, np.arange(len(a)), a).astype(np.float32)
    return np.stack([np.interp(x, np.arange(len(a)), a[:, c]) for c in range(a.shape[1])], axis=1).astype(np.float32)


def fit_length(a, n):
    """Recorta o rellena con silencio hasta n muestras."""
    if len(a) >= n:
        return a[:n]
    pad = np.zeros((n - len(a),) + a.shape[1:], dtype=a.dtype)
    return np.concatenate([a, pad])


def loop_crossfade(a, xfade=0.02, rate=RATE):
    """Hace que el final se funda con el inicio: devuelve (datos, ini, fin) del lazo."""
    n = min(int(xfade * rate), len(a) // 3)
    if n < 8:
        return a, 0, len(a) - 1
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    if a.ndim == 2:
        ramp = ramp[:, None]
    out = a[:-n].copy()
    out[:n] = a[:n] * ramp + a[-n:] * (1 - ramp)
    return out, 0, len(out) - 1


def overdub(base, layer, offset=0, gain=1.0):
    """Suma `layer` sobre `base` desde `offset` (circular, base no cambia de largo)."""
    out = base.copy()
    n = len(out)
    if n == 0:
        return out
    idx = (np.arange(len(layer)) + offset) % n
    if out.ndim == layer.ndim:
        np.add.at(out, idx, layer * gain)
    elif out.ndim == 2:
        np.add.at(out, idx, layer[:, None] * gain)
    else:
        np.add.at(out, idx, mono(layer) * gain)
    return np.clip(out, -1.0, 1.0)


def detect_pitch(a, rate=RATE):
    """Nota MIDI aproximada (autocorrelación) o None."""
    x = mono(a)
    x = x[len(x) // 10: len(x) // 10 + 8192] if len(x) > 16384 else x[:8192]
    if len(x) < 1024 or peak(x) < 0.02:
        return None
    x = x - x.mean()
    ac = np.correlate(x, x, "full")[len(x) - 1:]
    lo, hi = int(rate / 2000), min(int(rate / 50), len(ac) - 1)
    if hi <= lo:
        return None
    k = lo + int(np.argmax(ac[lo:hi]))
    if ac[k] < 0.3 * ac[0]:
        return None
    hz = rate / k
    return int(round(69 + 12 * np.log2(hz / 440.0)))


def waveform(a, width):
    """Resumen (min, max) por columna para dibujar la onda."""
    x = mono(a)
    if len(x) == 0 or width <= 0:
        return [(0.0, 0.0)] * max(width, 0)
    edges = np.linspace(0, len(x), width + 1).astype(int)
    out = []
    for i in range(width):
        seg = x[edges[i]:max(edges[i + 1], edges[i] + 1)]
        out.append((float(seg.min()), float(seg.max())))
    return out


class Capture:
    """Graba la entrada de la tarjeta de sonido con arecord y la guarda en memoria.

    Mantiene un búfer circular de pre-grabación (`preroll` s) y un medidor de nivel.
    `t0` de cada bloque se mide con time.monotonic() al leerlo, así se puede
    alinear la toma con los eventos MIDI aun con latencia variable.
    """

    def __init__(self, device="default", rate=RATE, channels=2, preroll=2.0, latency=0.0):
        self.device, self.rate, self.channels = device, rate, channels
        self.preroll = preroll
        self.latency = latency          # s: retardo conocido de entrada, se compensa al cortar
        self.proc = None
        self.level = 0.0
        self.clipped = False
        self.running = False
        self.recording = False
        self._chunks = []               # (t_monotonic_fin, array)
        self._lock = threading.Lock()
        self._rec = []
        self._rec_t0 = 0.0
        self._thread = None
        self.error = ""

    def start(self):
        if self.running:
            return True
        cmd = ["arecord", "-q", "-D", self.device, "-f", "S16_LE", "-r", str(self.rate),
               "-c", str(self.channels), "-t", "raw", "--buffer-size", "2048"]
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as e:
            self.error = str(e)
            log.warning("No se pudo iniciar arecord: %s", e)
            return False
        self.running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="capture")
        self._thread.start()
        return True

    def stop(self):
        self.running = False
        if self.proc:
            try:
                self.proc.terminate()
            except OSError:
                pass

    def _run(self):
        frame = 2 * self.channels
        blk = 1024 * frame
        out = self.proc.stdout
        keep = int(self.preroll * self.rate)
        have = 0
        while self.running:
            raw = out.read(blk)
            if not raw:
                break
            raw = raw[: len(raw) // frame * frame]
            a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            a = a.reshape(-1, self.channels) if self.channels > 1 else a
            now = time.monotonic()
            pk = peak(a)
            self.level = max(pk, self.level * 0.92)
            if pk >= 0.985:
                self.clipped = True
            with self._lock:
                self._chunks.append((now, a))
                have += len(a)
                while have - len(self._chunks[0][1]) > keep and not self.recording:
                    have -= len(self._chunks[0][1])
                    self._chunks.pop(0)
                if self.recording:
                    self._rec.append((now, a))
                    if sum(len(c[1]) for c in self._rec) > MAX_SECONDS * self.rate:
                        self.recording = False
        self.running = False

    def begin(self, from_preroll=False):
        """Empieza a guardar; con from_preroll incluye el búfer previo."""
        with self._lock:
            self._rec = list(self._chunks) if from_preroll else []
            self.clipped = False
            self._rec_t0 = (self._rec[0][0] - len(self._rec[0][1]) / self.rate) if self._rec else time.monotonic()
            self.recording = True
        return self._rec_t0

    def end(self):
        """Termina y devuelve (datos, t_inicio_monotonic) con la latencia ya compensada."""
        with self._lock:
            self.recording = False
            chunks, self._rec = self._rec, []
        if not chunks:
            return np.zeros(0, dtype=np.float32), time.monotonic()
        data = np.concatenate([c[1] for c in chunks])
        t_end = chunks[-1][0]
        t_start = t_end - len(data) / self.rate - self.latency
        return data, t_start

    def elapsed(self):
        with self._lock:
            return sum(len(c[1]) for c in self._rec) / self.rate if self.recording else 0.0
