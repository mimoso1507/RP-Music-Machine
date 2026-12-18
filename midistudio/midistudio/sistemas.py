"""Multiarranque (fase 2): varios sistemas en la misma microSD.

La microSD queda así (MBR):
  p1  bootfs (FAT)        arranque de RP MIDI Studio + carpeta RP-SISTEMAS (registro y archivos del selector)
  p2  rootfs (ext4)       RP MIDI Studio (32 GB)
  p3  extendida           el resto de la tarjeta
  p5… lógicas             cada sistema que se instala: su arranque (FAT) y sus datos (ext4)

El firmware de la Pi siempre arranca p1. El selector (selector.py) corre al principio del arranque de
RP MIDI Studio: si el último sistema elegido es otro, reinicia directo a la partición de arranque de ese
sistema («reboot N», como NOOBS y PINN). Con el botón (GPIO3) apretado al encender aparece el menú.

Los sistemas se instalan desde la web (Ajustes → Sistemas): se baja la imagen oficial (lista de Raspberry Pi
Imager) o se usa un archivo .img / .img.gz / .img.xz / .zip puesto en la microSD (bootfs/RP-MIDI/sistemas),
en una memoria USB o subido por la web. Nunca se reflashea la tarjeta entera.
"""
import glob
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request

log = logging.getLogger("sistemas")

BOOT = "/boot/firmware"
DIR = os.path.join(BOOT, "RP-SISTEMAS")
REG = os.path.join(DIR, "sistemas.json")
MENU_FLAG = os.path.join(DIR, "menu")
IMG_DIRS = [os.path.join(BOOT, "RP-MIDI", "sistemas"), "/var/lib/midistudio/sistemas", "/media"]
WORK = "/var/lib/midistudio/sistemas-tmp"
AUTO_DIR = "/var/lib/midistudio/sistemas/auto"     # imagen «todo junto»: se instalan solas al primer arranque
IMAGER_LIST = "https://downloads.raspberrypi.com/os_list_imagingutility_v4.json"
GB = 1024 ** 3

# Qué se instala y cómo se reconoce en la lista de Raspberry Pi Imager (dispositivos de la familia Pi 3,
# que es la de la Zero 2 W). «datos» = tamaño de la partición de datos en GB (tamaño fijo desde la 0.26.0:
# Batocera ya no se lleva «el resto», así queda espacio para instalar o reinstalar otro después).
SYSTEMS = {
    "midistudio": {"name": "RP MIDI Studio", "builtin": True},
    "escritorio": {"name": "Escritorio (Raspberry Pi OS con escritorio)", "datos": 32, "order": 1,
                   "match": [r"raspberry pi os \(64-bit\)", r"raspberry pi os \(legacy, 64-bit\)"],
                   "exclude": r"lite|full", "kind": "raspios"},
    "kodi": {"name": "Kodi (LibreELEC): radio, música, YouTube y videos", "datos": 16, "order": 2,
             "match": [r"libreelec"], "kind": "libreelec"},
    "batocera": {"name": "Batocera (juegos)", "datos": 120, "order": 3,
                 "match": [r"batocera"], "kind": "batocera"},
}
PI3_DEVICES = ("pi3-64bit", "pi3-32bit", "pi2-32bit")


# --- registro ------------------------------------------------------------------------------
def load_reg(path=REG):
    try:
        with open(path) as f:
            reg = json.load(f)
    except (OSError, ValueError):
        reg = {}
    reg.setdefault("sistemas", {"midistudio": {"boot": 1}})
    reg.setdefault("ultimo", "midistudio")
    return reg


def save_reg(reg, path=REG):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(reg, f, indent=1)
    os.replace(tmp, path)
    os.sync()


def set_last(name, path=REG):
    reg = load_reg(path)
    if name in reg["sistemas"]:
        reg["ultimo"] = name
        save_reg(reg, path)


def request_menu():
    os.makedirs(DIR, exist_ok=True)
    open(MENU_FLAG, "w").close()
    os.sync()


# --- discos y particiones ------------------------------------------------------------------
def sh(*cmd, timeout=600, check=True, input=None):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=input)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)}: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout


def root_disk():
    """/dev/mmcblk0 (el disco donde está la raíz)."""
    src = sh("findmnt", "-no", "SOURCE", "/").strip()
    m = re.match(r"(/dev/mmcblk\d+|/dev/sd[a-z]+|/dev/nvme\d+n\d+)", src)
    return m.group(1) if m else "/dev/mmcblk0"


def part_dev(disk, n):
    return f"{disk}p{n}" if disk[-1].isdigit() else f"{disk}{n}"


def table(disk=None):
    disk = disk or root_disk()
    return json.loads(sh("sfdisk", "-J", disk))["partitiontable"]


def free_layout(pt):
    """(sector de inicio libre, último sector usable, hay extendida, número de la siguiente lógica)."""
    parts = pt["partitions"]
    ssz = pt.get("sectorsize", 512)
    # sfdisk -J solo trae «lastlba» en tablas GPT; en MBR (la de la microSD) no viene y hay que medir el disco.
    # Antes quedaba en 0: «Falta espacio … quedan 0 MB» con la tarjeta vacía (0.25.0).
    total = pt.get("lastlba") or (disk_size(pt.get("device")) // ssz - 1)
    nums = [int(re.search(r"(\d+)$", p["node"]).group(1)) for p in parts]
    ext = next((p for p in parts if p.get("type") in ("5", "f", "85")), None)
    logical = [p for p, n in zip(parts, nums) if n >= 5]
    if ext:
        end = ext["start"] + ext["size"] - 1
        start = max([p["start"] + p["size"] for p in logical] + [ext["start"]])
    else:
        end = total
        start = max(p["start"] + p["size"] for p in parts)
    nxt = max([n for n in nums if n >= 5] + [4]) + 1
    return start, end, bool(ext), nxt, ssz


def free_bytes(pt=None):
    try:
        pt = pt or table()
        start, end, _, _, ssz = free_layout(pt)
        return max(0, (end - start - 2048 * 2) * ssz)
    except Exception:
        return 0


def disk_size(disk=None):
    try:
        return int(sh("blockdev", "--getsize64", disk or root_disk()).strip())
    except Exception:
        return 0


# microSD chica (menos de 200 GB, p. ej. 128 GB): RP MIDI Studio y Escritorio 16 GB, Kodi 8 GB, Batocera 60 GB
# (sobran unos 16 GB). Tarjeta grande: 32/32/16 y Batocera 120 GB.
SMALL_CARD = 200 * 1000 ** 3
SMALL_GB = {"midistudio": 16, "escritorio": 16, "kodi": 8, "batocera": 60}
LARGE_GB = {"midistudio": 32}
# 0.28.0: por defecto el reparto es proporcional a la microSD: RP MIDI Studio se queda con esta parte
# (la calcula rp-resize con la misma cuenta) y Batocera con lo que sobra (lo recorta lo que de verdad queda libre).
# Escritorio y Kodi siguen con su tamaño fijo. tamanos.txt manda sobre todo esto.
PARTE_RP = 0.25


def rp_gb(disk_bytes):
    """GB (GiB) de la raíz de RP MIDI Studio en la imagen «todo junto»: PARTE_RP de la microSD, mínimo 8."""
    return max(8, int(disk_bytes * PARTE_RP) // GB)


# tamanos.txt en la unidad «bootfs»: se edita en la PC justo después de quemar, antes del primer arranque.
# Líneas «nombre=GB» (midistudio, escritorio, kodi, batocera). Si un sistema no aparece, va el tamaño automático.
# «nombre=no» = ese sistema no se instala solo al primer arranque (su imagen se guarda para después).
TAMANOS = os.path.join(BOOT, "tamanos.txt")
NO_INSTALAR = ("no", "0", "nada", "sin")


def leer_no_instalar(path=None):
    """Sistemas marcados «=no» en tamanos.txt."""
    out = set()
    try:
        with open(path or TAMANOS, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if "=" not in line:
                    continue
                k, v = (x.strip().lower() for x in line.split("=", 1))
                if k in SYSTEMS and not SYSTEMS[k].get("builtin") and v in NO_INSTALAR:
                    out.add(k)
    except OSError:
        pass
    return out


def leer_tamanos(path=None):
    out = {}
    try:
        with open(path or TAMANOS, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if "=" not in line:
                    continue
                k, v = (x.strip().lower() for x in line.split("=", 1))
                v = v.replace("gb", "").strip()
                if k in SMALL_GB and v.isdigit() and 4 <= int(v) <= 1024:
                    out[k] = int(v)
    except OSError:
        pass
    return out


def otros_previstos():
    """Escritorio y Kodi que ya están instalados o que se van a instalar solos (y no dicen «=no»)."""
    try:
        reg = load_reg()["sistemas"]
    except Exception:
        reg = {}
    pend = {n for n, _ in auto_pending()} - leer_no_instalar()
    return [k for k in ("escritorio", "kodi") if k in reg or k in pend]


def datos_gb(name, disk_bytes=None, tamanos=None):
    """Tamaño (GB) de la partición de datos de un sistema según el tamaño de la microSD. None = el resto."""
    base = SYSTEMS[name].get("datos")
    if base is None:
        return None
    pedido = (leer_tamanos() if tamanos is None else tamanos).get(name)
    if pedido:
        return pedido
    size = disk_size() if disk_bytes is None else disk_bytes
    if name == "batocera" and size:
        # Proporcional: todo lo que no es de RP MIDI Studio ni de los otros sistemas de tamaño fijo
        t = leer_tamanos() if tamanos is None else tamanos
        otros = sum(t.get(k) or datos_gb(k, size, t) for k in otros_previstos())
        rp = t.get("midistudio") or rp_gb(size)
        return max(8, size // GB - rp - otros - 2)
    if size and size < SMALL_CARD:
        return SMALL_GB.get(name, base)
    return base


def reserved_for_others(reg, name, disk_bytes=None):
    """Bytes que hay que dejar libres para los sistemas que faltan (al dar «el resto» a uno)."""
    return sum(datos_gb(k, disk_bytes) * GB + 600 * 1024 ** 2 for k in SYSTEMS
               if not SYSTEMS[k].get("builtin") and k != name and k not in reg["sistemas"] and datos_gb(k, disk_bytes))


def add_logical(disk, size_bytes, ptype, align=2048):
    """Crea una partición lógica al final del espacio libre (y la extendida si no existe). Devuelve su número."""
    pt = table(disk)
    start, end, has_ext, nxt, ssz = free_layout(pt)
    if not has_ext:
        ext_start = ((start + align - 1) // align) * align
        sh("sfdisk", "--no-reread", "--no-tell-kernel", "-a", disk, input=f"start={ext_start}, type=5\n")
        pt = table(disk)
        start, end, has_ext, nxt, ssz = free_layout(pt)
    first = ((start + align) // align) * align                     # deja sitio al EBR
    sectors = min(size_bytes // ssz, end - first + 1) if size_bytes else end - first + 1
    sectors = (sectors // align) * align
    if sectors < align * 64:
        raise RuntimeError("No queda espacio libre en la microSD")
    sh("sfdisk", "--no-reread", "--no-tell-kernel", "-a", disk, input=f"start={first}, size={sectors}, type={ptype}\n")
    sh("partx", "-a", disk, check=False)
    sh("partx", "-u", disk, check=False)
    time.sleep(1)
    num = free_layout(table(disk))[3] - 1
    if not os.path.exists(part_dev(disk, num)):
        sh("partprobe", disk, check=False)
        time.sleep(2)
    return num


def disk_id(disk):
    out = sh("sfdisk", "--disk-id", disk).strip()
    return out.lower().replace("0x", "")


def partuuid(disk, n):
    return f"{disk_id(disk)}-{n:02d}"


# --- imágenes --------------------------------------------------------------------------------
def local_images():
    out = []
    for d in IMG_DIRS:
        for f in glob.glob(os.path.join(d, "**", "*"), recursive=True):
            if re.search(r"\.(img|img\.gz|img\.xz|zip)$", f, re.I) and os.path.isfile(f):
                out.append({"path": f, "name": os.path.basename(f), "size": os.path.getsize(f)})
    return out


def guess_system(filename):
    n = filename.lower()
    if "batocera" in n:
        return "batocera"
    if "libreelec" in n or "kodi" in n or "osmc" in n:
        return "kodi"
    if "raspios" in n or "raspberry" in n:
        return "escritorio"
    return None


def imager_find(name, url=IMAGER_LIST, opener=urllib.request.urlopen):
    """Busca la imagen oficial en la lista de Raspberry Pi Imager. Devuelve (nombre, url) o None."""
    sysdef = SYSTEMS[name]

    def get(u):
        with opener(u, timeout=30) as r:
            return json.load(r)

    def walk(items, depth=0):
        for it in items:
            label = (it.get("name") or "").lower()
            if "subitems" in it:
                yield from walk(it["subitems"], depth)
            elif "subitems_url" in it and depth < 2:
                if any(re.search(m, label) for m in sysdef["match"]) or "emulation" in label or "media" in label:
                    try:
                        yield from walk(get(it["subitems_url"]).get("os_list", []), depth + 1)
                    except Exception as e:
                        log.warning("Lista %s: %s", it["subitems_url"], e)
            elif it.get("url"):
                yield it

    for it in walk(get(url).get("os_list", [])):
        label = (it.get("name") or "").lower()
        devs = it.get("devices") or []
        if not any(re.search(m, label) for m in sysdef["match"]):
            continue
        if sysdef.get("exclude") and re.search(sysdef["exclude"], label):
            continue
        if devs and not any(d in devs for d in PI3_DEVICES):
            continue
        return it.get("name"), it["url"]
    return None


def image_parts(img):
    pt = json.loads(sh("sfdisk", "-J", img))["partitiontable"]
    ssz = pt.get("sectorsize", 512)
    return [{"start": p["start"] * ssz, "size": p["size"] * ssz, "type": p.get("type", "")} for p in pt["partitions"]]

class ImageReader:
    """Lee una imagen (.img, .img.gz, .img.xz o .zip) SIN descomprimirla al disco: la raíz de RP MIDI Studio puede ser
    chica (8 GB) y la imagen de Batocera descomprimida no cabe. Se lee de corrido, partición por partición."""
    HEAD = 1024 * 1024

    def __init__(self, path, work=WORK):
        self.path, self.proc, self.pos = path, None, 0
        low = path.lower()
        if low.endswith(".img"):
            self.f = open(path, "rb")
        else:
            if low.endswith(".zip"):
                names = sh("unzip", "-Z1", path).split()
                inner = next((n for n in names if n.lower().endswith(".img")), None)
                if not inner:
                    raise RuntimeError("El .zip no trae un .img")
                cmd = ["unzip", "-p", path, inner]
            else:
                cmd = ["xz" if low.endswith(".xz") else "gzip", "-dc", path]
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
            self.f = self.proc.stdout
        head = self._read(self.HEAD)
        if len(head) < 512:
            self.close()
            raise RuntimeError("No se pudo descomprimir la imagen")
        os.makedirs(work, exist_ok=True)
        hp = os.path.join(work, "cabecera.img")
        with open(hp, "wb") as f:
            f.write(head)
        try:
            self.parts = image_parts(hp)
        except Exception:
            self.close()
            raise RuntimeError("La imagen no trae una tabla de particiones que se entienda")
        finally:
            try:
                os.remove(hp)
            except OSError:
                pass

    def _read(self, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = self.f.read(n - len(buf))
            if not chunk:
                break
            buf += chunk
        self.pos += len(buf)
        return bytes(buf)

    def copy(self, offset, size, dst, progress=None):
        """Copia [offset, offset+size) de la imagen a dst. Solo hacia adelante."""
        if offset < self.pos:
            if self.proc:
                raise RuntimeError("Las particiones de la imagen no vienen en orden")
            self.f.seek(offset)
            self.pos = offset
        bs = 4 * 1024 * 1024
        while self.pos < offset:                       # saltar lo que hay entre particiones
            if not self._read(min(bs, offset - self.pos)):
                raise RuntimeError("No se pudo descomprimir la imagen (se acabó antes de tiempo)")
        done = 0
        with open(dst, "r+b") as fo:
            while done < size:
                chunk = self._read(min(bs, size - done))
                if not chunk:
                    break
                fo.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, size)
            fo.flush()
            os.fsync(fo.fileno())
        if done < size:
            raise RuntimeError("No se pudo descomprimir la imagen (se acabó antes de tiempo)")

    def close(self):
        try:
            self.f.close()
        except Exception:
            pass
        if self.proc:
            try:
                self.proc.kill()
                self.proc.wait(timeout=10)
            except Exception:
                pass


# --- pantalla de cada sistema: HDMI si hay, si no la pantallita ---------------------------------
ILI9341_BIN = (b"MIPI DBI" + bytes(7) + b"\x01"
               + bytes([0x01, 0x00, 0x00, 0x01, 150, 0x11, 0x00, 0x00, 0x01, 120,
                        0x3A, 0x01, 0x55, 0x36, 0x01, 0x28, 0x29, 0x00]))

TFT_CONFIG = """# RP: sin pantalla HDMI al arrancar -> todo a la pantallita de 2,8" (ILI9341 por SPI, en prueba)
dtparam=spi=on
dtoverlay=mipi-dbi-spi,spi0-0,speed=32000000
dtparam=compatible=rp-ili9341\\0panel-mipi-dbi-spi
dtparam=width=320,height=240,width-mm=58,height-mm=43
dtparam=reset-gpio=26,dc-gpio=25,backlight-gpio=12
dtoverlay=ads7846,cs=1,penirq=5,penirq_pull=2,speed=1000000,xohms=150,swapxy=1
"""


def trae_pantallita(boot_mnt):
    """Imagen ya preparada para la pantallita (Batocera arreglada «batocera-rp»): trae su propio overlay
    rp-ili9341 y decide sola entre HDMI y pantallita al arrancar. No hay que tocarle nada."""
    return os.path.exists(os.path.join(boot_mnt, "overlays", "rp-ili9341.dtbo"))


def write_display(boot_mnt, use_tft):
    """Escribe rp-pantalla.txt (incluido desde config.txt) y ajusta cmdline.txt de un sistema."""
    if trae_pantallita(boot_mnt):
        use_tft = False          # nada de video=HDMI-A-1:d ni mipi-dbi-spi: la imagen ya lo resuelve
    with open(os.path.join(boot_mnt, "rp-pantalla.txt"), "w") as f:
        f.write(TFT_CONFIG if use_tft else "# RP: hay pantalla HDMI\n")
    cl = os.path.join(boot_mnt, "cmdline.txt")
    if os.path.exists(cl):
        cmd = open(cl).read().strip()
        cmd = re.sub(r"\s*video=HDMI-A-1:d", "", cmd)
        if use_tft:
            cmd += " video=HDMI-A-1:d"
        with open(cl, "w") as f:
            f.write(cmd + "\n")


def base_config(boot_mnt):
    """Bluetooth interno apagado, botón de GPIO3 para apagar y el include de la pantalla."""
    cfg = os.path.join(boot_mnt, "config.txt")
    txt = open(cfg).read() if os.path.exists(cfg) else ""
    if "dtoverlay=rp-ili9341" in txt:
        pass                     # Batocera arreglada: ya trae disable-bt, botón de GPIO3 y su pantallita
    elif "# --- RP MIDI Studio (multiarranque) ---" not in txt:
        txt += ("\n[all]\n# --- RP MIDI Studio (multiarranque) ---\ndtoverlay=disable-bt\n"
                "dtoverlay=gpio-shutdown,gpio_pin=3,active_low=1,gpio_pull=up\ninclude rp-pantalla.txt\n")
        with open(cfg, "w") as f:
            f.write(txt)
    write_display(boot_mnt, False)


class Mount:
    def __init__(self, dev, fstype=None):
        self.dev, self.fstype = dev, fstype
        self.dir = None

    def __enter__(self):
        self.dir = f"/run/rp-sis-{os.path.basename(self.dev)}"
        os.makedirs(self.dir, exist_ok=True)
        args = ["mount"] + (["-t", self.fstype] if self.fstype else []) + [self.dev, self.dir]
        sh(*args)
        return self.dir

    def __exit__(self, *a):
        subprocess.run(["umount", self.dir])
        os.sync()


def prepare_boot(name, disk, boot_n):
    """Antes de arrancar un sistema: elige HDMI o pantallita según lo que haya conectado ahora."""
    from .hdmi import hdmi_connected
    use_tft = not hdmi_connected()
    try:
        with Mount(part_dev(disk, boot_n), "vfat") as d:
            write_display(d, use_tft)
    except Exception as e:
        log.warning("No se pudo ajustar la pantalla de %s: %s", name, e)
    return use_tft


def boot_into(name, reg=None):
    reg = reg or load_reg()
    info = reg["sistemas"].get(name)
    if not info:
        raise RuntimeError("Ese sistema no está instalado")
    reg["ultimo"] = name
    save_reg(reg)
    if name == "midistudio":
        subprocess.Popen(["systemctl", "reboot"])
        return
    prepare_boot(name, root_disk(), info["boot"])
    os.sync()
    subprocess.Popen(["systemctl", "reboot", f"--reboot-argument={info['boot']}"])


# --- instalación -------------------------------------------------------------------------------
class Installer:
    def __init__(self):
        self.state = {"running": False, "system": None, "step": "", "pct": 0, "error": None, "done": False}
        self.lock = threading.Lock()

    def view(self):
        return dict(self.state)

    def _set(self, **kw):
        self.state.update(kw)
        if kw.get("step"):
            log.info("Instalar %s: %s", self.state.get("system"), kw["step"])

    def start(self, name, source=None):
        if name not in SYSTEMS or SYSTEMS[name].get("builtin"):
            raise RuntimeError("Sistema desconocido")
        if not self.lock.acquire(blocking=False):
            raise RuntimeError("Ya hay una instalación en curso")
        self.state = {"running": True, "system": name, "step": "Empezando", "pct": 0, "error": None, "done": False}
        threading.Thread(target=self._run, args=(name, source), daemon=True, name="instalar").start()

    def _run(self, name, source):
        try:
            self._install(name, source)
            self._set(step="Listo: ya aparece en el menú de sistemas", pct=100, done=True)
        except Exception as e:
            log.exception("Instalación de %s", name)
            self._set(error=str(e), step="Error")
        finally:
            self.state["running"] = False
            shutil.rmtree(WORK, ignore_errors=True)
            self.lock.release()

    def run_sync(self, name, source):
        """Instala sin hilo propio (para la instalación automática). Devuelve True si salió bien."""
        with self.lock:
            self.state = {"running": True, "system": name, "step": "Empezando", "pct": 0, "error": None, "done": False}
            try:
                self._install(name, source)
                self._set(step="Listo", pct=100, done=True)
                return True
            except Exception as e:
                log.exception("Instalación de %s", name)
                self._set(error=str(e), step="Error")
                return False
            finally:
                self.state["running"] = False
                shutil.rmtree(WORK, ignore_errors=True)

    def _download(self, url):
        os.makedirs(WORK, exist_ok=True)
        dest = os.path.join(WORK, os.path.basename(url.split("?")[0]) or "imagen.img.xz")
        req = urllib.request.Request(url, headers={"User-Agent": "rp-midi-studio"})
        with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = r.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total:
                    self._set(pct=int(40 * done / total), step=f"Bajando {done // 1024 ** 2} de {total // 1024 ** 2} MB")
        return dest

    def _install(self, name, source):
        sysdef = SYSTEMS[name]
        reg = load_reg()
        if name in reg["sistemas"]:
            raise RuntimeError("Ya está instalado")
        disk = root_disk()
        if source:
            path = source
            if not os.path.isfile(path):
                raise RuntimeError("No encuentro el archivo de la imagen")
        else:
            self._set(step="Buscando la imagen oficial")
            found = imager_find(name)
            if not found:
                raise RuntimeError("No encontré la imagen en internet: pon el archivo en la microSD (RP-MIDI/sistemas)")
            self._set(step=f"Bajando {found[0]}")
            path = self._download(found[1])
        self._set(step="Leyendo la imagen", pct=42)
        img = ImageReader(path)
        try:
            self._install_from(name, sysdef, disk, img)
        finally:
            img.close()

    def _install_from(self, name, sysdef, disk, img):
        reg = load_reg()
        parts = sorted(img.parts, key=lambda p: p["start"])
        if len(parts) < 2:
            raise RuntimeError("La imagen no tiene las dos particiones esperadas (arranque y datos)")
        boot, data = parts[0], parts[1]
        pt = table(disk)
        hueco = find_hueco(reg, pt, boot["size"], data["size"])
        if hueco:
            self._set(step="Usando el espacio de un sistema borrado", pct=50)
            boot_n, data_n = hueco["boot"], hueco["datos"]
            reg["huecos"].remove(hueco)
            save_reg(reg)
        else:
            need = boot["size"] + data["size"] + 64 * 1024 ** 2
            free = free_bytes(pt)
            if free < need:
                raise RuntimeError(f"Falta espacio: hacen falta {need // 1024 ** 2} MB y quedan {free // 1024 ** 2} MB. "
                                   "Borra un sistema en Ajustes → Sistemas para hacer lugar.")
            dsize = disk_size(disk)
            gb = datos_gb(name, dsize)
            data_size = (gb * GB) if gb else data["size"]
            # Tamaño fijo, pero nunca más de lo que queda libre (ni menos de lo que trae la imagen)
            data_size = max(data["size"], min(data_size, free - boot["size"] - 64 * 1024 ** 2))
            self._set(step="Creando las particiones", pct=50)
            boot_n = add_logical(disk, boot["size"], "c")
            data_n = add_logical(disk, data_size, "83")
        self._set(step="Copiando el arranque", pct=55)
        img.copy(boot["start"], boot["size"], part_dev(disk, boot_n),
                   lambda d, t: self._set(pct=55 + int(10 * d / t)))
        self._set(step="Copiando el sistema (tarda varios minutos)", pct=65)
        img.copy(data["start"], data["size"], part_dev(disk, data_n),
                   lambda d, t: self._set(pct=65 + int(25 * d / t)))
        self._set(step="Ajustando", pct=92)
        dpart = part_dev(disk, data_n)
        fstype = sh("blkid", "-o", "value", "-s", "TYPE", dpart, check=False).strip()
        if fstype.startswith("ext"):
            sh("e2fsck", "-fy", dpart, check=False)
            sh("resize2fs", dpart, check=False, timeout=1800)
        self._fix(name, disk, boot_n, data_n)
        reg = load_reg()
        reg["sistemas"][name] = {"boot": boot_n, "datos": data_n, "nombre": sysdef["name"],
                                 "instalado": time.strftime("%Y-%m-%d %H:%M")}
        save_reg(reg)

    def _fix(self, name, disk, boot_n, data_n):
        kind = SYSTEMS[name]["kind"]
        with Mount(part_dev(disk, boot_n), "vfat") as b:
            base_config(b)
            cl = os.path.join(b, "cmdline.txt")
            if kind == "raspios" and os.path.exists(cl):
                # La raíz va a su partición nueva y SIN el «firstboot» de Raspberry Pi OS: cambiaría el
                # identificador de toda la microSD (y con eso el arranque de los demás sistemas).
                cmd = open(cl).read().strip()
                cmd = re.sub(r"root=\S+", f"root=PARTUUID={partuuid(disk, data_n)}", cmd)
                cmd = re.sub(r"\s*init=/usr/lib/raspberrypi-sys-mods/firstboot", "", cmd)
                cmd = re.sub(r"\s+resize\b", "", cmd)     # Trixie: agrandaría la raíz y cambiaría el disk-id
                with open(cl, "w") as f:
                    f.write(cmd + "\n")
            # LibreELEC busca sus particiones por UUID del sistema de archivos: la copia los conserva.
            if kind == "batocera" and os.path.exists(cl):
                cmd = open(cl).read().strip()
                cmd = re.sub(r"dev=\S+", f"dev={part_dev('/dev/mmcblk0', boot_n)}", cmd)
                with open(cl, "w") as f:
                    f.write(cmd + "\n")
            with open(os.path.join(b, "rp-ili9341.bin"), "wb") as f:
                f.write(ILI9341_BIN)
        if kind == "raspios":
            with Mount(part_dev(disk, data_n)) as r:
                fst = os.path.join(r, "etc", "fstab")
                if os.path.exists(fst):
                    t = open(fst).read()
                    t = re.sub(r"PARTUUID=\S+-01", f"PARTUUID={partuuid(disk, boot_n)}", t)
                    t = re.sub(r"PARTUUID=\S+-02", f"PARTUUID={partuuid(disk, data_n)}", t)
                    with open(fst, "w") as f:
                        f.write(t)
                fw = os.path.join(r, "lib", "firmware")
                os.makedirs(fw, exist_ok=True)
                with open(os.path.join(fw, "rp-ili9341.bin"), "wb") as f:
                    f.write(ILI9341_BIN)
                app = os.path.join(r, "usr", "share", "applications")
                if os.path.isdir(app):     # acceso directo «Cambiar de sistema» en el menú del escritorio
                    with open(os.path.join(app, "rp-cambiar-sistema.desktop"), "w") as f:
                        f.write("[Desktop Entry]\nType=Application\nName=Cambiar de sistema (RP)\nIcon=system-reboot\n"
                                "Exec=pkexec /usr/local/bin/rp-cambiar-sistema\nCategories=System;\n")
                    sbin = os.path.join(r, "usr", "local", "bin", "rp-cambiar-sistema")
                    os.makedirs(os.path.dirname(sbin), exist_ok=True)
                    with open(sbin, "w") as f:
                        f.write("#!/bin/sh\n# Pide el menú de sistemas de RP MIDI Studio y reinicia\n"
                                "mkdir -p /run/rp && mount /dev/mmcblk0p1 /run/rp && mkdir -p /run/rp/RP-SISTEMAS && "
                                "touch /run/rp/RP-SISTEMAS/menu && umount /run/rp; systemctl reboot\n")
                    os.chmod(sbin, 0o755)
        if kind == "libreelec":
            with Mount(part_dev(disk, data_n)) as r:
                try:                       # ya se agrandó aquí: que LibreELEC no intente agrandarla otra vez
                    os.remove(os.path.join(r, ".please_resize_me"))
                except OSError:
                    pass
                fw = os.path.join(r, ".config", "firmware")
                os.makedirs(fw, exist_ok=True)
                with open(os.path.join(fw, "rp-ili9341.bin"), "wb") as f:
                    f.write(ILI9341_BIN)
                kodi_media(r)


KODI_AUTOSTART = """#!/bin/sh
# RP MIDI Studio: la carpeta «multimedia» de Batocera (partición SHARE) se ve en Kodi como /storage/batocera.
# Las memorias y discos USB los monta LibreELEC solo, en /var/media.
(
  for i in 1 2 3 4 5 6 7 8 9 10; do
    DEV=$(blkid -L SHARE 2>/dev/null)
    [ -n "$DEV" ] && break
    sleep 1
  done
  if [ -n "$DEV" ]; then
    mkdir -p /storage/batocera
    mountpoint -q /storage/batocera || mount "$DEV" /storage/batocera
    mkdir -p /storage/batocera/multimedia/videos /storage/batocera/multimedia/musica /storage/batocera/multimedia/fotos
  fi
)
"""

KODI_SOURCES = """<sources>
  <video><default pathversion="1"></default>
    <source><name>Videos (Batocera)</name><path pathversion="1">/storage/batocera/multimedia/videos/</path><allowsharing>true</allowsharing></source>
  </video>
  <music><default pathversion="1"></default>
    <source><name>Música (Batocera)</name><path pathversion="1">/storage/batocera/multimedia/musica/</path><allowsharing>true</allowsharing></source>
  </music>
  <pictures><default pathversion="1"></default>
    <source><name>Fotos (Batocera)</name><path pathversion="1">/storage/batocera/multimedia/fotos/</path><allowsharing>true</allowsharing></source>
  </pictures>
</sources>
"""


def kodi_media(storage):
    """Kodi usa la carpeta «multimedia» de la partición de Batocera; así Kodi necesita poco espacio propio."""
    cfg = os.path.join(storage, ".config")
    os.makedirs(cfg, exist_ok=True)
    auto = os.path.join(cfg, "autostart.sh")
    old = open(auto).read() if os.path.exists(auto) else ""
    if "storage/batocera" not in old:
        with open(auto, "w") as f:
            f.write((old.rstrip() + "\n\n" if old.strip() else "") + KODI_AUTOSTART)
        os.chmod(auto, 0o755)
    src = os.path.join(storage, ".kodi", "userdata", "sources.xml")
    if not os.path.exists(src):
        os.makedirs(os.path.dirname(src), exist_ok=True)
        with open(src, "w") as f:
            f.write(KODI_SOURCES)


def auto_pending(d=None):
    """Imágenes que trae la imagen «todo junto», en el orden de instalación."""
    d = d or AUTO_DIR
    try:
        files = [os.path.join(d, f) for f in sorted(os.listdir(d))]
    except OSError:
        return []
    out = [(guess_system(os.path.basename(f)), f) for f in files if os.path.isfile(f)]
    out = [(n, f) for n, f in out if n in SYSTEMS]
    return sorted(out, key=lambda it: SYSTEMS[it[0]].get("order", 9))


AUTO_TRIES = 3          # intentos automáticos por sistema; después se instala a mano desde Ajustes → Sistemas


def _auto_tries(d=None):
    d = d or AUTO_DIR
    try:
        with open(os.path.join(d, ".intentos.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_auto_tries(tries, d=None):
    d = d or AUTO_DIR
    try:
        with open(os.path.join(d, ".intentos.json"), "w") as f:
            json.dump(tries, f)
    except OSError:
        pass


KEEP_DIR = "/var/lib/midistudio/sistemas/guardadas"   # imágenes que no elegiste: se instalan después desde la web
ELECCION = ".eleccion.json"
CHOOSE_SECONDS = 60


def auto_choice(d=None):
    """Lo que elegiste en la pantallita al primer arranque (lista de sistemas) o None si todavía no."""
    try:
        with open(os.path.join(d or AUTO_DIR, ELECCION)) as f:
            v = json.load(f)
        return [n for n in v if n in SYSTEMS] if isinstance(v, list) else None
    except (OSError, ValueError):
        return None


def save_auto_choice(names, d=None):
    try:
        with open(os.path.join(d or AUTO_DIR, ELECCION), "w") as f:
            json.dump(list(names), f)
    except OSError:
        pass


def keep_image(path, keep=None):
    """Guarda una imagen que no se va a instalar ahora (aparece en Ajustes → Sistemas para instalarla después)."""
    keep = keep or KEEP_DIR
    os.makedirs(keep, exist_ok=True)
    dest = os.path.join(keep, os.path.basename(path))
    try:
        os.replace(path, dest)
    except OSError:
        shutil.move(path, dest)
    return dest


def _cleanup_auto():
    for f in (".intentos.json", ELECCION):
        try:
            os.remove(os.path.join(AUTO_DIR, f))
        except OSError:
            pass
    try:
        os.rmdir(AUTO_DIR)
    except OSError:
        pass


def auto_install(installer, notify=lambda msg: None, ask=None):
    """Primer arranque de la imagen «todo junto».
    1) Qué se instala: «nombre=no» en bootfs/tamanos.txt lo quita; con pantallita, ask(lista, segundos) muestra las
       casillas (sin tocar nada en CHOOSE_SECONDS = todos los marcados). La elección se guarda.
    2) Lo que no elegiste se guarda en KEEP_DIR para instalarlo después desde Ajustes → Sistemas.
    3) Instala cada uno desde su archivo y lo borra. Si uno falla AUTO_TRIES veces ya no se reintenta solo."""
    pend = auto_pending()
    if not pend:
        return
    reg = load_reg()
    choice = auto_choice()
    if choice is None:
        names = [n for n, _ in pend if n not in reg["sistemas"]]
        skip = leer_no_instalar()
        default = [n for n in names if n not in skip]
        choice = default
        if ask and names:
            try:
                got = ask([(n, n in default) for n in names], CHOOSE_SECONDS)
                if got is not None:
                    choice = [n for n in got if n in names]
            except Exception:
                log.exception("Elegir sistemas en la pantallita")
        save_auto_choice(choice)
    for name, path in pend:
        if name not in choice and name not in reg["sistemas"]:
            keep_image(path)
            notify(f"{SYSTEMS[name]['name'].split(' (')[0]}: guardado para instalarlo después")
    pend = [(n, p) for n, p in auto_pending() if n in choice]
    tries = _auto_tries()
    for i, (name, path) in enumerate(pend, 1):
        if name in load_reg()["sistemas"]:
            os.remove(path)
            continue
        short = SYSTEMS[name]['name'].split(' (')[0]
        if tries.get(name, 0) >= AUTO_TRIES:
            notify(f"{short}: falló {AUTO_TRIES} veces; instálalo desde Ajustes → Sistemas")
            continue
        notify(f"Instalando {short} ({i} de {len(pend)}), no apagues")
        ok = installer.run_sync(name, path)
        if ok:
            os.remove(path)
            tries.pop(name, None)
        else:
            tries[name] = tries.get(name, 0) + 1
        _save_auto_tries(tries)
        notify(f"{short}: {'listo' if ok else 'error: ' + str(installer.state.get('error'))}")
    left = auto_pending()
    if not left or all(tries.get(n, 0) >= AUTO_TRIES for n, _ in left):
        for _, path in left:                    # los que fallaron se guardan para intentarlo a mano
            keep_image(path)
        _cleanup_auto()
        if left:
            names = ", ".join(SYSTEMS[n]["name"].split(" (")[0] for n, _ in left)
            notify(f"No se pudo instalar {names}: quedó guardado, instálalo desde Ajustes → Sistemas")
        else:
            notify("Sistemas listos. Mantén el botón al encender para elegir")


# --- borrar un sistema -------------------------------------------------------------------------
def borrar(name, disk=None):
    """Quita un sistema instalado. Si sus particiones son las últimas de la microSD se borran y el espacio vuelve a
    quedar libre; si no, quedan como «hueco» (borradas por dentro) y el próximo sistema que quepa las reutiliza.
    No se renumeran las demás particiones: los otros sistemas siguen arrancando igual."""
    if name not in SYSTEMS or SYSTEMS[name].get("builtin"):
        raise RuntimeError("Ese sistema no se puede borrar")
    reg = load_reg()
    info = reg["sistemas"].get(name)
    if not info:
        raise RuntimeError("Ese sistema no está instalado")
    disk = disk or root_disk()
    nums = sorted(n for n in (info.get("boot"), info.get("datos")) if n)
    for n in nums:
        sh("wipefs", "-a", part_dev(disk, n), check=False)
    del reg["sistemas"][name]
    if reg.get("ultimo") == name:
        reg["ultimo"] = "midistudio"
    huecos = reg.setdefault("huecos", [])
    huecos.append({"boot": info.get("boot"), "datos": info.get("datos")})
    save_reg(reg)
    _trim_tail(disk)
    return True


def _trim_tail(disk):
    """Borra de la tabla los huecos que quedaron al final (el espacio vuelve a «libre»)."""
    reg = load_reg()
    huecos = reg.get("huecos", [])
    changed = False
    while huecos:
        pt = table(disk)
        nums = [int(re.search(r"(\d+)$", p["node"]).group(1)) for p in pt["partitions"]]
        last = max(nums)
        h = next((h for h in huecos if last in (h.get("boot"), h.get("datos"))), None)
        if not h or last < 5:
            break
        for n in sorted((x for x in (h.get("boot"), h.get("datos")) if x), reverse=True):
            if n == max(int(re.search(r"(\d+)$", p["node"]).group(1)) for p in table(disk)["partitions"]):
                sh("sfdisk", "--no-reread", "--no-tell-kernel", "--delete", disk, str(n))
        huecos.remove(h)
        changed = True
    if changed:
        reg["huecos"] = huecos
        save_reg(reg)
        sh("partx", "-u", disk, check=False)


def part_bytes(pt, n):
    for p in pt["partitions"]:
        if int(re.search(r"(\d+)$", p["node"]).group(1)) == n:
            return p["size"] * pt.get("sectorsize", 512)
    return 0


def find_hueco(reg, pt, boot_size, data_size):
    """Un hueco (de un sistema borrado) donde quepan el arranque y los datos de la imagen."""
    for h in reg.get("huecos", []):
        if h.get("boot") and h.get("datos") and part_bytes(pt, h["boot"]) >= boot_size \
                and part_bytes(pt, h["datos"]) >= data_size:
            return h
    return None


def status():
    reg = load_reg()
    try:
        pt = table()
        free = free_bytes(pt)
    except Exception:
        free = 0
    dsize = disk_size()
    return {"registro": reg, "catalogo": {k: {"name": v["name"], "datos": datos_gb(k, dsize) if not v.get("builtin") else v.get("datos"),
                                              "builtin": v.get("builtin", False)}
                                          for k, v in SYSTEMS.items()},
            "libre": free, "disco": dsize, "imagenes": local_images(), "huecos": len(reg.get("huecos", []))}
