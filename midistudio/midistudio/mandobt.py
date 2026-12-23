"""Modo mando Bluetooth (0.31.0): la RP se presenta como 2 mandos Bluetooth (HID sobre BLE) con los botones del
panel de 30 teclas. Jugador 1 = dongle USB, jugador 2 = Bluetooth interno (cada mando necesita su propio adaptador
para que el celular, la PC o la tele los vean como dos mandos aparte).

Lo arranca RP MIDI Studio como proceso aparte:  python3 -m midistudio.mandobt hci0 hci1
y le escribe por la entrada estándar una línea por cambio:  «<jugador 0|1> <botones en hexadecimal>».
Necesita python3-dbus y python3-gi (vienen en la imagen desde la 0.31.0).
"""
import logging
import os
import subprocess
import sys
import threading
import time

log = logging.getLogger("mandobt")

REPORT_MAP = bytes([
    0x05, 0x01, 0x09, 0x05, 0xA1, 0x01, 0x85, 0x01,          # Gamepad, Report ID 1
    0x05, 0x09, 0x19, 0x01, 0x29, 0x10, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x10, 0x81, 0x02,  # 16 botones
    0x05, 0x01, 0x09, 0x39, 0x15, 0x00, 0x25, 0x07, 0x35, 0x00, 0x46, 0x3B, 0x01, 0x65, 0x14,
    0x75, 0x04, 0x95, 0x01, 0x81, 0x42,                      # cruceta (siempre al centro)
    0x75, 0x04, 0x95, 0x01, 0x81, 0x03,                      # relleno
    0x09, 0x30, 0x09, 0x31, 0x15, 0x81, 0x25, 0x7F, 0x75, 0x08, 0x95, 0x02, 0x81, 0x02,  # X, Y (al centro)
    0xC0,
])


def report(mask):
    """5 bytes: 16 botones, cruceta al centro (8 = nada), X e Y en 0."""
    return bytes([mask & 0xFF, (mask >> 8) & 0xFF, 0x08, 0, 0])


def parse_line(line):
    """«1 1f» -> (1, 0x1f). Devuelve None si la línea no sirve."""
    try:
        j, m = line.split()
        j, m = int(j), int(m, 16)
    except ValueError:
        return None
    return (j, m) if j in (0, 1) else None


def main(adapters):
    import dbus
    import dbus.exceptions
    import dbus.mainloop.glib
    import dbus.service
    from gi.repository import GLib

    BLUEZ = "org.bluez"
    GATT_MGR, ADV_MGR = "org.bluez.GattManager1", "org.bluez.LEAdvertisingManager1"
    PROPS, OM = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
    SVC, CHR, DSC, ADV = ("org.bluez.GattService1", "org.bluez.GattCharacteristic1",
                          "org.bluez.GattDescriptor1", "org.bluez.LEAdvertisement1")

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()

    class Application(dbus.service.Object):
        def __init__(self, path):
            self.path, self.services = path, []
            dbus.service.Object.__init__(self, bus, path)

        @dbus.service.method(OM, out_signature="a{oa{sa{sv}}}")
        def GetManagedObjects(self):
            out = {}
            for s in self.services:
                out[s.get_path()] = s.get_properties()
                for c in s.chars:
                    out[c.get_path()] = c.get_properties()
                    for d in c.descs:
                        out[d.get_path()] = d.get_properties()
            return out

    class Service(dbus.service.Object):
        def __init__(self, app, index, uuid):
            self.path = f"{app.path}/service{index}"
            self.uuid, self.chars = uuid, []
            dbus.service.Object.__init__(self, bus, self.path)
            app.services.append(self)

        def get_path(self):
            return dbus.ObjectPath(self.path)

        def get_properties(self):
            return {SVC: {"UUID": self.uuid, "Primary": True,
                          "Characteristics": dbus.Array([c.get_path() for c in self.chars], signature="o")}}

    class Characteristic(dbus.service.Object):
        def __init__(self, svc, uuid, flags, value=b""):
            self.path = f"{svc.path}/char{len(svc.chars)}"
            self.svc, self.uuid, self.flags, self.value = svc, uuid, flags, bytes(value)
            self.descs, self.notifying = [], False
            dbus.service.Object.__init__(self, bus, self.path)
            svc.chars.append(self)

        def get_path(self):
            return dbus.ObjectPath(self.path)

        def get_properties(self):
            return {CHR: {"Service": self.svc.get_path(), "UUID": self.uuid, "Flags": self.flags,
                          "Descriptors": dbus.Array([d.get_path() for d in self.descs], signature="o")}}

        @dbus.service.method(CHR, in_signature="a{sv}", out_signature="ay")
        def ReadValue(self, options):
            return dbus.Array(self.value, signature="y")

        @dbus.service.method(CHR, in_signature="aya{sv}")
        def WriteValue(self, value, options):
            self.value = bytes(value)

        @dbus.service.method(CHR)
        def StartNotify(self):
            self.notifying = True

        @dbus.service.method(CHR)
        def StopNotify(self):
            self.notifying = False

        @dbus.service.signal(PROPS, signature="sa{sv}as")
        def PropertiesChanged(self, interface, changed, invalidated):
            pass

        def set(self, value):
            self.value = bytes(value)
            if self.notifying:
                self.PropertiesChanged(CHR, {"Value": dbus.Array(self.value, signature="y")}, [])

    class Descriptor(dbus.service.Object):
        def __init__(self, chrc, uuid, flags, value):
            self.path = f"{chrc.path}/desc{len(chrc.descs)}"
            self.chrc, self.uuid, self.flags, self.value = chrc, uuid, flags, bytes(value)
            dbus.service.Object.__init__(self, bus, self.path)
            chrc.descs.append(self)

        def get_path(self):
            return dbus.ObjectPath(self.path)

        def get_properties(self):
            return {DSC: {"Characteristic": self.chrc.get_path(), "UUID": self.uuid, "Flags": self.flags}}

        @dbus.service.method(DSC, in_signature="a{sv}", out_signature="ay")
        def ReadValue(self, options):
            return dbus.Array(self.value, signature="y")

    class Advertisement(dbus.service.Object):
        def __init__(self, path, name):
            self.path, self.name = path, name
            dbus.service.Object.__init__(self, bus, path)

        @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
        def GetAll(self, interface):
            return {"Type": "peripheral", "ServiceUUIDs": dbus.Array(["1812"], signature="s"),
                    "LocalName": dbus.String(self.name), "Appearance": dbus.UInt16(0x03C4),
                    "Discoverable": dbus.Boolean(True)}

        @dbus.service.method(ADV)
        def Release(self):
            pass

    reports = {}
    registered = []
    for j, hci in enumerate(adapters[:2]):
        name = f"RP-PANEL Jugador {j + 1}"
        adapter = bus.get_object(BLUEZ, f"/org/bluez/{hci}")
        props = dbus.Interface(adapter, PROPS)
        try:
            props.Set("org.bluez.Adapter1", "Powered", dbus.Boolean(True))
            props.Set("org.bluez.Adapter1", "Alias", dbus.String(name))
            props.Set("org.bluez.Adapter1", "Pairable", dbus.Boolean(True))
        except dbus.exceptions.DBusException as e:
            print(f"{hci}: no se pudo preparar: {e}", file=sys.stderr, flush=True)
        try:
            # 0.31.2: sin «visible» el anuncio puede salir sin la marca de «descubrible» y el celular no lo lista
            # aunque el mando esté anunciándose (el Discoverable del anuncio no lo respetan todas las versiones)
            props.Set("org.bluez.Adapter1", "DiscoverableTimeout", dbus.UInt32(0))
            props.Set("org.bluez.Adapter1", "Discoverable", dbus.Boolean(True))
        except dbus.exceptions.DBusException as e:
            print(f"{hci}: no se pudo hacer visible: {e}", file=sys.stderr, flush=True)
        app = Application(f"/rp/mando{j}")
        hid = Service(app, 0, "1812")
        Characteristic(hid, "2a4a", ["read"], bytes([0x11, 0x01, 0x00, 0x02]))          # HID Information
        Characteristic(hid, "2a4b", ["read", "encrypt-read"], REPORT_MAP)               # Report Map
        Characteristic(hid, "2a4c", ["write-without-response"], b"\x00")                # Control Point
        Characteristic(hid, "2a4e", ["read", "write-without-response"], b"\x01")        # Protocol Mode
        rep = Characteristic(hid, "2a4d", ["read", "notify", "encrypt-read"], report(0))
        Descriptor(rep, "2908", ["read"], bytes([0x01, 0x01]))                           # Report ID 1, entrada
        bat = Service(app, 1, "180f")
        Characteristic(bat, "2a19", ["read", "notify"], b"\x64")
        info = Service(app, 2, "180a")
        Characteristic(info, "2a50", ["read"], bytes([0x02, 0x09, 0x12, 0x45, 0x23, 0x01, 0x01]))   # PnP ID
        Characteristic(info, "2a29", ["read"], b"RP MIDI Studio")
        adv = Advertisement(f"/rp/adv{j}", name)
        reports[j] = rep

        def ok(*a, hci=hci, what=""):
            print(f"{hci}: {what} listo", flush=True)

        def err(e, hci=hci, what=""):
            print(f"{hci}: {what} falló: {e}", file=sys.stderr, flush=True)

        dbus.Interface(adapter, GATT_MGR).RegisterApplication(
            app.path, {}, reply_handler=lambda *a, h=hci: ok(hci=h, what="mando"),
            error_handler=lambda e, h=hci: err(e, hci=h, what="mando"))
        dbus.Interface(adapter, ADV_MGR).RegisterAdvertisement(
            adv.path, {}, reply_handler=lambda *a, h=hci: ok(hci=h, what="anuncio"),
            error_handler=lambda e, h=hci: err(e, hci=h, what="anuncio"))
        registered.append((app, adv))

    def on_stdin(fd, cond):
        line = sys.stdin.readline()
        if not line:
            loop.quit()
            return False
        p = parse_line(line)
        if p and p[0] in reports:
            reports[p[0]].set(report(p[1]))
        return True

    loop = GLib.MainLoop()
    GLib.io_add_watch(sys.stdin.fileno(), GLib.IO_IN | GLib.IO_HUP, on_stdin)
    print("mandos listos: " + ", ".join(adapters[:2]), flush=True)
    loop.run()


class Control:
    """Lado de RP MIDI Studio: enciende o apaga el modo mando y le pasa los botones al proceso de los mandos."""

    def __init__(self, studio, popen=subprocess.Popen):
        self.s = studio
        self.popen = popen
        self.on = False
        self.proc = None
        self.mask = [0, 0]
        self.adapters = []
        self.lock = threading.Lock()

    def set(self, on):
        on = bool(on)
        if on == self.on:
            return
        self.on = on
        threading.Thread(target=self._start if on else self._stop, daemon=True, name="mando-bt").start()

    def boton(self, n, abajo):
        """Nota n del canal 16 en modo mando: n = jugador * 16 + botón."""
        j, b = divmod(int(n), 16)
        if j not in (0, 1) or b > 15:
            return
        bit = 1 << b
        self.mask[j] = (self.mask[j] | bit) if abajo else (self.mask[j] & ~bit)
        self._write(f"{j} {self.mask[j]:x}\n")

    def _write(self, line):
        with self.lock:
            p = self.proc
            if p and p.poll() is None:
                try:
                    p.stdin.write(line)
                    p.stdin.flush()
                except (OSError, ValueError):
                    pass

    def _start(self):
        from . import hardware
        s = self.s
        s.note("Modo mando Bluetooth: apagando el Wi-Fi y preparando los 2 mandos…")
        try:
            hardware.run("nmcli", "radio", "wifi", "off")
            hardware.run("rfkill", "unblock", "bluetooth")
            if hardware.attach_internal_bluetooth(True):
                time.sleep(2.5)
            ads = hardware.bt_adapters()
            usb = [a["id"] for a in ads if a["usb"]]
            internos = [a["id"] for a in ads if not a["usb"]]
            self.adapters = (usb[:1] + internos[:1]) or [a["id"] for a in ads][:2]
            if not self.adapters:
                s.note("Modo mando Bluetooth: no hay ningún adaptador Bluetooth")
                return
            if len(self.adapters) < 2:
                s.note("Modo mando Bluetooth: solo hay un adaptador, solo habrá jugador 1 "
                       "(el Bluetooth interno no aparece)")
            self.mask = [0, 0]
            with self.lock:
                self.proc = self.popen([sys.executable, "-m", "midistudio.mandobt", *self.adapters],
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, bufsize=1, cwd=os.path.dirname(os.path.dirname(__file__)))
            threading.Thread(target=self._reader, daemon=True, name="mando-bt-log").start()
            s.note("Modo mando Bluetooth: busca «RP-PANEL Jugador 1» y «Jugador 2» en el Bluetooth de tu aparato")
        except Exception as e:
            log.exception("Modo mando Bluetooth")
            s.note(f"Modo mando Bluetooth: no se pudo empezar ({e})")

    def _reader(self):
        p = self.proc
        try:
            for line in p.stdout:
                line = line.strip()
                if line:
                    log.info("mandos: %s", line)
                    if any(k in line for k in ("falló", "Error", "listo", "no se pudo", "mandos listos")):
                        self.s.note("Mando Bluetooth: " + line[:160])
        except (OSError, ValueError):
            pass
        try:
            code = p.wait(timeout=5)
        except Exception:
            return
        if self.on and self.proc is p:
            self.s.note(f"Mando Bluetooth: el programa de los mandos se cerró solo (código {code})")

    def _stop(self):
        from . import hardware
        with self.lock:
            p, self.proc = self.proc, None
        if p:
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        for hci in self.adapters:                       # el nombre Bluetooth vuelve a ser el de siempre
            hardware.run("busctl", "set-property", "org.bluez", f"/org/bluez/{hci}", "org.bluez.Adapter1", "Alias", "s", "")
            hardware.run("busctl", "set-property", "org.bluez", f"/org/bluez/{hci}", "org.bluez.Adapter1",
                         "Discoverable", "b", "false")
        self.adapters = []
        try:
            hardware.prefer_usb_bluetooth()             # con dongle, el interno se vuelve a desconectar
            time.sleep(1.0)
            self.s.bt.restart()
        except Exception:
            log.exception("Volviendo del modo mando")
        hardware.run("nmcli", "radio", "wifi", "on")
        try:
            self.s.apply_wifi()
        except Exception:
            log.exception("Wi-Fi al volver del modo mando")
        self.s.note("Modo musical: Wi-Fi y Bluetooth como siempre")


if __name__ == "__main__":
    main(sys.argv[1:] or ["hci0"])
