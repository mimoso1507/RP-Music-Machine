"""Selector de sistemas al encender (fase 2 del multiarranque).

Corre muy temprano en el arranque de RP MIDI Studio (servicio rp-selector.service, antes que todo lo demás):
  - Si solo está RP MIDI Studio, no hace nada.
  - Si el botón de GPIO3 está apretado (o otro sistema pidió el menú), muestra el menú táctil en la pantallita
    (y en la HDMI si hay una) con los sistemas instalados, Apagar y Reiniciar.
  - Si no, arranca el último sistema elegido: si es otro, reinicia directo a su partición («reboot N»).
Uso: python3 -m midistudio.selector
"""
import logging
import os
import sys
import threading
import time

from PIL import Image, ImageDraw

from . import sistemas

log = logging.getLogger("selector")
W, H = 320, 240
COLORS = {"bg": (11, 13, 42), "card": (18, 21, 74), "line": (44, 48, 119), "acc": (61, 220, 255), "txt": (238, 240, 255),
          "red": (170, 40, 40), "muted": (163, 167, 214)}


def menu_items(reg):
    items = []
    for key, info in reg["sistemas"].items():
        name = sistemas.SYSTEMS.get(key, {}).get("name", info.get("nombre", key))
        items.append((key, name.split(" (")[0].split(":")[0]))
    items.sort(key=lambda it: (it[0] != "midistudio", sistemas.SYSTEMS.get(it[0], {}).get("order", 9)))
    return items + [("__reiniciar", "Reiniciar"), ("__apagar", "Apagar")]


def layout(n):
    """Rectángulos de los botones: 2 columnas debajo del título."""
    rects = []
    top, gap, cols = 34, 6, 2
    rows = (n + 1) // 2
    bh = min(48, (H - top - 6 - gap * (rows - 1)) // max(1, rows))
    bw = (W - 12 - gap) // cols
    for i in range(n):
        r, c = divmod(i, cols)
        x, y = 6 + c * (bw + gap), top + r * (bh + gap)
        rects.append((x, y, x + bw, y + bh))
    return rects


def draw_menu(items, last=None, title="Elige el sistema", note=""):
    from .ui import font
    img = Image.new("RGB", (W, H), COLORS["bg"])
    d = ImageDraw.Draw(img)
    d.text((8, 6), title, font=font(17, True), fill=COLORS["acc"])
    if note:
        d.text((W - 8, 10), note, font=font(11), fill=COLORS["muted"], anchor="ra")
    for (key, name), (x0, y0, x1, y1) in zip(items, layout(len(items))):
        bg = COLORS["red"] if key == "__apagar" else COLORS["card"]
        d.rounded_rectangle((x0, y0, x1, y1), 8, fill=bg, outline=COLORS["acc"] if key == last else COLORS["line"],
                            width=3 if key == last else 1)
        f = font(15 if len(name) < 14 else 12, True)
        d.text(((x0 + x1) // 2, (y0 + y1) // 2), name, font=f, fill=COLORS["txt"], anchor="mm")
    return img


def hit(items, x, y):
    for (key, _), (x0, y0, x1, y1) in zip(items, layout(len(items))):
        if x0 <= x <= x1 and y0 <= y <= y1:
            return key
    return None


def run_choice(key):
    """Hace lo que se eligió en el menú (desde el selector o desde RP MIDI Studio ya encendida)."""
    import subprocess
    if key == "__apagar":
        subprocess.Popen(["systemctl", "poweroff"])
    elif key == "__reiniciar":
        subprocess.Popen(["systemctl", "reboot"])
    elif key:
        sistemas.boot_into(key)


# --- botón de GPIO3 -----------------------------------------------------------------------------
def power_button_device():
    try:
        import evdev
    except ImportError:
        return None
    for path in evdev.list_devices():
        try:
            dev = evdev.InputDevice(path)
        except OSError:
            continue
        if any(x in dev.name.lower() for x in ("shutdown_button", "pwr_button", "gpio_keys", "gpio-keys")):
            return dev
    return None


def button_held(wait=3.0):
    """True si el botón de encendido (GPIO3) está apretado ahora."""
    try:
        import evdev
        ec = evdev.ecodes
    except ImportError:
        return False
    end = time.time() + wait
    while time.time() < end:
        dev = power_button_device()
        if dev is not None:
            try:
                return ec.KEY_POWER in dev.active_keys()
            except OSError:
                return False
        time.sleep(0.2)
    return False


# --- pantalla para el menú del arranque ------------------------------------------------------------
class _MiniUi:
    def __init__(self, items, last):
        self.items, self.last = items, last
        self.screen = "menu"
        self.dirty = True
        self.choice = None
        self.event = threading.Event()

    def render(self):
        self.dirty = False
        return draw_menu(self.items, self.last, note="toca uno")

    def tap(self, x, y):
        k = hit(self.items, x, y)
        if k:
            self.choice = k
            self.event.set()

    def drag(self, x, y):
        pass

    def calib_raw(self, rx, ry):
        pass


class _MiniStudio:
    def __init__(self, cfg, ui):
        self.cfg, self.ui = cfg, ui


def show_menu(reg, timeout=120):
    from .config import Config
    from .hdmi import Hdmi
    from .tft import Display
    items = menu_items(reg)
    ui = _MiniUi(items, reg.get("ultimo"))
    cfg = Config()
    studio = _MiniStudio(cfg, ui)
    disp = Display(studio)
    disp.start()
    studio.display = disp
    hd = Hdmi(studio)
    cfg.data.setdefault("screen", {})["hdmi"] = "auto"       # en el menú, si hay HDMI también se ve ahí
    hd.start()
    if not disp.ok:
        log.warning("Sin pantallita: arranca el último sistema")
        return None
    ui.event.wait(timeout)
    return ui.choice


def main():
    logging.basicConfig(level=logging.INFO, format="selector: %(message)s")
    reg = sistemas.load_reg()
    menu_flag = os.path.exists(sistemas.MENU_FLAG)
    if menu_flag:
        try:
            os.remove(sistemas.MENU_FLAG)
        except OSError:
            pass
    if len(reg["sistemas"]) <= 1 and not menu_flag:
        return 0
    if menu_flag or button_held():
        choice = show_menu(reg)
        if choice and choice != "midistudio":
            run_choice(choice)
            time.sleep(60)
            return 0
        if choice == "midistudio":
            sistemas.set_last("midistudio")
        return 0
    last = reg.get("ultimo", "midistudio")
    if last != "midistudio" and last in reg["sistemas"]:
        log.info("Arrancando %s", last)
        sistemas.boot_into(last, reg)
        time.sleep(60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
