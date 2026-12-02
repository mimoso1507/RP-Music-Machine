"""Bluetooth: búsqueda, emparejado y reconexión de BLE-MIDI y teclados Bluetooth.

Se usa bluetoothctl. Cuando un dispositivo BLE-MIDI se conecta, BlueZ crea un
puerto ALSA seq y el enrutador lo conecta a FluidSynth como cualquier teclado USB.
"""
import logging
import re
import subprocess
import threading
import time

log = logging.getLogger("bluetooth")

MIDI_UUID = "03b80e5a-ede8-4b33-a751-6ce34ec4c700"
HID_UUID = "00001124-0000-1000-8000-00805f9b34fb"
HOG_UUID = "00001812-0000-1000-8000-00805f9b34fb"
_ansi = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x01|\x02")


def btctl(*args, timeout=10):
    try:
        r = subprocess.run(["bluetoothctl", *args], capture_output=True, text=True, timeout=timeout)
        return _ansi.sub("", r.stdout)
    except (OSError, subprocess.TimeoutExpired):
        return ""


def parse_info(text):
    info = {"uuids": []}
    for line in text.splitlines():
        line = line.strip()
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip()
        val = val.strip()
        if key == "UUID":
            m = re.search(r"\(([0-9a-f-]{36})\)", val, re.I)
            if m:
                info["uuids"].append(m.group(1).lower())
        elif key in ("Name", "Alias", "Icon"):
            info[key.lower()] = val
        elif key in ("Paired", "Trusted", "Connected", "Bonded"):
            info[key.lower()] = val == "yes"
    return info


def classify(info):
    if MIDI_UUID in info.get("uuids", []):
        return "midi"
    icon = info.get("icon", "")
    if icon.startswith("input-keyboard") or HID_UUID in info["uuids"] or HOG_UUID in info["uuids"]:
        return "teclado"
    if icon.startswith("input"):
        return "control"
    return "otro"


class Bluetooth:
    def __init__(self, saved_devices, log_fn):
        self.saved = saved_devices       # dict mac -> {name, kind, autoconnect}
        self.log_fn = log_fn
        self.proc = None
        self.lock = threading.Lock()
        self.scanning = False
        self.passkey = None              # clave que hay que escribir en un teclado BT
        self.busy = {}                   # mac -> texto de estado
        self._fails = {}

    def start(self):
        try:
            from . import hardware
            hardware.prefer_usb_bluetooth()      # dongle USB si lo hay; si no, el interno
            self.proc = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, bufsize=1)
        except OSError as e:
            log.error("bluetoothctl no disponible: %s", e)
            return
        threading.Thread(target=self._reader, daemon=True, name="bt-reader").start()
        cmds = ["power on", "agent KeyboardDisplay", "default-agent", "pairable on"]
        try:
            usb = [a for a in hardware.bt_adapters() if a["usb"]]
            addr = hardware.bt_address(usb[0]["id"]) if usb else ""
            if addr:
                cmds.insert(0, f"select {addr}")         # con el dongle puesto se usa siempre el dongle
        except Exception:
            log.exception("No se pudo fijar el adaptador Bluetooth")
        for c in cmds:
            self._send(c)
        threading.Thread(target=self._autoconnect_loop, daemon=True, name="bt-auto").start()

    def restart(self):
        """Vuelve a abrir bluetoothctl (al enchufar o quitar el dongle USB cambia el adaptador)."""
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
        except OSError:
            pass
        time.sleep(1.0)
        self.start()

    def _send(self, line):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.write(line + "\n")
                self.proc.stdin.flush()
            except OSError:
                pass

    def _reader(self):
        for raw in self.proc.stdout:
            line = _ansi.sub("", raw).strip()
            m = re.search(r"Passkey:?\s*(\d{6})", line)
            if m:
                self.passkey = m.group(1)
                self.log_fn(f"Escribe {self.passkey} en el teclado Bluetooth y pulsa Enter")
            if "(yes/no)" in line:
                self._send("yes")      # confirmación de clave numérica
            if "Enter PIN code" in line:
                self._send("0000")

    # --- búsqueda ---------------------------------------------------------
    def scan(self, seconds=10):
        if self.scanning:
            return
        self.scanning = True

        def run():
            self._send("scan on")
            time.sleep(seconds)
            self._send("scan off")
            self.scanning = False
        threading.Thread(target=run, daemon=True).start()

    def devices(self):
        out = []
        for line in btctl("devices").splitlines():
            m = re.match(r"Device\s+([0-9A-F:]{17})\s+(.*)", line.strip())
            if not m:
                continue
            mac = m.group(1)
            info = parse_info(btctl("info", mac, timeout=3))
            saved = self.saved.get(mac, {})
            out.append({
                "mac": mac,
                "name": info.get("alias") or info.get("name") or m.group(2),
                "kind": saved.get("kind") or classify(info),
                "paired": info.get("paired", False),
                "connected": info.get("connected", False),
                "saved": mac in self.saved,
                "autoconnect": saved.get("autoconnect", True),
                "status": self.busy.get(mac, ""),
            })
        out.sort(key=lambda d: (not d["saved"], d["kind"] != "midi", d["name"]))
        return out

    # --- conexión ---------------------------------------------------------
    def connect(self, mac, name="", kind=""):
        def run():
            self.busy[mac] = "Conectando…"
            info = parse_info(btctl("info", mac, timeout=3))
            kind_ = kind or classify(info)
            if not info.get("paired") and kind_ != "midi":
                # Teclados y controles necesitan emparejar; BLE-MIDI normalmente no.
                self.passkey = None
                self._send(f"pair {mac}")
                for _ in range(30):
                    time.sleep(1)
                    if parse_info(btctl("info", mac, timeout=3)).get("paired"):
                        break
            btctl("trust", mac)
            out = btctl("connect", mac, timeout=20)
            ok = "successful" in out.lower() or parse_info(btctl("info", mac, timeout=3)).get("connected")
            self.passkey = None
            if ok:
                self.saved[mac] = {"name": name or info.get("name", mac), "kind": kind_, "autoconnect": True}
                self._fails.pop(mac, None)
                self.busy[mac] = ""
                self.log_fn(f"Bluetooth conectado: {self.saved[mac]['name']}")
            else:
                self.busy[mac] = "No se pudo conectar"
                self.log_fn(f"No se pudo conectar {name or mac}")
        threading.Thread(target=run, daemon=True).start()

    def disconnect(self, mac):
        btctl("disconnect", mac)

    def forget(self, mac):
        self.saved.pop(mac, None)
        btctl("remove", mac)

    def _autoconnect_loop(self):
        """Reconecta solos los dispositivos guardados (por ejemplo tu ESP32 al encenderlo)."""
        while True:
            time.sleep(5)
            for mac, d in list(self.saved.items()):
                if not d.get("autoconnect", True) or self.busy.get(mac):
                    continue
                fails, next_try = self._fails.get(mac, (0, 0))
                if time.time() < next_try:
                    continue
                if parse_info(btctl("info", mac, timeout=3)).get("connected"):
                    self._fails.pop(mac, None)
                    continue
                out = btctl("connect", mac, timeout=12)
                if "successful" in out.lower():
                    self._fails.pop(mac, None)
                    self.log_fn(f"Bluetooth reconectado: {d.get('name', mac)}")
                else:
                    # Espera cada vez más entre intentos si el aparato está apagado (máx. 30 s).
                    self._fails[mac] = (fails + 1, time.time() + min(30, 5 * (fails + 1)))
