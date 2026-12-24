# Panel de 30 teclas v10.1: MIDI a la RP por UART

Va con RP MIDI Studio **0.33.0**. Solo se graba la **Pico 1** (`Pico1_panel_v10.1.uf2`); la Pico 2 sigue con la v9.8.

## Qué cambia respecto a la v10.0
- Enlace con la RP por **UART** (115200 baudios):
  - **GP22 (TX)**: la Pico 1 manda **todo** su MIDI, incluido el canal 16 (APAGAR 10 s, volumen).
  - **GP18 (RX)**: la RP le manda las luces y avisos (color del modo en el LED MUSICAL, barra de abajo al APAGAR,
    tempo, Estilos).
- **Se quita el pedal** (GP18 ahora es el RX del UART).
- Por USB sigue saliendo igual: en la PC o el celular funciona como siempre.
- Lo demás (teclas movidas, GIRAR, 2 jugadores) igual que la v10.0.

## Conexión a la RP
| Pico 1 | RP Zero 2 W |
|---|---|
| GP22 (TX) | **GPIO15** (RX), pin físico 10 |
| GP18 (RX) | **GPIO14** (TX), pin físico 8 |
| GND | **GND**, pin físico 6 |
| VSYS (pin 39) | 5 V de la fuente (alimenta el panel sin el USB) |

- **El USB de la Pico 1 ya no va al hub de la RP.** Si queda conectado al hub también, cada nota llegaría dos veces.
- Después de actualizar la RP a la 0.33.0, apágala y enciéndela una vez (el UART se activa al arrancar).

Compilado con arduino-pico 6.5.0, USB Stack «Adafruit TinyUSB», `ROL_PICO 1`. Sin probar en el panel.
