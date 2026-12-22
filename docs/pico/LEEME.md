# Firmware del panel de 30 teclas (2 Pico)

Firmware actual: **v9.3, versión cajón** (`PICO_PANEL_v9.3.ino`, compilado en `Pico1_panel_v9.3.uf2` y
`Pico2_panel_v9.3.uf2`): barra de 5 botones, 16 LEDs, modo Batocera (2 mandos USB) y modo mando Bluetooth.
Cómo se instala y el cableado: `NOTAS_PANEL_v9.3.md`.

La v9.1 (`NOTAS_PANEL_v9.1.md`) queda para el panel sin barra de 5 botones (CONFIG en GP19 de la Pico 1).

Desde la 0.26.0 se quitaron los firmwares viejos (CircuitPython con sliders y joystick, v7.0 y v8.1 con ALT,
CTRL y UNIFICAR por UART): ya no coinciden con el panel actual.
