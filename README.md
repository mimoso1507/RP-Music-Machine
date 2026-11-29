# RP MIDI Studio

Sistema para **Raspberry Pi Zero 2 W** que la convierte en un módulo de sonido MIDI: conectas tu teclado (por ejemplo una Yamaha PSR-E363) por USB o tus controladores BLE-MIDI (ESP32) y suena por la tarjeta de sonido USB, con la menor latencia posible. Se configura desde el celular por Wi-Fi.

## Instalar

1. Descarga la última `rp-midi-studio-X.Y.Z.img.xz` desde [Releases](../../releases).
2. Grábala en la microSD con Raspberry Pi Imager ("Use custom", **sin** personalizar usuario ni Wi-Fi) o con balenaEtcher.
3. Conecta el hub USB, la tarjeta de sonido y el teclado. Enciende (el primer arranque tarda 1–2 minutos).
4. Conéctate al Wi-Fi **RP-MIDI-STUDIO** (clave **midistudio**) y abre **http://192.168.4.1**

## Modos CONFIG y LIVE

La Zero 2 W tiene un solo chip y una sola antena para Wi-Fi y Bluetooth. Si los dos trabajan a la vez, el BLE-MIDI puede tener retrasos irregulares. Por eso hay dos modos:

| Modo | Wi-Fi | Para qué |
|---|---|---|
| **CONFIG** | Punto de acceso encendido | Configurar desde la web, subir SoundFonts, emparejar Bluetooth |
| **LIVE** | Apagado | Tocar: el Bluetooth tiene la antena para él solo |

Formas de cambiar de modo (todas configurables en la web, pestaña Controles):

- **Botones del panel (recomendado para tocar en vivo):** SHIFT + CTRL sostenidos 1 segundo (ver "Panel todo en uno"). Si mantienes SHIFT apretado al encender, arranca siempre en CONFIG (sirve de rescate). Con el panel apagado (`panel.enabled` en la configuración) vuelve el botón único de la v0.1 en GPIO17.
- **Combinación de notas:** mantener juntas la nota más grave (36) y la más aguda (96) durante 1 segundo. Funciona con cualquier teclado sin cables extra; puedes cambiar las notas.
- **Atajo de teclado:** F12 en un teclado de PC USB, Bluetooth o tu RP Pico.
- **Botón de tu ESP32:** asígnale "Cambiar modo" con "Aprender botón MIDI".

El LED verde de la Pi indica el modo: parpadeo lento = CONFIG, fijo = LIVE, parpadeo rápido = no hay tarjeta de sonido.

En "Ajustes > Al encender" eliges si arranca en CONFIG, en LIVE o en el último modo usado.

## Latencia

- FluidSynth escribe directo a la tarjeta USB por ALSA (sin JACK ni PipeWire): **64 muestras × 3 periodos a 48 kHz ≈ 4 ms** de buffer.
- Los teclados se conectan directo a FluidSynth dentro de ALSA. Los atajos se leen por una copia aparte, así que no agregan retardo.
- Split, layer y transposición usan el router interno de FluidSynth (sin pasar por Python).
- CPU fija en modo performance, prioridad de tiempo real para el audio, interrupciones con hilos (`threadirqs`), sin ahorro de energía USB y sin audio HDMI.
- BLE-MIDI con intervalo de conexión de 7,5–11,25 ms (lo mínimo que permite Bluetooth LE).

Si escuchas chasquidos: Ajustes > Buffer 128 × 2 (5,3 ms) o baja la polifonía (64 por defecto). Usa una fuente de 5 V 2,5 A; con voltaje bajo la Pi se frena y la web lo avisa.

## Montaje con DAC I2S (v0.5)

| Pieza | Conexión (GPIO / pin) |
|---|---|
| DAC PCM5102A | BCK 18 (pin 12), LRCK 19 (pin 35), DIN 21 (pin 40); SCK, FLT, DEMP y FMT a GND; XSMT a 3,3 V |
| LEDs WS2812B | datos GPIO13 (pin 33), 5 V aparte, GND común |
| Zumbador activo | GPIO27 (pin 13) |
| Pantalla TFT | MOSI 10, MISO 9, SCK 11, CS 8, DC 25, RST 26, luz 12; táctil CS 7, IRQ 5 |
| Apagado seguro | GPIO3 (pin 5) a GND |
| Botón MODO (toque = siguiente, mantener 2,5 s = entrar) | GPIO17 (pin 11) a GND |
| Sustain | GPIO22 a GND |
| Miniatura 6 x 5, luz, zumbador, pantalla | GPIO2, 4, 6, 16 (cada uno a GND): apagan o encienden miniatura, zumbador, LEDs principales y pantalla |
| Pedales 1 y 2 | GPIO23 y 24 a GND (asignables) |
| Miniatura de luces | 30 WS2812B en la misma cadena de GPIO13 (después de los 22 primeros, en serpentina: fila 1 de izquierda a derecha, fila 2 de derecha a izquierda...) |
| LEDs de las pistas | 8 WS2812B más, al final de la misma cadena (1 por pista, posiciones 52 a 59): el color es el estado, el brillo de fondo avanza con el bucle y late con cada tiempo del metrónomo |
| LEDs de unión de las Pico | 2 WS2812B más al final de la cadena (posiciones 60 y 61), junto al botón UNIFICAR de la Pico 1 |

## Modos completos (v0.4)

Estilos Yamaha `.sty` (se suben en la pestaña Estilos), Looper de 8 pistas, Sampler de 11 pads, Grabador multipista y extras del Sintetizador (arpegiador, metrónomo). Cada tecla, nota MIDI o botón Pico se asigna por separado a cada modo (Controles → "Teclas y botones por modo"); el LED de estado de la RP da el aviso visual. Ver `docs/CAMBIOS.md`.

## Panel todo en uno (v0.2) sin botones soldados (v0.3)

Desde la v0.3 el panel se maneja por defecto con **teclado HID USB** (Shift, Ctrl, teclas 1 a 9, 0 y -, flechas = joystick, espacio = sustain) y **dispositivos MIDI USB** (tus Pico u otros), todo reasignable en la web (Panel > Entradas). Los botones soldados siguen soportados: se activan en esa misma pestaña. La tabla de pines de abajo solo aplica si los activas.


Cinco modos: **Sintetizador, Estilos, Looper, Sampler y Grabador**. Cada uno tiene su LED WS2812B; solo el activo se enciende (verde 30 %).

| Pieza | Conexión |
|---|---|
| Botones | Cada uno entre su GPIO y GND: SHIFT 17, CTRL 4, botones 1 a 11 = 2, 6, 14, 15, 16, 18, 19, 20, 21, 23, 24 |
| Apagado seguro | GPIO3 (pin 5) a GND |
| LEDs WS2812B | GPIO13 (pin 33), cadena en serie, 5 V aparte |
| Zumbador activo | GPIO27 (con transistor NPN si es de 5 V) |
| Pedal de sustain | GPIO22 a GND (al pisarlo manda CC64) |
| TFT 2.8" | MOSI 10, SCK 11, CS 8, DC 25, RST 26, luz de fondo 12 |
| Táctil | T_DO 9, T_CS 7, T_IRQ 5 (más MOSI y SCK compartidos) |
| 2 Pico | USB, firmware en [`docs/pico`](docs/pico/LEEME.md) |

Los pines de los botones, la posición de cada LED en la cadena y todo lo demás están en `/var/lib/midistudio/config.json` (`panel`).

**Cómo se usa**
- SHIFT y CTRL no hacen nada solos. **SHIFT + botón 8 / 9 / 10 / 11** = Guardar / Cargar / Modo / Efectos.
- **SHIFT sostenido 1,5 s** (LED SHIFT azul parpadeando): el joystick navega la pantalla y CTRL acepta. SHIFT corto = volver.
- **SHIFT + CTRL sostenidos 1 s**: cambia CONFIG / LIVE.
- Guardar: 16 espacios, nombre con el teclado en pantalla. Cargar: lista de los 16 con su nombre.
- Sliders de las Pico: Reverb, Chorus, Release y Volumen general (se reasignan en la web, pestaña Panel).
- Joystick: Sintetizador = pitch bend (Y) y wah-wah (X). Estilos = tempo ±1 (Y) y tono ±1 (X).
- Estilos: botones 1 a 9 = Play/Stop, Sync Start, Main A, B, C, Intro A, B, Ending A, B. Los cambios se aplican al instante, en el siguiente beat (por defecto) o en el siguiente compás.
- Grabador: graba en cualquier modo a archivos `.mid` que se bajan desde la web. Botón 10 en Sintetizador y Estilos, botón 1 en Grabador.
- La primera vez que arranca con pantalla y táctil pide tocar tres cruces para calibrar (cualquier botón cancela). Se repite en Inicio > Táctil.

**Falta**: que suenen los archivos `.sty`, el Looper, el Sampler y la grabación de audio.

## Qué se puede configurar en la web

- **Sonidos:** subir y borrar SoundFonts `.sf2`/`.sf3`. Viene GeneralUser GS (32 MB, General MIDI).
- **Canales:** instrumento, volumen, paneo, envío de reverb/chorus por canal; ignorar los cambios de programa que mande el teclado.
- **Zonas:** split y layer (ej. bajo a la izquierda y piano a la derecha), transposición general.
- **Efectos:** volumen general, volumen de la tarjeta, reverb y chorus.
- **Presets:** 16 memorias con todo lo anterior, para cambiar de sonido en vivo con un botón.
- **Bluetooth:** buscar, conectar, reconectar solo, olvidar. Teclados Bluetooth: si piden clave, la web muestra el número que hay que escribir.
- **Controles:** botones MIDI aprendibles (notas, CC o cambios de programa de tu ESP32, pedales o pads), combinación de notas, botón GPIO y atajos de teclado.
- **Dispositivos MIDI:** marcar uno como "Solo control" (sus botones hacen acciones pero no suenan) o "Ignorar".

## Acciones disponibles

Cambiar modo, reverb/chorus encender/apagar y subir/bajar, volumen general, siguiente/anterior instrumento de un canal, cargar preset N, siguiente/anterior preset, transponer ±1 o a 0, silenciar canal, pánico (apaga todas las notas) y nota de prueba.

## Tus ESP32 BLE-MIDI

Cualquier firmware que anuncie el servicio BLE-MIDI estándar (por ejemplo las librerías `BLE-MIDI` de lathoub o `ESP32-BLE-MIDI` de max22-) aparece en la pestaña Bluetooth como "BLE-MIDI". Al conectarlo queda guardado y se reconecta solo cada vez que lo enciendes, también en modo LIVE. Para botones, lo más cómodo es que manden **Control Change con valor 127 al apretar y 0 al soltar**: la acción se ejecuta al apretar.

## Teclado HID con RP Pico

Una Pico con firmware de teclado se ve como un teclado normal. En [`docs/pico-hid/code.py`](docs/pico-hid/code.py) hay un ejemplo en CircuitPython con 12 botones (F1–F4, flechas, R, C, Esc, F12). En la web usa "Aprender tecla" para asignar cada botón.

Otra opción: si tu Pico manda MIDI USB en vez de teclas, también funciona directo como dispositivo MIDI.

## Atajos de teclado por defecto

| Tecla | Acción |
|---|---|
| F1–F4 | Presets 1–4 |
| ↑ / ↓ | Instrumento siguiente / anterior (canal 1) |
| ← / → | Transponer −1 / +1 |
| R / C | Reverb / chorus encender-apagar |
| + / − (teclado numérico) | Volumen general |
| Esc | Pánico |
| F12 | CONFIG / LIVE |

## Acceso técnico

- SSH en modo CONFIG: `ssh pi@192.168.4.1`, clave `midistudio`.
- Registro: `journalctl -u midistudio -f`
- Configuración: `/var/lib/midistudio/config.json`. SoundFonts: `/var/lib/midistudio/soundfonts/`.

## Desarrollo

- `python3 -m pytest -q tests` — pruebas.
- `python3 tools/dev_server.py` — la interfaz web en tu PC con un sintetizador simulado (http://localhost:8080).
- La imagen se genera en GitHub Actions con "Run workflow" (pestaña Actions) y se publica en Releases como `vX.Y.Z` según el archivo `VERSION`. Se puede generar en una PC Linux con `sudo build/build-image.sh`.

Licencia del SoundFont incluido: ver `assets/soundfonts/GeneralUser-GS-LICENSE.txt`.
