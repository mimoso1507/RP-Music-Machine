"""Metrónomo de 4 LEDs WS2812B en el cartucho (GPIO13) con botón de brillo (GPIO16).

Cada tiempo del compás enciende su LED con el color que elijas en la web. El botón cambia el brillo:
alto, medio, bajo y apagado.
"""
import logging

log = logging.getLogger("metro4")

LEVELS = [1.0, 0.4, 0.1, 0.0]          # alto, medio, bajo, apagado
LEVEL_NAMES = ["alto", "medio", "bajo", "apagado"]


def hex_rgb(h):
    h = (h or "#000000").lstrip("#")
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (0, 0, 0)


class Metro4:
    def __init__(self, cfg, strip=None):
        self.cfg = cfg                  # dict «metro4» de la configuración
        self.strip = strip
        self.beat = -1
        self.button = None

    def start(self, on_button=None):
        if self.strip is None:
            try:
                from .leds import Ws281xStrip
                self.strip = Ws281xStrip(4, int(self.cfg.get("pin", 13)))
            except Exception as e:          # sin la librería o fuera de una Pi
                log.warning("Metrónomo de 4 LEDs no disponible: %s", e)
                self.strip = None
        try:
            from gpiozero import Button
            self.button = Button(int(self.cfg.get("btn_pin", 16)), pull_up=True, bounce_time=0.05)
            self.button.when_pressed = on_button or self.cycle
        except Exception as e:
            log.info("Botón de brillo no disponible: %s", e)
        self.show(-1)

    def cycle(self):
        self.cfg["level"] = (int(self.cfg.get("level", 0)) + 1) % len(LEVELS)
        self.show(self.beat)
        return self.cfg["level"]

    def frame(self, beat):
        """Colores de los 4 LEDs para ese tiempo (-1 = quieto)."""
        lvl = LEVELS[int(self.cfg.get("level", 0)) % len(LEVELS)]
        cols = self.cfg.get("colors") or ["#ff0000"] + ["#00ff00"] * 3
        out = []
        for i in range(4):
            if beat >= 0 and i == beat % 4 and lvl > 0:
                r, g, b = hex_rgb(cols[i % len(cols)])
                out.append((int(r * lvl), int(g * lvl), int(b * lvl)))
            else:
                out.append((0, 0, 0))
        return out

    def show(self, beat):
        self.beat = beat
        if not self.strip:
            return
        try:
            for i, c in enumerate(self.frame(beat)):
                self.strip.set(i, c)
            self.strip.show()
        except Exception:
            log.exception("Error en el metrónomo de 4 LEDs")

    def tick(self, pos, subs=2):
        """Lo llama el transporte en cada corchea."""
        if pos % subs == 0:
            self.show(pos // subs)

    def stopped(self):
        self.show(-1)

    def off(self):
        """Negro (antes de apagar o reiniciar)."""
        self.beat = -1
        if not self.strip:
            return
        try:
            for i in range(4):
                self.strip.set(i, (0, 0, 0))
            self.strip.show()
        except Exception:
            log.exception("Error al apagar el metrónomo de 4 LEDs")


def apagar(pin=13, count=8):
    """Deja los LEDs en negro (al encender y al apagar la RP: los WS2812B guardan el último color mientras les llegue
    corriente, aunque la RP esté apagada; con batería eso la gasta)."""
    try:
        from .leds import Ws281xStrip
        strip = Ws281xStrip(count, pin)
        for i in range(count):
            strip.set(i, (0, 0, 0))
        strip.show()
        return True
    except Exception as e:
        log.warning("No se pudieron apagar los LEDs: %s", e)
        return False


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["apagar"]:
        apagar()
