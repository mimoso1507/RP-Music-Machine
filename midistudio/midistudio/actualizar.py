"""Actualizar RP MIDI Studio sin volver a quemar la microSD.

Cada Release `vX.Y.Z` trae, además de la imagen, el paquete del programa
`rp-midistudio-programa-X.Y.Z.tar.gz` (unos pocos MB, lo arma `build/programa.sh`):

    programa/            → /opt/midistudio (midistudio/, static/, pico-hid/, VERSION)
    rootfs/              → / (servicios y scripts del sistema; la red Wi-Fi propia no se toca)
    paquetes.txt         → paquetes de Debian que la versión necesita (se instalan si faltan)

Solo cambia la partición de RP MIDI Studio: los otros sistemas, los presets, SoundFonts,
grabaciones y ajustes (/var/lib/midistudio) quedan igual. La versión anterior se guarda en
/opt/midistudio.anterior para poder volver a ella.
"""
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tarfile
import threading
import urllib.request

from . import __version__

log = logging.getLogger(__name__)

REPO = "mimoso1507/RP-Music-Machine"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=40"
OPT = "/opt/midistudio"
PREV = "/opt/midistudio.anterior"
WORK = "/var/lib/midistudio/tmp/actualizar"
NAME_RE = re.compile(r"^rp-midistudio-programa-(\d+\.\d+\.\d+)\.tar\.gz$")
TAG_RE = re.compile(r"^v(\d+\.\d+\.\d+)$")
# Lo que nunca se pisa del sistema (lo cambia el usuario desde la web)
KEEP = ("etc/NetworkManager/system-connections/",)


def vtuple(v):
    try:
        return tuple(int(x) for x in str(v).strip().lstrip("v").split("."))
    except ValueError:
        return (0,)


def installed_version(opt=OPT):
    try:
        with open(os.path.join(opt, "VERSION")) as f:
            return f.read().strip()
    except OSError:
        return __version__


def latest(opener=urllib.request.urlopen, url=API):
    """La versión más nueva publicada con paquete del programa: {"version", "url", "sha_url", "notes"} o None."""
    req = urllib.request.Request(url, headers={"User-Agent": "rp-midi-studio", "Accept": "application/vnd.github+json"})
    with opener(req, timeout=20) as r:
        rels = json.loads(r.read().decode("utf-8"))
    best = None
    for rel in rels:
        m = TAG_RE.match(rel.get("tag_name", ""))
        if not m or rel.get("draft") or rel.get("prerelease"):
            continue
        assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}
        name = f"rp-midistudio-programa-{m.group(1)}.tar.gz"
        if name not in assets:
            continue
        if best is None or vtuple(m.group(1)) > vtuple(best["version"]):
            best = {"version": m.group(1), "url": assets[name], "sha_url": assets.get(name + ".sha256"),
                    "notes": (rel.get("body") or "")[:4000]}
    return best


def _safe_members(tar):
    """Solo archivos, carpetas y enlaces dentro de programa/ o rootfs/, sin rutas que se escapen."""
    for m in tar.getmembers():
        n = m.name.lstrip("./")
        if not n or n.startswith("/") or ".." in n.split("/"):
            raise RuntimeError(f"Paquete no válido: {m.name}")
        if not (n in ("programa", "rootfs", "paquetes.txt") or n.startswith(("programa/", "rootfs/"))):
            raise RuntimeError(f"Paquete no válido: {m.name}")
        if not (m.isfile() or m.isdir() or m.issym()):
            raise RuntimeError(f"Paquete no válido: {m.name}")
        if m.issym() and (m.linkname.startswith("/") or ".." in m.linkname.split("/")):
            raise RuntimeError(f"Enlace no válido: {m.name}")
        yield m


def unpack(pkg, dest):
    """Extrae y comprueba el paquete. Devuelve la versión que trae."""
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    with tarfile.open(pkg, "r:gz") as tar:
        members = list(_safe_members(tar))
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, members=members, filter="data")
        else:
            tar.extractall(dest, members=members)
    for need in ("programa/midistudio/__init__.py", "programa/static/index.html", "programa/VERSION"):
        if not os.path.isfile(os.path.join(dest, need)):
            raise RuntimeError("El paquete está incompleto (falta " + need + ")")
    with open(os.path.join(dest, "programa/VERSION")) as f:
        return f.read().strip()


def copy_rootfs(src, root="/", backup=None):
    """Copia rootfs/ sobre el sistema. Devuelve los servicios nuevos (que no existían antes)."""
    new_units = []
    if not os.path.isdir(src):
        return new_units
    for dirpath, _dirs, files in os.walk(src):
        for fn in files:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, src)
            if rel.startswith(KEEP):
                continue
            dst = os.path.join(root, rel)
            existed = os.path.lexists(dst)
            if existed and backup:
                b = os.path.join(backup, rel)
                os.makedirs(os.path.dirname(b), exist_ok=True)
                shutil.copy2(dst, b, follow_symlinks=False)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = dst + ".rp-nuevo"
            shutil.copy2(full, tmp, follow_symlinks=False)
            os.replace(tmp, dst)
            if not existed and rel.startswith("etc/systemd/system/") and rel.endswith((".service", ".timer")):
                new_units.append(fn)
    return new_units


def swap_program(newdir, opt=OPT, prev=PREV):
    """Pone el programa nuevo en /opt/midistudio y guarda el actual en /opt/midistudio.anterior."""
    shutil.rmtree(prev, ignore_errors=True)
    staged = opt + ".nuevo"
    shutil.rmtree(staged, ignore_errors=True)
    shutil.copytree(newdir, staged, symlinks=True)
    if os.path.isdir(opt):
        os.rename(opt, prev)
    os.rename(staged, opt)


def restore_previous(opt=OPT, prev=PREV, root="/"):
    """Vuelve a la versión guardada (programa y archivos del sistema que se habían cambiado)."""
    if not os.path.isfile(os.path.join(prev, "VERSION")):
        raise RuntimeError("No hay una versión anterior guardada")
    back = os.path.join(prev, ".rootfs-anterior")
    if os.path.isdir(back):
        copy_rootfs(back, root)
        shutil.rmtree(back, ignore_errors=True)
    tmp = opt + ".cambio"
    shutil.rmtree(tmp, ignore_errors=True)
    os.rename(opt, tmp)
    os.rename(prev, opt)
    os.rename(tmp, prev)
    return installed_version(opt)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _run(cmd):
    log.info("Actualizar: %s", " ".join(cmd))
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1800)


class Updater:
    def __init__(self, restart=None):
        self.state = {"running": False, "step": "", "pct": 0, "error": None, "done": False}
        self.lock = threading.Lock()
        self.restart = restart or (lambda: _run(["systemctl", "--no-block", "restart", "midistudio.service"]))
        self.last_check = None

    def view(self):
        prev = installed_version(PREV) if os.path.isfile(os.path.join(PREV, "VERSION")) else None
        return {**self.state, "instalada": installed_version(), "anterior": prev, "ultima": self.last_check}

    def check(self):
        info = latest()
        if info:
            info["nueva"] = vtuple(info["version"]) > vtuple(installed_version())
        self.last_check = info
        return info

    def _set(self, **kw):
        self.state.update(kw)
        if kw.get("step"):
            log.info("Actualizar: %s", kw["step"])

    def start(self, url=None, sha_url=None, local=None):
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Ya hay una actualización en curso")
        self.state = {"running": True, "step": "Empezando", "pct": 0, "error": None, "done": False}
        threading.Thread(target=self._thread, args=(url, sha_url, local), daemon=True, name="actualizar").start()

    def _thread(self, url, sha_url, local):
        try:
            self._install(url, sha_url, local)
            self._set(step="Listo: el programa se reinicia en unos segundos", pct=100, done=True)
            threading.Timer(2.0, self.restart).start()
        except Exception as e:
            log.exception("Actualizar")
            self._set(error=str(e), step="Error")
        finally:
            self.state["running"] = False
            self.lock.release()

    def _download(self, url, dest):
        req = urllib.request.Request(url, headers={"User-Agent": "rp-midi-studio"})
        with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got = 0
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if total:
                    self._set(pct=int(got * 60 / total))

    def _install(self, url, sha_url, local):
        os.makedirs(WORK, exist_ok=True)
        pkg = local
        if not pkg:
            if not url:
                info = self.check()
                if not info:
                    raise RuntimeError("No encontré ninguna versión publicada (¿la RP tiene internet?)")
                url, sha_url = info["url"], info.get("sha_url")
            pkg = os.path.join(WORK, "paquete.tar.gz")
            self._set(step="Descargando el programa nuevo")
            self._download(url, pkg)
            if sha_url:
                sfile = os.path.join(WORK, "paquete.sha256")
                self._download(sha_url, sfile)
                with open(sfile) as f:
                    want = f.read().split()[0].lower()
                if sha256(pkg) != want:
                    raise RuntimeError("La descarga llegó dañada (no coincide la suma de comprobación); prueba otra vez")
        self._set(step="Revisando el paquete", pct=62)
        tree = os.path.join(WORK, "paquete")
        version = unpack(pkg, tree)
        self.state["version"] = version
        need = os.path.join(tree, "paquetes.txt")
        if os.path.isfile(need):
            with open(need) as f:
                pk = [p for p in f.read().split() if re.match(r"^[a-z0-9][a-z0-9+.-]+$", p)]
            missing = [p for p in pk if _run(["dpkg", "-s", p]).returncode != 0]
            if missing:
                self._set(step="Instalando paquetes del sistema: " + " ".join(missing), pct=70)
                _run(["apt-get", "update"])
                r = _run(["apt-get", "install", "-y", "--no-install-recommends", *missing])
                if r.returncode != 0:
                    raise RuntimeError("No se pudieron instalar los paquetes: " + " ".join(missing))
        self._set(step="Cambiando el programa", pct=85)
        swap_program(os.path.join(tree, "programa"))
        self._set(step="Actualizando los servicios", pct=92)
        new_units = copy_rootfs(os.path.join(tree, "rootfs"), "/", backup=os.path.join(PREV, ".rootfs-anterior"))
        _run(["systemctl", "daemon-reload"])
        for u in new_units:
            if u != "rp-resize.service":
                _run(["systemctl", "enable", u])
        _run(["sync"])
        shutil.rmtree(WORK, ignore_errors=True)

    def rollback(self):
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Hay una actualización en curso")
        try:
            v = restore_previous()
            _run(["systemctl", "daemon-reload"])
        finally:
            self.lock.release()
        threading.Timer(2.0, self.restart).start()
        return v
