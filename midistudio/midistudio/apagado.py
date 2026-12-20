"""Atajo único de apagado seguro (0.29.0): una tecla de un teclado HID o un botón/tecla MIDI que hay que mantener
apretado unos segundos. Mientras se mantiene, la pantallita muestra la cuenta regresiva; si se suelta antes, no
pasa nada."""
import threading
import time


class PowerShortcut:
    def __init__(self, studio):
        self.s = studio
        self._t0 = None
        self._gen = 0
        self.lock = threading.Lock()

    @property
    def cfg(self):
        return self.s.cfg["power_shortcut"]

    def hold_s(self):
        try:
            return max(0.5, min(15.0, float(self.cfg.get("hold_s", 3))))
        except (TypeError, ValueError):
            return 3.0

    # --- ¿es el atajo? ----------------------------------------------------
    def key(self, devname, key, pressed):
        c = self.cfg
        if c.get("kind") != "key" or not c.get("key") or c["key"] != key:
            return False
        if c.get("device") and c["device"] != devname:
            return False
        self.press() if pressed else self.release()
        return True

    def midi(self, dev, ev):
        c = self.cfg
        if c.get("kind") != "midi":
            return False
        if c.get("device") and c["device"] != dev:
            return False
        if int(c.get("ch", 0)) and int(c["ch"]) != ev.get("ch", 0) + 1:
            return False
        if int(c.get("num", -1)) != ev.get("num"):
            return False
        t, typ = ev.get("type"), c.get("type", "note")
        if typ == "note" and t in ("note_on", "note_off"):
            down = t == "note_on" and ev.get("val", 1) > 0
        elif typ == "cc" and t == "cc":
            down = ev.get("val", 0) >= 64
        elif typ == "pc" and t == "pc":
            self.press()                                      # un cambio de programa no se «suelta»: apaga directo
            self.release(fire_now=True)
            return True
        else:
            return False
        self.press() if down else self.release()
        return True

    # --- cuenta regresiva ---------------------------------------------------
    def press(self):
        with self.lock:
            if self._t0 is not None:
                return
            self._t0 = time.time()
            self._gen += 1
            gen = self._gen
        threading.Thread(target=self._count, args=(gen,), daemon=True, name="apagado").start()

    def release(self, fire_now=False):
        with self.lock:
            was = self._t0
            self._t0 = None
            self._gen += 1
        if fire_now:
            self._fire()
            return
        if was is not None:
            self._alert(None)
            self.s.ui.toast("Apagado cancelado")

    def _count(self, gen):
        hold = self.hold_s()
        while True:
            with self.lock:
                if gen != self._gen or self._t0 is None:
                    return
                left = hold - (time.time() - self._t0)
            if left <= 0:
                break
            self._alert(("Apagar la RP", [f"Mantén apretado: {left:0.0f} s", "Suelta para cancelar"]))
            time.sleep(min(0.25, left))
        with self.lock:
            if gen != self._gen:
                return
            self._t0 = None
        self._fire()

    def _fire(self):
        self._alert(("Apagando…", ["Espera a que se apague la luz verde", "antes de desconectar"]))
        self.s.note("Atajo de apagado: apagando la RP")
        self.s.power_off()

    def _alert(self, a):
        try:
            self.s.ui.alert = a
        except AttributeError:
            pass

    def view(self):
        c = dict(self.cfg)
        c["holding"] = self._t0 is not None
        return c
