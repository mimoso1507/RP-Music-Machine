"""Archivos de la RP: estilos, SoundFonts, MIDI y audio, y la carpeta de la microSD que se ve desde la PC.

Los archivos viven en /var/lib/midistudio (partición de Linux, que Windows no ve). Para poder meter y sacar
archivos con la microSD en la PC se usa una carpeta en la partición de arranque (la que Windows sí ve):
RP-MIDI/estilos, RP-MIDI/soundfonts, RP-MIDI/midi y RP-MIDI/audio. «Traer de la microSD» copia lo nuevo
hacia la RP y «Enviar a la microSD» copia lo de la RP hacia allá.
"""
import logging
import os
import re
import shutil
import subprocess

from .config import DATA_DIR, SF_DIR, STYLE_DIR

log = logging.getLogger(__name__)

SD_DIR = os.environ.get("MIDISTUDIO_SD_DIR", "/boot/firmware/RP-MIDI")

# nombre -> (carpeta en la RP, extensiones, carpeta en la microSD)
KINDS = {
    "estilos": (STYLE_DIR, (".sty", ".prs", ".sst")),
    "soundfonts": (SF_DIR, (".sf2", ".sf3")),
    "midi": (os.path.join(DATA_DIR, "midi"), (".mid", ".midi")),
    "audio": (os.path.join(DATA_DIR, "audio"), (".mp3", ".wav")),
}


def clean_name(name):
    return re.sub(r"[^A-Za-z0-9._ ()-]+", "_", os.path.basename(name or "")).strip(". ")


def kind_dir(kind):
    return KINDS[kind][0]


def allowed(kind, name):
    return name.lower().endswith(KINDS[kind][1])


def list_files(kind, base=None):
    base = base or kind_dir(kind)
    out = []
    if os.path.isdir(base):
        for f in sorted(os.listdir(base), key=str.lower):
            p = os.path.join(base, f)
            if os.path.isfile(p) and allowed(kind, f):
                out.append({"name": f, "mb": round(os.path.getsize(p) / 1048576, 2)})
    return out


def path_of(kind, name):
    """Ruta segura de un archivo de la RP, o None."""
    base = os.path.normpath(kind_dir(kind))
    p = os.path.normpath(os.path.join(base, name))
    return p if p.startswith(base + os.sep) and os.path.isfile(p) else None


def sd_available():
    return os.path.isdir(os.path.dirname(SD_DIR)) and os.access(os.path.dirname(SD_DIR), os.W_OK)


def ensure_sd_dirs():
    if not sd_available():
        return False
    for k in KINDS:
        os.makedirs(os.path.join(SD_DIR, k), exist_ok=True)
    return True


def _copy_new(src_dir, dst_dir, kind):
    os.makedirs(dst_dir, exist_ok=True)
    n = 0
    for f in os.listdir(src_dir) if os.path.isdir(src_dir) else []:
        s = os.path.join(src_dir, f)
        if not os.path.isfile(s) or not allowed(kind, f):
            continue
        d = os.path.join(dst_dir, clean_name(f) or f)
        if os.path.isfile(d) and os.path.getsize(d) == os.path.getsize(s):
            continue
        tmp = d + ".part"
        shutil.copyfile(s, tmp)
        os.replace(tmp, d)
        n += 1
    return n


def sync(direction):
    """«in»: de la microSD a la RP. «out»: de la RP a la microSD. Devuelve cuántos archivos se copiaron."""
    if direction == "out" and not ensure_sd_dirs():
        return None
    if direction == "in" and not os.path.isdir(SD_DIR):
        return 0 if sd_available() and ensure_sd_dirs() else None
    total = 0
    for kind, (local, _ext) in KINDS.items():
        sd = os.path.join(SD_DIR, kind)
        try:
            total += _copy_new(sd, local, kind) if direction == "in" else _copy_new(local, sd, kind)
        except OSError:
            log.exception("No se pudo copiar %s", kind)
    return total


def convert_mp3(name):
    """Convierte un .mp3 de la carpeta audio a .wav (44,1 kHz estéreo) para usarlo en el Sampler. Devuelve el nombre
    del .wav, o None si no hay ffmpeg o falló."""
    p = path_of("audio", name)
    if not p or not name.lower().endswith(".mp3") or not shutil.which("ffmpeg"):
        return None
    out = p[:-4] + ".wav"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-ac", "2", "-ar", "44100", "-sample_fmt", "s16", out],
                       capture_output=True, timeout=300)
    if r.returncode != 0 or not os.path.isfile(out):
        log.warning("ffmpeg no pudo convertir %s: %s", name, r.stderr.decode(errors="replace")[:200])
        return None
    return os.path.basename(out)


# ---------------------------------------------------------------- copia de seguridad (zip)
import json  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import zipfile  # noqa: E402

from .config import DEFAULT_SF  # noqa: E402

# grupo -> (nombre, [archivos o carpetas dentro de DATA_DIR]); lo que viene de fábrica no se guarda
BACKUP_GROUPS = {
    "config": ("Ajustes, mapeos de botones, canales y los 16 presets", ["config.json"]),
    "presets": ("Presets guardados en archivo", ["presets"]),
    "estilos": ("Estilos (.sty, .prs, .sst)", ["styles"]),
    "soundfonts": ("SoundFonts que subiste (.sf2, .sf3)", ["soundfonts"]),
    "midi": ("Archivos MIDI (.mid, .midi)", ["midi"]),
    "audio": ("Audio (.wav, .mp3)", ["audio"]),
    "grabaciones": ("Proyectos del Multipistas (y tomas del Grabador viejo)", ["multipistas", "recordings"]),
    "loops": ("Looper guardado y pistas exportadas", ["loops"]),
    "kits": ("Kits del Sampler", ["kits"]),
}
BIG_GROUPS = ("soundfonts", "audio", "grabaciones")


def _group_files(group):
    out = []
    for rel in BACKUP_GROUPS[group][1]:
        p = os.path.join(DATA_DIR, rel)
        if os.path.isfile(p):
            out.append((p, rel))
        elif os.path.isdir(p):
            for root, _d, fs in os.walk(p):
                for f in fs:
                    fp = os.path.join(root, f)
                    r = os.path.relpath(fp, DATA_DIR)
                    if group == "soundfonts" and f == DEFAULT_SF:
                        continue                     # el SoundFont de fábrica no se copia
                    if f.endswith(".part"):
                        continue
                    out.append((fp, r))
    return out


def backup_info():
    info = []
    for g, (label, _p) in BACKUP_GROUPS.items():
        fs = _group_files(g)
        info.append({"id": g, "label": label, "files": len(fs),
                     "mb": round(sum(os.path.getsize(p) for p, _r in fs) / 1048576, 2)})
    return info


def make_backup(groups, dest=None):
    """Crea el .zip con los grupos pedidos y devuelve su ruta."""
    groups = [g for g in groups if g in BACKUP_GROUPS]
    if dest is None:
        fd, dest = tempfile.mkstemp(suffix=".zip", dir=os.environ.get("TMPDIR") or None)
        os.close(fd)
    tmp = dest + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("copia.json", json.dumps({"app": "rp-midi-studio", "creada": time.strftime("%Y-%m-%d %H:%M:%S"),
                                             "grupos": groups}))
        for g in groups:
            for p, rel in _group_files(g):
                z.write(p, rel, compress_type=zipfile.ZIP_STORED if g in BIG_GROUPS else zipfile.ZIP_DEFLATED)
    os.replace(tmp, dest)
    return dest


def _allowed_member(name):
    top = name.replace("\\", "/").split("/")[0]
    tops = {rel.split("/")[0] for _l, rels in BACKUP_GROUPS.values() for rel in rels}
    n = os.path.normpath(name)
    return name == "copia.json" or (top in tops and not n.startswith("..") and not os.path.isabs(n))


def _group_of(name):
    top = name.replace("\\", "/").split("/")[0]
    for g, (_l, rels) in BACKUP_GROUPS.items():
        if top in {r.split("/")[0] for r in rels}:
            return g
    return None


def _open_backup(path):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ValueError("No es un archivo .zip válido")
    if "copia.json" not in z.namelist():
        z.close()
        raise ValueError("Este .zip no es una copia de la RP")
    return z


def inspect_backup(path):
    """Qué trae el .zip: {grupo: cantidad de archivos}."""
    with _open_backup(path) as z:
        out = {}
        for n in z.namelist():
            if n.endswith("/") or n == "copia.json" or not _allowed_member(n):
                continue
            g = _group_of(n)
            if g:
                out[g] = out.get(g, 0) + 1
        return out


def restore_backup(path, groups=None):
    """Restaura los grupos pedidos (todos si no se dice). Devuelve los grupos restaurados."""
    done = set()
    with _open_backup(path) as z:
        for n in z.namelist():
            if n.endswith("/") or n == "copia.json" or not _allowed_member(n):
                continue
            g = _group_of(n)
            if not g or (groups is not None and g not in groups):
                continue
            dest = os.path.normpath(os.path.join(DATA_DIR, n))
            if not dest.startswith(os.path.normpath(DATA_DIR) + os.sep):
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(n) as src, open(dest + ".part", "wb") as out:
                shutil.copyfileobj(src, out)
            os.replace(dest + ".part", dest)
            done.add(g)
    return sorted(done)
