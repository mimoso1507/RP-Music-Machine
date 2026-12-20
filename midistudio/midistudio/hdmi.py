"""Salida HDMI: la misma vista de la pantallita, en grande (0.21.0).

Con «screen.hdmi» en «auto» la RP mira cada 2 s si hay una pantalla conectada por HDMI
(/sys/class/drm/*HDMI*/status). Si la hay, copia la imagen de la pantallita al framebuffer /dev/fb0,
escalada y centrada. Si no hay pantalla, no hace nada: todo queda en la pantallita.
"""
import glob
import hashlib
import logging
import os
import threading
import time

log = logging.getLogger("hdmi")
MODES = {"off": "Apagada", "auto": "Automática (si hay una pantalla conectada)"}


def hdmi_connected(pattern="/sys/class/drm/card*-HDMI-A-*/status"):
    for f in glob.glob(pattern):
        try:
            if open(f).read().strip() == "connected":
                return True
        except OSError:
            pass
    return False


def fb_info(dev="fb0"):
    base = f"/sys/class/graphics/{dev}"
    try:
        w, h = (int(v) for v in open(f"{base}/virtual_size").read().strip().split(","))
        bpp = int(open(f"{base}/bits_per_pixel").read().strip())
        stride = int(open(f"{base}/stride").read().strip()) if os.path.exists(f"{base}/stride") else w * bpp // 8
        return w, h, bpp, stride
    except (OSError, ValueError):
        return None


def rgb565_le(img):
    """Imagen RGB -> RGB565 little-endian (lo que espera /dev/fb0), con numpy: rápido aun en la Zero 2 W."""
    import numpy as np
    a = np.asarray(img.convert("RGB"), dtype=np.uint16)
    v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    return v.astype("<u2").tobytes()


def frame_bytes(img, w, h, bpp, stride):
    """Imagen PIL -> bytes para el framebuffer (escalada manteniendo 4:3, centrada, fondo negro).
    0.29.0: con el HDMI en 640×480 la escala es justo ×2 y solo se duplica cada punto (casi sin procesador);
    la pantalla misma la estira a su tamaño."""
    from PIL import Image
    sw, sh = img.size
    k = min(w / sw, h / sh)
    if k >= 1 and k == int(k):
        k = int(k)
        nw, nh = sw * k, sh * k
        big = img.convert("RGB").resize((nw, nh), Image.NEAREST)
    else:
        nw, nh = max(1, int(sw * k)), max(1, int(sh * k))
        big = img.convert("RGB").resize((nw, nh), Image.NEAREST if k >= 2 else Image.BILINEAR)
    if (nw, nh) == (w, h):
        canvas = big
    else:
        canvas = Image.new("RGB", (w, h))
        canvas.paste(big, ((w - nw) // 2, (h - nh) // 2))
    if bpp == 16:
        raw = rgb565_le(canvas)
        row = w * 2
    else:
        raw = canvas.convert("RGBA").tobytes("raw", "BGRA")
        row = w * 4
    if stride == row:
        return raw
    pad = bytes(stride - row)
    return b"".join(raw[i:i + row] + pad for i in range(0, len(raw), row))


class Hdmi:
    def __init__(self, studio):
        self.s = studio
        self.connected = False
        self.last = None

    def mode(self):
        return self.s.cfg["screen"].get("hdmi", "off")

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="hdmi").start()

    def _loop(self):
        check = 0.0
        while True:
            try:
                now = time.time()
                if now - check > 2:
                    check = now
                    was = self.connected
                    self.connected = self.mode() == "auto" and hdmi_connected()
                    if self.connected and not was:
                        self._console_off()
                        self.last = None
                        log.info("Pantalla HDMI conectada: se muestra la vista en grande")
                if self.connected:
                    disp = getattr(self.s, "display", None)
                    img = getattr(disp, "last_img", None) if disp is not None and disp.ok else None
                    if img is None:
                        img = self.s.ui.render()
                    h = hashlib.md5(img.tobytes()).digest()
                    if h != self.last:
                        self._push(img)
                        self.last = h
                time.sleep(0.25)
            except Exception:
                log.exception("Error en la salida HDMI")
                time.sleep(5)

    def _console_off(self):
        for path, val in (("/sys/class/graphics/fbcon/cursor_blink", "0"),):
            try:
                open(path, "w").write(val)
            except OSError:
                pass

    def _push(self, img):
        info = fb_info()
        if not info:
            return
        data = frame_bytes(img, *info)
        with open("/dev/fb0", "r+b") as fb:
            fb.write(data)
