# Interfaz (REST) de RP MIDI Studio

La usa la web, y la usarán la app Android y la copia HTML. Disponible en modo CONFIG en `http://192.168.4.1`. JSON, sin clave.

| Método y ruta | Para qué |
|---|---|
| `GET /api/status` | Estado: modo, audio, dispositivos MIDI, eventos, panel (modo, pantalla, grabación, estilo) |
| `GET /api/config` | Toda la configuración y la lista de acciones |
| `GET /api/panel` | Botones por modo, SHIFT, sliders, joystick, entradas (teclas y MIDI), hardware |
| `POST /api/panel` | Guarda cualquiera de esos campos (`buttons`, `shift_map`, `sliders`, `inputs`, `hardware`, `quantize`, `metro_leds`, `buzzer`, `joystick`) |
| `POST /api/panel/button` | `{"name":"shift\|ctrl\|f1..f11\|sustain\|pa1..\|pb1..\|joy_up..","pressed":true}` pulsa un botón virtual (sin `pressed`: pulsa y suelta) |
| `POST /api/panel/joystick` | `{"axis":"x\|y","value":0..127}` |
| `POST /api/action` | `{"action":"preset","arg":3}` ejecuta cualquier acción (modo, grabar, estilos...) |
| `POST /api/learn` | `{"kind":"key\|midi"}` espera 15 s una tecla o evento MIDI y lo devuelve |
| `POST /api/presets/<0-15>/save\|load\|delete` | Presets (16) |
| `GET /api/screen.png` | La pantalla de 320x240 |
| `GET /api/recordings`, `GET\|DELETE /api/recordings/<nombre>` | Grabaciones .mid |
| `GET\|POST /api/soundfonts` ... | SoundFonts, canales, zonas, efectos, Bluetooth (ver `web.py`) |
| `GET /api/modes`, `POST /api/modes/settings` | Estado de Estilos, Looper, Sampler, Grabador, arpegiador y metrónomo; ajustes de cada uno |
| `GET\|POST\|DELETE /api/styles`, `POST /api/styles/load\|fav` | Estilos Yamaha .sty: lista, subir, borrar, cargar, favoritos |
| `GET\|POST /api/style/mixer` | Volumen, silencio y solo de los 8 canales del estilo |
| `GET /api/looper`, `POST /api/looper/<pista>`, `/bounce`, `/slot/<op>/<n>`, `GET /api/looper/export/<pista>` | Looper: 8 pistas, deshacer, mezclar, espacios de guardado, exportar WAV |
| `GET /api/sampler`, `POST /api/sampler/pad/<n>`, `/pad/<n>/wav`, `/pad/<n>/from`, `/capture`, `/kit/<op>`, `GET /api/sampler/export` | Sampler: 11 pads, importar WAV, tomar de una pista, captura, kits |
| `GET /api/recorder`, `POST /api/recorder/<op>`, `POST\|DELETE /api/recorder/track/<n>` | Grabador multipista: grabar, reproducir, marcadores, cuantizar, renombrar, borrar |
| `GET /api/favorites`, `DELETE /api/favorites/<n>` | Favoritos de estilos y sonidos |
| `POST\|DELETE /api/direct` | Asignaciones directas: una tecla o evento MIDI hace una función en un modo concreto (o en todos con `*`) |
| `POST /api/inject` | `{"device","type":"note_on\|note_off\|cc\|pc\|bend","ch","num","val"}` evento MIDI desde la app (controlador Bluetooth del teléfono) |
