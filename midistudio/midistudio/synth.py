"""Control de FluidSynth: se ejecuta como proceso aparte y se maneja por su shell TCP.

El audio y el MIDI nunca pasan por Python: el teclado entra por ALSA seq directo a
FluidSynth y FluidSynth escribe directo a la tarjeta USB. Python solo cambia parámetros.
"""
import logging
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from collections import deque

log = logging.getLogger("synth")

SHELL_PORT = 9800
DRUM_CH = 9
MIDI_CHANNELS = 66     # 0-15 teclado y estilos, 16-31 looper, 32-47 sampler, 48-65 multipistas (0.36: 18 platos)


def _cut(lo, hi, holes):
    """Rango lo-hi sin las notas de «holes» (teclas usadas como botón: no suenan)."""
    out, start = [], lo
    for n in sorted(h for h in holes if lo <= h <= hi):
        if n > start:
            out.append((start, n - 1))
        start = n + 1
    if start <= hi:
        out.append((start, hi))
    return out


def build_router_rules(zones, channels, transpose=0, notes=True, lock_vol=False, skip=()):
    """Convierte las zonas en reglas del router MIDI interno de FluidSynth.

    El router corre dentro de FluidSynth (en C), así que el split, layer y la
    transposición no agregan latencia. Los eventos que no coinciden con ninguna
    regla se descartan.
    """
    rules = []
    for cin in range(16):
        targets = []
        for z in zones:
            if not z.get("on", True):
                continue
            zin = int(z.get("in", 0))
            if zin and zin - 1 != cin:
                continue
            out = int(z.get("out", 0))
            cout = cin if out == 0 else out - 1
            lo = max(0, min(127, int(z.get("lo", 0))))
            hi = max(0, min(127, int(z.get("hi", 127))))
            if lo > hi:
                lo, hi = hi, lo
            tr = int(z.get("tr", 0))
            if cout != DRUM_CH:
                tr += int(transpose)
            targets.append((cout, lo, hi, tr, bool(z.get("layer"))))
        seen_out = []
        holes = {n for c, n in skip if c is None or c == cin}
        for cout, lo, hi, tr, layer in targets:
            for kind in (("note", "kpress") if notes else ()):
                for a, b in _cut(lo, hi, holes):
                    rules += [f"router_begin {kind}",
                              f"router_chan {cin} {cin} 0 {cout}",
                              f"router_par1 {a} {b} 1 {tr}",
                              "router_end"]
            if cout in seen_out:
                continue
            seen_out.append(cout)
            kinds = ["pbend"] if layer else ["cc", "pbend", "cpress"]
            if not layer and not (channels[cout] if cout < len(channels) else {}).get("lock_prog"):
                kinds.append("prog")
            for kind in kinds:
                # Con el volumen bloqueado el CC7 (volumen) de los estilos no pasa: manda el fader de la Mezcla.
                spans = [(0, 6), (8, 127)] if (kind == "cc" and lock_vol) else [None]
                for span in spans:
                    rules += [f"router_begin {kind}",
                              f"router_chan {cin} {cin} 0 {cout}"]
                    if span:
                        rules.append(f"router_par1 {span[0]} {span[1]} 1 0")
                    rules.append("router_end")
    return ["router_clear"] + rules


def parse_instruments(text):
    out = []
    for line in text.splitlines():
        m = re.match(r"^\s*(\d{3})-(\d{3})\s+(.*\S)\s*$", line)
        if m:
            out.append({"bank": int(m.group(1)), "prog": int(m.group(2)), "name": m.group(3)})
    return out


def pin_cores(cores, ncpu=None, which=shutil.which):
    """FluidSynth trabaja en los últimos núcleos y deja libre el núcleo 0: ahí llegan los avisos del Wi-Fi, la
    microSD y los botones GPIO. Con FluidSynth (prioridad de tiempo real) en el núcleo 0, los botones no contaban
    y la subida de un SoundFont se quedaba parada."""
    ncpu = ncpu or os.cpu_count() or 1
    if ncpu < 2 or not which("taskset"):
        return []
    n = max(1, min(int(cores), ncpu - 1))
    return ["taskset", "-c", ",".join(str(c) for c in range(ncpu - n, ncpu))]


class Synth:
    def __init__(self, settings_fn):
        self.settings_fn = settings_fn   # devuelve el dict "audio" actual
        self.on_note = None              # función(canal, nota, encendida): luz de actividad de la Mezcla
        self.buf_override = None         # (period, periods) temporal si la tarjeta no abre con el buffer elegido
        self.rate_override = None        # frecuencia que sí acepta la tarjeta (la Yamaha solo 44100)
        self.proc = None
        self.sock = None
        self.lock = threading.RLock()
        self.device = None
        self.sf_ids = {}                 # ruta -> id dentro de FluidSynth
        self.inst_cache = {}             # ruta -> lista de instrumentos
        self.started_at = 0
        self.has_echo = None             # se averigua con el primer comando
        self.fast = None                 # segunda conexión solo para notas (sin esperar respuesta)
        self.flock = threading.Lock()
        self.stderr_tail = deque(maxlen=20)   # últimos avisos de FluidSynth (para el Diagnóstico)

    # --- proceso -----------------------------------------------------------
    def command_line(self, device):
        a = self.settings_fn()
        per, pers = self.buf_override or (a["period"], a["periods"])
        rate = self.rate_override or a["rate"]
        return pin_cores(int(a.get("cpu_cores", 2))) + [
            "fluidsynth", "-is",
            "-a", "alsa", "-m", "alsa_seq",
            "-r", str(rate), "-z", str(per), "-c", str(pers),
            "-o", f"audio.alsa.device={device}",
            "-o", "audio.realtime-prio=90",
            "-o", "midi.realtime-prio=85",
            "-o", "midi.alsa_seq.id=MidiStudio",
            "-o", f"synth.polyphony={a['polyphony']}",
            "-o", f"synth.cpu-cores={a['cpu_cores']}",
            "-o", "synth.midi-bank-select=gs",
            "-o", f"synth.midi-channels={MIDI_CHANNELS}",
            "-o", "synth.lock-memory=1",
            "-o", f"shell.port={SHELL_PORT}",
        ]

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, device):
        with self.lock:
            self.stop()
            cmd = self.command_line(device)
            log.info("Iniciando FluidSynth: %s", " ".join(cmd))
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            self.device = device
            self.sf_ids = {}
            for _ in range(60):
                if not self.running():
                    err = self.proc.stderr.read().decode(errors="replace")[-500:]
                    log.error("FluidSynth terminó al iniciar: %s", err)
                    self.last_error = err                # 0.38.0: se muestra en Ajustes y en los avisos
                    self.proc = None
                    return False
                try:
                    self.sock = socket.create_connection(("127.0.0.1", SHELL_PORT), timeout=1)
                    self.sock.settimeout(0.5)
                    self.started_at = time.time()
                    self.last_error = ""
                    if self.has_echo is None:
                        self.cmd("", timeout=1.5)   # averigua si existe 'echo'
                    self._open_fast()
                    threading.Thread(target=self._drain_stderr, daemon=True).start()
                    return True
                except OSError:
                    time.sleep(0.2)
            log.error("No se pudo conectar a la consola de FluidSynth")
            self.stop()
            return False

    def _drain_stderr(self):
        proc = self.proc
        try:
            for line in proc.stderr:
                txt = line.decode(errors="replace").rstrip()
                log.info("fluidsynth: %s", txt)
                if txt:
                    self.stderr_tail.append(time.strftime("%H:%M:%S ") + txt)
        except (OSError, ValueError, AttributeError):
            pass

    def _open_fast(self):
        """Segunda conexión a la consola: manda notas de los estilos, loops y arpegiador sin esperar."""
        try:
            self.fast = socket.create_connection(("127.0.0.1", SHELL_PORT), timeout=1)
            self.fast.settimeout(None)
            threading.Thread(target=self._drain_fast, args=(self.fast,), daemon=True).start()
        except OSError as e:
            log.warning("Sin conexión rápida a FluidSynth: %s", e)
            self.fast = None

    @staticmethod
    def _drain_fast(sock):
        try:
            while sock.recv(65536):
                pass
        except OSError:
            pass

    def send(self, lines):
        """Manda comandos sin esperar respuesta (para notas con tiempo exacto)."""
        if isinstance(lines, str):
            lines = [lines]
        if self.on_note:
            for ln in lines:
                if ln.startswith(("noteon ", "noteoff ")):
                    try:
                        kind, ch, n, *vel = ln.split()
                        self.on_note(int(ch), int(n), kind == "noteon" and (not vel or int(vel[0]) > 0))
                    except ValueError:
                        pass
        with self.flock:
            if self.fast:
                try:
                    self.fast.sendall(("\n".join(lines) + "\n").encode())
                    return
                except OSError:
                    self.fast = None
        self.cmds(lines)                  # sin conexión rápida: por la normal

    def noteon(self, ch, n, v):
        self.send(f"noteon {ch} {n} {v}")

    def noteoff(self, ch, n):
        self.send(f"noteoff {ch} {n}")

    def voice_count(self):
        m = re.search(r"voice_count:\s*(\d+)", self.cmd("voice_count", timeout=1.0))
        return int(m.group(1)) if m else None

    def stop(self):
        with self.lock:
            if self.fast:
                try:
                    self.fast.close()
                except OSError:
                    pass
                self.fast = None
            if self.sock:
                try:
                    self.sock.sendall(b"quit\n")
                    self.sock.close()
                except OSError:
                    pass
                self.sock = None
            if self.proc:
                try:
                    self.proc.terminate()
                    self.proc.wait(3)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    try:
                        self.proc.wait(3)               # 0.38.0: que suelte la tarjeta antes de volver a abrirla
                    except (subprocess.TimeoutExpired, OSError):
                        pass
                except OSError:
                    pass
                self.proc = None

    # --- consola -----------------------------------------------------------
    def cmd(self, line, timeout=3.0):
        """Envía un comando y devuelve su salida.

        Se manda 'echo <marca>' detrás para saber cuándo terminó la respuesta. Si esta
        versión de FluidSynth no tuviera 'echo', se lee hasta que deje de llegar texto.
        """
        with self.lock:
            if not self.sock:
                return ""
            marker = f"__fin{time.monotonic_ns()}__"
            use_echo = self.has_echo is not False
            try:
                self.sock.sendall((f"{line}\necho {marker}\n" if use_echo else f"{line}\n").encode())
                buf = b""
                end = time.time() + (timeout if use_echo else min(timeout, 0.4))
                quiet_after = None
                while time.time() < end:
                    if use_echo and marker.encode() in buf:
                        break
                    if quiet_after and time.time() > quiet_after:
                        break
                    try:
                        chunk = self.sock.recv(65536)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    if not use_echo:
                        self.sock.settimeout(0.1)
                        quiet_after = time.time() + 0.1
                if not use_echo:
                    self.sock.settimeout(0.5)
                elif self.has_echo is None:
                    self.has_echo = marker.encode() in buf
                    if not self.has_echo:
                        log.warning("FluidSynth sin comando 'echo': modo de lectura por pausa")
                text = buf.decode(errors="replace")
                return text.split(marker)[0].replace("> ", "")
            except OSError as e:
                log.warning("Error en consola de FluidSynth: %s", e)
                self.sock = None
                return ""

    def cmds(self, lines):
        # Varias líneas en un solo envío: más rápido para reglas del router.
        with self.lock:
            if not self.sock:
                return
            try:
                self.sock.sendall(("\n".join(lines) + "\n").encode())
            except OSError:
                self.sock = None
            self.cmd("")   # espera a que termine de procesar

    # --- operaciones -------------------------------------------------------
    def load_sf(self, path):
        if path in self.sf_ids:
            return self.sf_ids[path]
        # reset=0: si no, cargar una fuente reinicia los programas de todos los canales
        out = self.cmd(f"load {path} 0", timeout=60)  # sin espacios: los nombres se limpian al subir
        m = re.search(r"ID\s+(\d+)", out)
        if not m:
            m = None
            for line in self.cmd("fonts").splitlines():
                parts = line.split(None, 1)
                if len(parts) == 2 and parts[0].isdigit() and parts[1].strip() == path:
                    m = parts[0]
            if m is None:
                log.error("No se pudo cargar %s: %s", path, out.strip())
                return None
            sfid = int(m)
        else:
            sfid = int(m.group(1))
        self.sf_ids[path] = sfid
        return sfid

    def unload_sf(self, path):
        sfid = self.sf_ids.pop(path, None)
        if sfid is not None:
            self.cmd(f"unload {sfid}")

    def instruments(self, path):
        if path not in self.inst_cache:
            sfid = self.load_sf(path)
            if sfid is None:
                return []
            lst = parse_instruments(self.cmd(f"inst {sfid}"))
            if not lst:
                return []                  # no se guarda una lista vacía: se vuelve a pedir la próxima vez
            self.inst_cache[path] = lst
        return self.inst_cache[path]

    def select(self, ch, path, bank, prog):
        sfid = self.load_sf(path)
        if sfid is not None:
            self.cmd(f"select {ch} {sfid} {bank} {prog}")

    def cc(self, ch, ctrl, val):
        self.cmd(f"cc {ch} {ctrl} {val}")

    def gain(self, g):
        self.cmd(f"gain {g:.3f}")

    def reverb(self, r):
        self.cmds([f"reverb {1 if r['on'] else 0}",
                   f"rev_setroomsize {r['room']:.2f}",
                   f"rev_setdamp {r['damp']:.2f}",
                   f"rev_setwidth {r['width'] * 100:.1f}",
                   f"rev_setlevel {r['level']:.2f}"])

    def chorus(self, c):
        self.cmds([f"chorus {1 if c['on'] else 0}",
                   f"cho_set_nr {int(c['nr'])}",
                   f"cho_set_level {c['level']:.2f}",
                   f"cho_set_speed {c['speed']:.2f}",
                   f"cho_set_depth {c['depth']:.1f}"])

    def router(self, rules):
        self.cmds(rules)

    def panic(self):
        lines = []
        for ch in range(16):
            lines += [f"cc {ch} 64 0", f"cc {ch} 123 0", f"cc {ch} 120 0"]
        self.cmds(lines)

    def test_note(self, ch=0, note=60):
        self.cmd(f"noteon {ch} {note} 100")
        threading.Timer(0.6, lambda: self.cmd(f"noteoff {ch} {note}")).start()


def render_offline(sf_paths, midi_path, wav_path, rate=48000, gain=0.6, timeout=600):
    """Convierte un .mid en .wav con los mismos SoundFonts (no en tiempo real, prioridad baja)."""
    cmd = ["nice", "-n", "19", "fluidsynth", "-ni", "-g", str(gain), "-r", str(rate), "-F", wav_path,
           *sf_paths, midi_path]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("No se pudo convertir a audio: %s", e)
        return False
    ok = r.returncode == 0 and os.path.isfile(wav_path)
    if not ok:
        log.error("fluidsynth -F falló: %s", r.stderr[-300:])
    return ok
