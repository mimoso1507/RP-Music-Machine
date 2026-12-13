"""Reproductor de música: carpetas de /var/lib/midistudio/musica con varios modos de reproducción.

El audio lo reproduce ffmpeg + aplay (fuera de Python). Con el reproductor encendido, FluidSynth abre la
tarjeta por dmix para que los dos suenen a la vez.
"""
import logging
import os
import random
import subprocess
import threading

log = logging.getLogger("player")

from .config import DATA_DIR

MUSIC_DIR = os.path.join(DATA_DIR, "musica")
EXTS = (".mp3", ".ogg", ".flac", ".wav", ".m4a", ".aac", ".opus")
PLAYLIST_DIR = "Listas"
MODES = {"normal": "Normal (una tras otra)", "one": "Repetir una", "folder": "Repetir carpeta",
         "shuffle": "Aleatorio", "stop": "Una y parar"}


def list_folders(root=MUSIC_DIR):
    out = []
    for dirpath, dirs, files in os.walk(root):
        dirs.sort()
        songs = sorted(f for f in files if f.lower().endswith(EXTS))
        if songs:
            out.append({"folder": os.path.relpath(dirpath, root).replace(".", "", 1) if dirpath == root
                        else os.path.relpath(dirpath, root), "songs": songs})
    return out


def read_m3u(text, root):
    """Canciones de una lista .m3u (de VLC u otro programa) que existan dentro de la carpeta de música."""
    out = []
    for line in text.splitlines():
        line = line.strip().replace("\\", "/")
        if not line or line.startswith("#"):
            continue
        if line.startswith("file://"):
            from urllib.parse import unquote
            line = unquote(line[7:])
        name = os.path.basename(line)
        for dirpath, _, files in os.walk(root):
            if name in files:
                out.append(os.path.relpath(os.path.join(dirpath, name), root))
                break
    return out


def list_playlists(root=MUSIC_DIR):
    try:
        return sorted(f for f in os.listdir(os.path.join(root, PLAYLIST_DIR)) if f.lower().endswith((".m3u", ".m3u8")))
    except OSError:
        return []


class Player:
    def __init__(self, device_fn, root=MUSIC_DIR, runner=subprocess.Popen):
        self.device_fn = device_fn       # () -> dispositivo ALSA (dmix de la tarjeta activa)
        self.root = root
        self.runner = runner
        self.mode = "normal"
        self.folder = ""
        self.queue = []
        self.index = -1
        self.proc = None
        self.playing = False
        self.paused = False
        self.volume = 80
        self.lock = threading.RLock()
        self.on_state = None
        self.gen = 0

    def songs(self, folder=None):
        folder = self.folder if folder is None else folder
        path = os.path.join(self.root, folder)
        try:
            return sorted(f for f in os.listdir(path) if f.lower().endswith(EXTS))
        except OSError:
            return []

    def open_folder(self, folder, start=0):
        with self.lock:
            self.folder = folder
            self.queue = self.songs(folder)
            if self.mode == "shuffle":
                random.shuffle(self.queue)
            self.index = max(0, min(start, len(self.queue) - 1)) if self.queue else -1

    def open_playlist(self, name, start=0):
        """Lista .m3u: la cola guarda rutas relativas a la carpeta de música."""
        try:
            with open(os.path.join(self.root, PLAYLIST_DIR, os.path.basename(name)), encoding="utf-8", errors="replace") as f:
                songs = read_m3u(f.read(), self.root)
        except OSError:
            songs = []
        with self.lock:
            self.folder = ""
            self.queue = songs
            if self.mode == "shuffle":
                random.shuffle(self.queue)
            self.index = 0 if songs else -1

    def current(self):
        return self.queue[self.index] if 0 <= self.index < len(self.queue) else ""

    def play(self, index=None):
        with self.lock:
            if not self.queue:
                self.open_folder(self.folder)
            if not self.queue:
                return False
            if index is not None:
                self.index = max(0, min(int(index), len(self.queue) - 1))
            self._kill()
            path = os.path.join(self.root, self.folder, self.current())
            dev = self.device_fn() or "default"
            vol = max(0, min(150, int(self.volume))) / 100.0
            cmd = ("ffmpeg -nostdin -loglevel error -i {src} -af volume={vol} -f s16le -ar 48000 -ac 2 - "
                   "| aplay -q -D {dev} -f S16_LE -r 48000 -c 2")
            import shlex
            line = cmd.format(src=shlex.quote(path), vol=vol, dev=shlex.quote(dev))
            try:
                self.proc = self.runner(["/bin/sh", "-c", line], start_new_session=True)
            except OSError:
                log.exception("No se pudo reproducir %s", path)
                return False
            self.playing, self.paused = True, False
            self.gen += 1
            threading.Thread(target=self._wait, args=(self.proc, self.gen), daemon=True).start()
        self._changed()
        return True

    def _wait(self, proc, gen):
        try:
            proc.wait()
        except Exception:
            return
        with self.lock:
            if gen != self.gen or not self.playing:
                return
        self.finished()

    def finished(self):
        """La canción terminó sola: sigue según el modo."""
        with self.lock:
            nxt = self.next_index()
            if nxt is None:
                self.playing = False
                self.proc = None
        if nxt is None:
            self._changed()
        else:
            self.play(nxt)

    def next_index(self):
        n = len(self.queue)
        if not n:
            return None
        if self.mode == "one":
            return self.index
        if self.mode == "stop":
            return None
        if self.index + 1 < n:
            return self.index + 1
        if self.mode in ("folder", "shuffle"):
            if self.mode == "shuffle":
                random.shuffle(self.queue)
            return 0
        return None

    def next(self, d=1):
        if not self.queue:
            return
        self.play((self.index + d) % len(self.queue))

    def pause(self):
        import signal
        with self.lock:
            if not self.proc:
                return
            try:
                os.killpg(self.proc.pid, signal.SIGCONT if self.paused else signal.SIGSTOP)
                self.paused = not self.paused
            except (OSError, AttributeError):
                pass
        self._changed()

    def stop(self):
        with self.lock:
            self.playing = False
            self.gen += 1
            self._kill()
        self._changed()

    def _kill(self):
        import signal
        if self.proc:
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
                if self.paused:
                    os.killpg(self.proc.pid, signal.SIGCONT)
            except (OSError, AttributeError):
                pass
            self.proc = None
        self.paused = False

    def _changed(self):
        if self.on_state:
            try:
                self.on_state()
            except Exception:
                log.exception("Error al avisar del estado del reproductor")

    def view(self):
        return {"playing": self.playing, "paused": self.paused, "mode": self.mode, "folder": self.folder,
                "song": self.current(), "index": self.index, "count": len(self.queue), "volume": self.volume,
                "modes": MODES}
