"""Detección de dispositivos MIDI en ALSA seq y lectura de eventos para atajos.

Se lee /proc/asound/seq/clients cada medio segundo (leer un archivo es casi
gratis), así cualquier teclado USB o BLE-MIDI que aparezca se conecta enseguida.
"""
import logging
import re
import subprocess
import threading

log = logging.getLogger("alsaseq")

CLIENTS_PROC = "/proc/asound/seq/clients"
MONITOR_NAME = "aseqdump"
SYNTH_PREFIX = "FLUID Synth"

_client_re = re.compile(r'^Client\s+(\d+)\s*:\s*"(.*)"\s*\[(\w+)')
_port_re = re.compile(r'^\s+Port\s+(\d+)\s*:\s*"(.*)"\s*\(([^)]*)\)')
_conn_re = re.compile(r'^\s+Connecting To:\s*(.*)$')


def parse_clients(text):
    clients = []
    cur = port = None
    for line in text.splitlines():
        m = _client_re.match(line)
        if m:
            cur = {"id": int(m.group(1)), "name": m.group(2), "type": m.group(3), "ports": []}
            clients.append(cur)
            port = None
            continue
        m = _port_re.match(line)
        if m and cur is not None:
            port = {"id": int(m.group(1)), "name": m.group(2), "caps": m.group(3), "to": set()}
            cur["ports"].append(port)
            continue
        m = _conn_re.match(line)
        if m and port is not None:
            for item in m.group(1).split(","):
                mm = re.match(r"\s*(\d+):(\d+)", item)
                if mm:
                    port["to"].add((int(mm.group(1)), int(mm.group(2))))
    return clients


def read_clients():
    try:
        with open(CLIENTS_PROC) as f:
            return parse_clients(f.read())
    except OSError:
        return []


def is_source(client, port):
    """Puertos de entrada reales: legibles y que no sean del sistema ni nuestros."""
    if client["id"] in (0, 14):          # System y Midi Through
        return False
    if client["name"].startswith(SYNTH_PREFIX) or client["name"] == MONITOR_NAME:
        return False
    return port["caps"][:1] == "R"


def find_client(clients, prefix):
    for c in clients:
        if c["name"].startswith(prefix):
            return c
    return None


def aconnect(src, dst, disconnect=False):
    cmd = ["aconnect"] + (["-d"] if disconnect else []) + [f"{src[0]}:{src[1]}", f"{dst[0]}:{dst[1]}"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 and not disconnect:
        log.warning("aconnect %s falló: %s", cmd[1:], r.stderr.strip())
    return r.returncode == 0


_ev_re = re.compile(r"^\s*(\d+):(\d+)\s+(.+?)\s{2,}(\d+),\s*(.*)$")


_clock_re = re.compile(r"^\s*(\d+):(\d+)\s+(Clock|Start|Continue|Stop)\s*$")


def parse_aseqdump(line):
    """Convierte una línea de aseqdump en un evento simple (el reloj MIDI llega como type «clock», «start»…)."""
    m = _ev_re.match(line)
    if not m:
        c = _clock_re.match(line)
        if c:
            return {"src": (int(c.group(1)), int(c.group(2))), "ch": 0, "type": c.group(3).lower(), "num": 0, "val": 0}
        return None
    src = (int(m.group(1)), int(m.group(2)))
    name = m.group(3).strip().lower()
    ch = int(m.group(4))
    data = m.group(5)
    nums = dict((k.strip().lower(), int(v)) for k, v in re.findall(r"([a-z ]+?)\s+(-?\d+)", data, re.I))
    ev = {"src": src, "ch": ch}
    if name == "note on":
        ev.update(type="note_on", num=nums.get("note", 0), val=nums.get("velocity", 0))
        if ev["val"] == 0:
            ev["type"] = "note_off"
    elif name == "note off":
        ev.update(type="note_off", num=nums.get("note", 0), val=0)
    elif name == "control change":
        ev.update(type="cc", num=nums.get("controller", 0), val=nums.get("value", 0))
    elif name == "program change":
        ev.update(type="pc", num=nums.get("program", 0), val=0)
    elif name == "pitch bend":
        ev.update(type="bend", num=0, val=nums.get("value", 0))
    else:
        return None
    return ev


class Monitor:
    """Ejecuta aseqdump y pasa cada evento al callback (solo para atajos)."""

    def __init__(self, callback):
        self.callback = callback
        self.proc = None

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="monitor").start()

    def _run(self):
        import time
        while True:
            try:
                self.proc = subprocess.Popen(["stdbuf", "-oL", "aseqdump"], stdout=subprocess.PIPE,
                                             stderr=subprocess.DEVNULL, text=True)
                for line in self.proc.stdout:
                    ev = parse_aseqdump(line)
                    if ev:
                        try:
                            self.callback(ev)
                        except Exception:
                            log.exception("Error procesando evento MIDI")
            except OSError as e:
                log.error("No se pudo iniciar aseqdump: %s", e)
            time.sleep(2)
