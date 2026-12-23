# Firmware del panel de 30 teclas (2 Pico)

Firmware actual: **v9.9, solo lo musical** (`PICO_PANEL_v9.9.ino`, compilado en `Pico1_panel_v9.9.uf2` y
`Pico2_panel_v9.9.uf2`): barra de 5 botones (TEMA GP28, BATOCERA GP21 sin uso, CONFIG GP17, METRÓNOMO GP15,
APAGAR GP19 en la Pico 2), 16 LEDs, siempre empieza en el canal 10. Desde la 0.32.0 ya no hay Batocera ni modo
mando Bluetooth. Cómo se instala: `NOTAS_PANEL_v9.9.md`.

La v9.1 (`NOTAS_PANEL_v9.1.md`) queda para el panel sin barra de 5 botones (CONFIG en GP19 de la Pico 1).

Desde la 0.26.0 se quitaron los firmwares viejos (CircuitPython con sliders y joystick, v7.0 y v8.1 con ALT,
CTRL y UNIFICAR por UART): ya no coinciden con el panel actual.
