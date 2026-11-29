# Firmware de las dos Pico (MIDI USB)

Cada Pico se ve como un dispositivo MIDI USB llamado `RP-PICO-A` o `RP-PICO-B`. La Pi las reconoce
por ese nombre: no suenan solas, solo mandan botones, sliders y joystick.

## Instalar (una vez por placa)

1. Pon CircuitPython 8 o 9 en la Pico (https://circuitpython.org/board/raspberry_pi_pico/).
2. Copia `boot.py` y `code.py` al disco `CIRCUITPY`.
3. En **los dos archivos** cambia `ROL = "A"` por `"B"` en la segunda placa.
4. Desconecta y vuelve a conectar. La Pi debe mostrarla en Inicio > Dispositivos MIDI.

## Cableado

| | Pico A | Pico B |
|---|---|---|
| GP26 | slider 1 → CC 21 (Reverb) | joystick X → CC 25 |
| GP27 | slider 2 → CC 22 (Chorus) | joystick Y → CC 26 |
| GP28 | slider 3 → CC 23 (Release) | slider → CC 24 (Volumen general) |
| GP0 a GP22 | 23 botones, cada uno entre el pin y GND | igual |

Sliders y potenciómetros: extremos a 3V3 (pin 36) y GND analógica (pin 33), cursor al GP. El joystick
se calibra al encender: no lo muevas en ese momento.

Los botones mandan las notas 36 a 58 (GP0 = 36). En la web (pestaña Panel) se asigna la función de cada
botón por modo. El joystick no tiene botón (clic) asignado.
