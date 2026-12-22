# Panel de 30 teclas v9.4 (versión cajón)

La RP Zero 2 W va dentro del cajón del panel. **A la RP no se suelda nada**: todo va por USB.
Mapas: `Mapa_conexiones_panel_30_cajon.png` y `Mapa_funciones_panel_30_cajon.png` (en la carpeta del panel).

## Instalar
1. Mantén BOOTSEL de la Pico de abajo, conéctala a la PC y copia `Pico1_panel_v9.4.uf2`.
2. Lo mismo con la Pico de arriba y `Pico2_panel_v9.4.uf2`.

## Conexiones
- **Hub de la RP:** puerto 1 tarjeta de sonido USB, 2 dongle Bluetooth, 3 Pico 1 (abajo), 4 afuera del cajón (organeta o mando USB).
- **Enlace entre Picos** (igual que antes): Pico 2 GP26 → Pico 1 GP28, Pico 1 GP27 → Pico 2 GP27, y GND común.
- **Barra de 5 botones en la Pico 2** (cada botón a GND): TEMA GP15, BATOCERA GP16, CONFIG GP17, METRÓNOMO GP18, APAGAR GP19.
- **Pico 1:** GIRAR sigue en GP15. El CONFIG viejo (GP19) se quitó: ese pin queda libre.
- **LEDs (16 WS2812 en GP16 de la Pico 1), en orden desde la Pico:**
  - 1-8: los 8 de abajo, alrededor del panel por debajo. El 1 es el de la esquina de abajo a la izquierda (visto de frente).
  - 9-12: metrónomo (tira de arriba, Beat 1 a la izquierda).
  - 13 AVISO, 14 BATOCERA, 15 MANDO BT, 16 MUSICAL (tira del lado, de arriba hacia abajo).
  - Resistencia de 330 Ω en el DIN y capacitor de 1000 µF entre 5V y GND, en el conector de la tira. 5V del cargador, GND común.
- Zumbador como antes.

## Los 3 modos
| Modo | Cómo se entra | Qué hace el panel |
|---|---|---|
| **Musical** (por defecto) | encender normal | MIDI (canal 10 de fábrica; recuerda el último) |
| **Mando Bluetooth** | CONFIG + BATOCERA (sin reiniciar; igual para volver) | 2 mandos Bluetooth (dongle = jugador 1, interno = jugador 2). Wi-Fi apagado mientras tanto |
| **Batocera** | encender con BATOCERA apretado (Batocera instalada desde la web) | 2 mandos USB de 15 botones (jugador 1 columnas 1-3, jugador 2 columnas 4-6) |

- **Volver de Batocera:** toca BATOCERA → la RP reinicia en modo musical.
- **Apagado seguro (los 3 modos):** mantén APAGAR 10 s. Pita cada segundo con AVISO en rojo; pitido largo al final. Soltar antes cancela.
- **Encender:** interruptor del cable de corriente.
- **Avisos:** musical 1 pitido verde, mando BT 2 azules, Batocera o reinicio 3 morados.
- **LED MUSICAL:** un color por modo de la RP: Sintetizador verde, Estilos naranja, Looper rojo, Sampler amarillo, Multipistas rosa.
- **TEMA + tecla** elige el tema de los 8 LEDs de abajo (el número que ves, 1 = abajo a la izquierda):
  - 1-10 fijos: rojo, naranja, amarillo, verde, turquesa, azul, morado, rosa, blanco cálido, blanco frío.
  - 11 arcoíris, 12 respiración, 13 persecución, **14 al tocar** (se encienden los LEDs cerca de la tecla que tocas), 15 rebote rojo, 16 destellos, 17 fuego, 18 mar, 19 policía, 20 navidad, 21 arcoíris rápido, 22 todo junto cambiando, 23 teatro, 24 cometa, 25 al compás (con el metrónomo), 26 morado y rosa, 27 se llena y se vacía, 28 estrellas de colores, 29 lava, 30 aurora.
  - **TEMA solo** pasa al siguiente (después del 30 vienen los LEDs apagados). Se recuerda.
- **METRÓNOMO:** enciende o apaga los Beat. Se recuerda.
- **Instalando Batocera:** los 8 LEDs de abajo son la barra (amarillo llenando, verde = terminó, rojo parpadeando = falló).
- **GIRAR** (solo en modo musical) da vuelta al teclado 90° en sentido antihorario. En vertical, la tira que queda arriba hace de metrónomo y la que queda al lado muestra los modos (AVISO arriba, MUSICAL abajo). Otro toque lo regresa. **CONFIG** en los primeros 1,5 s del arranque = Wi-Fi del ESP (si lo hay).

## Protocolo con la RP (canal 16)
- Panel → RP: CC102 volumen, CC103=127 apagado seguro, CC104 = 1 mando / 0 musical (cada 2 s en mando), notas = jugador*16 + botón en modo mando.
- RP → Panel: CC115 progreso de Batocera (0-100, 120 bien, 121 falló, 127 nada); CC116 modo de la RP (0 Sintetizador, 1 Estilos, 2 Looper, 3 Sampler, 4 Multipistas).
- En Batocera, los botones 30 y 31 del jugador 1 son «apagar» y «reiniciar» (los lee `/boot/rp-ordenes.py`).

## Sin probar en hardware
Arranque por partición en la Zero 2 W, Batocera desde la partición 3, los 2 mandos Bluetooth a la vez.
