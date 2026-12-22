#!/usr/bin/env python3
"""RP MIDI Studio dentro de Batocera: órdenes del panel de 30 teclas.

El panel (firmware v9.3) en Batocera es «RP-PANEL-30 Jugador 1» y «Jugador 2». Dos botones del mando 1 que no
están en el panel físico llevan órdenes:
  botón 30 (BTN_TRIGGER_HAPPY14) = APAGAR mantenido 10 s  -> apagado seguro
  botón 31 (BTN_TRIGGER_HAPPY15) = BATOCERA tocado        -> reiniciar (vuelve a RP MIDI Studio)
Solo usa la biblioteca estándar (lee /dev/input/eventX directo).
"""
import glob
import os
import struct
import subprocess
import time

NOMBRE = "RP-PANEL-30 Jugador 1"
EV_KEY = 1
APAGAR, REINICIAR = 0x2cd, 0x2ce
FMT = "llHHi" if struct.calcsize("l") == 8 else "iiHHi"
TAM = struct.calcsize(FMT)


def buscar():
    for d in glob.glob("/sys/class/input/event*"):
        try:
            name = open(os.path.join(d, "device", "name")).read().strip()
        except OSError:
            continue
        if NOMBRE in name:
            return "/dev/input/" + os.path.basename(d)
    return None


def hacer(cmd):
    print("orden:", cmd, flush=True)
    subprocess.run(["sync"])
    if cmd == "apagar":
        for c in (["shutdown", "-h", "now"], ["poweroff"]):
            try:
                subprocess.Popen(c)
                return
            except OSError:
                pass
    else:
        for c in (["shutdown", "-r", "now"], ["reboot"]):
            try:
                subprocess.Popen(c)
                return
            except OSError:
                pass


def main():
    while True:
        dev = buscar()
        if not dev:
            time.sleep(2)
            continue
        try:
            with open(dev, "rb") as f:
                while True:
                    data = f.read(TAM)
                    if len(data) < TAM:
                        break
                    _s, _us, typ, code, val = struct.unpack(FMT, data)
                    if typ == EV_KEY and val == 1 and code in (APAGAR, REINICIAR):
                        hacer("apagar" if code == APAGAR else "reiniciar")
                        time.sleep(30)
        except OSError:
            time.sleep(1)


if __name__ == "__main__":
    main()
