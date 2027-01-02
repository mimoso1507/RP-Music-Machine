# Cambios

## 0.39.0
**Se instala con Ajustes → Actualizar** (no hay que grabar la microSD). Va con el panel **v10.7**.

- **Recuerda todas las redes Wi-Fi a las que la conectes** (hasta 20), con su clave. Antes solo guardaba una: al
  pasarla a la zona Wi-Fi del celular se perdía la de la casa, y si cambiabas de red sin volver a escribir la clave se
  guardaba vacía. Ahora, si no encuentra la red elegida, prueba las otras guardadas que vea. En Ajustes → Red salen
  las redes guardadas (tocar una la elige, «Olvidar» la borra).
- **Vuelve a buscar tu red aunque un celular esté conectado a la red propia** (los celulares se conectan solos a
  RP-MIDI-STUDIO). Antes, mientras hubiera alguien conectado, no lo volvía a intentar nunca; ahora solo espera si
  alguien está usando la web.
- **Dice por qué no se conectó**: la clave no es correcta, no vio la red, la red no le dio dirección IP o no respondió
  a tiempo. Sale en Inicio, en Ajustes → Red y en el Diagnóstico (antes el Diagnóstico decía «conectado» aunque
  hubiera vuelto a su red propia).
- **Casilla «Ver clave»** al escribir la clave del Wi-Fi (la de tu red y la de la red propia).
- **Metrónomo con el botón METRÓNOMO del panel** (firmware **v10.7**, solo la Pico 1: `Pico1_panel_v10.7.uf2`):
  un toque = solo las luces (la tira marca el compás sin sonar); dos toques seguidos = luces y sonido; otra vez dos
  toques = solo el sonido; mantenido 3 s = todo apagado. La RP contesta con pitidos (1, 2, 3 o largo). En
  Multipistas sigue siendo el Clic, y CONFIG + METRÓNOMO sigue siendo el TAP TEMPO.
- **Grabar sin tocar una nota:** con la cajita lista (rojo intermitente), **Tocar todo** (tecla 20) empieza a grabar
  y a sonar lo ya grabado después de un compás de cuenta (o la cuenta que elijas en la web). Antes la grabación solo
  arrancaba con la primera nota, y esa nota quedaba en la toma. Empezar con la primera nota sigue funcionando.
- **La tira del metrónomo del panel marca el compás** en cualquier modo con las luces prendidas. Antes solo marcaba
  en Multipistas grabando o sonando.
- **TAP TEMPO más seguro:** si CONFIG y METRÓNOMO llegaban casi juntos, el golpe no contaba (y soltar CONFIG dos
  veces rápido hacía el «pánico», 3 pitidos).
- **El sustain del piano ya no calla el metrónomo:** al soltar una nota con sustain, el desvanecido bajaba también el
  canal 10 (clic y batería) unos segundos. Ahora solo baja los canales con notas sostenidas.
- **LED verde de la RP afuera (GPIO24):** config.txt lo pide de forma más segura (un «dtoverlay=» vacío antes, para
  que la línea sea de la placa y no del botón de apagado), y el LED de la placa queda apagado.
- **Brillo del LED verde de afuera, por software** (Panel → «Brillo del LED verde de afuera»): barra de 5 a 100 %,
  sin desoldar nada. 100 % = como viene de fábrica (no cambia nada). La primera vez que lo bajas, apaga y enciende la
  RP una vez; después se ve al instante mientras mueves la barra y queda guardado. Sigue avisando igual (fijo =
  lista, rápido = sin tarjeta de audio, lento = CONFIG) y se apaga al terminar de apagarse. Usa el PWM por software
  del kernel (unos 250 Hz, no pasa por Python ni toca el audio). Si en algún arranque no cargara, la RP lo deja
  encendido normal y vuelve sola a como venía de fábrica.
- **Diagnóstico:** muestra qué pin usa el LED verde en este arranque, si config.txt lo pide bien y si el brillo está
  activo.

## 0.38.0
**Se instala con Ajustes → Actualizar** (no hay que grabar la microSD). Trae también todo lo de la 0.37.0. Va con el
firmware **v10.6** del panel de 30 teclas (`docs/pico/`, solo la Pico de abajo: `Pico1_panel_v10.6.uf2`; la Pico 2
sigue con la v9.8). Después de actualizar, apaga y enciende la RP una vez.

- **La RP ya no cambia sola tu audio.** Antes subía el buffer (hasta 512 × 4) y ponía 48000 Hz por su cuenta cuando
  la tarjeta tardaba en abrir o se trababa, y lo recordaba. Ahora abre y reintenta **siempre con tu buffer y tu
  frecuencia** (si la tarjeta trabaja a otra frecuencia, ALSA convierte sin tocar tu ajuste). Si no abre, lo dice
  claro con el mensaje de FluidSynth y te sugiere subir el buffer; tú decides. Se borran los buffers que versiones
  viejas habían recordado por tarjeta.
- **El aviso de Ajustes → Audio ahora es real:** muestra lo que la tarjeta abrió de verdad (leído de la propia
  tarjeta), no lo que se le pidió. Antes el texto naranja podía no coincidir con lo que sonaba.
- **Luces de abajo del panel:** TEMA mantenido 1 s las apaga por completo (un toque las prende); dos toques seguidos
  = tema «al tocar»; tienen su brillo propio, de fábrica al máximo. En la web, **Panel → Panel de 30 teclas → Brillo
  de las luces de abajo**: se ve en el panel mientras mueves la barra (CC 122).
- **Sin «eco» del sustain:** al soltar una nota con sustain se oía otra vez medio segundo después (la expresión volvía
  a 127 con las notas aún en su cola). Arreglado en el panel v10.6.
- **Canal 10 en el split del panel:** los toms van de agudo a grave (48, 47, 43), igual que en las 30 teclas y en
  las 18 del Multipistas (tarola 2 y luego 50, 48, 47, 45, 43).
- **LED verde de la RP afuera del cajón:** la RP pasa su LED al **GPIO24** (pin 18). Se suelda GPIO24 → 330 Ω → LED
  (+) y LED (−) → GND (pin 20). Hace lo mismo que el de la placa: fijo = lista, rápido = sin tarjeta de audio.
- Manual al día.

## 0.37.0
**Se instala con Ajustes → Actualizar.** Va con el firmware **v10.5** del panel de 30 teclas (`docs/pico/`, solo la
Pico de abajo: `Pico1_panel_v10.5.uf2`; la Pico 2 sigue con la v9.8).

- **TAP TEMPO desde el panel:** mantén **CONFIG** y golpea **METRÓNOMO** al ritmo, 4 veces. Cada golpe da un pitido y
  al cuarto la RP pone ese tempo en todo: Estilos, metrónomo, arpegiador del panel y la canción abierta del
  Multipistas (2 pitidos). Si la canción está grabando o sonando, esa no cambia (4 pitidos) porque lo grabado no se
  estira. Seguir golpeando lo afina. El atajo «Tempo con toques» de la web también cambia ahora el tempo general.
- Manual al día.

## 0.36.1
**Se instala con Ajustes → Actualizar** (no hay que grabar la microSD ni el panel: sigue la v10.4).

- **Voz con las teclas del panel:** Grabar → cajita de voz la deja lista (rojo parpadeando) y ahora **tocar la misma
  cajita otra vez empieza a grabar**. Antes la voz solo arrancaba desde la web.

## 0.36.0
**Se instala con Ajustes → Actualizar.** Va con el firmware **v10.4** del panel de 30 teclas (`docs/pico/`, solo la
Pico de abajo: `Pico1_panel_v10.4.uf2`; la Pico 2 sigue con la v9.8).

- **Multipistas con las 30 teclas del panel.** Las 18 de abajo son **platos** (cajitas con una grabación cada una)
  y las 12 de arriba son **órdenes**. La regla es una sola: **primero la orden, después el plato.**
  - Fila de arriba (25–30): **Grabar**, **Stop**, **Solo**, **Mute**, **Deshacer**, **Vaciar** (se mantiene 2 s).
  - Segunda fila (19–24): **Platos / Teclas**, **Tocar todo**, **Loop**, **Copiar**, **Sonido**, **MIDI / Voz**.
  - **Grabar → plato:** las 18 de abajo pasan a ser el instrumento y graba desde tu primera nota. **Grabar** otra
    vez termina y guarda; las teclas vuelven a ser platos.
  - **Copiar → plato grabado → plato vacío** (nunca pisa uno lleno). **Sonido → plato → una de las 18** elige el
    instrumento (piano, piano eléctrico, órgano, guitarras, bajos, violín, cuerdas, coro, trompeta, saxo, flauta,
    sintetizador, pad, marimba, acordeón, batería). **Loop → plato:** se repite hasta que termina la canción.
  - Un plato sin orden antes solo queda elegido. La misma orden otra vez la cancela.
  - Cada plato graba con el **canal** que tenga el panel (CONFIG + tecla 17) y se queda con su instrumento: la
    batería del canal 10 sigue sonando como batería aunque después grabes el piano en el canal 1.
  - En Multipistas el botón **METRÓNOMO** es el **Clic**.
  - Todo se remapea en la web: Multipistas → **Teclas del panel de 30**.
- **Luces y zumbador del panel en Multipistas:** tira de estado naranja intermitente = espera el plato, rojo
  intermitente = lista para grabar, rojo fijo = grabando, verde = sonando, morado = Loop en el plato elegido. La tira
  del metrónomo marca el compás al grabar y al reproducir. Zumbador: 1 pitido = orden, 2 = hecho o guardado, 4 = no
  se puede, largo = vaciado. No pita mientras graba.
- **18 platos** en lugar de 9 (también en la web y en la pantallita, en 6 × 3). Los proyectos de antes se abren
  igual.
- **Do central siempre:** al encender, la tecla 1 del panel es la nota 60 (el panel pone su octava y transposición
  en 0 y la RP su transposición en 0 la primera vez que ve el panel). Después se cambia como siempre.
- **Batería básica en canal 10 dentro de Multipistas:** 1–6 = bombo, tarola, aro, hi-hat cerrado, pedal y abierto;
  7 = tarola 2; 8–12 = toms (del más agudo al más grave); 13–18 = crash 1, crash 2, ride, campana, splash y palmas.
- Manual al día.

## 0.35.0
**Se instala con Ajustes → Actualizar.** Va con el firmware **v10.3** del panel de 30 teclas (`docs/pico/`, solo la
Pico de abajo: `Pico1_panel_v10.3.uf2`; la Pico 2 sigue con la v9.8).

- **Subir SoundFonts y estilos desde el celular:** el celular abría la web en su ventanita «Acceder a
  RP-MIDI-STUDIO», que no abre la lista de archivos. Ahora la RP contesta «conectado» a las pruebas de conexión de
  Android, iPhone, Windows y Firefox, así que esa ventanita ya no sale y la web se usa en Chrome
  (http://192.168.4.1). Los botones de subir ya no filtran por tipo (Android escondía los .sf2 y .sty); la RP
  revisa el archivo al recibirlo. Aviso en Sonidos y Estilos por si la lista no abre.
- **Piano menos grave con el panel:** la octava más abajo de fábrica (transposición −12, pensada para la Yamaha)
  hacía sonar muy grave el piano del panel. La primera vez que se conecta un panel se deja en 0 (solo si seguía en
  −12); después se respeta lo que elijas.
- **Arranque más rápido:** se apagan más servicios que no se usan (udisks2, console-setup, keyboard-setup,
  sshswitch, cron).
- **CONFIG + tecla 6 = siguiente modo** (CC 105): Sintetizador → Estilos → Looper → Sampler → Multipistas → Caja de
  ritmos, saltando los apagados. El CC 116 manda 5 = Caja de ritmos y el CC 117 nuevo dice si hay algo listo para
  grabar, grabando o sonando (Looper, Multipistas y Sampler).
- **Panel v10.3:** tema «al tocar» sin zonas invertidas; TEMA solo = siguiente tema animado y CONFIG + TEMA =
  siguiente tema fijo; tira del metrónomo con el modo en azul cuando no marca; tira de estado con las señales
  (CONFIG, grabar acorde, espera, grabar/grabando/sonando); toms del canal 10 al revés en las teclas 8–12.
- Manual al día.

## 0.34.0
**Se instala con Ajustes → Actualizar.** Va con el firmware **v10.2** del panel de 30 teclas (`docs/pico/`, solo la
Pico de abajo: `Pico1_panel_v10.2.uf2`). Trae también lo de la 0.33.1 (buffer de audio y arranque más rápido).

- **Señal de «ya puedes tocar»:** cuando FluidSynth arrancó con el SoundFont y el panel del UART está conectado a él,
  la RP se lo dice al panel cada 2 s (CC 118 por el GPIO14) y **los 8 LEDs de abajo parpadean en blanco 5 s**, al
  máximo de brillo. Vuelve a salir si el panel o la RP se reconectan.
- **Señal de «ya puedes quitar la corriente»:** en el último paso del apagado (discos ya desmontados), el script
  `rp-panel-apagada` le manda al panel CC 119 por el UART y **las 8 luces de arriba parpadean en rojo** hasta que
  quites la corriente. Al reiniciar no sale.
- **Botón GIRAR en la barra:** con el firmware v10.2, el botón de la Pico 2 GP21 (el antiguo BATOCERA) hace GIRAR
  (con CONFIG = 2 jugadores), sin soldar nada.
- **Manual:** la sección del panel de 30 teclas ahora describe la versión cajón: conexión por UART, barra de 5
  botones, luces y señales, APAGAR 10 s y canal 10 de inicio (antes hablaba de la v9.1 con pedales y USB).

## 0.33.1
**Se instala con Ajustes → Actualizar.**

- **Diagnóstico del panel por UART:** dice si falta `enable_uart=1`, si falta reiniciar la RP para que se active, si el
  servicio `rp-uart-midi` y el puerto MIDI virtual están listos, y cuántos bytes llegaron por el GPIO15 (si es 0, el
  cable GP22 → GPIO15, la tierra o el firmware de la Pico 1). Al final muestra la versión de RP MIDI Studio.
- **El buffer de audio ya no se queda pegado en 512 × 4 (43 ms de latencia):** si la tarjeta no abría o se trababa,
  la RP subía el buffer sola y lo recordaba para siempre; guardar Ajustes no lo borraba y lo volvía a recordar para el
  valor nuevo. Ahora «Guardar ajustes» lo olvida y vuelve a intentar con el que elegiste, y Ajustes → Audio avisa en
  naranja cuando la RP está usando otro buffer o frecuencia, con los milisegundos.
- **Arranque más rápido:** numpy (solo lo usan Looper, Sampler, Multipistas y WAV) se carga al usarlo y no al encender,
  y el servicio que apaga los LEDs del metrónomo ya no hace esperar al programa.
- **Diagnóstico «Arranque por tramos»:** cuánto tarda Linux (kernel y servicios) y a qué segundo arranca el programa,
  termina de cargarse, ve la tarjeta, FluidSynth queda listo y se cargan los instrumentos.

## 0.33.0
**Se instala con Ajustes → Actualizar y después hay que apagar y encender la RP una vez** (el cambio del UART se
aplica al arrancar). Va con el firmware **v10.1** del panel de 30 teclas (`docs/pico/`, solo la Pico de abajo).

- **Panel de 30 teclas por UART, sin USB de datos:** con la tarjeta de sonido USB en el mismo hub, el USB del panel
  se trababa (miles de «urb status -32» en el diagnóstico) y las teclas dejaban de llegar hasta desconectarlo. Ahora
  van dos cables: **GP22 de la Pico 1 → GPIO15 (pin 10)** con el MIDI y **GPIO14 (pin 8) → GP18 de la Pico 1** con
  las luces y avisos, más GND común; el panel se alimenta por VSYS. El USB de la Pico 1 ya no va al hub. Se quita el
  pedal (GP18).
- **El MIDI sigue sin pasar por Python:** el servicio `rp-uart-midi` pasa los bytes del UART tal cual a un puerto MIDI
  virtual del kernel (`snd-virmidi`), y RP MIDI Studio lo conecta directo a FluidSynth como cualquier teclado. En la
  web aparece como «RP-PANEL-30 (UART)»; el canal 16 (APAGAR 10 s, volumen) funciona igual. Las luces (modo, barra
  de APAGAR, tempo, Estilos) salen por GPIO14.
- `enable_uart=1` en config.txt (UART del conector con reloj fijo; el Bluetooth interno no se toca) y sin consola ni
  login en ese UART.

## 0.32.0
**Se instala con Ajustes → Actualizar.** Va con el firmware **v9.9** del panel de 30 teclas (`docs/pico/`, solo la Pico de abajo).

- **Solo lo musical:** se quitaron Batocera (instalación, arranque con BATOCERA, partición) y el modo mando Bluetooth. GIRAR y los 2 jugadores frente a frente se quedan.
- **La microSD vuelve a ser toda para RP MIDI Studio:** al actualizar, la raíz (que en la 0.31 quedaba en 1/4 de la tarjeta para Batocera) se agranda sola a toda la microSD, una sola vez. Si en la tarjeta sí quedó una Batocera instalada, no se toca nada.
- **El Inicio de la web carga más rápido:** los 16 canales pedían la lista de instrumentos a la vez (16–18 peticiones a la RP); ahora es una sola. Además la web va comprimida (gzip): unas 3 veces menos datos por Wi-Fi.
- **Arranque más ligero:** se apagan servicios que no hacen falta (ModemManager, triggerhappy, actualizaciones automáticas de apt, man-db, e2scrub, rpi-eeprom-update).
- **LED MUSICAL del panel con el color del modo** (Sintetizador verde, Estilos naranja, Looper rojo, Sampler amarillo, Multipistas rosa): la RP le avisa el modo al panel (CC 116); el firmware v9.8/v9.9 ya lo esperaba.
- **Panel v9.9:** siempre empieza en el canal 10 al encender; BATOCERA al encender y CONFIG + BATOCERA ya no cambian de modo (el panel siempre es MIDI).

## 0.31.2
**Se instala con Ajustes → Actualizar.**

- **APAGAR 10 s del panel:** en la prueba la RP siguió encendida (LED verde parpadeando). En el programa no se halló el fallo, así que ahora: al recibir la orden la RP **llena la barra de LEDs de abajo** (así se ve si le llegó) y deja el mensaje «Panel: APAGAR recibido» en Inicio; si el apagado normal falla o se traba, a los 30 s **se fuerza**. Si la barra no se llena, la orden no llegó a la RP.
- **Mandos Bluetooth «RP-PANEL Jugador 1/2»:** los adaptadores se ponen «visibles» (sin tiempo límite) además del anuncio; algunos celulares no listan un mando que no lo está. En Inicio quedan mensajes de cada paso («hciX: mando listo», «anuncio listo» o qué falló), y un aviso si el programa de los mandos se cierra. La causa no está confirmada.
- **Instalar Batocera desde memoria USB:** la RP ahora monta sola las memorias USB (solo lectura) para encontrar el `batocera-….img.gz` / `.img.xz`. Antes nada las montaba y nunca aparecían.
- **Aviso rojo de Batocera en el panel:** el parpadeo rojo (o verde) de los LEDs de abajo se apaga solo al minuto; antes se quedaba hasta tocar TEMA y se confundía con otros avisos.
- **Tarjeta de sonido que no abre:** FluidSynth ya no reintenta cada 4 s para siempre: después de 6 intentos espera cada vez más (hasta 30 s), para no ahogar la RP.

## 0.31.1
**Se instala con Ajustes → Actualizar.**

- **La RP ya no olvida tu red Wi-Fi al reiniciar:** al encender, la red de tu laptop o celular todavía no salía en la lista y la RP se rendía al primer intento y se quedaba en su propia red. Ahora espera a ver la red (hasta 30 s) y lo intenta 3 veces. Si aun así no la encuentra, levanta su red propia y **la sigue buscando sola** (al minuto y luego cada vez más espaciado, hasta cada 5 min), solo cuando no hay nadie conectado a la red propia, para no cortarte la web. Lo mismo al volver del modo mando Bluetooth y si la red se pierde un rato.
- **Instalar Batocera (internet) ya no falla con «No encontré Batocera en la lista de Raspberry Pi Imager»:** esa lista oficial ahora trae «Batocera.linux» vacía. Si no la encuentra ahí, la baja de la página oficial de descargas de Batocera (Batocera 44 para Pi 3 / Zero 2 W, `.img.gz` de 1,9 GB).
- **Modo mando Bluetooth:** las teclas del panel ya no suenan (graves y distorsionadas) mientras es mando; el panel se desconecta del sintetizador y vuelve a sonar al regresar al modo musical.

## 0.31.0
**Hay que quemar la imagen nueva** (deja espacio en la microSD para Batocera y trae lo del Bluetooth). Va junto con el firmware **v9.3** del panel de 30 teclas (`docs/pico/`).

- **Versión cajón:** la RP va dentro del cajón del panel de 30 teclas, sin pantallita y sin nada soldado a la RP. Se maneja desde la web o la app; Batocera sale por HDMI.
- **Batocera en la misma microSD:** web → Inicio → «Batocera (juegos)» → Instalar. La baja de internet (lista oficial de Raspberry Pi Imager) o la toma de una memoria USB, y la pone en el espacio libre (particiones BATOCERA y SHARE). RP MIDI Studio sigue funcionando mientras tanto.
  - **Monitor en tiempo real:** barra con %, paso, registro en vivo y aviso si lleva 3 min sin avanzar o si falló. En el panel, los 8 LEDs de abajo hacen de barra (amarillo, verde = lista, rojo parpadeando = falló).
  - **Arranque:** el modo musical es el de siempre. Batocera solo si enciendes con **BATOCERA** apretado en el panel (la Pico se presenta como mandos y la RP salta a Batocera). Dentro de Batocera, **BATOCERA** reinicia en modo musical y **APAGAR 10 s** apaga bien.
  - Microsd de 30 GB o más: la raíz de RP MIDI Studio ocupa 1/4 (mínimo 12 GB) y el resto queda para Batocera. En tarjetas más chicas no cabe Batocera.
  - No actualices Batocera desde su propio menú (reinstálala desde la web si hace falta).
- **Modo mando Bluetooth:** **CONFIG + BATOCERA** en el panel convierte la RP en 2 mandos Bluetooth («RP-PANEL Jugador 1» por el dongle y «Jugador 2» por el Bluetooth interno) para celular, PC o tele, sin reiniciar. El Wi-Fi se apaga mientras tanto; al volver al modo musical, Wi-Fi y Bluetooth quedan como siempre.
- El Bluetooth interno ya no se apaga en `config.txt` (hace falta para el jugador 2). Con el dongle puesto se sigue usando el dongle para todo lo demás.
- **Sin probar en hardware todavía:** el salto a Batocera por partición, Batocera desde la partición 3 y los 2 mandos Bluetooth a la vez.

## 0.30.0
**Se instala con Ajustes → Actualizar.**

- **Mezcla 1–4 en la pantallita:** nueva pantalla en Modo → «Mezcla 1–4» con el volumen de los canales 1 a 4 (tocar o arrastrar la barra, o perilla arriba/abajo). Hasta abajo = MUTE. Muestra el instrumento de cada canal; se guarda solo.

## 0.29.0
**Se instala con Ajustes → Actualizar: no hace falta volver a quemar la microSD.**

- **Yamaha PSR-E373 con sonido desde el primer arranque:** la RP lee qué frecuencias acepta cada tarjeta y con la Yamaha usa 44100 Hz sola. El buffer que funciona se recuerda por tarjeta; si el audio se traba, el vigilante sube el buffer un paso en vez de reiniciar una y otra vez.
- **La lista de instrumentos ya no se queda vacía** si se pidió antes de que el sintetizador estuviera listo (en la RP y en la web).
- **Octava base una más abajo de fábrica** (transposición −12). Se aplica una vez a quien la tenía en 0; se cambia como siempre.
- **Arranque más rápido:** el sintetizador arranca primero, antes que el Wi-Fi, la pantallita y el Bluetooth (este espera a que haya sonido). Sin selector de sistemas, sin esperar la red, sin logo de arranque ni initramfs, SSH apagado y el servidor de música (DLNA) solo con el Reproductor encendido. Diagnóstico dice a los cuántos segundos quedó listo el sonido. (Para volver a usar initramfs: en la PC, en `config.txt` de la partición de arranque, cambia `auto_initramfs=0` por `1`.)
- **Se quitó por completo el multiarranque:** solo RP MIDI Studio (sin menú Sistemas, sin imagen con Batocera). El botón de encendido abre un menú con Apagar, Reiniciar y Cancelar.
- **FluidSynth trabaja en los núcleos 2 y 3** y deja libre el núcleo 0, donde llegan el Wi-Fi, la microSD y los botones.
- **Subir SoundFonts grandes:** el archivo va directo a la microSD mientras llega (sin copias dobles), la barra muestra los MB, avisa si no cabe y, si se queda parada 90 s, lo dice en vez de quedarse pegada.
- **Probar botones** (pantallita: Sistema → Probar botones, y web: Inicio → Sistema): muestra en vivo si la RP ve apretados el botón de encendido (GPIO3) y el de brillo (GPIO16), y cuántas veces.
- **Atajo único de apagado seguro** (Inicio): una tecla del teclado (USB o Bluetooth) o una tecla/botón MIDI con «Aprender», y cuántos segundos hay que mantenerla (de 0,5 a 15). La pantallita muestra la cuenta atrás; soltar antes cancela. Una tecla MIDI usada para esto deja de sonar.
- **HDMI ligero:** sale a 640x480 copiando la pantallita al doble, con muy poco trabajo para la RP.
- **Multipistas (reemplaza al Grabador):** 9 platos en la pantallita, cada uno MIDI (con su instrumento y SoundFont) o voz (micrófono de una tarjeta USB).
  - Tocar un plato = espera la primera nota (rojo intermitente); tocarlo otra vez = graba ya (con cuenta previa si está puesta); tocarlo mientras graba = para y guarda. Al grabar suena todo lo grabado que no esté en MUTE (o solo lo que esté en SOLO).
  - Mantenerlo 2 s = opciones del plato: grabar, tipo, instrumento (lista), batería, nombre corto, volumen, efecto de voz, deshacer toma, MUTE, SOLO, vaciar (pide segundo toque).
  - Abajo: ▶/❚❚, ■ Stop, SOLO, MUTE y «Más»: proyectos (varios), BPM de la grabación, cuenta previa, clic, escuchar la voz en vivo, micrófono, exportar.
  - Cada toma se guarda en la microSD al terminar y nada se borra solo. «Deshacer» devuelve la toma anterior del plato.
  - Efectos de voz después de grabar (Natural, Cálida, Radio, Sala, o ninguno) y mezcla masterizada.
  - **Exportar:** MIDI con todas las pistas, un WAV por plato, la mezcla en WAV y MP3, y un ZIP con todo; se bajan desde la web (teléfono o PC).
  - Las tomas del Grabador viejo pasan solas a proyectos del Multipistas (las originales no se borran). Abrir un .mid desde Archivos lo abre como proyecto (una pista por plato).
- **Pestaña web «Multipistas»:** arriba, sin desplazar, lo mismo que la pantallita en grande y táctil; abajo el plato elegido, el proyecto, exportar y los atajos.
- **Atajos por modo:** Sonidos (Sintetizador), Estilos, Looper, Sampler y Multipistas tienen al final su sección «Atajos» (teclado USB/Bluetooth o MIDI con «Aprender», varios atajos por función). La página general de Controles sigue igual. Una tecla MIDI asignada no suena en su modo.
- **Metrónomo sincronizado:** si la Yamaha manda reloj MIDI, el metrónomo, los 4 LEDs y los estilos siguen su tempo y su tiempo (Extras → Metrónomo, «Seguir el reloj MIDI»). Sin reloj, la RP usa su BPM exacto. Los 4 LEDs del metrónomo son solo para el metrónomo.

## 0.28.0
- **Imagen «RP MIDI Studio + Batocera» en una sola microSD** (Release `rp-batocera-v0.28.0`): trae la Batocera arreglada para la pantallita del cartucho (la misma que funcionó en la microSD aparte: overlay rp-ili9341, luz en GPIO12, botón de apagado GPIO3 y menú en la pantallita cuando no hay HDMI). Al primer arranque la RP la instala sola; después se cambia de sistema manteniendo el botón al encender o desde Ajustes → Sistemas.
- **Reparto proporcional a la microSD:** por defecto RP MIDI Studio usa la cuarta parte de la tarjeta y Batocera lo que sobra (en 128 GB: unos 29 GB y 88 GB). `tamanos.txt` sigue mandando si se edita antes del primer arranque.
- Al saltar a una Batocera que ya trae su pantallita, la RP ya no le agrega la configuración de pantalla vieja (mipi-dbi-spi ni `video=HDMI-A-1:d`).
- **Arreglado:** instalar un sistema fallaba con un error interno desde la 0.26.1 (el instalador usaba el registro de sistemas sin leerlo).

## 0.27.2
- **Metrónomo y tap tempo en Looper → Ajustes ▸** (pantallita): «Metrónomo: SÍ/NO» y «Tempo · toca = tap». El metrónomo usa el mismo reloj que la grabación de los loops y las luces de pulso, así que van juntos.
- **Si la salida de audio se traba** (por ejemplo al activar «Todo junto» con muchos canales), la RP lo detecta en unos segundos y reinicia el sintetizador sola; ya no hace falta desconectar la tarjeta.
- **Botón «Reiniciar sonido»** en la pantalla Sistema de la pantallita, para hacerlo a mano.

## 0.27.1
- **Al salir del Looper a otro modo, los loops se paran** (y con ellos las luces del metrónomo). Al volver, «▶ Seguir» los retoma. Opción `parar_al_salir` en la configuración del looper.

## 0.27.0
- **Looper manejable desde la pantallita, sin la web:**
  - Tocar una pista = grabar / reproducir / sobregrabar (como siempre). **Dejarla presionada medio segundo** abre la pantalla de esa pista: Grabar o Terminar, Pausa / Seguir, Mute, Solo, Deshacer, Rehacer, Doble, Borrar, Volumen − / +, Transponer − / +, pista anterior / siguiente, Cuantizar (MIDI) y tipo Audio / MIDI (con la pista vacía).
  - Debajo de las pistas: **■ Parar** (todas), **▶ Seguir** (las pausadas), **Pista ▸** y **Ajustes ▸**.
  - Ajustes del looper: tipo de las pistas nuevas, **entrada de audio** (automática o cada tarjeta con entrada), largo en compases, cuenta previa, arranque al compás o al pulso, mezclar pistas de audio, parar todo y borrar todo (pide un segundo toque).

## 0.26.15
- **Arreglado: la RP quedaba muda con FluidSynth 2.4** (el de Raspberry Pi OS Trixie). El ajuste de brillo y envolvente de cada canal se mandaba con dos bytes (CC 38 y CC 6); esta versión de FluidSynth aplica el ajuste ya al primero, con el otro todavía en cero, y eso cerraba el filtro del todo. Ahora se manda solo el byte alto. Lo encontró el botón «Buscar el ajuste que calla el sonido».

## 0.26.14
- **Botón «Buscar el ajuste que calla el sonido»** (Inicio → Sistema): sin tener que oír nada, graba un acorde a un archivo con los ajustes que la RP le pone a FluidSynth (canales, efectos, enrutado), mide qué tan fuerte salió y va quitando ajustes hasta encontrar la línea exacta que lo deja mudo.

## 0.26.13
- **Botón «Probar arranque de la RP (3 acordes)»** (Inicio → Sistema): toca tres acordes de Do (grave, medio y agudo) con un FluidSynth aparte: con las opciones y los ajustes con que lo arranca la RP, solo con las opciones, y solo con los ajustes. El que no suene dice qué parte deja mudo al sintetizador.
- **«Probar sonido» muestra lo que FluidSynth tiene por dentro** en el canal 1 (instrumento cargado) y su ganancia real.

## 0.26.12
- **Arreglado:** «Probar sonido» fallaba con «No se pudo probar el sonido» (error al leer los volúmenes de la RP).
- **Botón «Probar FluidSynth (2 acordes)»** (Inicio → Sistema): para el sintetizador de la RP y toca dos acordes de piano con un FluidSynth aparte. El 1 lo graba a un archivo (y dice qué tan fuerte salió) y lo toca con aplay; el 2 lo toca FluidSynth directo a la tarjeta, sin las opciones de la RP. Así se sabe si falla la síntesis, la salida de FluidSynth o la forma en que la RP lo arranca.

## 0.26.11
- **Botón «Probar tarjeta (3 pitidos)»** (Inicio → Sistema): para FluidSynth un momento y toca tres pitidos directo a la tarjeta de sonido (grave a 48 kHz, medio a 44,1 kHz y agudo abriendo la tarjeta sin conversión). Así se sabe si la falla está en la tarjeta o en FluidSynth, y cuál modo sí suena. Al terminar FluidSynth vuelve solo.
- **«Probar sonido» revisa también los volúmenes de la RP:** ganancia de FluidSynth, volumen del canal 1 y si está en silencio o hay otro canal en solo.

## 0.26.10
- **Botón «Probar sonido»** (Inicio → Sistema): toca un acorde de Do en el canal 1 y al mismo tiempo revisa si el sonido de verdad sale hacia la tarjeta de audio.
- **El Diagnóstico revisa la salida de audio por dentro:** si la RP le está mandando sonido a la tarjeta (o si la salida está trabada o cortada), el formato y el buffer con que se abrió, si el volumen de la tarjeta está en silencio o muy bajo, y los últimos avisos de FluidSynth.
- **Arreglado:** los errores USB del tipo «urb status -32» no se contaban y el Diagnóstico decía «Sin errores USB». Ahora los cuenta y dice en qué aparato pasan (por ejemplo «PAD16», puerto 1-1.2).
- **Botón «Copiar todo»:** copia el resultado completo, con el detalle técnico, para pegarlo en un mensaje.

## 0.26.9
- **Ya se puede salir de Efectos (y de las demás pantallas) con el dedo:** en Efectos, Mezcla, Estilos, Guardar, Cargar, Elegir modo y Sistema el título de arriba dice «‹ …»; tocarlo vuelve al inicio. Antes se salía con los botones viejos, que se quitaron en la 0.26.0, y uno quedaba atrapado.

## 0.26.8
- **Manual al día:** el botón «Diagnóstico completo», «Probar LEDs», cómo prenden ahora los 4 LEDs y una sección nueva «Si algo no funciona» (no suena, la tarjeta aparece y desaparece, LEDs, botones).

## 0.26.7
- **«Diagnóstico completo»** (antes «Diagnóstico USB y audio», en Inicio → Sistema) ahora también revisa:
  - cada aparato MIDI (teclado, PAD16, panel de 30): si está conectado a FluidSynth, si está ignorado y cuándo llegó su última nota;
  - el botón de encendido (GPIO3): si el sistema lo tiene y cuántas veces se apretó;
  - la pantallita y el táctil: si arrancaron (o por qué no) y cuántos toques llegaron;
  - Bluetooth (dongle y aparatos conectados), Wi-Fi (red y dirección IP), temperatura del chip, espacio libre en la microSD y memoria.

## 0.26.6
- **Los 4 LEDs del metrónomo ya se ven al encender:** hacen un barrido corto al arrancar el programa y, al apretar el botón de brillo, los 4 prenden un momento con el brillo nuevo (antes se quedaban negros hasta poner a andar el metrónomo, y parecía que no funcionaban).
- **Botón «Probar LEDs»** en Panel → Qué hardware tiene tu RP: los prende uno por uno y dice cuántas veces se apretó el botón de brillo.
- **El Diagnóstico revisa más:** si FluidSynth está corriendo, si el soundfont de fábrica está entero y cargado, si algún canal usa un soundfont borrado, si los LEDs arrancaron (o por qué no) y si el botón de brillo llega a la RP.

## 0.26.5
- **Botón «Diagnóstico USB y audio»** en Inicio → Sistema: dice en español si hay tarjeta de sonido USB conectada, cuántas veces se desconectaron aparatos USB, si hubo errores de comunicación (cables D+/D−) y si la corriente bajó. Así no hace falta SSH: basta una captura.

## 0.26.4
- **Actualizar subiendo el archivo desde el teléfono:** ya no importa el nombre (el teléfono le pone «(1)» o, desde la app de Android, un número); se revisa el contenido. En Android el selector ya deja elegir el `.tar.gz`, y si algo falla el aviso se ve (antes se borraba al instante). Si subes la imagen `.img.xz` por error, lo dice.

## 0.26.3
- **Las apps encuentran la RP mucho más rápido:** la RP contesta en `/api/ping` al instante (antes las apps preguntaban `/api/status`, que en la Zero 2 W podía tardar más que el tiempo de espera y la daban por perdida). La app de Android ya no espera 2,5 s al cable USB, prueba la última dirección y la red propia a la vez y, si no la encuentra, busca 4 veces antes de cambiar el Wi-Fi del teléfono. La de Windows también prueba todo a la vez. Con una RP más vieja siguen funcionando.

## 0.26.2
- **Imagen solo RP MIDI Studio:** la imagen normal (`rp-midi-studio-X.img.xz`) ahora usa toda la microSD al primer arranque, sin editar `tamanos.txt`. La imagen «todo junto» sigue dejando lugar a los otros sistemas.
- Las imágenes se arman aunque el repositorio de Microsoft del servidor de GitHub dé error 403.

## 0.26.1
- **Batocera no se instalaba («No se pudo descomprimir la imagen») con RP MIDI Studio en 8 GB:** la imagen se descomprimía entera en la raíz y no cabía. Ahora se copia directo a la microSD, partición por partición, sin descomprimirla al disco. Si ya falló: actualiza (Ajustes → Actualizar) y en Ajustes → Sistemas toca «Instalar este archivo» con la imagen de Batocera que quedó guardada.
- **App de Android en Android Studio:** ya compila sin la llave de GitHub («Keystore file … not found»): en la laptop se firma con la llave de depuración, como antes.

## 0.26.0
**Instalador de sistemas (multiarranque)**
- **Arreglo del «Falta espacio … quedan 0 MB»:** en la microSD (tabla MBR) el espacio libre se calculaba en 0 y no se instalaba ningún sistema. Ahora se mide el disco. La microSD de la 0.25.0 no hay que quemarla de nuevo: basta con actualizar.
- **Elegir qué sistemas instalar antes:** al primer arranque la pantallita muestra casillas («¿Qué instalo?», botón Instalar arriba). Sin tocar nada en 1 minuto van los marcados. También en `tamanos.txt` con `escritorio=no` (sin pantallita, van todos menos esos).
- **Lo que no eliges se guarda** y aparece en Ajustes → Sistemas → «Instalar este archivo» para instalarlo después.
- **Borrar un sistema** (Ajustes → Sistemas → Borrar): si era el último de la tarjeta el espacio queda libre; si estaba en medio, su lugar se reutiliza solo al instalar otro. Los demás sistemas no se renumeran ni se tocan.
- **Batocera con tamaño fijo:** 60 GB en tarjetas de menos de 200 GB y 120 GB en las grandes (antes se llevaba «el resto»). Se cambia con `batocera=` en `tamanos.txt`.
- La instalación automática ya no se reintenta en cada arranque: después de 3 fallos queda guardada para instalarla a mano.

**Se quitó lo que no coincide con el hardware actual**
- Fuera de la web y de la configuración: tira de LEDs WS2812B y tarjeta «Luces» (miniatura 6 × 5, LEDs principales, colores del metrónomo visual), «Botones fijos de la RP» (MODO, pedales GPIO23/24, botón de pantalla en GPIO16), «Los 13 botones del panel completo», botones virtuales SHIFT/CTRL/1-11, «Botones por modo», sliders y joystick, «Entradas» a botones del panel, botón GPIO17 y el enlace UART con las Pico (v8.1).
- Se borraron los firmwares viejos de las Pico (CircuitPython con sliders/joystick, v7.0 y v8.1) y la sección del panel anterior del manual.
- El Bluetooth interno queda **siempre** apagado (antes dependía de la casilla del UART).
- **DAC I2S opcional:** ya no viene activado (sin la placa, el sonido se iba a un DAC que no existe). Se marca en Panel → Qué hardware tiene tu RP si le sueldas un PCM5102A.
- Al actualizar desde una versión anterior, la configuración vieja se limpia sola.

**Cartucho**
- Pantallita, metrónomo de 4 LEDs (botón de brillo en GPIO16) y zumbador **encendidos de fábrica** (perfil Completo).
- **Los LEDs del metrónomo se apagan al apagar o reiniciar la RP** (también al encender): antes se quedaban prendidos con la RP apagada.
- El aviso amarillo de abajo de la pantallita se borra solo a los 4 s (tapaba Guardar, Cargar, Modo, Efectos y Táctil).
- Teclado del nombre del preset con **× (cancelar) y OK arriba**: abajo no se alcanzaba.
- La **IP** de la RP sale en la pantallita (Sistema y primera página del Sintetizador).
- Mezclador de la pantallita: tocar la barra pone el volumen (antes solo con joystick).

**Web y apps**
- **Piano y Mezcla se ponen en horizontal solos:** en la app de Android gira la pantalla al entrar y vuelve como estaba al salir; en el navegador del teléfono se intenta con pantalla completa, y si no deja, aviso «Gira el teléfono».
- **RP-MIDI-Studio.html busca en toda la red:** botón «Buscar en toda la red» (las redes de casa más comunes, o la que escribas, por ejemplo 192.168.40).
- **Manual completo al día** (el de la web y el aparte).

**Panel de 30 teclas: firmware v9.1**
- El equipo conectado puede pedir un canal al conectarse (CC 113 por el canal 16). El cartucho ESP32 pide el canal 10. Es temporal y al desconectar vuelve tu canal. Solo cambia la Pico 1.

- Sin probar en hardware real.

## 0.25.0
- **Tamaños según la microSD:** en tarjetas de menos de 200 GB (p. ej. 128 GB) RP MIDI Studio y Escritorio ocupan 16 GB y Kodi 8 GB; Batocera se queda con el resto. En 256 GB sigue igual (32 / 32 / 16).
- **Elegir los tamaños al quemar:** la unidad «bootfs» trae `tamanos.txt`; se edita en la PC antes del primer arranque (`midistudio=`, `escritorio=`, `kodi=`).
- **Kodi usa la carpeta `multimedia` de Batocera** (videos, musica, fotos) y ya trae esas fuentes; las memorias USB también aparecen.
- Para cambiar los tamaños hay que quemar de nuevo la imagen «todo junto» 0.25.0 (Actualizar no reparte la tarjeta otra vez).
- Sin probar en hardware real.

## 0.24.1
- **Manual al día:** «Actualizar RP MIDI Studio» (Ajustes), apps para Android TV, Windows y el HTML sin instalar, el plano de soldaduras nuevo (cables rectos, sin cruces), el armado compacto en placa perforada y la caja de acrílico con imanes.
- Se instala con Ajustes → Actualizar RP MIDI Studio desde la 0.24.0, sin volver a quemar la microSD.

## 0.24.0
- **Actualizar RP MIDI Studio sin quemar la microSD** (Ajustes → Actualizar RP MIDI Studio): busca en GitHub la versión nueva, baja solo el programa (`rp-midistudio-programa-X.Y.Z.tar.gz`, unos 4 MB, con suma de comprobación) y lo cambia. Los otros sistemas, presets, SoundFonts, grabaciones y ajustes quedan igual. Necesita que la RP tenga internet (conectada a tu red Wi-Fi); sin internet, el archivo se baja en el teléfono o la PC y se sube desde la misma tarjeta.
- Guarda la versión anterior: botón «Volver a la X.Y.Z».
- Si la versión nueva necesita paquetes del sistema que faltan, los instala sola.
- Escritorio, Kodi y Batocera se actualizan desde adentro de cada uno, como siempre.
- Sin probar en hardware real.

## 0.23.0
- **App Android también para Android TV / Google TV:** la misma APK aparece en el menú de la tele (con su banner), no pide pantalla táctil, queda siempre horizontal y se maneja con el control remoto: las tarjetas y botones se marcan con borde blanco al pasar con las flechas, y la web de la RP abre en modo TV (CH+/CH−, colores, Atrás).
- **RP-MIDI-Studio.html** (en el Release `exe-vX.Y.Z`): para usar la RP desde cualquier navegador sin instalar nada. Busca la RP sola (última dirección, cable USB, 192.168.4.1, midistudio.local) y abre su página; si no la encuentra, se escribe la dirección.
- La imagen no cambia de funciones: sube a 0.23.0 para llevar el mismo número que las apps.
- Sin probar en hardware real.

## 0.22.1
- **Arreglo:** al instalar el Escritorio (Raspberry Pi OS Trixie) se quita también «resize» de su cmdline.txt: en su primer arranque habría intentado agrandar su raíz y cambiar el identificador de la microSD, y los otros sistemas ya no arrancarían.
- Sin probar en hardware real.

## 0.22.0
- **Imagen «todo junto»** (Release `todo-vX.Y.Z`, workflow «Imagen todo junto»): RP MIDI Studio con las imágenes oficiales de Escritorio, Kodi (LibreELEC) y Batocera adentro, en pedazos .7z de 1,9 GB. Se extrae con 7-Zip y se quema una sola vez. Al primer arranque la RP instala sola los tres sistemas en el espacio libre (la pantallita y la web muestran el avance) y borra los archivos.
- La instalación de la web y la automática usan el mismo instalador (no pueden correr dos a la vez).
- Sin probar en hardware real.

## 0.21.1
- **Arreglo del multiarranque:** Raspberry Pi OS Trixie agranda la raíz a toda la microSD en el primer arranque (parámetro «resize»), y así no quedaba espacio para los otros sistemas. Ahora se quita y el servicio nuevo `rp-resize` la agranda solo hasta 32 GB (en tarjetas más chicas, a toda la tarjeta).
- Sin probar en hardware real.

## 0.21.0
- **Una sola imagen** para la organeta y la caja completa: el **perfil del equipo** (Completo u Organeta) se cambia en Ajustes y reinicia el programa. `POST /api/hw_profile`.
- **Módulos:** Estilos, Looper, Sampler, Grabador, Caja de ritmos y Reproductor de música se encienden o apagan (Ajustes → Módulos); los apagados desaparecen de la web y de la pantallita. Perfiles de módulos con nombre (Completo, Organeta, Panel en vivo, Looper + ritmos y los tuyos). `POST /api/modules`, `/api/module_profiles`.
- **Prioridad del audio:** organeta primero (entrada y salida), luego la tarjeta USB y el DAC; cambia solo al conectar o desconectar. Orden editable. La entrada del Grabador, Looper y Sampler sigue el mismo orden. `POST /api/audio_order`.
- **Estilos solo acordes** (de fábrica): todo el teclado solo elige el acorde y solo suena el acompañamiento, con el acorde retenido. Mapa de acordes del panel de 30 teclas y teclas del teclado de computadora con acorde (como One Man Band). `POST /api/styles/chords`.
- **Caja de ritmos** (8 × 16, ritmos A y B, relleno) en la web (pestaña Ritmos) y en la pantallita. `POST /api/drums`.
- **Reproductor de música:** carpetas, listas .m3u de VLC, modos, salida Bluetooth o tarjeta USB (la tarjeta se comparte con el sintetizador). Web sencilla (pestaña Música); la pantallita tiene todo. DLNA (minidlna) para verla en VLC del teléfono. `GET/POST /api/music`, `/api/music/upload`.
- **Metrónomo de 4 LEDs** WS2812B en GPIO13 con botón de brillo en GPIO16 (alto, medio, bajo, apagado) y colores por tiempo en la web. **Zumbador de la RP** en GPIO27.
- **Pantallita:** 6 temas de color, vista de escenario cuando se usa la web, acorde grande en Estilos.
- **Salida HDMI:** la misma vista de la pantallita, en grande, si hay una pantalla conectada (Ajustes → Pantallita y HDMI; apagada de fábrica).
- **Panel de 30 teclas v9.0** (`docs/pico/PICO_PANEL_v9.0.ino` y los `.uf2` listos): las dos Pico unidas por UART y un solo USB («RP-PANEL-30»), botón Config, 30 escalas, acordes por canal, split por pares, giro, sustain que se desvanece, rasgueo, arpegiador, layer, bloqueo, memorias, 3 pedales, LED y zumbador. La RP le manda el tempo y el modo de Estilos; respaldo desde la web (pestaña Panel).
- **Varios sistemas en la microSD (multiarranque):** RP MIDI Studio ocupa 32 GB y deja el resto libre. Ajustes → Sistemas instala Escritorio (32 GB), Kodi/LibreELEC (16 GB) y Batocera (el resto) desde internet o desde un archivo, sin reflashear la tarjeta. Al encender arranca el último sistema; con el botón apretado aparece el menú táctil. Con la RP encendida, el botón abre «Apagar o cambiar». Sin pantalla en el HDMI, los otros sistemas se configuran para la pantallita (en prueba).
- Bluetooth interno apagado en todos los sistemas (solo el dongle).
- Manual con índice y temas nuevos: pantallita y HDMI, panel de 30 teclas, cartucho y soldaduras, multiarranque, audio.
- Las apps de Android y Windows suben a 0.21.0 sin cambios propios.
- Sin probar en hardware real.

## 0.20.0
- **Arreglo:** «Bloq. vol. estilos» (Mezcla) daba «Error» y no se guardaba.
- **«Todo junto» con casillas:** con «Todo junto» encendido, la S de cada canal se cambia por una casilla; solo los canales marcados suenan juntos (los demás quedan fuera sin silenciarlos). Si desmarcas el canal de entrada, ese canal no suena por sí mismo. `POST /api/layer_all` con `chans`.
- **Presets de «Todo junto»** (menú debajo de «Entrada», con Guardar y Borrar; elegir uno lo carga): guardan los canales marcados, el SoundFont, instrumento, volumen y efectos de cada canal, la reverb y el chorus generales y el canal de entrada. Hasta 50, con nombre. `GET/POST /api/layer_presets`, `/load`, `/delete`.
- **Efectos por canal** (Mezcla → «…» o número del canal): expresión, brillo (filtro) y resonancia, ataque, decaimiento y liberación (generadores SF2 por NRPN), vibrato, rango del pitch bend, afinación fina y transposición del canal (RPN). Doble toque en una barra la regresa a lo normal; botón «Efectos a lo normal». Se guardan en los presets. La pestaña Efectos sigue con los efectos generales.
- **Ir directo al canal:** al tocar el número o el «…» de un canal, la página baja sola hasta sus parámetros.
- **Sustain automático que se desvanece:** al soltar la última tecla las notas siguen y bajan poco a poco (expresión, CC11) hasta apagarse justo en el tiempo elegido; el tiempo no corre mientras mantienes la tecla, y una nota nueva corta el desvanecimiento. Solo afecta a los canales donde suena lo que tocaste (no a la batería ni a los estilos de otros canales).
- Las apps de Android y Windows suben a 0.20.0 sin cambios propios.
- Sin probar en hardware real.

## 0.19.0
- La imagen no cambia: sube junto con las apps para que las tres lleven el mismo número.

### App Android
- **Ajustes en una carpeta visible** (por ejemplo Documentos/RP-MIDI-Studio/ajustes.json): pantalla, conexión, dirección de la RP y controladores Bluetooth se guardan ahí con cada cambio. Al instalar la app pregunta una vez qué carpeta usar (Android solo deja entrar a una carpeta elegida por ti); si ya tenía un ajustes.json de antes, los recupera sola. Se cambia en ⋮ → «Carpeta de ajustes». Así no se pierde nada aunque haya que desinstalarla.

### App Windows
- **Ajustes en Documentos\RP-MIDI-Studio\ajustes.json** (antes en la carpeta interna de la app; se pasan solos la primera vez). Se ven desde el Explorador y quedan aunque se desinstale.

## 0.18.0
- **Conexión USB con la app** (Ajustes): interruptor que pone el puerto USB de datos de la RP como dispositivo de red USB (NCM, `dtoverlay=dwc2,dr_mode=peripheral`, pide reiniciar). Con un cable a la PC o al teléfono, la RP queda en **http://10.55.0.1** y da dirección por el cable (10.55.0.2–20) sin puerta de enlace ni DNS, así la PC o el teléfono no pierden su internet. Windows 10/11 la reconoce sola (descriptor WINNCM); Android y Linux también. Mientras está encendido, ese puerto no sirve para la organeta, teclados, hubs ni tarjetas de sonido USB (el Wi-Fi sigue). Servicio `midistudio-usb`, `POST /api/usb_app`, estado en `/api/status` (`usb_app`). Sin probar en hardware real.

### App Android
- **Misma versión que la imagen** (0.18.0, antes iba aparte como 0.3.0): la app toma el número del archivo `VERSION` de la raíz.
- **Ícono propio** (el mismo de la web: faders sobre un teclado), adaptable a la forma de cada teléfono.
- **Busca la RP sola**: primero por el cable USB (con «Conexión USB con la app» encendida en la RP, desde la imagen 0.18.0), después en el Wi-Fi donde ya está el teléfono (la red propia RP-MIDI-STUDIO o tu red de casa si la RP está conectada a ella: revisa toda la red y guarda la dirección) y, si no la encuentra, conecta el teléfono a RP-MIDI-STUDIO. Si enchufas el cable con la app abierta, se pasa al cable; si lo quitas, vuelve al Wi-Fi.
- **Actualizaciones**: al abrir (una vez cada 12 horas) y en ⋮ → «Buscar actualización» revisa las Releases de GitHub; si hay una APK nueva la descarga y abre el instalador, que la instala encima sin perder los ajustes. La primera vez Android pide permitir instalar desde esta app.
- La llave de firma ya no va en el repositorio: GitHub Actions la toma del secreto `ANDROID_KEYSTORE_B64`.

### App Windows
- **Misma versión que la imagen** (0.18.0, antes 0.2.0).
- **Instalador** (`RP-MIDI-Studio-Setup-X.Y.Z.exe`) en vez del .exe portátil: se instala para tu usuario sin pedir administrador, con acceso directo en el escritorio y el menú Inicio, y con el **ícono** de la RP.
- **Busca la RP sola**: cable USB (10.55.0.1) → última dirección → RP-MIDI-STUDIO → tu red (revisa toda la red y guarda la dirección) → si no la encuentra, conecta el Wi-Fi de la PC a RP-MIDI-STUDIO. Si enchufas o quitas el cable con la app abierta, cambia sola. El título de la ventana dice si vas por USB o Wi-Fi.
- **Actualizaciones**: al abrir (una vez cada 12 horas) y en el menú (Alt) → «Buscar actualización»; descarga el instalador nuevo de GitHub Releases, cierra la app, la actualiza y la vuelve a abrir. Windows puede avisar con SmartScreen porque la app no está firmada: «Más información» → «Ejecutar de todas formas».

## 0.17.0
- **Pasar a modo LIVE** se esconde en la imagen de la organeta (con el dongle Bluetooth USB el Wi-Fi y el Bluetooth no comparten antena); Ajustes → «Pestañas de hardware» lo vuelve a mostrar.
- **Bluetooth con dongle**: con el dongle USB puesto el Bluetooth interno se desconecta del todo (antes solo se bloqueaba y BlueZ podía quedarse con él, y «Buscar» no encontraba nada) y bluetoothctl fija la dirección del dongle. Nuevo botón «Diagnóstico» en la pestaña Bluetooth (adaptadores, rfkill, bluetoothctl y dmesg). Sin probar con el dongle real.
- **Reproducir MIDI** (Archivos → MIDI → «▶ Reproducir»): abre el .mid en el Grabador y lo toca con tu mezcla; ahí se puede cuantizar, poner marcadores, exportar y mezclar a WAV. **mp3**: al subirlo se convierte a .wav (ffmpeg, que ahora trae la imagen) para cargarlo en un pad del Sampler (hasta 20 s por pad); «Convertir a .wav» para los que ya estaban.\n- Manual: Apéndice B con el árbol de carpetas y los formatos.

## 0.16.0
- **Todo junto** (Mezcla): botón pequeño que hace que lo que tocas por el canal de entrada elegido (selector «Entrada», el 1 por defecto) suene a la vez en todos los canales, batería incluida, cada uno con su instrumento, volumen y efectos, como la casilla «Mezclar canales activos» de la app Android. Las copias llevan notas y pitch bend, no cambian el programa ni el volumen de los otros canales. Los demás canales de entrada (estilos de la organeta) siguen a su canal. Se guarda en los presets (`POST /api/layer_all`).
- **M y S por canal** (Mezcla): junto a M cada canal tiene S (solo). Con S solo suenan los canales con S (con S en el 10, solo la batería); se recalcula el «Todo junto» al cambiar M o S.
- **Bloquear volumen de los estilos** (Mezcla): ignora el CC7 que mandan los estilos para que mande el fader.
- **Pestaña Pads**: botones grandes de ritmo (Play, Stop, Intro A–C, Main A–D, Break, Ending A–C, tempo, tono y cuantización) que se apagan si el estilo cargado no trae esa sección; cada pad se puede redimensionar y recolorear (se recuerda en el teléfono).
- **Pestaña MIDI**: dispositivos conectados con «Tocar y controlar / Solo control / Ignorar», «Aprender» por función del ritmo y monitor de mensajes MIDI (`GET /api/monitor`).
- **Pestaña Archivos**: subir, bajar y borrar estilos, SoundFonts, MIDI y audio (`/api/files/<tipo>`); carpeta `RP-MIDI` en la partición de arranque de la microSD (visible desde la PC) con «Traer de la microSD» y «Enviar a la microSD»; la RP trae sola lo nuevo al encender. Los .wav se cargan a un pad del Sampler. Reproducir .mid y .mp3 queda pendiente.
- **Copia de seguridad** (Archivos): casillas para elegir qué guardar (ajustes y mapeos, presets, estilos, SoundFonts, MIDI, audio, grabaciones, loops, kits; sin lo que trae la imagen), descarga del .zip al dispositivo que lo pide y restauración eligiendo con casillas qué grupos devolver (la RP se reinicia). Al restaurar, cada archivo vuelve solo a su carpeta de la RP. `GET /api/backup`, `POST /api/backup/inspect` y `POST /api/backup/restore`.
- **Buscar redes Wi-Fi** (Ajustes → Red Wi-Fi): al elegir «Conectar a mi red» la RP busca y lista las redes cercanas con su señal; tocar una rellena el nombre (`GET /api/net/scan`).
- **Aprender tecla** (MIDI): junto a «Aprender» cada función del ritmo puede asignarse a una tecla de un teclado HID USB o Bluetooth.
- **Imagen de la organeta**: se esconden la pestaña Panel y la tarjeta «Botón GPIO» (hardware que no usa). Ajustes → «Pestañas de hardware» los vuelve a mostrar.

## 0.15.0
- **Portal cautivo**: al conectar el teléfono (o el PC) a RP-MIDI-STUDIO, cualquier nombre que pida el aparato lleva a la RP (DNS del punto de acceso: `address=/#/192.168.4.1`) y la web desvía a http://192.168.4.1; así el teléfono muestra «Iniciar sesión en la red» y abre la página solo. Solo en la red propia de la RP; en tu Wi-Fi no se desvía nada. Con otro puerto distinto de 80 las pruebas de conexión no llegan; en la red propia conviene dejar el 80. Sin probar en hardware real.
- **Ancho completo y pantalla completa**: botones ↔ y ⛶ en la cabecera (y en Ajustes). El ancho completo quita el ancho máximo de la página; la pantalla completa oculta las barras del navegador (no existe en el iPhone). Se recuerda.
- **Modo TV** (se activa solo en una smart TV o con el botón «Modo TV»): todo más grande, foco bien marcado y navegación con las flechas del control remoto, OK para pulsar, botones de colores (rojo Mezcla, verde Piano, amarillo Estilos, azul Efectos), CH+/CH− para cambiar de pestaña, ⏹ como Pánico y Atrás para subir a las pestañas. En Mezcla arriba/abajo mueven la perilla y en Piano OK toca la tecla. Sin probar en una tele real: los códigos de los botones cambian según la marca.
- **Acceso directo**: ícono y `manifest.webmanifest` para «Añadir a pantalla de inicio» (Android, iPhone), botón «Instalar como app» cuando el navegador lo permite, y descarga de un acceso directo de Windows (`/atajo.url`) con la dirección que estás usando. Un ícono en el menú de apps de una tele necesita una app empaquetada por marca y no viene todavía.
- Incluye el ícono nuevo de la 0.14.1 (favicon, pantalla de inicio y logo de la cabecera con los colores del tema).

## 0.14.1
- **Ícono de la app**: mezclador de faders sobre un teclado con una tecla encendida. Va como favicon (SVG y PNG), ícono de pantalla de inicio del teléfono (`apple-touch-icon`, `manifest.webmanifest` con ícono normal y «maskable») y como logo en la cabecera, que toma los colores del tema elegido. Los rótulos verde y azul de la cabecera mantienen el texto blanco en el tema Claro.

## 0.14.0
- **Arreglo de audio con la organeta**: al apagar y encender la organeta (o desconectar el USB) la tarjeta vuelve con el mismo nombre pero FluidSynth quedaba pegado a la anterior y no sonaba. Ahora la RP detecta que la tarjeta se reconectó y reinicia el sintetizador. Además, si FluidSynth no lograba abrir la tarjeta, la RP agrandaba el buffer y lo dejaba grande (512 x 4, mucha latencia): ahora reintenta primero con el buffer elegido en Ajustes y el buffer mayor es solo temporal. El ciclo del sintetizador revisa la tarjeta cada 2 s (antes 2 s también, con reintentos de 1,5 s).
- **Luz de actividad en Mezcla**: la luz verde de cada canal se enciende fuerte mientras suena (teclado, estilos, looper, arpegiador; respeta splits y layers) y el nombre del instrumento se pone verde. Consulta `GET /api/activity` cuatro veces por segundo solo con la pestaña abierta.
- **Pestaña Piano** (entre Inicio y Mezcla, en horizontal): piano virtual de tres octavas con canal, octava, sustain y pánico (`POST /api/note`, `POST /api/cc`).
- **Sustain automático** (Efectos): mantiene las notas el tiempo elegido (0,2 a 15 s) después de soltar la última tecla; el pedal real manda si está pisado. Se guarda en los presets.
- **Red Wi-Fi y puerto** (Ajustes): la RP puede conectarse a tu red (SSID y clave) en vez de crear la suya; si no logra conectarse o pierde la red más de un minuto, vuelve a RP-MIDI-STUDIO. El puerto de la web se elige (80 o 1024–65535) y la página muestra las direcciones. Sin probar en hardware real.
- **Zoom**: el piano virtual suma o quita teclas (− y +, de 8 a 36 blancas) y se acomoda al ancho; la Mezcla muestra de 4 a 16 canales a la vez (− y +). Se recuerdan en el teléfono.
- **Dongle Bluetooth USB**: la RP detecta el dongle (por ejemplo el TP-Link UB500, chip RTL8761B), lo usa en vez del Bluetooth interno y apaga el interno; así el Wi-Fi y el Bluetooth funcionan a la vez, sin modo LIVE. Si se quita el dongle vuelve al interno. La imagen instala `firmware-realtek` para ese chip. La pestaña Bluetooth dice qué adaptador se usa. Sin probar con el dongle real.
- Manual al día con Piano, Sustain automático y Red Wi-Fi y puerto.

## 0.13.0
- **Pestaña Mezcla** (en horizontal; en vertical pide girar el teléfono): mezclador en vivo de los 16 canales, inspirado en la app Midi Fluido Synth. Cada canal tiene perilla (Panpot, Reverb o Chorus a elegir), instrumento, M (silenciar), fader de volumen y luz de activo, más el Master a la derecha. Se ven 8 canales a la vez y los faders usan todo el alto de la pantalla. Delay y compresor de la app no existen en FluidSynth y no se incluyen.
- **Presets en la microSD**: cada preset se guarda como archivo en `/var/lib/midistudio/presets`, se baja al teléfono como `.json` o se sube uno; los archivos de la microSD se importan a cualquier casilla.
- **6 temas de color** en Ajustes → Aspecto: Azul marino (el de la app), Noche verde, Atardecer, Bosque, Escenario rojo y Claro.
- Manual: pestaña Mezcla, tarjeta Aspecto y presets en archivo, con pantallazos nuevos.

## 0.12.3
- Manual: consejos para usar la PSR-E363 (un solo cable, Local Control apagado para no oír dos sonidos, volúmenes y elección de tarjeta).

## 0.12.2
- **Organeta como tarjeta de sonido**: según Yamaha, el USB TO HOST de la PSR-E363 lleva MIDI y audio digital (44,1 kHz, 16 bits, estéreo). El perfil «organeta» usa 44100 Hz por defecto; con un solo cable USB la organeta es entrada MIDI, salida MIDI y salida de audio (no hace falta hub ni tarjeta aparte). Si Linux no la reconoce como tarjeta, se usa una tarjeta USB aparte. Sin probar en el hardware real.

## 0.12.1
- **Manual con enlaces**: cada parte del manual tiene «Ir a esta parte →», que abre esa pestaña de la web y marca la tarjeta. También funcionan enlaces directos como `/#ir=ajustes:3` (pestaña y número de tarjeta).

## 0.12.0
- **Manual en la web**: pestaña «Manual» (también en `/static/manual.html`) con cada pestaña y tarjeta de la web, su pantallazo, dónde está y qué hace cada control; incluye cómo usar APRENDER, el panel físico de 30 teclas (ALT/CTRL) y el apéndice con todas las acciones. Los pantallazos y la página se regeneran con `tools/manual/shots.js` y `tools/manual/gen.py`.

## 0.11.0
**Imagen para la organeta Yamaha PSR-E363** (perfil `organeta`). Sin probar en el hardware real.
- Se genera desde Actions con "Run workflow" y el campo `perfil` = `organeta` (`gh workflow run imagen.yml --ref main -f perfil=organeta`); sale como Release `organeta-vX.Y.Z` con `rp-organeta-X.Y.Z.img.xz`.
- La RP va por USB a la organeta (entrada y salida MIDI por el mismo cable) y se maneja solo desde la web del teléfono: sintetizador con los .sf2 de la RP, metrónomo, sliders, grabador MIDI y asignaciones con "APRENDER" para poner atajos (presets, rec, play/pausa, stop) en teclas que no uses.
- Sin Pico, LEDs, pantalla, zumbador ni botones: el Wi-Fi siempre queda encendido (nunca pasa a LIVE).
- Sin DAC I2S ni pantalla ni UART: el audio sale por una tarjeta de sonido USB (la organeta y la tarjeta van en un hub USB). El `config.txt` de este perfil no activa el DAC, el SPI ni el botón de GPIO3.
- Los SoundFonts se suben hasta 400 MB en este perfil (600 MB en la imagen completa).

## 0.10.0
Teclado reducido a **30 teclas** (6 columnas x 5 filas, notas 60 a 89) y firmware `PICO_MIDI_v8.1.ino`. **Sin probar en el hardware real.**
- **Pico 1**: teclas 0 a 14 (GP0-GP14), ALT GP19, CTRL GP20, UNIFICAR GP21, UART igual que antes. **Pico 2**: teclas 15 a 29 (GP0-GP14), UART igual. Las ranuras guardadas por la v8.0 se descartan (versión 4).
- **Capa ALT**: 0-10 f1-f11; 11/12 octava; 13/14 transposición; 15/16 sustain 70/127; 17 pánico; 18 grabar acorde; 19-22 pantallas guardar/cargar/modo/efectos; 23 navegación; 24 CONFIG/LIVE; 25 GUARDAR; 26 CARGAR; 27 metrónomo visual; 28 girar el teclado; 29 mantenida 3 s reinicia ajustes y 15 s borra las 16 ranuras.
- **Capa CTRL**: 0-10 segunda capa f1-f11; 11-26 escalas 1-16 (la 11 es la cromática); 27/28/29 split 1/2/3. ALT+CTRL y una tecla 0-14 elige canal.
- **LEDs**: un LED por tecla (30) en serpentina, posiciones 24 a 53: la cadena empieza arriba a la derecha (tecla 29) y el último LED (53) es el de la tecla 0, el primer Do; la cadena queda en **54 LEDs**. Las configuraciones viejas migran solas.

## 0.9.0
Teclado de 42 teclas mecánicas (6 columnas x 7 filas, tecla 0 abajo a la izquierda = nota 60, hasta la 101) y firmware `PICO_MIDI_v8.0.ino`. **Sin probar en el hardware real.**
- **Pico 1**: teclas 0 a 18, ALT (GP19), CTRL (GP20), UNIFICAR (GP21), UART a la RP (TX GP22, RX GP26), UART a la Pico 2 (TX GP27, RX GP28). **Pico 2**: teclas 19 a 41 (GP0 a GP22), UART TX GP26 / RX GP27. Cruce: Pico1 GP27 -> Pico2 GP27 y Pico2 GP26 -> Pico1 GP28.
- **Capa ALT**: teclas 0-10 = f1-f11 del modo; 11/12 octava; 13/14 transposición; 15-18 sustain; 19 pánico; 20-22 split; 23 grabar acorde; 24 cromática; 25-28 pantallas guardar/cargar/modo/efectos; 29 navegación; 30 CONFIG/LIVE; 31 GUARDAR y 32 CARGAR (luego una tecla 0-15 elige la ranura); 33 metrónomo visual; 34 (3 s) reinicia ajustes; 35 (15 s) borra las 16 ranuras; 36 gira el teclado.
- **Capa CTRL**: teclas 0-10 = segunda capa f1-f11; 11-26 = escalas 1-16. ALT+CTRL y una tecla 0-15 elige el canal.
- **Apagado seguro**: ALT+CTRL+UNIFICAR 5 s, aviso en pantalla, MODO, segundo aviso, MODO otra vez. Cualquier otra cosa lo cancela (10 s).
- **Giro del teclado 90 horario** (ALT+tecla 36 o casilla en la web): solo cambia el orden cromático.
- **Matriz 8x8** = LEDs de las teclas (42 de 64), las pulsadas brillan más. **88 LEDs** en total: modos 0-4, metrónomo 5-8, estado 9, uniones 10-11, encendido de los 4 botones grises 12-15, pistas 16-23, matriz 24-87. Se quitan los 11 LEDs de botones; las configs viejas migran solas.
- Mapas de batería de 42 notas, ranuras versión 3 (hasta 23 acordes locales).

## 0.8.1
- **Bluetooth interno apagado de fábrica**: el dongle USB es el Bluetooth definitivo. La imagen trae `dtoverlay=disable-bt` y `enable_uart=1`, y el enlace UART con las Pico viene activo por defecto (sin reiniciar para activarlo). Para volver al Bluetooth interno: Panel → hardware → desmarcar "Enlace UART con las Pico" y reiniciar.

## 0.8.0
Enlace UART con las dos Pico y firmware `PICO_MIDI_v7.0.ino`. **Sin probar en el hardware real.**
- **UART**: Pico 2 → Pico 1 → RP por GPIO14 (TX) y GPIO15 (RX) a 230400 baudios, con tramas con comprobación de errores. Se activa en la web (Panel → "Las dos Pico por UART"); eso agrega `dtoverlay=disable-bt` a `config.txt` (el Bluetooth pasa al dongle USB) y pide reiniciar la RP.
- **Pads de función**: por defecto los 11 primeros pads de la Pico 1 (botones rojos de abajo y el primero de la fila 4) son los botones f1 a f11 del modo actual y no suenan; los demás pads suenan y entran a los modos como cualquier teclado. `panel.pico_fn` en `false` los deja a todos como teclas.
- **Avisos de las Pico** (pitidos y destellos) los hace la RP con su zumbador y LEDs.
- **2 LEDs de unión** al final de la cadena (posiciones 60 y 61, 62 en total): izquierdo = Pico 1, derecho = Pico 2, los dos = unidas.
- Firmware de las Pico v7.0: un solo `.ino` con `ROL_PICO`, unir o separar con GP21, teclado cromático continuo 60 a 91, parámetros comunes sincronizados, acordes de hasta 4 notas, respaldo por USB. Ver `docs/pico/NOTAS_PICO_v7.0.md`.


## 0.7.1
- **Miniatura en serpentina**: la tira de 30 LEDs de la miniatura se cablea sin saltos largos: fila 1 de izquierda a derecha, fila 2 de derecha a izquierda, y así hasta la fila 6. Los colores del panel quedan en su lugar (antes se leía fila por fila). Si cableas por filas normales, cambia `panel.leds.matrix` a `[22..51]`.

## 0.7.0
Un LED por pista del Looper. **Sin probar en el hardware real.**
- **8 LEDs más** al final de la cadena de GPIO13 (60 en total, posiciones 52 a 59), uno por cada pista de las 8.
- **Color = estado**: grabando rojo, sobregrabando naranja, armada amarillo parpadeante, sonando verde, silenciada o en pausa azul, vacía apagada.
- **Late con el metrónomo visual**: destella en cada tiempo, más fuerte en el primer tiempo del compás, igual que los 4 LED del metrónomo (mismo reloj). Al volver el bucle al principio destella en blanco.
- **Avance del bucle**: el brillo de fondo sube poco a poco a lo largo de todo el bucle (sirve para hasta 8 compases).
- En el Sampler los mismos LED muestran los 8 primeros pads: con audio en azul tenue y sonando en verde.
- La posición de cada LED se puede cambiar en `panel.leds.tracks`.

## 0.6.4
- **Colores de la interfaz web**: ahora usa los mismos de la app Midi Fluido Synth (fondo azul marino, tarjetas casi negras con borde lavanda, acento cian). Se ve igual en el navegador, la app Android y la de Windows.

## APK 0.2.1
- **Registro de errores**: si la app se cierra sola, al reabrirla muestra el motivo en pantalla (se puede copiar o capturar). Además el Wi-Fi, el Bluetooth y los modos de pantalla completa ya no pueden cerrar la app si fallan.

## APK 0.2.0
- **Pantalla de inicio**: se elige Vertical u Horizontal y cómo conectarse (Wi-Fi, Bluetooth o ambos), con la casilla "Recordar mi elección y no preguntar al abrir". Se cambia después en ⋮ → Pantalla y ⋮ → Conexión.
- **Pantalla completa**: sin barra de notificaciones ni de navegación (se asoman al deslizar desde el borde).
- Colores como la app Midi Fluido Synth.

## EXE 0.1.0
App para Windows (`RP-MIDI-Studio-0.1.0.exe`, portátil, no se instala). Sin probar en una PC real.
- Pantalla de inicio igual que la de Android: Vertical u Horizontal, Wi-Fi, Bluetooth o ambos, y "Recordar mi elección". Se vuelve a ella con Alt → Pantalla de inicio.
- **Wi-Fi**: crea el perfil de `RP-MIDI-STUDIO` y se conecta solo, y abre la interfaz completa de la RP.
- **Controladores MIDI de la PC** (USB o Bluetooth emparejados en Windows): lo que tocan viaja a la RP como un dispositivo más. Requiere la imagen 0.4.1 o posterior.
- F11 pantalla completa, F5 recarga.

## 0.6.3
Arreglo de la conexión al Wi‑Fi (la red aparecía pero los equipos no lograban entrar).
- El programa ya no reinicia el punto de acceso unos segundos después de que el servicio del arranque lo levantó (cortaba a quien se estaba conectando).
- Sin WPA3/PMF en el punto de acceso (el chip del Pi Zero 2 W no lo maneja y el celular quedaba en "conectando"), sin ahorro de energía del Wi‑Fi y sin el dispositivo P2P de NetworkManager, que provocaba escaneos fallidos constantes.

## 0.6.2
Arreglo del Wi‑Fi que no aparecía (causa encontrada con el diagnóstico de la v0.6.1).
- **Dueño de los archivos**: la imagen copiaba los archivos con el dueño de la máquina que compila (UID 1001) y NetworkManager rechazaba el perfil `RP-MIDI-STUDIO` ("File owner is insecure"), por eso nunca se creaba la red. Ahora todo queda de root y la construcción falla si no es así.
- **MIDI**: se cargan los módulos `snd-seq`, `snd-seq-midi` y `snd-rawmidi` al arrancar; sin ellos FluidSynth no podía abrir el secuenciador y no entraba MIDI.
- **Botón de apagado seguro**: el lector de teclados ya no captura el botón GPIO ni el CEC del HDMI (si lo capturaba, el apagado seguro dejaba de funcionar).

## 0.6.1
- **Arreglo del diagnóstico**: el servicio que escribe `diagnostico.txt` en la partición de arranque tenía una dependencia circular con `multi-user.target` y systemd lo descartaba, así que el archivo nunca aparecía. Ahora se escribe a los 25 s, 100 s y 240 s, e incluye modelo, tareas pendientes, servicios fallidos, estado del Wi‑Fi y avisos del arranque.

## 0.6.0
Miniatura de luces, botones fijos de la RP y sin sliders por defecto. **Sin probar en el hardware real.**
- **Miniatura de luces 6 x 5** (30 WS2812B más en la misma cadena de la GPIO13, 52 en total, posiciones 22 a 51, por filas) con los colores del panel arcade: fila 1 amarillo x4 y verde, fila 2 blanco x4 y verde, fila 3 azul x2 y blanco x3, fila 4 azul x5, filas 5 y 6 rojo.
- **Botones fijos de la RP**: GPIO 2 apaga o enciende la miniatura, 4 el zumbador, 6 los LEDs principales, 16 la pantalla (luz de fondo), 23 y 24 son los pedales 1 y 2 (se asignan a cualquier acción en la web o la APK). MODO sigue en 17 y el sustain en 22. Se activan con "Botones fijos de la RP" en el Panel.
- **Brillo de los LEDs** (30 % por defecto) y encendido de los LEDs principales y de la miniatura, desde la web o la APK (tarjeta "Luces").
- **Sliders y potenciómetros**: ya no vienen asignados por defecto; un ESP32 con MIDI se asigna en la web como antes. Todas las funciones, acordes y notas de los 5 modos se tocan desde las Pico.
- Pico: `PICO_MIDI_20PAD_v6.0.ino` (20 pads, guardado de 16 ranuras corregido, ALT + CTRL sin límite de rapidez).

## 0.5.1
Un solo botón de modo, LEDs junto a los botones y audio con salida I2S y entrada USB. **Sin probar en el hardware real.**
- **Botón MODO único (GPIO17)**: un toque pasa al modo siguiente (su LED parpadea en verde); mantenerlo 2,5 s entra a ese modo (`panel.mode_hold_ms`). Ya no hay botón ENTER físico; `enter_btn` sigue existiendo como acción asignable a una tecla o MIDI.
- **LEDs junto a los botones f1 a f11** (cadena de 22 LED: se agregan 11 al final, posiciones 11 a 21): Sintetizador (reverb, coro, arpegiador, metrónomo, grabando), Estilos (reproduciendo, sincronía, main activo fijo o esperando parpadeando), Looper (estado de cada pista: grabando rojo, overdub naranja, armado amarillo parpadeante, sonando verde, silenciada azul), Sampler (pad con audio azul, sonando verde), Grabador (grabando, reproduciendo, clic, audio).
- **Audio**: la salida automática prefiere el DAC I2S; la tarjeta USB se usa solo como entrada (mono por defecto) para Looper de audio, Sampler y grabación de audio. Sin el DAC conectado no hay sonido hasta que se elija la tarjeta USB en Ajustes, Tarjeta.

## 0.5.0
Montaje con DAC I2S, pantalla, LEDs, zumbador y botones MODO/ENTER. **Sin probar en el hardware real.** Todo viene apagado por defecto y se enciende en la web (Panel, "Qué hardware tiene tu RP"), después "Guardar y reiniciar el programa".
- **DAC I2S PCM5102A** (sin tarjeta USB): BCK a GPIO18 (pin 12), LRCK a GPIO19 (pin 35), DIN a GPIO21 (pin 40), SCK, FLT, DEMP y FMT a GND, XSMT a 3,3 V. La tarjeta aparece como "sndrpihifiberry"; si hay una tarjeta USB, esa tiene prioridad (cámbialo en Ajustes, Tarjeta). Sin DAC no hay entrada de audio: Looper de audio, captura del Sampler y grabación de audio necesitan una tarjeta USB (puede ser solo de entrada).
- **Botones MODO (GPIO17) y ENTER (GPIO4)**: cada toque de MODO pasa al modo siguiente y su LED parpadea en verde; ENTER lo elige. Sin ENTER en 6 s se cancela. También se pueden asignar a una tecla o a MIDI (se llaman "mode_btn" y "enter_btn").
- **Cadena de LEDs por defecto**: 5 de modo (solo el activo, verde al 30 %), 4 de metrónomo y 2 de estado (11 en total, datos en GPIO13). El anillo del Looper es opcional.
- **Colores del metrónomo** por tiempo, elegibles en la web (Panel).
- **Pitidos distintos** por función: CONFIG/LIVE, conectar/desconectar dispositivo, parar grabación, pánico, elegir modo (un toque por número).
- Web: tarjeta "Qué hardware tiene tu RP" y botón para reiniciar el programa.

## 0.4.2
Arreglo: la RP no levantaba el Wi-Fi en una prueba real.
- El punto de acceso ahora lo levanta un servicio aparte (`midistudio-wifi`), antes que el programa; aunque el programa falle, la red RP-MIDI-STUDIO aparece y se puede entrar por SSH (`pi@192.168.4.1`, clave `midistudio`).
- Si un componente opcional falla al arrancar (pantalla, LEDs, zumbador, Bluetooth, teclado HID), se anota en el registro y el resto sigue: ya no tumba el Wi-Fi ni la web.
- Sin pantalla, LEDs, zumbador ni botones por defecto (solo teclado HID, MIDI USB y tarjeta de sonido). Si los conectas, se activan en la web, pestaña Panel.
- Si FluidSynth no logra abrir la tarjeta de sonido, prueba solo con buffers más grandes (64, 128, 256, 512) en vez de reintentar igual cada 3 s.
- **Diagnóstico automático**: a los 90 y 150 s del arranque se escribe `diagnostico.txt` en la partición de arranque (unidad "bootfs" al poner la SD en Windows) con el estado de Wi-Fi, USB, audio y el registro del programa.

## 0.4.1
Nueva ruta `POST /api/inject`: la app Android reenvía a la RP lo que tocan los controladores Bluetooth/USB conectados al teléfono; la RP los trata como un dispositivo más (suenan y se pueden asignar a cada modo).

## APK 0.1.0
App Android (`RP-MIDI-Studio-0.1.0.apk`). Sin probar en un teléfono real.
- **Wi-Fi**: botón "Wi-Fi" se conecta solo a `RP-MIDI-STUDIO` (clave `midistudio`) y abre la interfaz completa de la RP: todos los modos, el mapeo por modo, estilos, SoundFonts, grabaciones (subir y bajar archivos funciona). Si la RP está en tu red, cambia la dirección en ⋮.
- **Bluetooth**: botón "Bluetooth" busca controladores BLE-MIDI y los conecta al teléfono (también abre los USB por OTG). Lo que tocan viaja por Wi-Fi a la RP, que los trata como un dispositivo más: suenan y se pueden asignar a cada función de cada modo ("Teclas y botones por modo", aprender con MIDI). Se reconectan solos.
- Ambas conexiones conviven en la misma pantalla de estado.
- Requiere la imagen 0.4.1 (`/api/inject`).

## 0.4.0
Los cinco modos completos. **Sin probar en el hardware real**; pruebas automáticas y con FluidSynth de verdad en la PC.
- **Estilos Yamaha .sty (SFF1/SFF2)**: se suben en la web (pestaña Estilos) o se copian a la tarjeta. Intro A/B/C, Main A–D, rellenos, Break, Ending A/B/C, Sync Start, cambio de acorde con transposición como Yamaha (tipos de acorde, notas de acorde, límites, retrigger), ritmo solo hasta el primer acorde, un dedo / dedos, tempo, tono, volumen y mute por canal, lista con favoritos. Parte del reloj común (`Transport`), así que estilo, looper, grabador y metrónomo van sincronizados.
- **Looper**: 8 pistas de audio (tarjeta de sonido) o MIDI, sobregrabar, deshacer, silenciar, velocidad con la palanca, cuantización, anillo de LEDs con el punto del bucle, guardar/cargar 8 espacios, exportar WAV.
- **Sampler**: 11 pads (golpe, mantener o bucle, grupos de corte, afinación, filtro), importar WAV, tomar una pista del looper, captura por umbral, kits guardables, joystick = pitch bend y filtro.
- **Grabador**: MIDI multipista con cuenta previa, sobregrabar, marcadores, cuantizar, mapa de tempo, pre-grabación, punch, audio por la tarjeta y WAV de cada toma.
- **Sintetizador**: arpegiador (patrón, velocidad, octavas), metrónomo, sustain enganchado, layer, split, octava, favoritos, siguiente/anterior SoundFont.
- **Teclas y botones por modo**: cada tecla HID, nota/CC MIDI USB o botón Pico se asigna a una función distinta en cada modo (Controles → "Teclas y botones por modo"), con capa CTRL aparte. Acciones al soltar (pads).
- **LED de estado de la RP** (indicador 38/39): verde = acción hecha, rojo = tecla sin función, azul = aprendiendo, celeste/naranja = dispositivo conectado/desconectado.
- Pantalla: inicio de cada modo, lista de estilos, mezclador, información del sistema.
- Imagen: `python3-numpy`. Se retira el reloj antiguo.
- Límites conocidos: la latencia del audio del looper hay que afinarla en el hardware real; no hay monitoreo de entrada por FluidSynth (usa el monitor directo de la tarjeta); el WAV de una toma MIDI se vuelve a renderizar; hay estilos que no sonarán igual que en un Yamaha; Bluetooth HID sin probar.

## 0.3.0
Todo el panel sin botones soldados: se maneja con teclados HID USB y dispositivos MIDI USB (tus Pico incluidas). Sin probar en el hardware real.
- Los botones de GPIO vienen **apagados** por defecto (`panel.hardware.buttons`); se activan en la web, pestaña Panel, si algún día los sueldas. Ya no hay botón de GPIO17 ni pedal de GPIO22 por defecto.
- **Teclado HID**: Shift = SHIFT, Ctrl = CTRL, teclas 1 a 9 = botones 1 a 9, 0 = botón 10, - = botón 11, flechas = joystick, barra espaciadora = sustain. Las teclas se sueltan y se mantienen (SHIFT + tecla funciona).
- **MIDI USB**: cualquier nota, CC o cambio de programa de cualquier dispositivo se asigna a un botón del panel (también las Pico, cuyos 46 botones además se asignan por modo).
- **Web, pestaña Panel**: tarjeta "Entradas" con "Tecla" y "MIDI" para aprender cada botón, y casillas de qué hardware hay conectado.
- Los atajos de la v0.1 que no chocan se conservan (F12 CONFIG/LIVE, R, C, +, -, Esc). Las flechas ahora son el joystick.
- `docs/API.md`: lista de la interfaz que usarán la app Android y la copia HTML.

## 0.2.0
Primera versión del "todo en uno": panel físico, pantalla, LEDs, modos y firmware de las Pico. **Sin probar en el hardware real**: es la primera prueba de esta parte.
- **5 modos**: Sintetizador, Estilos, Looper, Sampler y Grabador. Cada uno tiene su LED WS2812B (solo el activo, verde al 30 %).
- **13 botones directos** en los GPIO 17 (SHIFT), 4 (CTRL), 2, 6, 14, 15, 16, 18, 19, 20, 21, 23, 24 (botones 1 a 11). SHIFT y CTRL no hacen nada solos. SHIFT + botón 8/9/10/11 = Guardar / Cargar / Modo / Efecto. SHIFT sostenido 1,5 s = navegar la pantalla con el joystick (LED SHIFT azul parpadeando). SHIFT + CTRL sostenidos 1 s = CONFIG / LIVE. El botón único de GPIO17 de la v0.1 se retira (ahora es SHIFT).
- **Pantalla TFT 2.8" con táctil** (ILI9341 + XPT2046 por SPI): inicio de cada modo, guardar (16 espacios, nombre con teclado en pantalla), cargar, elegir modo (los 5 LEDs parpadean), efectos con sliders y calibración del táctil (se pide sola la primera vez). La misma pantalla se ve en la web (Panel).
- **Presets**: ahora 16 espacios; guardan también el modo y los datos de Estilos.
- **Sliders y joystick de las Pico** (MIDI USB): Reverb, Chorus, Release (CC72) y Volumen general; reasignables en la web. Joystick: Sintetizador = pitch bend (eje Y) y wah-wah (eje X); Estilos = tempo ±1 (Y) y tono ±1 (X), con repetición lenta al mantener; en pantallas = navegar. CTRL = aceptar mientras se navega.
- **Estilos** (lógica y pantalla): Play/Stop, Sync Start (espera un acorde), Main A/B/C con relleno, Intro A/B, Ending A/B, cuantización instantánea / siguiente beat (por defecto) / siguiente compás, reconocimiento de acordes del teclado, metrónomo visual de 4 u 8 LEDs (rojo = primer tiempo). **Todavía no suenan los archivos .sty**: eso viene después.
- **Grabador**: graba en cualquier modo lo que toques a un archivo `.mid` (botón 10 en Sintetizador y Estilos, botón 1 en Grabador). Se bajan desde la web.
- Looper y Sampler: pantalla "Próximamente"; el anillo de LEDs y el metrónomo ya están listos.
- **Zumbador activo** (GPIO27): avisos de clic, modo, grabación, error.
- **Botón de apagado seguro** en GPIO3 (pin 5): apaga bien y, al apretarlo de nuevo, enciende.
- **Web, pestaña Panel**: vista previa de la pantalla, botones virtuales, función de cada botón por modo (incluidos los 46 de las Pico), sliders, cuantización, LEDs del metrónomo, grabaciones.
- **Firmware de las dos Pico** en `docs/pico` (Pico A: 3 sliders; Pico B: 1 slider y joystick; 23 botones cada una). También queda en la partición de arranque, en `pico-firmware`.
- Imagen: SPI activado, consola serie desactivada (GPIO14/15 libres), librería de LEDs WS2812B, tipografía y Pillow.

## 0.1.0
Primera versión de prueba.
- Imagen basada en Raspberry Pi OS Lite 64 bits para Raspberry Pi Zero 2 W.
- FluidSynth directo a la tarjeta de sonido USB por ALSA (buffer de 4 ms por defecto), CPU en modo performance, prioridad de tiempo real e interrupciones con hilos.
- Cualquier teclado MIDI USB o BLE-MIDI se conecta solo al sintetizador en menos de medio segundo.
- Modo CONFIG (punto de acceso Wi-Fi `RP-MIDI-STUDIO` con interfaz web) y modo LIVE (Wi-Fi apagado, prioridad a Bluetooth). Cambio con botón GPIO17, combinación de notas o atajo de teclado.
- Interfaz web: SoundFonts, instrumento por canal, zonas (split/layer), transposición, ganancia, reverb, chorus, presets, Bluetooth, botones MIDI aprendibles, atajos de teclado y ajustes de audio.
- Atajos con teclados HID USB, Bluetooth o hechos con RP Pico (ejemplo en `docs/pico-hid/code.py`).
