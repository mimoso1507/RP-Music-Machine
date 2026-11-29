"""Zumbador activo: avisos sonoros sin mirar la pantalla."""
import logging
import queue
import threading
import time

log = logging.getLogger("buzzer")

# patrones: lista de (encendido_s, apagado_s)
PATTERNS = {
    "click": [(0.012, 0)],
    "ok": [(0.05, 0.06), (0.05, 0)],
    "error": [(0.30, 0)],
    "mode": [(0.08, 0.08)],
    "rec": [(0.15, 0.08), (0.05, 0)],
    "boot": [(0.06, 0.06), (0.06, 0.06), (0.15, 0)],
    # Se distinguen por el ritmo (el zumbador activo tiene un solo tono)
    "pick": [(0.03, 0.07)],                                   # recorriendo los modos: un toque por número
    "config_on": [(0.04, 0.04), (0.04, 0.04), (0.04, 0.04), (0.12, 0)],
    "config_off": [(0.25, 0.08), (0.04, 0)],
    "rec_stop": [(0.05, 0.05), (0.05, 0.05), (0.05, 0)],
    "connect": [(0.04, 0.05), (0.18, 0)],
    "disconnect": [(0.18, 0.05), (0.04, 0)],
    "panic": [(0.04, 0.03), (0.04, 0.03), (0.04, 0.03), (0.04, 0.03), (0.04, 0)],
    "save": [(0.06, 0.06), (0.06, 0.06), (0.14, 0)],
    "load": [(0.14, 0.06), (0.06, 0.06), (0.06, 0)],
}


class Buzzer:
    def __init__(self, pin=27, enabled=True, device=None):
        self.enabled = enabled
        self.dev = device
        self.q = queue.Queue(maxsize=8)
        self.log = []                 # para pruebas: patrones pedidos
        if device is None and enabled:
            try:
                from gpiozero import OutputDevice
                self.dev = OutputDevice(pin, active_high=True, initial_value=False)
            except Exception as e:
                log.warning("Zumbador no disponible: %s", e)
        threading.Thread(target=self._run, daemon=True, name="buzzer").start()

    def play(self, name, times=1):
        if not self.enabled:
            return
        self.log.append((name, times))
        del self.log[:-50]
        try:
            self.q.put_nowait((name, times))
        except queue.Full:
            pass

    def _run(self):
        while True:
            name, times = self.q.get()
            pattern = PATTERNS.get(name, PATTERNS["click"])
            for _ in range(max(1, times)):
                for on, off in pattern:
                    self._set(True)
                    time.sleep(on)
                    self._set(False)
                    if off:
                        time.sleep(off)

    def _set(self, v):
        if self.dev:
            try:
                self.dev.on() if v else self.dev.off()
            except Exception:
                pass
