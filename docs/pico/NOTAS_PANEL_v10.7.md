# Panel de 30 teclas v10.7: MIDI a la RP por UART

Va con RP MIDI Studio **0.39.0**. Solo se graba la **Pico 1** (`Pico1_panel_v10.7.uf2`); la Pico 2 sigue con la v9.8.

## Qué cambia respecto a la v10.6
- **Botón METRÓNOMO** (sin CONFIG, fuera de Multipistas) maneja el metrónomo de la RP (CC 109):
  - **un toque** = solo las luces (la tira marca el compás sin sonar), 1 pitido;
  - **dos toques seguidos** = luces y sonido (2 pitidos); **otra vez dos toques** = solo el sonido (3 pitidos);
  - **mantenido 3 s** = todo apagado (pitido largo).
  En Multipistas sigue siendo el Clic de la canción. CONFIG + METRÓNOMO sigue siendo el TAP TEMPO.
- La tira del metrónomo marca siempre que la RP mande el compás (CC 114).
- **TAP TEMPO más seguro:** si CONFIG y METRÓNOMO llegaban en la misma vuelta de la Pico 2, el golpe no contaba.
- **El sustain del piano ya no calla el metrónomo:** la expresión (CC 11) del desvanecido iba a todos los canales
  usados, también al 10 (clic y batería). Ahora solo a los canales con notas sostenidas.

# Lo anterior (v10.6)

- **TEMA mantenido 1 s** (y soltado sin tocar ninguna tecla): apaga por completo los 8 LEDs de abajo (2 pitidos).
  Un toque a TEMA los vuelve a prender. TEMA + tecla sigue eligiendo el tema directo aunque lo mantengas.
- **TEMA dos toques seguidos** (menos de 0,4 s entre uno y otro): tema «al tocar» (2 pitidos). Un solo toque sigue
  pasando al siguiente tema animado (un instante después, por si llega el segundo). CONFIG + TEMA = siguiente fijo.
- **Más brillo en los 8 LEDs de abajo**: tienen su brillo propio, de fábrica al máximo (antes usaban el brillo
  general, más bajo). Se ajusta en la web de la RP (Panel → Panel de 30 teclas → Brillo de las luces de abajo) y se
  ve al instante mientras mueves la barra (CC 122, 0–127). El panel lo guarda.
- **Sin «eco» del sustain**: al terminar el desvanecido la expresión (CC 11) volvía a 127 cuando las notas seguían en
  su cola y se oía otra vez medio segundo después. Ahora termina en silencio y vuelve con la próxima nota (o a los 5 s).

- **Canal 10 en el split**: los toms de la mitad con batería ahora van de agudo a grave (48, 47, 43), como en las
  30 teclas y en las 18 del Multipistas (tarola 2 y luego 50, 48, 47, 45, 43).

# Lo anterior (v10.5)

- **TAP TEMPO**: mantén **CONFIG** y golpea **METRÓNOMO** al ritmo, 4 veces. Cada golpe da un pitido y manda CC 108
  (canal 16); al cuarto, la RP pone ese tempo en todo (Estilos, metrónomo, arpegiador y la canción abierta del
  Multipistas) y contesta con 2 pitidos. Si sigues golpeando, lo va afinando. METRÓNOMO solo (sin CONFIG) sigue igual.

# Lo anterior (v10.4)

## Qué cambia respecto a la v10.3
- **Do central siempre al encender**: la tecla 1 es la nota 60 (octava y transposición en 0, aunque se hubieran
  guardado otras). Después se cambian con CONFIG como siempre. El canal sigue empezando en el 10.
- **Multipistas con las teclas** (la RP manda CC 120):
  - **Platos** (de fábrica): las 30 teclas no suenan; mandan su número a la RP (nota 0–29 del canal 16). Las 18 de
    abajo son los platos 1–18 y las 12 de arriba las órdenes (Grabar, Stop, Solo, Mute, Deshacer, Vaciar; Platos /
    Teclas, Tocar todo, Loop, Copiar, Sonido, MIDI / Voz). Se remapean en la web de la RP.
  - **Teclas** (mientras graba un plato MIDI, o con Platos / Teclas): las 18 de abajo tocan el instrumento; las 12
    de arriba siguen siendo órdenes.
  - En **canal 10** las 18 de abajo llevan la batería básica: 1–6 = 36, 38, 37, 42, 44, 46; 7 = 40; 8–12 = 50, 48,
    47, 45, 43; 13–18 = 49, 57, 51, 53, 55, 39 (platillos y palmas).
  - Sin split ni 2 jugadores mientras dura (vuelven al salir de Multipistas). CONFIG + tecla sigue igual
    (CONFIG + tecla 17 = canal); el panel avisa su canal a la RP (CC 106) para que el plato se grabe con ese canal.
  - **METRÓNOMO** en Multipistas = Clic sí/no de la RP (CC 107). La tira del metrónomo marca el compás que manda la
    RP (CC 114) al grabar y al reproducir.
  - **Tira de estado**: naranja intermitente = espera el plato; rojo intermitente = lista, graba con la primera
    nota; rojo fijo = grabando; verde = reproduciendo; morado = Loop en el plato elegido (CC 117 = 0–5).
  - **Zumbador** por orden de la RP (CC 121): 1 pitido = orden tocada, 2 = hecho o guardado, 4 = no se puede,
    largo = vaciado. La RP no lo hace pitar mientras graba.

Compilado con arduino-pico 6.5.0 y Adafruit NeoPixel 1.16.0, USB Stack «Adafruit TinyUSB», `ROL_PICO 1`. Sin probar
en el panel.

# Lo anterior (v10.3)

## Qué cambió en la v10.3 respecto a la v10.2
- **Tema «al tocar»**: los 8 LEDs de abajo ya no salen invertidos (el 1 arriba a la izquierda de frente, junto al
  capacitor, y sigue a la derecha).
- **TEMA solo** = siguiente tema **animado** (11–30). **CONFIG + TEMA** = siguiente tema **fijo** (1–10).
  TEMA + tecla sigue eligiendo el tema directo.
- **CONFIG + tecla 6** = siguiente modo de la RP: Sintetizador → Estilos → Looper → Sampler → Multipistas → Caja de
  ritmos (salta los que estén apagados). Manda CC 105 por el canal 16.
- **Tira del metrónomo**: cuando no marca, muestra el modo en azul: Sintetizador 1; Estilos 1+2; Looper 1+2+3;
  Sampler 1+3; Multipistas las 4; Caja de ritmos 1+4. Cuando el metrónomo marca, manda el metrónomo.
- **Tira de estado**: las 4 luces hacen de señal mientras dura: CONFIG apretado verde con parpadeo rápido; grabando
  acorde morado parpadeando; esperando la segunda tecla naranja; la RP lista para grabar rojo parpadeando, grabando
  rojo fijo, reproduciendo verde fijo (CC 117). Sin señal queda como antes.
- **Canal 10**: toms al revés en las teclas 8–12 (50, 48, 47, 45, 43: el más grave a la derecha).

## Qué cambió en la v10.2 respecto a la v10.1
Dos señales de la RP, al máximo de brillo (aunque los LEDs estén apagados con Config):
- **Los 8 LEDs de abajo parpadean en blanco 5 s** cuando la RP queda lista para sonar (FluidSynth con el SoundFont
  cargado y el panel conectado a él). La RP manda CC 118 = 127 (canal 16) cada 2 s; si deja de llegar 6 s, la
  próxima vez que llegue vuelve a avisar.
- **Las 8 luces de arriba (tira del metrónomo + tira de estado) parpadean en rojo** cuando la RP terminó de apagarse
  (CC 119 = 127, lo manda en el último paso del apagado): ya se puede quitar la corriente. Siguen hasta quitar la
  corriente o hasta que la RP vuelva a encender. El panel tiene que seguir con sus 5 V para mostrarlo.

**Botón GIRAR en la Pico 2:** el botón de la Pico 2 GP21 (el antiguo BATOCERA) ahora hace GIRAR, igual que el de la
Pico 1 GP15 (con CONFIG apretado = 2 jugadores). No hay que soldar nada ni grabar la Pico 2.

## Qué cambió en la v10.1 respecto a la v10.0
- Enlace con la RP por **UART** (115200 baudios):
  - **GP22 (TX)**: la Pico 1 manda **todo** su MIDI, incluido el canal 16 (APAGAR 10 s, volumen).
  - **GP18 (RX)**: la RP le manda las luces y avisos (color del modo en el LED MUSICAL, barra de abajo al APAGAR,
    tempo, Estilos).
- **Se quita el pedal** (GP18 ahora es el RX del UART).
- Por USB sigue saliendo igual: en la PC o el celular funciona como siempre.
- Lo demás (teclas movidas, GIRAR, 2 jugadores) igual que la v10.0.

## Conexión a la RP
| Pico 1 | RP Zero 2 W |
|---|---|
| GP22 (TX) | **GPIO15** (RX), pin físico 10 |
| GP18 (RX) | **GPIO14** (TX), pin físico 8 |
| GND | **GND**, pin físico 6 |
| VSYS (pin 39) | 5 V de la fuente (alimenta el panel sin el USB) |

- **El USB de la Pico 1 ya no va al hub de la RP.** Si queda conectado al hub también, cada nota llegaría dos veces.
- Después de actualizar la RP a la 0.33.0, apágala y enciéndela una vez (el UART se activa al arrancar).

Compilado con arduino-pico 6.5.0 y Adafruit NeoPixel 1.16.0, USB Stack «Adafruit TinyUSB», `ROL_PICO 1`. Sin probar en el panel.
