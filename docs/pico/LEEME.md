# Firmware del panel de 30 teclas (2 Pico)

Firmware actual: **v9.4, versión cajón** (`PICO_PANEL_v9.4.ino`, compilado en `Pico1_panel_v9.4.uf2` y
`Pico2_panel_v9.4.uf2`): barra de 5 botones, 16 LEDs en el orden del cajón, 30 temas con TEMA + tecla, LED MUSICAL
con el color del modo, modo Batocera (2 mandos USB) y modo mando Bluetooth.
Cómo se instala y el cableado: `NOTAS_PANEL_v9.4.md`.

La v9.1 (`NOTAS_PANEL_v9.1.md`) queda para el panel sin barra de 5 botones (CONFIG en GP19 de la Pico 1).

Desde la 0.26.0 se quitaron los firmwares viejos (CircuitPython con sliders y joystick, v7.0 y v8.1 con ALT,
CTRL y UNIFICAR por UART): ya no coinciden con el panel actual.
