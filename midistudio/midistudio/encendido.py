"""Botón de encendido de la RP (GPIO3) y su menú en la pantallita: Apagar / Reiniciar / Cancelar.

Desde la 0.29.0 no hay multiarranque: la microSD es solo de RP MIDI Studio.
"""
from PIL import Image, ImageDraw

W, H = 320, 240
COLORS = {"bg": (11, 13, 42), "card": (18, 21, 74), "line": (44, 48, 119), "acc": (61, 220, 255), "txt": (238, 240, 255),
          "red": (170, 40, 40), "muted": (163, 167, 214)}
ITEMS = [("__apagar", "Apagar"), ("__reiniciar", "Reiniciar"), ("__cancelar", "Cancelar")]


def layout(n):
    """Botones grandes, uno debajo del otro."""
    top, gap = 40, 8
    bh = (H - top - 8 - gap * (n - 1)) // max(1, n)
    return [(10, top + i * (bh + gap), W - 10, top + i * (bh + gap) + bh) for i in range(n)]


def draw_menu(items=ITEMS, title="Apagar la RP"):
    from .ui import font
    img = Image.new("RGB", (W, H), COLORS["bg"])
    d = ImageDraw.Draw(img)
    d.text((8, 8), title, font=font(18, True), fill=COLORS["acc"])
    for (key, name), (x0, y0, x1, y1) in zip(items, layout(len(items))):
        bg = COLORS["red"] if key == "__apagar" else COLORS["card"]
        d.rounded_rectangle((x0, y0, x1, y1), 10, fill=bg, outline=COLORS["line"], width=1)
        d.text(((x0 + x1) // 2, (y0 + y1) // 2), name, font=font(18, True), fill=COLORS["txt"], anchor="mm")
    return img


def hit(items, x, y):
    for (key, _), (x0, y0, x1, y1) in zip(items, layout(len(items))):
        if x0 <= x <= x1 and y0 <= y <= y1:
            return key
    return None


def run_choice(key):
    import subprocess
    if key == "__apagar":
        subprocess.Popen(["systemctl", "poweroff"])
    elif key == "__reiniciar":
        subprocess.Popen(["systemctl", "reboot"])


def power_button_device():
    """El dispositivo de entrada del botón de GPIO3 (overlay gpio-shutdown), o None."""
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
