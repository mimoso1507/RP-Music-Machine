# Pico v7.0: una sola versión para las dos Pico, con enlace UART

Archivo: `PICO_MIDI_v7.0.ino`. Arriba del archivo está `#define ROL_PICO 1` (Pico de abajo) o `2` (Pico de arriba). Es lo único que cambias entre las dos.

Arduino IDE: placa "Raspberry Pi Pico" (arduino-pico), Tools > USB Stack = "Adafruit TinyUSB".

## Conexión
| Pico 1 (abajo) | Pico 2 (arriba) |
|---|---|
| GP0 a GP14 pads del panel, GP15 tecla extra (nota 90) | GP0 a GP14 pads del panel, GP15 tecla extra (nota 91) |
| GP16 ALT, GP17 CTRL, GP20 SAVE, GP22 LOAD | (sin botones de modificación) |
| GP21 UNIFICAR | |
| GP18 TX a RP GPIO15, GP19 RX desde RP GPIO14 | GP18 TX a Pico 1 GP27, GP19 RX desde Pico 1 GP26 |
| GP26 TX a Pico 2 GP19, GP27 RX desde Pico 2 GP18 | |
| VSYS a 5 V de la RP, GND común | VSYS a 5 V de la RP, GND común |

TX siempre va con RX, nunca TX con TX. El zumbador y el NeoPixel de la Pico ya no existen: la RP hace los pitidos y las luces.

## Qué hace
- **Unir o separar**: GP21 en la Pico 1 recorre solo Pico 1, solo Pico 2 y unidas (por defecto unidas). Los dos LED junto a ese botón (posiciones 60 y 61 de la cadena) muestran cuál: izquierdo = Pico 1, derecho = Pico 2, los dos = unidas.
- **Unidas**: un solo teclado cromático. Pico 1 son las notas 60 a 74, Pico 2 las 75 a 89, y las teclas extra 90 y 91. Octava, sustain, transposición, canal, escala y split se comparten: lo que cambies en una Pico se lo manda a la otra. Las escalas siguen hacia las notas agudas. SAVE y LOAD guardan o cargan la misma ranura en las dos. Los acordes (hasta 4 notas por pad) siempre son de cada Pico.
- **Solo Pico 1 o solo Pico 2**: ALT, CTRL, SAVE y LOAD solo llegan a la Pico elegida; la otra solo toca.
- **ALT, CTRL, SAVE y LOAD** funcionan como en la v6.0, con ALT + CTRL (en cualquier orden y sin límite de rapidez) para elegir canal con el siguiente pad.
- **Enlace**: la RP contesta cada segundo; mientras contesta, todo viaja por UART (230400 baudios). Si la RP no contesta, las Pico mandan MIDI por USB como respaldo.
- **Botones rojos de abajo**: la RP usa por defecto los 11 primeros pads de la Pico 1 (filas 6, 5 y el primero de la 4) como botones de función f1 a f11 de cada modo; esos pads no suenan. Se cambia en la web.

## Protocolo (para quien quiera mirarlo)
Trama: `A5, destino, origen, tipo, largo, datos, crc8`. Destinos 0 RP, 1 Pico 1, 2 Pico 2. Tipos: `N` nota (`[pad, estado, d1, d2]`), `D` pad (`[pad, 1 o 0]`), `K` modificadores, `P` parámetros comunes, `C` orden de ranura, `T` estado, `A` aviso, `H` latido de la RP.
