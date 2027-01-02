# Firmware del panel de 30 teclas (2 Pico)

Firmware actual: **v10.7** (`PICO_PANEL_v10.7.ino`): la Pico 1 (`Pico1_panel_v10.7.uf2`) manda su MIDI a la RP
por **UART** (GP22 → GPIO15 y GPIO14 → GP18, con GND común; sin pedal), sin el USB de datos; las 4 teclas de GPIO dañados de la Pico 2
se leen en la Pico 1 (v10.0). La Pico 2 sigue con la v9.8 (`Pico2_panel_v9.9.uf2`, idéntica). Barra de 5 botones
(TEMA GP28, GIRAR GP21 desde la v10.2, CONFIG GP17, METRÓNOMO GP15, APAGAR GP19 en la Pico 2), 16 LEDs, siempre empieza
en el canal 10. Luces de «RP lista» (8 de abajo en blanco) y «RP apagada» (8 de arriba en rojo) desde la v10.2. Luces de modo (tira del metrónomo en azul), señales en la tira de estado y CONFIG + tecla 6 = siguiente modo
desde la v10.3. Multipistas con las teclas (platos / órdenes), Do central al encender y batería de 18 desde la v10.4. TAP TEMPO (CONFIG + METRÓNOMO) desde la v10.5. TEMA mantenido = apagar los LEDs de abajo, dos toques = «al tocar», brillo propio desde la web y sin eco del sustain desde la v10.6. METRÓNOMO con 1 toque / 2 toques / 3 s y el sustain sin callar el metrónomo desde la v10.7.
Cómo se conecta e instala: `NOTAS_PANEL_v10.7.md`.

La v9.1 (`NOTAS_PANEL_v9.1.md`) queda para el panel sin barra de 5 botones (CONFIG en GP19 de la Pico 1).

Desde la 0.26.0 se quitaron los firmwares viejos (CircuitPython con sliders y joystick, v7.0 y v8.1 con ALT,
CTRL y UNIFICAR por UART): ya no coinciden con el panel actual.
