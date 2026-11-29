# Pico MIDI v8.1 (30 teclas)

Un solo `.ino`; cambia `ROL_PICO` (1 o 2) antes de compilar.

| Pico 1 | Uso | Pico 2 | Uso |
|---|---|---|---|
| GP0-14 | teclas 0-14 | GP0-14 | teclas 15-29 |
| GP19 | ALT | GP26 | UART TX a Pico 1 |
| GP20 | CTRL | GP27 | UART RX de Pico 1 |
| GP21 | UNIFICAR | | |
| GP22 / GP26 | TX / RX a RP (GPIO15 / GPIO14) | | |
| GP27 / GP28 | TX / RX a Pico 2 | | |

Cruce: Pico1 GP27 -> Pico2 GP27; Pico2 GP26 -> Pico1 GP28. Tierras comunes.
Teclado 6x5: tecla 0 abajo a la izquierda = nota 60. Funciones ALT y CTRL: ver `docs/CAMBIOS.md` (0.10.0).
