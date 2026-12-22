# Panel de 30 teclas v9.3 (versión cajón)

La RP Zero 2 W va dentro del cajón del panel. **A la RP no se suelda nada**: todo va por USB.
Mapas: `Mapa_conexiones_panel_30_cajon.png` y `Mapa_funciones_panel_30_cajon.png` (en la carpeta del panel).

## Instalar
1. Mantén BOOTSEL de la Pico de abajo, conéctala a la PC y copia `Pico1_panel_v9.3.uf2`.
2. Lo mismo con la Pico de arriba y `Pico2_panel_v9.3.uf2`.

## Conexiones
- **Hub de la RP:** puerto 1 tarjeta de sonido USB, 2 dongle Bluetooth, 3 Pico 1 (abajo), 4 afuera del cajón (organeta o mando USB).
- **Enlace entre Picos** (igual que antes): Pico 2 GP26 → Pico 1 GP28, Pico 1 GP27 → Pico 2 GP27, y GND común.
- **Barra de 5 botones en la Pico 2** (cada botón a GND): TEMA GP15, BATOCERA GP16, CONFIG GP17, METRÓNOMO GP18, APAGAR GP19.
- **Pico 1:** GIRAR sigue en GP15. El CONFIG viejo (GP19) se quitó: ese pin queda libre.
- **LEDs (16 WS2812 en GP16 de la Pico 1):** 0 AVISO, 1-4 Beat, 5 MUSICAL, 6 MANDO BT, 7 BATOCERA, 8-15 los 8 de abajo.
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
- **TEMA:** cambia los 8 LEDs de abajo (arcoíris, respiración, persecución, fijos rojo/verde/azul/morado/blanco cálido, apagados). **METRÓNOMO:** enciende o apaga los Beat. Se recuerdan.
- **Instalando Batocera:** los 8 LEDs de abajo son la barra (amarillo llenando, verde = terminó, rojo parpadeando = falló).
- **GIRAR** solo funciona en modo musical. **CONFIG** en los primeros 1,5 s del arranque = Wi-Fi del ESP (si lo hay).

## Protocolo con la RP (canal 16)
- Panel → RP: CC102 volumen, CC103=127 apagado seguro, CC104 = 1 mando / 0 musical (cada 2 s en mando), notas = jugador*16 + botón en modo mando.
- RP → Panel: CC115 progreso de Batocera (0-100, 120 bien, 121 falló, 127 nada).
- En Batocera, los botones 30 y 31 del jugador 1 son «apagar» y «reiniciar» (los lee `/boot/rp-ordenes.py`).

## Sin probar en hardware
Arranque por partición en la Zero 2 W, Batocera desde la partición 3, los 2 mandos Bluetooth a la vez.
