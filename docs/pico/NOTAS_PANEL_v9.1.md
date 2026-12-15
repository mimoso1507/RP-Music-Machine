# Panel de 30 teclas v9.1 (botón Config, un solo USB)

**Novedad v9.1:** el equipo conectado puede pedir un canal al conectarse (CC 113 por el canal 16, valor 1-16).
El cartucho ESP32 pide el canal 10 (batería). Es temporal: no se guarda, Config + Canal lo cambia, y al
desconectar el USB vuelve tu canal. Solo cambia la Pico 1; la Pico 2 puede seguir con la v9.0.

Un solo `.ino` (`PICO_PANEL_v9.1.ino`) para las dos Pico; cambia `ROL_PICO` (1 o 2) antes de compilar.
Ya compilados: `Pico1_panel_v9.1.uf2` y `Pico2_panel_v9.1.uf2` (en los archivos del proyecto, carpeta `panel/firmware_v9.1`).

## Subir el firmware (sin Arduino IDE)
1. Mantén apretado el botón BOOTSEL de la Pico y conéctala a la PC: aparece el disco `RPI-RP2`.
2. Arrastra el `.uf2` que le toca (Pico1 a la de abajo, Pico2 a la de arriba). Se reinicia sola.
3. La Pico 1 aparece en la RP como dispositivo MIDI **RP-PANEL-30**.

## Cableado
| Pico 1 (abajo, va por USB a la RP) | Uso | Pico 2 (arriba) | Uso |
|---|---|---|---|
| GP0–GP14 | teclas 1–15 (cada una a GND) | GP0–GP14 | teclas 16–30 |
| GP19 | botón **Config** (a GND) | GP26 | TX → GP28 de la Pico 1 |
| GP18 / GP20 / GP21 | pedales 1 / 2 / 3 (a GND) | GP27 | RX ← GP27 de la Pico 1 |
| GP16 | DIN del LED WS2812B (5 V a VBUS pin 40) | VSYS (pin 39) | a VSYS de la Pico 1 |
| GP17 | zumbador activo: pata roja; negra a GND | GND | a GND de la Pico 1 |
| GP27 / GP28 | TX / RX hacia la Pico 2 | | |

Las teclas se numeran como notas: la 1 es la de abajo a la izquierda, filas de 6.

## Config sostenido + tecla (fila de arriba primero)
| | col 1 | col 2 | col 3 | col 4 | col 5 | col 6 |
|---|---|---|---|---|---|---|
| fila 5 | LED on/off | Zumbador on/off | Fuerza − | Fuerza + | Humanizar | Bloqueo |
| fila 4 | Split → tecla 1–10 | Acorde on/off | Grabar acorde | Girar 90° | Guardar → 1–16 | Cargar → 1–16 |
| fila 3 | Volumen − | Volumen + | Sustain −0,4 s | Sustain +0,4 s | Canal → 1–16 | Escala → 1–30 |
| fila 2 | Transp. − izq. | Transp. + izq. | Rasgueo → 1–5 | Transp. − der. | Transp. + der. | Layer → canal 1–16 |
| fila 1 | Octava − izq. | Octava + izq. | Arpegiador → 1–6 | Octava − der. | Octava + der. | (libre) |

«→» = función de dos tiempos: Config + función, sueltas, y tocas la tecla de la opción (8 s para elegir; un toque de Config cancela).

- **Config solo:** doble toque rápido = pánico. Mantener 10 s = pide apagar la RP; otro toque de Config lo confirma (15 s para hacerlo).
- **Split:** 1 = canales 1/2 · 2 = 3/4 · 3 = 5/6 · 4 = 7/8 · 5 = 9/1 · 6 = 11/12 · 7 = 13/14 · 8 = 15/16 (impar a la izquierda). 9 = batería a la izquierda + tu canal a la derecha; 10 = tu canal a la izquierda + batería a la derecha. La misma tecla otra vez quita el split. Corte físico de 3 + 3 columnas.
- **Octava y transposición:** sin split, las de izquierda y derecha cambian todo el panel.
- **Acordes:** Grabar → tocas la tecla destino (o un pedal) → hasta 4 notas; se guarda al llegar a 4 o al tocar otra vez el destino. Destino dos veces sin notas = borra ese acorde. Config + Grabar mantenidas 5 s = borra los acordes del canal. 30 acordes por canal (480) más los 3 pedales. El acorde guarda las notas tal cual (no cambia con escala, octava ni transposición); el sustain sí se aplica.
- **Canal 10:** 30 percusiones en todo el panel; en un split, 15 percusiones en su mitad.
- **Sustain:** 0 a 10 s en pasos de 0,4 s; al soltar la última tecla el sonido se desvanece en ese tiempo.
- **Rasgueo:** 1 = apagado, 2–5 = 10 / 20 / 40 / 80 ms entre las notas del acorde.
- **Arpegiador:** 1 = apagado, 2 = negras, 3 = corcheas, 4 = semicorcheas, 5 = tresillos de corchea, 6 = tresillos de semicorchea, al tempo de la RP.
- **Pedales:** el 1 es sustain de fábrica. Config + pedal + tecla de función le asigna esa función. Un pedal con acorde grabado toca el acorde.
- **Memorias:** 16 (canal, escala, octavas, transposiciones, sustain, giro, acorde, split, layer, fuerza, rasgueo, arpegiador).
- **Respaldo:** desde la web de la RP, pestaña Panel → «Panel de 30 teclas (respaldo)».
- **Estilos de la RP en «solo acordes»:** las teclas no suenan; mandan su número y la RP pone el acorde del mapa.

## LED
Verde = normal · azul = Config apretado · amarillo = esperando la tecla de una opción · rojo parpadeando = grabando acorde o
apagado pedido · morado = bloqueo · cian = Estilos · naranja = canal 10 · naranja parpadeando = la Pico 2 no contesta.

## Zumbador
1 pitido = hecho · 2 = guardado o apagado · 3 = pánico o máximo · 4 = no se puede · largo = apagado confirmado o borrado.
