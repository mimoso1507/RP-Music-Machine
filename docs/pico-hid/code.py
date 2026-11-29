# Teclado HID casero para RP MIDI Studio con una Raspberry Pi Pico (CircuitPython).
#
# 1. Instala CircuitPython en la Pico: https://circuitpython.org/board/raspberry_pi_pico/
# 2. Copia la carpeta "adafruit_hid" del bundle de librerías a CIRCUITPY/lib/
#    https://circuitpython.org/libraries
# 3. Copia este archivo como CIRCUITPY/code.py
#
# Cada botón va entre el pin GPx y GND (sin resistencias). Al conectarla por USB a la
# Pi (o por el hub), RP MIDI Studio la ve como un teclado normal: en la web, pestaña
# Controles > "Aprender tecla", puedes asignar cada botón a la acción que quieras.
import time

import board
import digitalio
import usb_hid
from adafruit_hid.keyboard import Keyboard
from adafruit_hid.keycode import Keycode

# pin -> tecla. Por defecto: F1-F4 presets, flechas instrumento/transposición, F12 modo.
BOTONES = {
    board.GP2: Keycode.F1,
    board.GP3: Keycode.F2,
    board.GP4: Keycode.F3,
    board.GP5: Keycode.F4,
    board.GP6: Keycode.UP_ARROW,
    board.GP7: Keycode.DOWN_ARROW,
    board.GP8: Keycode.LEFT_ARROW,
    board.GP9: Keycode.RIGHT_ARROW,
    board.GP10: Keycode.R,      # reverb
    board.GP11: Keycode.C,      # chorus
    board.GP12: Keycode.ESCAPE,  # pánico
    board.GP13: Keycode.F12,    # CONFIG / LIVE
}

kbd = Keyboard(usb_hid.devices)
pines = []
for pin, tecla in BOTONES.items():
    io = digitalio.DigitalInOut(pin)
    io.switch_to_input(pull=digitalio.Pull.UP)
    pines.append([io, tecla, True])

while True:
    for p in pines:
        io, tecla, antes = p
        ahora = io.value
        if antes and not ahora:       # se apretó
            kbd.press(tecla)
        elif not antes and ahora:     # se soltó
            kbd.release(tecla)
        p[2] = ahora
    time.sleep(0.005)
