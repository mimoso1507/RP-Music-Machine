"""Pantalla TFT SPI 2.8" (ILI9341) con táctil XPT2046, sin librerías externas.

Cableado (BCM): MOSI 10, SCK 11, CS 8 (CE0), DC 25, RST 26, luz de fondo 12;
táctil: T_DO 9, T_CS 7 (CE1), T_IRQ 5.
"""
import hashlib
import logging
import threading
import time

log = logging.getLogger("tft")

T_R = bytes(v & 0xF8 for v in range(256))
T_GH = bytes(v >> 5 for v in range(256))
T_GL = bytes((v & 0x1C) << 3 for v in range(256))
T_BL = bytes(v >> 3 for v in range(256))


def rgb565(img):
    """Imagen PIL RGB -> bytes RGB565 (alto primero), como los pide el ILI9341."""
    r, g, b = (c.tobytes() for c in img.split())
    n = len(r)
    hi = (int.from_bytes(r.translate(T_R), "big") | int.from_bytes(g.translate(T_GH), "big")).to_bytes(n, "big")
    lo = (int.from_bytes(g.translate(T_GL), "big") | int.from_bytes(b.translate(T_BL), "big")).to_bytes(n, "big")
    out = bytearray(2 * n)
    out[0::2] = hi
    out[1::2] = lo
    return bytes(out)


def map_touch(raw_x, raw_y, t, w=320, h=240):
    """Coordenadas crudas (0-4095) -> píxeles, según la calibración."""
    rx, ry = (raw_y, raw_x) if t["swap_xy"] else (raw_x, raw_y)
    fx = (rx - t["x_min"]) / max(1, t["x_max"] - t["x_min"])
    fy = (ry - t["y_min"]) / max(1, t["y_max"] - t["y_min"])
    if t["inv_x"]:
        fx = 1 - fx
    if t["inv_y"]:
        fy = 1 - fy
    return int(max(0, min(w - 1, fx * w))), int(max(0, min(h - 1, fy * h)))


class Display:
    def __init__(self, studio):
        self.s = studio
        self.ok = False
        self.error = ""                  # por qué no arrancó (para el Diagnóstico)
        self.touch_error = ""
        self.touches = 0                 # toques en la pantallita desde que arrancó
        self.spi = None
        self.tspi = None
        self.last_hash = None
        self.touching = False
        self.bl_on = True

    def set_backlight(self, on):
        bl = getattr(self, "bl", None)
        if bl is not None:
            bl.value = 1 if on else 0
        self.bl_on = bool(on)

    def start(self):
        d = self.s.cfg["display"]
        if not d["enabled"]:
            return
        try:
            import spidev
            from gpiozero import Button, OutputDevice
            self.dc = OutputDevice(d["dc"])
            self.rst = OutputDevice(d["rst"], initial_value=True)
            self.bl = OutputDevice(self.s.cfg["panel"]["backlight_pin"], initial_value=True)
            self.spi = spidev.SpiDev()
            self.spi.open(0, 0)
            self.spi.max_speed_hz = int(d["mhz"]) * 1_000_000
            self.spi.mode = 0
            self._init_panel(d["rotation"])
            try:
                self.tspi = spidev.SpiDev()
                self.tspi.open(0, int(d["touch_cs"]))
                self.tspi.max_speed_hz = 1_500_000
                self.irq = Button(d["touch_irq"], pull_up=True)
            except Exception as e:
                log.warning("Táctil no disponible: %s", e)
                self.touch_error = str(e) or type(e).__name__
                self.tspi = None
            self.ok = True
        except Exception as e:
            log.warning("Pantalla TFT no disponible: %s", e)
            self.error = str(e) or type(e).__name__
            return
        threading.Thread(target=self._draw_loop, daemon=True, name="tft").start()
        if self.tspi:
            threading.Thread(target=self._touch_loop, daemon=True, name="touch").start()

    # --- ILI9341 -----------------------------------------------------------
    def _cmd(self, c, data=b""):
        self.dc.off()
        self.spi.writebytes([c])
        if data:
            self.dc.on()
            self.spi.writebytes(list(data))

    def _init_panel(self, madctl):
        self.rst.off()
        time.sleep(0.05)
        self.rst.on()
        time.sleep(0.12)
        self._cmd(0x01)
        time.sleep(0.15)
        self._cmd(0x11)
        time.sleep(0.15)
        self._cmd(0x3A, b"\x55")
        self._cmd(0x36, bytes([madctl]))
        self._cmd(0x29)
        time.sleep(0.05)

    def blit(self, img):
        data = rgb565(img)
        self._cmd(0x2A, bytes([0, 0, 1, 0x3F]))
        self._cmd(0x2B, bytes([0, 0, 0, 0xEF]))
        self._cmd(0x2C)
        self.dc.on()
        for i in range(0, len(data), 4096):
            self.spi.writebytes2(data[i:i + 4096]) if hasattr(self.spi, "writebytes2") \
                else self.spi.writebytes(list(data[i:i + 4096]))

    def _draw_loop(self):
        ui = self.s.ui
        last = 0.0
        while True:
            try:
                now = time.time()
                if ui.dirty or now - last > 0.5:      # al menos 2 veces por segundo (reloj, grabación)
                    img = ui.render()
                    h = hashlib.md5(img.tobytes()).digest()
                    if h != self.last_hash:
                        self.blit(img)
                        self.last_hash = h
                        self.last_img = img          # la salida HDMI copia esta misma imagen
                    last = now
            except Exception:
                log.exception("Error dibujando la pantalla")
                time.sleep(1)
            time.sleep(0.05)

    # --- XPT2046 -------------------------------------------------------------
    def _read(self, cmd):
        r = self.tspi.xfer2([cmd, 0, 0])
        return ((r[1] << 8) | r[2]) >> 3

    def _touch_loop(self):
        ui = self.s.ui
        while True:
            try:
                if self.irq.is_pressed:
                    xs, ys = [], []
                    for _ in range(4):
                        xs.append(self._read(0xD0))
                        ys.append(self._read(0x90))
                        time.sleep(0.003)
                    xs.sort()
                    ys.sort()
                    rx, ry = xs[len(xs) // 2], ys[len(ys) // 2]
                    if ui.screen == "calib":
                        if not self.touching:
                            self.touching = True
                            ui.calib_raw(rx, ry)
                    else:
                        x, y = map_touch(rx, ry, self.s.cfg["display"]["touch"])
                        if not self.touching:
                            self.touching = True
                            self.touches += 1
                            ui.tap(x, y)
                        else:
                            ui.drag(x, y)
                else:
                    if self.touching and ui.screen != "calib":
                        ui.release()             # soltar: el looper distingue toque corto de dejar presionado
                    self.touching = False
            except Exception:
                log.exception("Error leyendo el táctil")
                time.sleep(1)
            time.sleep(0.02)
