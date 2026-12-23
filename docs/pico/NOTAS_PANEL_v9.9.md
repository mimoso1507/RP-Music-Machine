# Panel de 30 teclas v9.9 (solo lo musical)

Va con **RP MIDI Studio 0.32.0**, que quitó Batocera y el modo mando Bluetooth.

## Qué cambia respecto a la v9.8
- **Solo la Pico 1 (la de abajo) cambia.** La Pico 2 queda igual que la v9.8 (`Pico2_panel_v9.9.uf2` es el mismo programa: no hace falta grabarla de nuevo).
- **Siempre empieza en el canal 10** al encender. El canal que elijas dura hasta que apagues.
- **BATOCERA apretado al encender ya no cambia nada:** el panel siempre se presenta como MIDI («RP-PANEL-30»).
- **CONFIG + BATOCERA ya no hace nada** (antes era el modo mando Bluetooth). El botón BATOCERA solo da 4 pitidos.
- Los LEDs BATOCERA y MANDO BT quedan apagados.
- Todo lo demás igual: GIRAR, 2 jugadores frente a frente, TEMA, METRÓNOMO, APAGAR 10 s, pines de la v9.8.

## Instalar
1. Mantén BOOTSEL de la Pico de abajo, conéctala a la PC y copia `Pico1_panel_v9.9.uf2`.
2. (La Pico de arriba puede quedarse con la v9.8.)

Compilado con arduino-pico 6.5.0, USB Stack «Adafruit TinyUSB», `ROL_PICO 1` (y `2` para la Pico 2). Sin probar en el panel.
