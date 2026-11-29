# RP MIDI Studio - firmware de la Pico (CircuitPython 8 o 9).
# Pico A: 3 sliders (GP26, GP27, GP28) -> CC 21, 22, 23    + 23 botones (GP0 a GP22)
# Pico B: slider GP28 -> CC 24, joystick X GP26 -> CC 25, joystick Y GP27 -> CC 26 + 23 botones
# Botones: nota 36 + número (GP0 = 36, GP1 = 37, ...), canal 1, velocidad 100. Cada botón entre su GP y GND.
# La Pi decide qué hace cada uno (se asignan desde la web o la app). No hace falta tocar este archivo.
import time

import analogio
import board
import digitalio
import usb_midi

ROL = "A"                       # "A" o "B": igual que en boot.py
CANAL = 0                       # canal MIDI 1
NOTA_BASE = 36

if ROL == "A":
    ANALOGICOS = [(board.GP26, 21), (board.GP27, 22), (board.GP28, 23)]
    CENTRADOS = ()
else:
    ANALOGICOS = [(board.GP26, 25), (board.GP27, 26), (board.GP28, 24)]
    CENTRADOS = (25, 26)         # joystick: se calibra el centro al encender (no lo muevas)

out = usb_midi.ports[1]


def enviar(*datos):
    out.write(bytes(datos))


# --- botones ---------------------------------------------------------------------
botones = []
for i in range(23):
    pin = getattr(board, f"GP{i}")
    b = digitalio.DigitalInOut(pin)
    b.switch_to_input(pull=digitalio.Pull.UP)
    botones.append([b, True, 0.0])          # pin, estado anterior (True = suelto), último cambio


# --- sliders y potenciómetros -------------------------------------------------------
class Analogico:
    def __init__(self, pin, cc, centrado):
        self.adc = analogio.AnalogIn(pin)
        self.cc = cc
        self.centrado = centrado
        self.centro = 32768
        self.ultimo_raw = -9999
        self.ultimo_cc = -1
        if centrado:
            self.centro = self.leer()

    def leer(self):
        return sum(self.adc.value for _ in range(8)) // 8

    def valor(self, raw):
        if self.centrado:
            if raw >= self.centro:
                v = 64 + (raw - self.centro) * 63 // max(1, 65535 - self.centro)
            else:
                v = 64 - (self.centro - raw) * 64 // max(1, self.centro)
        else:
            v = raw * 127 // 65535
        return max(0, min(127, v))

    def revisar(self):
        raw = self.leer()
        if abs(raw - self.ultimo_raw) < 300:      # ruido del ADC
            return
        v = self.valor(raw)
        self.ultimo_raw = raw
        if v != self.ultimo_cc:
            self.ultimo_cc = v
            enviar(0xB0 | CANAL, self.cc, v)


analogicos = [Analogico(p, cc, cc in CENTRADOS) for p, cc in ANALOGICOS]
for a in analogicos:                             # valores iniciales para que la Pi arranque sincronizada
    a.revisar()

while True:
    ahora = time.monotonic()
    for n, b in enumerate(botones):
        suelto = b[0].value
        if suelto != b[1] and ahora - b[2] > 0.015:      # antirrebote de 15 ms
            b[1] = suelto
            b[2] = ahora
            if suelto:
                enviar(0x80 | CANAL, NOTA_BASE + n, 0)
            else:
                enviar(0x90 | CANAL, NOTA_BASE + n, 100)
    for a in analogicos:
        a.revisar()
    time.sleep(0.002)
