# Panel de 30 teclas v10.1: MIDI a la RP por UART

Va con RP MIDI Studio **0.33.0**. Solo se graba la **Pico 1** (`Pico1_panel_v10.1.uf2`); la Pico 2 sigue con la v9.8.

## Qué cambia respecto a la v10.0
- La Pico 1 manda **todo** su MIDI también por **GP22** (TX, 115200 baudios), incluido el canal 16 (APAGAR 10 s, volumen). Antes GP22 solo iba al ESP32 y sin el canal 16.
- Por USB sigue saliendo igual: en la PC o el celular funciona como siempre.
- Lo demás (teclas movidas, un solo pedal en GP18, GIRAR, 2 jugadores) igual que la v10.0.

## Conexión a la RP (3 cables)
| Pico 1 | RP Zero 2 W |
|---|---|
| GP22 (TX) | **GPIO15** (RX), pin físico 10 |
| GND | **GND**, pin físico 6 |
| VSYS (pin 39) | 5 V de la fuente (para alimentar el panel sin el USB) |

- **El USB de la Pico 1 ya no va al hub de la RP.** Si queda conectado al hub también, cada nota llegaría dos veces.
- Solo va un cable de datos (Pico → RP). Lo que la RP le mandaba al panel por USB ya no llega: el LED MUSICAL queda en verde, la barra de abajo no se llena al APAGAR (la RP igual se apaga) y el panel no recibe el tempo ni el modo Estilos.

Compilado con arduino-pico 6.5.0, USB Stack «Adafruit TinyUSB», `ROL_PICO 1`. Sin probar en el panel.
