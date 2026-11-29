"""Teclados HID (USB, Bluetooth o uno casero con RP Pico) para atajos.

Cualquier dispositivo que el kernel vea como teclado sirve. Se "captura" (grab)
para que las teclas no lleguen a la consola de texto.
"""
import glob
import logging
import select
import threading
import time

log = logging.getLogger("hid")

try:
    import evdev
    from evdev import ecodes
except ImportError:          # en la PC de desarrollo puede no estar
    evdev = None


class HidKeys:
    def __init__(self, callback, enabled_fn):
        self.callback = callback       # callback(nombre_dispositivo, "KEY_F1", presionada)
        self.enabled_fn = enabled_fn
        self.devices = {}              # ruta -> InputDevice

    def start(self):
        if evdev is None:
            log.warning("python3-evdev no está instalado: sin atajos de teclado")
            return
        threading.Thread(target=self._run, daemon=True, name="hid").start()

    def names(self):
        return sorted({d.name for d in self.devices.values()})

    def _is_keyboard(self, dev):
        # El botón de apagado seguro (GPIO) y el CEC del HDMI no son teclados: si se capturan, dejan de funcionar
        if any(x in dev.name.lower() for x in ("shutdown_button", "pwr_button", "vc4-hdmi")):
            return False
        keys = dev.capabilities().get(ecodes.EV_KEY, [])
        # Teclas normales (no solo botones de mouse); sirve para teclados de 1 tecla hechos con una Pico.
        return any(1 <= k < 0x100 or 0x2c0 <= k < 0x2e8 for k in keys)

    def _rescan(self):
        for path in glob.glob("/dev/input/event*"):
            if path in self.devices:
                continue
            try:
                dev = evdev.InputDevice(path)
                if not self._is_keyboard(dev):
                    dev.close()
                    continue
                try:
                    dev.grab()
                except OSError:
                    pass
                self.devices[path] = dev
                log.info("Teclado HID detectado: %s (%s)", dev.name, path)
                self.callback(dev.name, None)
            except OSError:
                continue

    def _run(self):
        last_scan = 0
        while True:
            if time.time() - last_scan > 2:
                self._rescan()
                last_scan = time.time()
            if not self.devices:
                time.sleep(1)
                continue
            fds = {d.fd: (p, d) for p, d in self.devices.items()}
            r, _, _ = select.select(list(fds), [], [], 1.0)
            for fd in r:
                path, dev = fds[fd]
                try:
                    for ev in dev.read():
                        if ev.type == ecodes.EV_KEY and ev.value in (0, 1) and self.enabled_fn():
                            name = ecodes.KEY.get(ev.code) or ecodes.BTN.get(ev.code) or str(ev.code)
                            if isinstance(name, list):
                                name = name[0]
                            self.callback(dev.name, name, ev.value == 1)
                except OSError:
                    log.info("Teclado desconectado: %s", dev.name)
                    self.devices.pop(path, None)
                    try:
                        dev.close()
                    except OSError:
                        pass
