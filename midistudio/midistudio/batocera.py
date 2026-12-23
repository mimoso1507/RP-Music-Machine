"""Batocera en la misma microSD (0.31.0, versión cajón: la RP va dentro del panel de 30 teclas).

La microSD queda así (MBR, 4 particiones primarias):
  p1  bootfs (FAT)       arranque de RP MIDI Studio
  p2  rootfs (ext4)      RP MIDI Studio (la cuarta parte de la tarjeta, ver rp-resize)
  p3  BATOCERA (FAT)     sistema de Batocera (copia exacta de la partición 1 de la imagen oficial)
  p4  SHARE (ext4)       juegos y partidas de Batocera (el resto de la tarjeta)

Cómo se elige el sistema: nada va soldado a la RP. Si el panel se enciende con BATOCERA apretado, la Pico 1 se
presenta por USB como «RP-PANEL-30 Mandos»; rp-elegir-sistema lo ve apenas arranca RP MIDI Studio y reinicia directo
a la partición 3 («reboot 3», como NOOBS). Dentro de Batocera, rp-ordenes.py atiende los botones 30 y 31 del mando 1
(apagar y volver a RP MIDI Studio).

Se instala desde la web (Inicio → Batocera): se baja la imagen oficial de la lista de Raspberry Pi Imager (o se usa
un .img.xz / .img.gz de una memoria USB) y se copia partición por partición sin descomprimirla al disco. El avance se
ve en la web y en los 8 LEDs de abajo del panel (CC 115 del canal 16).
"""
import glob
import json
import logging
import os
import re
import subprocess
import threading
import time
import urllib.request

log = logging.getLogger("batocera")

BOOT = "/boot/firmware"
MARCA = os.path.join(BOOT, "rp-batocera.txt")       # «particion=3»: Batocera instalada
DIR = "/var/lib/midistudio/batocera"
DESCARGA = os.path.join(DIR, "batocera.img.xz")
DESCARGA_GZ = os.path.join(DIR, "batocera.img.gz")    # las descargas oficiales de Batocera vienen en .img.gz
DESCARGAS = (DESCARGA, DESCARGA_GZ)
# Desde dic. 2026 la lista de Raspberry Pi Imager trae «Batocera.linux» VACÍA: se baja de sus servidores oficiales
BATOCERA_WEB = ("https://updates.batocera.org/bcm2837/stable/last/",
                "https://mirrors.o2switch.fr/batocera/bcm2837/stable/last/")
ESTADO = os.path.join(DIR, "estado.json")
IMAGER_LIST = "https://downloads.raspberrypi.com/os_list_imagingutility_v4.json"
PI3_DEVICES = ("pi3-64bit", "pi3-32bit")
GB = 1024 ** 3
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "batocera_rp")
MIN_SHARE = 4 * GB
SIN_AVANCE_S = 180                                  # tanto tiempo sin avanzar = «parece trabada»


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


def table(disk):
    return json.loads(sh("sfdisk", "-J", disk))["partitiontable"]


def disk_sectors(disk):
    return int(sh("blockdev", "--getsz", disk).strip())


def particion(path=MARCA):
    """Número de la partición de arranque de Batocera, o None si no está instalada."""
    try:
        m = re.search(r"particion\s*=\s*(\d+)", open(path).read())
        return int(m.group(1)) if m else None
    except OSError:
        return None


def instalada():
    return particion() is not None


def arrancar():
    """Reinicia directo en Batocera (la próxima vez que se encienda sin BATOCERA vuelve RP MIDI Studio)."""
    n = particion()
    if not n:
        raise RuntimeError("Batocera no está instalada")
    os.sync()
    subprocess.Popen(["systemctl", "reboot", f"--reboot-argument={n}"])


# --- de dónde sale la imagen -------------------------------------------------------------------
def imager_find(url=IMAGER_LIST, opener=urllib.request.urlopen):
    """Busca Batocera para la familia Pi 3 (la de la Zero 2 W) en la lista de Raspberry Pi Imager: (nombre, url)."""
    def get(u):
        with opener(u, timeout=30) as r:
            return json.load(r)

    def walk(items, depth=0):
        for it in items:
            label = (it.get("name") or "").lower()
            if "subitems" in it:
                yield from walk(it["subitems"], depth)
            elif "subitems_url" in it and depth < 2:
                if "batocera" in label or "emulation" in label or "gam" in label:
                    try:
                        yield from walk(get(it["subitems_url"]).get("os_list", []), depth + 1)
                    except Exception as e:
                        log.warning("Lista %s: %s", it["subitems_url"], e)
            elif it.get("url"):
                yield it

    for it in walk(get(url).get("os_list", [])):
        label = (it.get("name") or "").lower()
        devs = it.get("devices") or []
        if "batocera" not in label:
            continue
        if devs and not any(d in devs for d in PI3_DEVICES):
            continue
        return it.get("name"), it["url"]
    return None


def web_find(bases=BATOCERA_WEB, opener=urllib.request.urlopen):
    """Busca la última Batocera estable para Pi 3 / Zero 2 W (bcm2837) en las páginas de descarga de Batocera."""
    for base in bases:
        try:
            with opener(base, timeout=30) as r:
                html = r.read().decode("utf-8", "replace")
        except Exception as e:
            log.warning("Batocera en %s: %s", base, e)
            continue
        m = re.findall(r'href="([^"]*batocera-bcm2837[^"]*\.img\.(?:gz|xz))"', html)
        if m:
            u = m[-1]
            return os.path.basename(u).split(".img")[0], (u if u.startswith("http") else base + u.lstrip("./"))
    return None


USB_MNT = "/media/rp-usb"
USB_FS = ("vfat", "exfat", "ntfs", "ext4", "ext3", "ext2")


def montar_usb(runner=None, base=USB_MNT):
    """0.31.2: nada montaba las memorias USB, así que «Instalar desde USB» nunca las veía. Monta (solo lectura) las
    particiones de memorias USB que no estén montadas, en /media/rp-usb/<nombre>. Devuelve las carpetas montadas."""
    runner = runner or (lambda *c: sh(*c, timeout=60))
    try:
        data = json.loads(runner("lsblk", "-J", "-p", "-o", "NAME,FSTYPE,MOUNTPOINT,TRAN"))
    except Exception as e:
        log.warning("lsblk: %s", e)
        return []
    out = []

    def walk(devs, usb):
        for d in devs or []:
            es_usb = usb or (d.get("tran") or "") == "usb"
            fs, mp = (d.get("fstype") or "").lower(), d.get("mountpoint")
            if es_usb and fs in USB_FS:
                if mp:
                    out.append(mp)
                else:
                    dst = os.path.join(base, os.path.basename(d["name"]))
                    try:
                        os.makedirs(dst, exist_ok=True)
                        runner("mount", "-o", "ro", d["name"], dst)
                        out.append(dst)
                    except Exception as e:
                        log.warning("No se pudo montar %s: %s", d["name"], e)
            walk(d.get("children"), es_usb)
    walk(data.get("blockdevices"), False)
    return out


def imagenes_usb(montar=montar_usb):
    """Imágenes de Batocera en memorias USB o en la carpeta de arranque (RP-MIDI/)."""
    try:
        montar()
    except Exception:
        log.exception("Memorias USB")
    out = []
    for pat in ("/media/**/*", "/mnt/**/*", os.path.join(BOOT, "RP-MIDI", "*"), os.path.join(DIR, "*")):
        for f in glob.glob(pat, recursive=True):
            n = os.path.basename(f).lower()
            if "batocera" in n and re.search(r"\.img(\.xz|\.gz)?$", n) and os.path.isfile(f):
                if f not in DESCARGAS or os.path.getsize(f) > 100 * 1024 * 1024:
                    out.append(f)
    return out


# --- lectura de la imagen sin descomprimirla al disco --------------------------------------------
def image_parts(path):
    pt = json.loads(sh("sfdisk", "-J", path))["partitiontable"]
    ssz = pt.get("sectorsize", 512)
    return [{"start": p["start"] * ssz, "size": p["size"] * ssz, "type": p.get("type", "")} for p in pt["partitions"]]


class ImageReader:
    """Lee una imagen (.img, .img.gz o .img.xz) de corrido, partición por partición."""
    HEAD = 1024 * 1024

    def __init__(self, path, work=DIR):
        self.path, self.proc, self.pos = path, None, 0
        low = path.lower()
        if low.endswith(".img"):
            self.f = open(path, "rb")
        else:
            cmd = ["xz" if low.endswith(".xz") else "gzip", "-dc", path]
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
            self.f = self.proc.stdout
        head = self._read(self.HEAD)
        if len(head) < 512:
            self.close()
            raise RuntimeError("No se pudo descomprimir la imagen (¿archivo incompleto?)")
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
        while self.pos < offset:
            if not self._read(min(bs, offset - self.pos)):
                raise RuntimeError("La imagen se acabó antes de tiempo (¿descarga incompleta?)")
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
            raise RuntimeError("La imagen se acabó antes de tiempo (¿descarga incompleta?)")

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


# --- particiones ---------------------------------------------------------------------------------
def plan_particiones(pt, total_sectors, boot_bytes, align=2048, reinstalar=False):
    """Dónde van p3 (BATOCERA, del tamaño exacto de la imagen) y p4 (SHARE, el resto). Devuelve
    [(número, inicio, sectores, tipo), ...] o lanza RuntimeError con el motivo, en palabras.
    Con reinstalar=True, las p3/p4 de una Batocera anterior no cuentan (se borran antes de crear las nuevas)."""
    ssz = pt.get("sectorsize", 512)
    parts = pt["partitions"]
    num = lambda p: int(re.search(r"(\d+)$", p["node"]).group(1))  # noqa: E731
    if reinstalar:
        parts = [p for p in parts if num(p) not in (3, 4)]
    nums = sorted(num(p) for p in parts)
    if nums != [1, 2]:
        raise RuntimeError("La microSD ya tiene otras particiones además de RP MIDI Studio (¿otro sistema?). "
                           "Quema la imagen nueva de RP MIDI Studio para empezar limpio.")
    end2 = max(p["start"] + p["size"] for p in parts)
    start3 = ((end2 + align - 1) // align) * align
    sec3 = ((boot_bytes // ssz + align - 1) // align) * align
    start4 = start3 + sec3
    last = total_sectors - 1
    sec4 = ((last - start4 + 1) // align) * align
    if sec4 * ssz < MIN_SHARE:
        libre = max(0, (last - start3) * ssz) / GB
        raise RuntimeError(f"No hay espacio: quedan {libre:.1f} GB libres y Batocera necesita al menos "
                           f"{(sec3 * ssz + MIN_SHARE) / GB:.1f} GB. Usa la imagen nueva de RP MIDI Studio "
                           "(deja espacio para Batocera) o una microSD más grande.")
    return [(3, start3, sec3, "c"), (4, start4, sec4, "83")]


BOOT_CUSTOM = "boot-custom.sh"


def preparar_arranque(mnt):
    """Deja en la partición de Batocera lo de RP MIDI Studio: rp-ordenes.py (apagar / volver con el panel) y un
    boot-custom.sh que lo arranca."""
    for name in ("rp-ordenes.py", BOOT_CUSTOM):
        src = os.path.join(ASSETS, name)
        with open(src, "rb") as f:
            data = f.read()
        with open(os.path.join(mnt, name), "wb") as f:
            f.write(data)


class Instalador:
    """Descarga e instala Batocera en un hilo. self.estado se guarda en ESTADO (se ve en la web y sobrevive a un
    reinicio de RP MIDI Studio, que entonces lo marca como interrumpido)."""

    def __init__(self, avisar_panel=None, opener=urllib.request.urlopen):
        self.avisar_panel = avisar_panel or (lambda v: None)
        self.opener = opener
        self.lock = threading.Lock()
        self.thread = None
        self.cancelar = False
        self._ultimo_led = (-1, 0.0)
        self._usb = (0.0, [])
        self.estado = self._cargar()

    # --- estado ---------------------------------------------------------------------------
    def _cargar(self):
        try:
            with open(ESTADO) as f:
                st = json.load(f)
        except (OSError, ValueError):
            st = {}
        if st.get("fase") in ("buscando", "descargando", "particiones", "copiando", "terminando"):
            st.update(fase="error", error="Se interrumpió (la RP se apagó o se reinició a la mitad). "
                                          "Vuelve a tocar «Instalar».")
        st.setdefault("fase", "lista" if instalada() else "nada")
        st.setdefault("log", [])
        return st

    def _guardar(self):
        try:
            os.makedirs(DIR, exist_ok=True)
            tmp = ESTADO + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self.estado, f)
            os.replace(tmp, ESTADO)
        except OSError:
            pass

    def _set(self, **kw):
        with self.lock:
            st = self.estado
            if "pct" in kw and kw["pct"] != st.get("pct"):
                st["t_avance"] = time.time()
            if "msg" in kw and kw["msg"] != st.get("msg"):
                st["t_avance"] = time.time()
                st["log"] = (st.get("log", []) + [time.strftime("%H:%M:%S ") + kw["msg"]])[-60:]
            st.update(kw)
            self._guardar()
        self._led(st)

    def _led(self, st):
        fase = st.get("fase")
        v = 120 if fase == "lista" else 121 if fase == "error" else int(st.get("pct", 0))
        last_v, last_t = self._ultimo_led
        if v == last_v and time.time() - last_t < 30:
            return
        self._ultimo_led = (v, time.time())
        try:
            self.avisar_panel(max(0, min(121, v)))
        except Exception:
            pass
        if v in (120, 121):             # 0.31.2: el aviso de los LEDs de abajo se apaga solo al minuto
            t = threading.Timer(60, self._led_nada, args=(v,))
            t.daemon = True
            t.start()

    def _led_nada(self, v):
        if self._ultimo_led[0] == v:
            self._ultimo_led = (127, time.time())
            try:
                self.avisar_panel(127)
            except Exception:
                pass

    def view(self):
        with self.lock:
            st = dict(self.estado)
        st["instalada"] = instalada()
        st["particion"] = particion()
        st["corriendo"] = bool(self.thread and self.thread.is_alive())
        t = st.get("t_avance")
        st["sin_avance_s"] = int(time.time() - t) if (t and st["corriendo"]) else 0
        st["trabada"] = st["sin_avance_s"] > SIN_AVANCE_S
        if time.time() - self._usb[0] > 15:
            self._usb = (time.time(), imagenes_usb())   # buscar en las memorias cada 15 s, no en cada consulta
        st["usb"] = self._usb[1]
        return st

    # --- hilo -----------------------------------------------------------------------------
    def start(self, origen=None):
        if self.thread and self.thread.is_alive():
            raise RuntimeError("Ya hay una instalación en curso")
        self.cancelar = False
        self.estado = {"fase": "buscando", "pct": 0, "msg": "Empezando", "log": [], "error": "",
                       "inicio": time.time(), "t_avance": time.time()}
        self.thread = threading.Thread(target=self._run, args=(origen,), daemon=True)
        self.thread.start()

    def stop(self):
        self.cancelar = True

    def _run(self, origen):
        try:
            path = origen
            if not path:
                path = self._descargar()
            self._instalar(path)
            if path in DESCARGAS:
                try:
                    os.remove(path)
                except OSError:
                    pass
            self._set(fase="lista", pct=100, msg="Batocera instalada. Para usarla: enciende con BATOCERA apretado.",
                      error="")
        except Exception as e:
            log.exception("Instalación de Batocera")
            self._set(fase="error", msg="Falló: " + str(e), error=str(e))

    def _check(self):
        if self.cancelar:
            raise RuntimeError("Cancelada")

    def _descargar(self):
        self._set(fase="buscando", pct=0, msg="Buscando Batocera para Raspberry Pi Zero 2 W")
        found = None
        try:
            found = imager_find(opener=self.opener)
        except Exception as e:
            log.warning("Lista de Raspberry Pi Imager: %s", e)
        if not found:
            found = web_find(opener=self.opener)
        if not found:
            raise RuntimeError("No encontré Batocera ni en la lista de Raspberry Pi Imager ni en batocera.org "
                               "(¿la RP tiene internet?)")
        name, url = found
        dest = DESCARGA_GZ if url.lower().endswith(".gz") else DESCARGA
        self._set(fase="descargando", pct=0, msg=f"Descargando {name}")
        os.makedirs(DIR, exist_ok=True)
        tmp = dest + ".part"
        with self.opener(url, timeout=60) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done, last = 0, 0.0
            while True:
                self._check()
                chunk = r.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if time.time() - last > 1:
                    last = time.time()
                    pct = int(45 * done / total) if total else 0
                    self._set(pct=pct, bajado_mb=done // (1024 * 1024), total_mb=total // (1024 * 1024))
        if total and done < total:
            raise RuntimeError(f"La descarga se cortó ({done // (1024 * 1024)} de {total // (1024 * 1024)} MB)")
        os.replace(tmp, dest)
        self._set(pct=45, msg="Descarga completa")
        return dest

    def _instalar(self, path):
        base = 45 if path in DESCARGAS else 0
        span = 100 - base - 5
        self._set(fase="particiones", pct=base, msg="Leyendo la imagen " + os.path.basename(path))
        reader = ImageReader(path)
        try:
            if len(reader.parts) < 2:
                raise RuntimeError("La imagen no parece de Batocera (no trae 2 particiones)")
            p_boot, p_share = reader.parts[0], reader.parts[1]
            disk = root_disk()
            pt = table(disk)
            nums = {int(re.search(r"(\d+)$", p["node"]).group(1)) for p in pt["partitions"]}
            reinstalar = instalada() and nums == {1, 2, 3, 4}
            plan = plan_particiones(pt, disk_sectors(disk), p_boot["size"], reinstalar=reinstalar)
            if reinstalar:
                self._set(msg="Borrando la Batocera anterior (sus juegos también)")
                os.remove(MARCA)
                sh("sfdisk", "--no-reread", "--no-tell-kernel", "--delete", disk, "4", "3")
                sh("partx", "-d", "--nr", "3:4", disk, check=False)
            self._set(msg=f"Creando particiones: BATOCERA {plan[0][2] * 512 / GB:.1f} GB y juegos "
                          f"{plan[1][2] * 512 / GB:.1f} GB")
            spec = "".join(f"start={s}, size={n}, type={t}\n" for _, s, n, t in plan)
            sh("sfdisk", "--no-reread", "--no-tell-kernel", "-a", disk, input=spec)
            sh("partx", "-a", disk, check=False)
            sh("partx", "-u", disk, check=False)
            for _ in range(20):
                if all(os.path.exists(part_dev(disk, n)) for n, *_ in plan):
                    break
                time.sleep(0.5)
            else:
                sh("partprobe", disk, check=False)
                time.sleep(2)
            total = p_boot["size"] + p_share["size"]
            hecho = [0]

            def prog(done, size, offset=0):
                self._check()
                pct = base + int(span * (offset + done) / total)
                if pct != self.estado.get("pct"):
                    self._set(pct=pct)

            self._set(fase="copiando", msg="Copiando el sistema de Batocera")
            reader.copy(p_boot["start"], p_boot["size"], part_dev(disk, 3), prog)
            hecho[0] = p_boot["size"]
            self._set(msg="Copiando la partición de juegos")
            reader.copy(p_share["start"], p_share["size"], part_dev(disk, 4),
                        lambda d, s: prog(d, s, hecho[0]))
        finally:
            reader.close()
        self._set(fase="terminando", pct=96, msg="Agrandando la partición de juegos")
        dev4 = part_dev(disk, 4)
        fstype = sh("blkid", "-o", "value", "-s", "TYPE", dev4, check=False).strip()
        if fstype.startswith("ext"):
            sh("e2fsck", "-fy", dev4, check=False, timeout=1800)
            sh("resize2fs", dev4, timeout=1800)
        self._set(pct=98, msg="Dejando listos los botones de apagar y volver")
        mnt = "/run/rp-batocera"
        os.makedirs(mnt, exist_ok=True)
        sh("mount", "-t", "vfat", part_dev(disk, 3), mnt)
        try:
            preparar_arranque(mnt)
        finally:
            subprocess.run(["umount", mnt])
        with open(MARCA, "w") as f:
            f.write("# Batocera instalada por RP MIDI Studio (no borrar)\nparticion=3\n")
        os.sync()
