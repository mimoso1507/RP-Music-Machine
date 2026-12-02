#!/usr/bin/env python3
"""Genera midistudio/static/manual.html:  python3 tools/manual/gen.py midistudio/static/manual.html
Los pantallazos salen de tools/manual/shots.js (servidor de pruebas en el puerto 8091)."""
import html
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "midistudio"))
from midistudio.config import DEFAULTS  # noqa: E402
from midistudio.studio import ACTIONS  # noqa: E402

e = html.escape

# (pestaña, título, [(archivo, título de la tarjeta, descripción HTML, [(control, qué hace), ...])])
TABS = [
 ("inicio", "Inicio", "Es la primera pestaña. Resume el estado de la RP y tiene los controles de uso inmediato.", [
  ("inicio-1", "Tocar en vivo",
   "Pestaña <b>Inicio</b> → primera tarjeta.",
   [("Pasar a modo LIVE", "Apaga el Wi-Fi para dejar la antena al Bluetooth (BLE-MIDI). Esta página deja de responder hasta que vuelvas a CONFIG (botón GPIO, combinación de teclas o un atajo). En la imagen de la organeta no se usa: el Wi-Fi siempre queda encendido."),
    ("Nota de prueba", "Suena una nota para comprobar que el audio sale."),
    ("Pánico", "Apaga todas las notas que estén sonando.")]),
  ("inicio-2", "Dispositivos MIDI",
   "Pestaña <b>Inicio</b> → «Dispositivos MIDI».",
   [("Lista", "Cada dispositivo conectado (USB, BLE-MIDI o software) con un punto que se enciende cuando manda datos. Un teclado USB o BLE-MIDI se conecta solo al sintetizador al enchufarlo."),
    ("Solo control", "El dispositivo no suena: sus notas y botones sirven únicamente para controlar (atajos, botones). Úsalo con pedales o controladores que solo tienen botones."),
    ("Ignorar", "La RP ignora por completo ese dispositivo.")]),
  ("inicio-3", "Presets",
   "Pestaña <b>Inicio</b> → «Presets». Hay 16 casillas.",
   [("Guardar aquí", "Guarda en esa casilla todo el sonido actual (instrumentos por canal, volúmenes, efectos, zonas, transposición). Te pide un nombre."),
    ("Cargar", "Aplica el preset guardado en esa casilla."),
    ("Borrar", "Vacía la casilla."),
    ("A la microSD", "Guarda el preset como archivo en la carpeta presets de la microSD de la RP."),
    ("Bajar / Subir archivo", "Bajar lo descarga al teléfono como .json; Subir archivo trae uno a esa casilla."),
    ("Archivos en la microSD", "Lista de los presets guardados en la microSD: elige la casilla de destino y pulsa Importar.")]),
  ("inicio-4", "Sistema",
   "Pestaña <b>Inicio</b> → «Sistema».",
   [("Temperatura, Carga CPU, RAM libre, Espacio libre", "Estado de la Raspberry Pi."),
    ("Alimentación", "Aparece un aviso si la Pi detecta voltaje bajo o calor: usa una fuente de 5 V 2,5 A."),
    ("Actividad", "Registro de lo último que pasó (SoundFont cargado, dispositivos que se conectan, acciones) con la hora.")]),
 ]),
 ("piano", "Piano", "Piano virtual de tres octavas para tocar desde la pantalla. Se usa con el teléfono en horizontal.", [
  ("piano-1", "Piano virtual",
   "Pestaña <b>Piano</b> (en horizontal), entre Inicio y Mezcla.",
   [("Canal", "Canal MIDI donde suena el piano. Con el 10 tocas la batería."),
    ("Octava − / Octava +", "Mueve el piano una octava; el número del centro dice la nota Do más grave."),
    ("Teclas − / +", "Quita o suma teclas blancas (de 8 a 36). El piano se acomoda para ocupar todo el ancho: con menos teclas salen más grandes. Se recuerda en el teléfono."),
    ("Sustain", "Mantiene las notas sonando como un pedal; vuelve a pulsarlo para soltarlas."),
    ("Pánico", "Apaga todas las notas."),
    ("Teclas", "Tócalas con los dedos; se pueden pulsar varias a la vez.")]),
 ]),
 ("mezcla", "Mezcla", "Mezclador en vivo de los 16 canales. Se usa con el teléfono en horizontal: en vertical aparece un aviso para girarlo.", [
  ("mezcla-1", "Mezclador en vivo",
   "Pestaña <b>Mezcla</b> (en horizontal). Desliza hacia los lados para ver los 16 canales; el Master queda fijo a la derecha.",
   [("Perilla", "Arrástrala hacia arriba o abajo. Cambia lo que elijas a la derecha: Panpot, Reverb o Chorus del canal. Doble toque la deja en el centro (Panpot) o en 0 (envíos)."),
    ("Panpot / Reverb / Chorus (a la derecha)", "Elige qué controlan las perillas de todos los canales."),
    ("Nombre del instrumento / «…»", "Abre el panel del canal: SoundFont, instrumento, volumen, paneo, envíos de reverb y chorus, e ignorar cambios de programa del teclado."),
    ("M", "Silencia el canal (se pone naranja). Vuelve a pulsar para activarlo."),
    ("Fader", "Volumen del canal. El círculo de abajo se enciende si el canal está activo."),
    ("Todo junto", "Botón pequeño arriba de la columna derecha: lo que tocas por el canal de entrada (el 1 de tu teclado, o el que elijas en el desplegable «Entrada») suena a la vez en todos los canales, batería incluida, cada uno con su instrumento, volumen y efectos. Los canales silenciados con M no entran. Los demás canales de entrada, como los estilos de la organeta, siguen a su canal."),
    ("M y S", "M silencia el canal y S lo pone en solo: con S encendida solo suenan los canales con S (con S en el 10 suena solo la batería). Se pueden poner varios solos."),
    ("Número del canal", "El canal 10 es la batería."),
    ("Canales − / + (abajo a la derecha)", "Cuántos canales se ven a la vez (de 4 a 16): con menos salen más anchos y fáciles de tocar. Los demás se ven deslizando. Se recuerda en el teléfono."),
    ("Master", "Volumen general del sintetizador.")]),
 ]),
 ("sonidos", "Sonidos", "Aquí se administran los archivos de sonido (SoundFonts).", [
  ("sonidos-1", "SoundFonts",
   "Pestaña <b>Sonidos</b>.",
   [("Lista", "Cada SoundFont instalado con su tamaño en MB. El de fábrica (GeneralUser GS) no se puede borrar."),
    ("Borrar", "Elimina el SoundFont (pide confirmación)."),
    ("Subir SoundFont (.sf2 / .sf3)", "Elige un archivo del teléfono o la PC; una barra muestra el avance. Después lo eliges por canal en la pestaña Canales. La imagen de la organeta admite hasta 400 MB por archivo y la completa hasta 600 MB. Con 512 MB de RAM conviene usar SoundFonts de menos de 150 MB; los .sf3 cargan más lento.")]),
 ]),
 ("canales", "Canales", "Qué instrumento suena en cada uno de los 16 canales MIDI, zonas (split / layer) y transposición.", [
  ("canales-1", "Instrumento por canal",
   "Pestaña <b>Canales</b> → primera tarjeta. Toca el nombre de un canal para abrirlo. El canal 10 es la batería.",
   [("SoundFont / instrumento", "Los dos desplegables de cada canal: primero el SoundFont y luego el instrumento (banco-programa y nombre)."),
    ("Volumen, Paneo, Envío reverb, Envío chorus", "Controles deslizantes del canal."),
    ("Ignorar cambios de programa del teclado", "Si lo marcas, el instrumento que elegiste aquí no cambia cuando el teclado manda un cambio de programa."),
    ("Probar", "Hace sonar una nota en ese canal.")]),
  ("canales-2", "Zonas (split / layer)",
   "Pestaña <b>Canales</b> → «Zonas». Se procesan dentro de FluidSynth, sin agregar latencia.",
   [("Entrada / Salida", "Canal por el que llegan las notas (Todos o uno) y canal al que se mandan (El mismo o uno)."),
    ("Nota baja / Nota alta", "Rango de notas de la zona."),
    ("Transponer", "Semitonos que sube o baja esa zona."),
    ("Quitar / Agregar zona / Guardar zonas", "Para armar un split: notas 0–59 al canal 2 (bajo) y 60–127 al canal 1 (piano). Para un layer, dos zonas con el mismo rango. Hay que pulsar Guardar zonas.")]),
  ("canales-3", "Transposición general",
   "Pestaña <b>Canales</b> → «Transposición general».",
   [("−1 / +1 / 0", "Baja o sube un semitono todo lo que tocas; 0 vuelve a la afinación normal. El número del centro es la transposición actual.")]),
 ]),
 ("efectos", "Efectos", "Volumen general, reverb y chorus.", [
  ("efectos-1", "Volumen general",
   "Pestaña <b>Efectos</b> → primera tarjeta.",
   [("Volumen general", "Ganancia del sintetizador (0 a 2)."),
    ("Volumen de la tarjeta de sonido", "Volumen de hardware de la tarjeta USB (0 a 100 %).")]),
  ("efectos-2", "Reverb",
   "Pestaña <b>Efectos</b> → «Reverb». El interruptor del título la enciende o apaga.",
   [("Tamaño de sala, Amortiguación, Amplitud, Nivel", "Los cuatro parámetros de la reverb.")]),
  ("efectos-3", "Chorus",
   "Pestaña <b>Efectos</b> → «Chorus». El interruptor del título lo enciende o apaga.",
   [("Voces, Nivel, Velocidad (Hz), Profundidad (ms)", "Los cuatro parámetros del chorus.")]),
  ("efectos-4", "Sustain automático",
   "Pestaña <b>Efectos</b> → «Sustain automático» (la última tarjeta). El interruptor del título lo enciende o apaga.",
   [("Tiempo (segundos)", "Las notas siguen sonando ese tiempo después de soltar la última tecla, sin pedal (de 0,2 a 15 s). Si tu teclado trae pedal y lo pisas, manda el pedal. Sirve igual que el «Sustain» de la organeta, pero con el tiempo que tú quieras.")]),
 ]),
 ("bluetooth", "Bluetooth", "Conexión de teclados y controladores Bluetooth.", [
  ("bluetooth-1", "Bluetooth",
   "Pestaña <b>Bluetooth</b>.",
   [("Buscar dispositivos", "Enciende tu ESP32 BLE-MIDI o pon tu teclado Bluetooth en modo de emparejamiento y pulsa Buscar. En la lista aparecen para conectarlos. Los guardados se reconectan solos al encenderlos, también en modo LIVE."),
    ("Clave de emparejamiento", "Si un teclado pide clave, aparece aquí el número para escribirlo en ese teclado y pulsar Enter.")]),
 ]),
 ("estilos", "Estilos", "Reproductor de estilos Yamaha (.sty).", [
  ("estilos-1", "Estilo",
   "Pestaña <b>Estilos</b> → primera tarjeta.",
   [("Play", "Arranca o detiene el estilo."), ("Sync Start", "El estilo arranca al tocar la primera nota."),
    ("Main A, B, C, D", "Partes principales."), ("Intro A, B, C", "Introducciones."), ("Break", "Relleno de corte."),
    ("Ending A, B, C", "Finales."), ("Tempo − / +", "Baja o sube el tempo."), ("Tono − / +", "Baja o sube el tono del estilo."),
    ("Tap tempo", "Marca el tempo tocando el botón al compás.")]),
  ("estilos-2", "Biblioteca",
   "Pestaña <b>Estilos</b> → «Biblioteca».",
   [("Subir estilo .sty", "Sube archivos .sty, .prs o .sst (Yamaha SFF1 / SFF2). Las voces suenan con el SoundFont del canal 1."), ("Lista", "Cada estilo con tres botones: Cargar, ★ / ☆ (favorito) y Borrar. Un ★ delante del nombre marca los favoritos y «(cargado)» el que está en uso.")]),
  ("estilos-3", "Mezcla",
   "Pestaña <b>Estilos</b> → «Mezcla».",
   [("Un renglón por canal del estilo", "Deslizador de volumen y botón Activo / Silenciado por canal. Los canales vacíos aparecen deshabilitados.")]),
  ("estilos-4", "Ajustes",
   "Pestaña <b>Estilos</b> → «Ajustes».",
   [("Acordes", "Completos (fingered) o Un dedo."), ("Punto de división (nota MIDI)", "Nota que separa la mano izquierda (acordes) de la derecha."),
    ("Cambios de parte", "Cuándo se aplica un cambio de parte: Instantáneo, Siguiente beat o Siguiente compás."), ("Volumen del estilo", "Volumen del acompañamiento.")]),
 ]),
 ("looper", "Looper", "Grabación de capas (loops) de audio o MIDI, hasta 8 pistas.", [
  ("looper-1", "Looper",
   "Pestaña <b>Looper</b> → primera tarjeta. Cada pista tiene su fila.",
   [("Encabezado «Memoria X/Y MB · largo …»", "Memoria usada y el largo del loop (libre o en pulsos)."),
    ("Pista N (cada fila)", "Muestra el tipo (AUDIO o MIDI), el estado (vacía, lista, GRABANDO, suena, SOBREGRABANDO, en pausa) y la forma de onda."),
    ("Grabar / Sobregrabar / Parar y seguir", "El primer botón cambia según la pista: Grabar si está vacía, Sobregrabar si suena, Parar / seguir en los demás casos."),
    ("Deshacer / Rehacer", "Quitan o devuelven la última capa."), ("Silenciar (Activar) / Solo / Pausa", "Controles de escucha de la pista."),
    ("Duplicar largo", "Duplica la longitud del loop."), ("Transp. +1 / −1 / Cuantizar", "Solo en pistas MIDI."), ("Exportar / Borrar", "Descarga la pista o la borra."),
    ("Volumen", "Volumen de la pista."), ("Audio / MIDI", "En una pista vacía se elige el tipo."),
    ("Mezclar pistas de audio", "Une las pistas de audio en una (hacen falta 2)."), ("Borrar todo / Parar todo", "Borra todas las pistas o las detiene.")]),
  ("looper-2", "Ajustes",
   "Pestaña <b>Looper</b> → «Ajustes».",
   [("Pistas nuevas", "Audio o MIDI."), ("Largo del primer loop", "Libre (segundo toque), 1, 2, 4 u 8 compases."), ("Cuenta previa (compases)", "Compases de cuenta antes de grabar."),
    ("Entrada a las pistas", "Siguiente compás o siguiente pulso."), ("Latencia de entrada (ms)", "Compensación de la latencia de la tarjeta."), ("Memoria máxima (MB)", "Límite de memoria para loops.")]),
  ("looper-3", "Guardar / cargar loops",
   "Pestaña <b>Looper</b> → «Guardar / cargar loops».",
   [("Espacio 1 a 4: Guardar / Cargar", "Cuatro espacios para guardar el conjunto de pistas y recuperarlo después.")]),
 ]),
 ("sampler", "Sampler", "11 pads con muestras grabadas o importadas.", [
  ("sampler-1", "Kit",
   "Pestaña <b>Sampler</b> → «Kit».",
   [("Nuevo / Guardar / Borrar", "Administra el kit de 11 pads."), ("Exportar .sf2", "Convierte el kit en un SoundFont.")]),
  ("sampler-2", "Pads",
   "Pestaña <b>Sampler</b> → «Pads».",
   [("Pads 1 a 11", "Cada pad muestra su nombre y, si tiene muestra, su duración y modo («vacío» si no). Al pulsarlo suena y queda seleccionado: la tarjeta «Pad» de abajo edita ese pad.")]),
  ("sampler-3", "Pad",
   "Pestaña <b>Sampler</b> → «Pad» (el pad que elegiste arriba).",
   [("Grabar / Parar grabación / Grabar al sonar", "Graba de la entrada de audio, o empieza al detectar sonido."), ("Importar WAV", "Carga un archivo WAV al pad."),
    ("Recortar silencio / Normalizar / Invertir / Fundido / Bucle suave / Deshacer", "Edición de la muestra."), ("Tocar en el teclado", "El pad se toca por notas como un instrumento."), ("Borrar pad", "Vacía el pad."),
    ("Nombre, Modo, Grupo de corte, Nota base, Afinación, Ataque, Release, Filtro, Ganancia", "Parámetros del pad. Modo: Una vez, Mientras se pulsa, Bucle mientras se pulsa o Alternar (bucle).")]),
  ("sampler-4", "Ajustes",
   "Pestaña <b>Sampler</b> → «Ajustes».",
   [("Disparo de los pads", "Instantáneo, siguiente pulso o siguiente compás."), ("Umbral de «grabar al sonar»", "Nivel que dispara la grabación."),
    ("Recortar el silencio al grabar / Normalizar al grabar", "Aplican automáticamente.")]),
 ]),
 ("grabador", "Grabador", "Grabación MIDI de lo que tocas (y opcionalmente audio) en tomas.", [
  ("grabador-1", "Grabador",
   "Pestaña <b>Grabador</b> → primera tarjeta.",
   [("Grabar / Parar grabación", "Empieza o termina una toma."), ("Reproducir / Parar", "Reproduce o detiene la toma."), ("Sobregrabar", "Agrega una pista a la toma."),
    ("Marcador", "Pone un marcador; los marcadores quedan como botones para saltar a ellos."), ("Cuantizar 1/16 · 1/8", "Ajusta las notas a la rejilla."),
    ("Pistas de la toma", "Debajo aparece cada pista con Silenciar (Activar), Renombrar y Borrar.")]),
  ("grabador-2", "Tomas",
   "Pestaña <b>Grabador</b> → «Tomas».",
   [("Lista", "Cada toma con su tamaño y estos botones: Abrir (la carga en el grabador), MIDI (descarga el .mid), WAV (descarga) o Crear WAV, Audio (si tiene audio de entrada), Renombrar y Borrar.")]),
  ("grabador-3", "Ajustes",
   "Pestaña <b>Grabador</b> → «Ajustes».",
   [("Cuenta previa (compases) / Clic durante la cuenta", "Cuenta antes de grabar y si suena el clic."), ("Empezar a grabar", "Al instante, en el siguiente pulso o en el siguiente compás."),
    ("Pre-grabación (s)", "Segundos anteriores al toque que se conservan (solo al instante)."), ("Grabar también el audio de la tarjeta USB", "Graba audio además del MIDI."),
    ("Convertir a WAV al terminar", "Genera un WAV (tarda en la Pi)."), ("Grabar la salida del estilo en su pista", "El acompañamiento queda en su propia pista.")]),
 ]),
 ("extras", "Extras", "Arpegiador, metrónomo, favoritos y entrada de audio.", [
  ("extras-1", "Arpegiador",
   "Pestaña <b>Extras</b> → «Arpegiador».",
   [("Arpegiador encendido", "Activa el arpegiador."), ("Patrón", "Acorde, Abajo, Como se tocó, Azar, Arriba o Sube y baja."), ("Velocidad", "1/4, 1/8, 1/16, 1/8T o 1/16T."),
    ("Octavas / Duración de la nota", "Cuántas octavas recorre y cuánto dura cada nota."), ("Mantener", "Sigue sonando aunque sueltes las teclas."), ("Canal de salida (0-15)", "Canal al que manda el arpegio.")]),
  ("extras-2", "Metrónomo y tempo",
   "Pestaña <b>Extras</b> → «Metrónomo y tempo».",
   [("Metrónomo", "Enciende el clic."), ("Volumen del clic", "Volumen del metrónomo."), ("Acento en el primer pulso", "Marca el primer tiempo del compás."),
    ("Tempo (BPM)", "Velocidad."), ("Tap tempo (toca 3 veces)", "Marca el tempo con tres toques.")]),
  ("extras-3", "Instrumentos favoritos",
   "Pestaña <b>Extras</b> → «Instrumentos favoritos».",
   [("Lista", "Los instrumentos marcados como favoritos; se marcan desde un botón del panel (botón 11 en Sintetizador).")]),
  ("extras-4", "Entrada de audio",
   "Pestaña <b>Extras</b> → «Entrada de audio».",
   [("Dispositivo / Canales / Latencia de entrada (ms)", "Entrada que usan el Looper, el Sampler y el Grabador. El audio de la tarjeta se graba y se reproduce, pero no se escucha en vivo por FluidSynth: usa el monitoreo directo de tu tarjeta.")]),
 ]),
 ("panel", "Panel", "Todo lo del panel físico de la RP: pantalla, hardware conectado, luces, botones y sliders. En la imagen de la organeta no hay panel físico y estas opciones no se usan.", [
  ("panel-1", "Pantalla y modos",
   "Pestaña <b>Panel</b> → primera tarjeta.",
   [("Imagen de la pantalla", "Copia en vivo de lo que muestra la pantalla de la RP."), ("Sintetizador · Estilos · Looper · Sampler · Grabador", "Cambian el modo del panel."),
    ("Botones virtuales", "SHIFT, CTRL y los botones 1 a 11 para probar sin soldar. SHIFT y CTRL no hacen nada solos; SHIFT + Salvar / Cargar / Modo / Efecto abren las pantallas; SHIFT sostenido 1,5 s mueve la pantalla con el joystick; SHIFT + CTRL sostenidos cambian CONFIG / LIVE.")]),
  ("panel-2", "Entradas: teclado HID y MIDI USB",
   "Pestaña <b>Panel</b> → «Entradas».",
   [("Lista", "Teclas de un teclado USB o notas, CC o cambios de programa de un dispositivo MIDI que mueven un botón del panel. «Quitar» borra la asignación.")]),
  ("panel-3", "Qué hardware tiene tu RP",
   "Pestaña <b>Panel</b> → «Qué hardware tiene tu RP». Marca solo lo que conectaste.",
   [("Pantalla TFT con táctil / Tira de LEDs / Zumbador activo", "Activan cada pieza."), ("Botones fijos de la RP", "MODO (toque = siguiente, 2,5 s = entrar), miniatura, zumbador, LEDs, pantalla y 2 pedales."),
    ("Los 13 botones del panel completo (GPIO)", "Botones directos al GPIO."), ("Enlace UART con las Pico", "GPIO14 y GPIO15; el Bluetooth interno queda apagado y el Bluetooth va por el dongle USB. Pide reiniciar la RP."),
    ("Teclado horizontal", "Gira el teclado 90º en sentido horario: solo cambia el orden de las notas (también con ALT + tecla 28)."), ("Guardar / Guardar y reiniciar el programa", "Los cambios se aplican al reiniciar el programa.")]),
  ("panel-4", "Luces",
   "Pestaña <b>Panel</b> → «Luces».",
   [("LEDs principales", "Modos, metrónomo, botones y avisos."), ("Miniatura de luces", "La matriz de teclas con los colores del panel."), ("Brillo", "De 2 a 100 %.")]),
  ("panel-5", "Colores del metrónomo visual",
   "Pestaña <b>Panel</b> → «Colores del metrónomo visual».",
   [("Tiempo 1 a 4", "Un color por tiempo del compás."), ("Guardar colores", "Aplica los colores.")]),
  ("panel-6", "Botones por modo",
   "Pestaña <b>Panel</b> → «Botones por modo».",
   [("Modo", "Elige el modo que vas a editar."), ("Lista de botones", "Qué hace cada botón en ese modo (sin SHIFT, con CTRL y con SHIFT)."),
    ("Botones de las Pico", "Desplegables para los botones de las Pico."), ("Guardar botones", "Aplica los cambios.")]),
  ("panel-7", "Sliders y joystick",
   "Pestaña <b>Panel</b> → «Sliders y joystick».",
   [("Sliders", "Cada slider de las Pico manda un CC; aquí eliges qué mueve cada uno. «Agregar slider» y «Guardar sliders»."),
    ("Cambios de parte en Estilos", "Instantáneo, siguiente beat o siguiente compás."), ("LEDs del metrónomo", "4 u 8."), ("Zumbador activo", "Enciende el zumbador."),
    ("Invertir eje X / Y del joystick", "Invierte la dirección."), ("Guardar opciones", "Aplica los cambios.")]),
  ("panel-8", "Grabaciones",
   "Pestaña <b>Panel</b> → «Grabaciones».",
   [("Lista", "Las grabaciones MIDI guardadas, para descargarlas o borrarlas.")]),
 ]),

 ("pads", "Pads", "Botones grandes para tocar el ritmo del estilo cargado, con tamaño y color a tu gusto (como la pantalla Pads de la app).", [
  ("pads-1", "Pads de ritmo",
   "Pestaña <b>Pads</b>, entre Estilos y Looper.",
   [("Play / Pausa y Stop", "Arrancan y paran el estilo. Sync arranca el estilo al tocar la primera tecla."),
    ("Intro A–C, Main A–D, Break, Ending A–C", "Cambian de sección. Los que el estilo cargado no trae salen apagados. El pad de la sección que suena se enciende; con borde punteado es la que está esperando su turno."),
    ("Tempo − / +, Tono − / +", "Cambian la velocidad y el tono del estilo."),
    ("Cuantizar", "Cuándo cambia la sección: al instante, en el siguiente beat o en el siguiente compás."),
    ("Editar botones", "Toca un pad para cambiar su ancho, su alto y su color. «Restablecer» deja todos como de fábrica. Se recuerda en este teléfono."),
    ("Estilos que se cargan aquí", "Los pads mandan los estilos que subiste a la RP (Estilos o Archivos). Los estilos de la propia organeta suenan por su cuenta y se controlan con la Mezcla.")]),
 ]),
 ("midi", "MIDI", "Dispositivos MIDI, aprender botones para el ritmo y monitor de mensajes (como la pantalla MIDI de la app).", [
  ("midi-1", "Dispositivos conectados",
   "Pestaña <b>MIDI</b> → primera tarjeta.",
   [("Lista", "Cada teclado o controlador conectado con un punto que se enciende cuando manda datos."),
    ("Tocar y controlar", "Suena y además sus teclas o botones asignados controlan el ritmo."),
    ("Solo control", "No suena; solo sirve para controlar (pedales, pads, botoneras)."),
    ("Ignorar", "La RP no lo usa."),
    ("Buscar por Bluetooth", "Lleva a la pestaña Bluetooth para conectar teclados BLE-MIDI.")]),
  ("midi-2", "Asignar botones del ritmo",
   "Pestaña <b>MIDI</b> → «Asignar botones del ritmo».",
   [("Aprender", "Pulsa Aprender junto a una función (Play, Intro A, Main B…) y toca la tecla, pad o botón de tu dispositivo MIDI en los 15 segundos siguientes."),
    ("Aprender tecla", "Lo mismo con un teclado de computador (HID) conectado por USB o Bluetooth: pulsa «Aprender tecla» y luego la tecla que quieras. Los teclados Bluetooth se emparejan en la pestaña Bluetooth."),
    ("Borrar", "Quita la asignación de esa función."),
    ("Otras acciones", "Para el resto de acciones y por modo, usa la pestaña Controles.")]),
  ("midi-3", "Monitor MIDI",
   "Pestaña <b>MIDI</b> → «Monitor MIDI».",
   [("Ver mensajes MIDI", "Muestra los últimos mensajes que llegan (nota, CC, programa, pitch bend) con el dispositivo y el canal. Sirve para ver qué manda cada botón.")]),
 ]),
 ("archivos", "Archivos", "Estilos, SoundFonts, MIDI y audio: subir, bajar y borrar, y pasar archivos con la microSD desde la PC.", [
  ("archivos-1", "MicroSD y PC",
   "Pestaña <b>Archivos</b> → primera tarjeta. El árbol completo de carpetas está en el Apéndice B.",
   [("Traer de la microSD", "Copia a la RP lo nuevo que dejaste en la carpeta RP-MIDI de la microSD (desde la PC). La RP también lo hace sola al encender."),
    ("Enviar a la microSD", "Copia a la carpeta RP-MIDI de la microSD lo que hay en la RP, para llevártelo a la PC."),
    ("Antes de grabar una imagen nueva", "Grabar una imagen borra la tarjeta. Pulsa «Enviar a la microSD», copia la carpeta RP-MIDI a la PC y devuélvela a la tarjeta nueva.")]),
  ("archivos-2", "Copia de seguridad",
   "Pestaña <b>Archivos</b> → «Copia de seguridad».",
   [("Casillas", "Elige qué guardar: ajustes con mapeos de botones, canales y los 16 presets; presets en archivo; estilos; SoundFonts que subiste (el de fábrica no se copia); MIDI; audio; grabaciones; looper; kits del sampler. Cada casilla dice cuántos archivos y megas tiene."),
    ("Crear copia (.zip)", "Arma un .zip con lo marcado y el navegador lo baja al dispositivo desde el que lo pediste (teléfono o PC). Con SoundFonts o audio grandes puede tardar."),
    ("Restaurar", "Elige un .zip: la RP lista lo que trae con casillas. Marca solo lo que quieres devolver (por ejemplo los estilos, sin tocar tus ajustes más nuevos) y pulsa «Restaurar lo marcado». Lo no marcado no se toca. Cada archivo vuelve solo a su carpeta de la RP, sin que tengas que moverlo. La RP se reinicia sola; después puedes crear otra copia con todo al día. Solo acepta copias hechas por la RP."),
    ("Para qué sirve", "Antes de grabar una imagen nueva crea la copia (o copia la carpeta RP-MIDI a la PC) y después restáurala.")]),
  ("archivos-3", "Estilos",
   "Pestaña <b>Archivos</b> → «Estilos».",
   [("Subir", "Archivos .sty, .prs o .sst (Yamaha SFF1/SFF2). Si el archivo no es un estilo válido se rechaza."),
    ("Bajar / Borrar", "Descarga el archivo al teléfono o lo borra de la RP.")]),
  ("archivos-4", "SoundFonts",
   "Pestaña <b>Archivos</b> → «SoundFonts».",
   [("Subir", "Archivos .sf2 y .sf3. Después se eligen en Sonidos y Canales. Máximo 400 MB en total.")]),
  ("archivos-5", "MIDI",
   "Pestaña <b>Archivos</b> → «MIDI».",
   [("Subir / Bajar / Borrar", "Archivos .mid y .midi para guardarlos en la RP o llevarlos a la PC."),
    ("▶ Reproducir", "Abre el archivo en la pestaña Grabador y lo toca con tu mezcla (instrumentos, volúmenes y efectos de cada canal). En el Grabador puedes cuantizar, poner marcadores, exportar y mezclar a WAV.")]),
  ("archivos-6", "Audio (mp3, wav)",
   "Pestaña <b>Archivos</b> → «Audio».",
   [("Subir / Bajar / Borrar", "Archivos .mp3 y .wav."),
    ("Al sampler", "Los .wav tienen un selector de pad (1 a 11) y el botón «Al sampler», que lo carga en ese pad. Los .mp3 se convierten solos a .wav al subirlos (o con «Convertir a .wav»), y entonces se cargan igual. Cada pad del Sampler admite hasta 20 segundos: sirve para frases, golpes y loops cortos, no para canciones enteras.")]),
 ]),
 ("controles", "Controles", "Botones MIDI, teclas y atajos. Aquí está la función <b>APRENDER</b>.", [
  ("controles-1", "Botones MIDI (BLE-MIDI, pedales, pads)",
   "Pestaña <b>Controles</b> → primera tarjeta.",
   [("Aprender botón MIDI", "Pulsa el botón y luego toca la tecla, el pedal o el botón de tu dispositivo: la RP lo reconoce y te deja elegir qué botón del panel mueve. Si el dispositivo solo tiene botones, márcalo «Solo control» en Inicio para que no suene.")]),
  ("controles-2", "Teclas y botones por modo",
   "Pestaña <b>Controles</b> → «Teclas y botones por modo».",
   [("Aprender tecla", "Pulsa Aprender y luego una tecla de un teclado USB o Bluetooth. Eliges la acción y el modo donde vale."),
    ("Aprender botón MIDI", "Lo mismo con una nota, CC o cambio de programa de un controlador MIDI (por ejemplo una tecla que no usas de la organeta)."),
    ("Lista", "Cada asignación con su modo (o todos) y su acción. La misma tecla puede hacer cosas distintas en cada modo. Las acciones disponibles están en el Apéndice A.")]),
  ("controles-3", "Combinación de teclas",
   "Pestaña <b>Controles</b> → «Combinación de teclas».",
   [("Activada / Notas / Tiempo (ms) / Acción", "Mantén estas notas juntas durante el tiempo para ejecutar la acción. Por defecto: Do más grave (36) y Do más agudo (96) durante 1 segundo cambian entre CONFIG y LIVE."),
    ("Aprender notas / Guardar", "Toca las notas en tu teclado para registrarlas.")]),
  ("controles-4", "Botón GPIO",
   "Pestaña <b>Controles</b> → «Botón GPIO».",
   [("Activado / Pin GPIO (BCM) / Pulsación larga (ms)", "Pulsador entre GPIO17 (pin físico 11) y GND. Si lo mantienes apretado al encender, la Pi arranca siempre en CONFIG."),
    ("Pulsación corta / larga", "Acción que ejecuta cada una.")]),
  ("controles-5", "Atajos de teclado (USB, Bluetooth o RP Pico)",
   "Pestaña <b>Controles</b> → «Atajos de teclado».",
   [("Atajos activados", "Enciende o apaga todos los atajos."), ("Lista", "Tecla → acción. «Quitar» borra uno."),
    ("Aprender tecla", "Pulsa y luego la tecla a asignar. De fábrica: F12 CONFIG/LIVE, F1 a F4 presets 1 a 4, R reverb, C chorus, + y − volumen, Esc pánico.")]),
 ]),
 ("ajustes", "Ajustes", "Configuración general de la RP.", [
  ("ajustes-1", "Al encender",
   "Pestaña <b>Ajustes</b> → primera tarjeta.",
   [("Modo al encender", "Usar el último modo, Siempre CONFIG (Wi-Fi) o Siempre LIVE (sin Wi-Fi). La imagen de la organeta siempre arranca en CONFIG.")]),
  ("ajustes-2", "Audio",
   "Pestaña <b>Ajustes</b> → «Audio». Se guarda con «Guardar ajustes».",
   [("Tarjeta", "Automática (el DAC I2S si está activo; si no, la primera tarjeta USB) o la que elijas."), ("Frecuencia", "44100 o 48000 Hz."),
    ("Buffer", "32 × 3 (2 ms, puede cortarse), 64 × 3 (4 ms, recomendado), 64 × 2, 128 × 2 (más estable) o 256 × 2."), ("Polifonía", "Notas simultáneas (8 a 256)."),
    ("Núcleos de CPU", "1 a 4. Si hay chasquidos, sube el buffer o baja la polifonía. Cambiar esto reinicia el sintetizador.")]),
  ("ajustes-3", "Wi-Fi",
   "Pestaña <b>Ajustes</b> → «Wi-Fi».",
   [("Nombre (SSID)", "Nombre de la red de la RP (de fábrica RP-MIDI-STUDIO)."), ("Clave nueva", "De 8 a 63 caracteres; vacío = sin cambios (de fábrica midistudio)."),
    ("País", "Código de 2 letras, por ejemplo MX o CR."), ("Aviso", "Los cambios de Wi-Fi se aplican la próxima vez que entres a modo CONFIG.")]),
  ("ajustes-4", "Sistema",
   "Pestaña <b>Ajustes</b> → «Sistema» (debajo del botón Guardar ajustes).",
   [("Guardar ajustes", "Guarda lo de Al encender, Audio y Wi-Fi."), ("Reiniciar sintetizador", "Reinicia solo FluidSynth."), ("Reiniciar Pi", "Reinicia la RP."),
    ("Apagar", "Apaga la RP de forma segura; para volver a encenderla hay que quitar y poner la corriente (o un botón en GPIO3).")]),
  ("ajustes-5", "Aspecto",
   "Pestaña <b>Ajustes</b> → «Aspecto» (la última tarjeta).",
   [("Temas de color", "Seis temas para toda la web: Azul marino (el de la app), Noche verde, Atardecer, Bosque, Escenario rojo y Claro. Se recuerda en ese teléfono o navegador.")]),
  ("ajustes-6", "Red Wi-Fi y puerto",
   "Pestaña <b>Ajustes</b> → «Red Wi-Fi y puerto» (la última tarjeta).",
   [("Red", "«Red propia de la RP» es RP-MIDI-STUDIO, como siempre. «Conectar a mi red Wi-Fi» hace que la RP se una a la red de tu casa o escenario."),
    ("Buscar redes", "Al elegir «Conectar a mi red Wi-Fi» la RP busca sola las redes cercanas y las lista con su señal (🔒 = con clave). Toca la tuya y se escribe el nombre; solo falta la clave. «Buscar redes» vuelve a buscar. No sale la propia red de la RP."),
    ("Nombre de tu red (SSID) y Clave de tu red", "Los datos de tu red. La clave no se muestra; si no la cambias se queda la anterior. Si la red no existe o la clave es mala, la RP vuelve sola a RP-MIDI-STUDIO."),
    ("Puerto de la web", "Número de puerto de esta página: 80 (el normal, sin escribir nada más) o uno entre 1024 y 65535, por ejemplo 8080; entonces la dirección termina en «:8080». Al cambiarlo la RP reinicia la aplicación unos segundos."),
    ("Guardar y aplicar", "Aplica la red y el puerto. Abajo aparecen las direcciones donde abrir la web; con tu red también sirve http://midistudio.local (según el teléfono).")]),
  ("ajustes-7", "Acceso directo y pantalla completa",
   "Pestaña <b>Ajustes</b> → «Acceso directo y pantalla completa» (la última tarjeta). Los botones ↔ (ancho completo) y ⛶ (pantalla completa) también están arriba a la derecha, en la cabecera.",
   [("Instalar como app", "Aparece solo si el navegador deja instalar la página; crea el icono en el menú de apps o el escritorio."),
    ("Acceso directo de Windows (.url)", "Descarga un archivo que abre la RP con doble clic; arrástralo al escritorio."),
    ("Ancho completo", "Quita el ancho máximo de la página para que use todo el ancho del navegador."),
    ("Pantalla completa", "Oculta las barras del navegador (no existe en el iPhone)."),
    ("Modo TV", "Agranda todo y marca bien dónde está el foco; se activa solo en una smart TV. Control remoto: flechas, OK, botones de colores (rojo Mezcla, verde Piano, amarillo Estilos, azul Efectos), CH+/CH− cambian de pestaña, ⏹ es Pánico y Atrás sube a las pestañas. En la Mezcla, arriba/abajo mueven la perilla elegida; en el Piano, OK toca la tecla."),
    ("Cómo agregarlo", "Pasos para Android, iPhone, Windows, Mac y smart TV. Un icono en el menú principal de apps de la tele necesita una app empaquetada por marca y todavía no viene.")]),
  ("ajustes-8", "Pestañas de hardware",
   "Pestaña <b>Ajustes</b> → «Pestañas de hardware» (solo en la imagen de la organeta; es la última tarjeta).",
   [("Mostrar las pestañas de hardware", "La imagen de la organeta esconde la pestaña Panel, el botón «Pasar a modo LIVE» de Inicio y la tarjeta «Botón GPIO» de Controles: son para la caja con botones, luces y pantalla, y con el dongle Bluetooth USB el Wi-Fi y el Bluetooth ya no compiten por la antena. Marca la casilla para volver a verlos. Se recuerda en este dispositivo.")]),
 ]),
]

APX_GROUPS = [("General y pantalla", ("none", "mode_", "reverb", "chorus", "gain", "prog_", "preset", "transpose", "channel_mute", "panic", "test_note", "screen_", "nav_", "metro_visual", "panel_mode", "rec_toggle", "arp_", "metro_toggle", "tap_tempo", "fav_", "sf_", "octave", "layer", "split_toggle", "sustain", "home_page")),
              ("Estilos", ("style_",)), ("Looper", ("loop_",)), ("Sampler", ("pad_", "kit_")), ("Grabador", ("rec_",))]


def group_actions():
    used, out = set(), []
    for name, prefixes in APX_GROUPS:
        keys = []
        for k in ACTIONS:
            if k in used:
                continue
            if any(k == p or k.startswith(p) for p in prefixes):
                keys.append(k)
                used.add(k)
        out.append((name, keys))
    rest = [k for k in ACTIONS if k not in used]
    if rest:
        out.append(("Otras", rest))
    return out


def panel_tables():
    b, c = DEFAULTS["panel"]["buttons"], DEFAULTS["panel"]["ctrl_buttons"]
    modes = [("synth", "Sintetizador"), ("styles", "Estilos"), ("looper", "Looper"), ("sampler", "Sampler"), ("recorder", "Grabador")]
    out = []
    for mid, name in modes:
        rows = ""
        for i in range(1, 12):
            f = f"f{i}"
            a, cc = b.get(mid, {}).get(f, "none"), c.get(mid, {}).get(f, "none")
            rows += f"<tr><td>{i}</td><td>{e(ACTIONS.get(a, a))}</td><td>{e(ACTIONS.get(cc, cc))}</td></tr>"
        out.append(f"<h4>{name}</h4><table><tr><th>Botón</th><th>Solo</th><th>Con CTRL</th></tr>{rows}</table>")
    return "".join(out)


def build():
    toc, body = [], []
    for tid, tname, intro, cards in TABS:
        toc.append(f'<a href="#t-{tid}">{e(tname)}</a>')
        s = f'<section id="t-{tid}"><h2>{e(tname)}</h2><p class="lead">{intro}</p>'
        for fid, title, where, ctrls in cards:
            rows = "".join(f"<tr><td>{e(a)}</td><td>{b}</td></tr>" for a, b in ctrls)
            tab, num = fid.rsplit("-", 1)
            s += (f'<article><h3>{e(title)}</h3><p class="where">📍 {where} <a class="go" href="/#ir={tab}:{num}" data-tab="{tab}" data-card="{num}">Ir a esta parte →</a></p>'
                  f'<img loading="lazy" src="/static/manual/{fid}.png" alt="Pantalla: {e(title)}">'
                  f'<table><tr><th>Control</th><th>Qué hace</th></tr>{rows}</table></article>')
        body.append(s + "</section>")
    apx = ""
    for name, keys in group_actions():
        rows = "".join(f"<tr><td><code>{e(k)}</code></td><td>{e(ACTIONS[k])}</td></tr>" for k in keys)
        apx += f"<h4>{e(name)}</h4><table><tr><th>Código</th><th>Acción</th></tr>{rows}</table>"
    doc = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Manual de RP MIDI Studio</title>
<style>
:root{{--bg:#0b0d2a;--card:#12154a;--ink:#eef0ff;--muted:#a3a7d6;--line:#2c3077;--acc:#3ddcff}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,"Segoe UI",sans-serif;padding:16px max(16px,env(safe-area-inset-left))}}
main{{max-width:860px;margin:0 auto}}
h1{{font-size:28px;margin:6px 0}} h2{{font-size:22px;margin:28px 0 4px;color:var(--acc);scroll-margin-top:12px}}
h3{{font-size:17px;margin:0 0 4px}} h4{{margin:16px 0 4px;color:var(--acc)}}
.lead,.where{{color:var(--muted);margin:4px 0}} .where{{font-size:14px}}
a.go{{display:inline-block;margin-left:6px;padding:2px 10px;border:1.5px solid var(--acc);border-radius:99px;color:var(--acc);text-decoration:none;font-size:13px;font-weight:600;white-space:nowrap}}
nav.toc{{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}}
nav.toc a{{padding:5px 11px;border:1.5px solid var(--line);border-radius:99px;color:var(--ink);text-decoration:none;font-size:13px}}
article{{background:var(--card);border:1.5px solid var(--line);border-radius:14px;padding:14px;margin:12px 0}}
article img{{max-width:100%;height:auto;border-radius:10px;border:1px solid var(--line);margin:8px 0;display:block}}
table{{width:100%;border-collapse:collapse;font-size:14px;margin:6px 0}}
th{{text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.6px;color:var(--muted);padding:4px 8px 4px 0}}
td{{border-top:1px solid var(--line);padding:6px 8px 6px 0;vertical-align:top}} td:first-child{{font-weight:600;min-width:34%}}
code{{background:#171a5a;padding:1px 5px;border-radius:4px;font-size:12.5px}}
.box{{background:var(--card);border:1.5px solid var(--line);border-left:4px solid var(--acc);border-radius:10px;padding:10px 14px;margin:12px 0}}
.scroll{{overflow-x:auto}}
</style></head><body><main>
<h1>Manual de RP MIDI Studio</h1>
<p class="lead">Versión de este manual: se genera con cada versión de la imagen. Cada sección dice en qué pestaña de la web está y muestra cómo se ve.</p>

<section id="inicio-rapido"><h2>Primeros pasos</h2>
<div class="box"><ol>
<li>Enciende la RP. Aparece la red Wi-Fi <b>RP-MIDI-STUDIO</b> (clave <b>midistudio</b>; se cambia en Ajustes → Wi-Fi).</li>
<li>Conecta el teléfono a esa red y abre <b>http://192.168.4.1</b> en el navegador.</li>
<li>Conecta tu teclado u organeta por USB (o Bluetooth) y una tarjeta de sonido USB (por un hub si hace falta): el teclado se enlaza solo al sintetizador y la tarjeta se usa como salida de audio. Con la Yamaha PSR-E363 basta un cable USB: su USB TO HOST lleva MIDI y audio digital (44,1 kHz), así que la organeta también es la salida de audio.</li>
<li>Sube tus SoundFonts en la pestaña Sonidos y asígnalos a los canales en la pestaña Canales.</li></ol></div>
<p class="lead">La barra superior tiene las pestañas; se desliza hacia los lados en pantallas pequeñas. El rótulo verde indica el audio y el azul el modo (CONFIG con Wi-Fi o LIVE sin Wi-Fi).</p>
<img src="/static/manual/cabecera.png" alt="Barra superior de la web" style="max-width:100%;border-radius:10px;border:1px solid var(--line)">
<div class="box"><b>Imagen de la organeta (Yamaha PSR-E363).</b> No usa Pico, LEDs, pantalla, zumbador ni botones y siempre queda en modo CONFIG. Las pestañas útiles son Inicio, Sonidos, Canales, Efectos, Estilos, Looper, Sampler, Grabador, Extras, Controles y Ajustes. La pestaña Panel (hardware) no se usa. Los SoundFonts se suben hasta 400 MB.</div>
<div class="box"><b>Consejos con la PSR-E363.</b> Un solo cable USB lleva MIDI y audio (según Yamaha, 44,1 kHz, 16 bits, estéreo); en Ajustes → Audio la tarjeta aparece con el nombre de la organeta y la frecuencia queda en 44100. Si oyes dos sonidos a la vez (el de la organeta y el de la RP), apaga el «Local Control» en el menú de funciones de la organeta, si lo tiene: así las teclas solo mandan MIDI y suena lo de la RP. Ajusta el volumen de la RP en Efectos → Volumen general y el de la organeta con su MASTER VOLUME. Si no suena nada, revisa en Ajustes → Audio que la tarjeta elegida sea la organeta.</div>
<nav class="toc">{''.join(toc)}<a href="#panel-fisico">Panel físico</a><a href="#carpetas">Carpetas</a><a href="#apendice">Apéndice</a></nav>
</section>
{''.join(body)}
<section id="panel-fisico"><h2>Panel físico (solo imagen completa)</h2>
<p class="lead">Teclado de 30 teclas en 6 columnas × 5 filas; la tecla 0 es la de abajo a la izquierda (nota 60). Con ALT o CTRL sostenidos las teclas hacen funciones en lugar de sonar.</p>
<article><h3>ALT + tecla</h3><div class="scroll"><table><tr><th>Tecla</th><th>Función</th></tr>
<tr><td>0 a 10</td><td>f1 a f11 del modo actual (tablas de abajo)</td></tr><tr><td>11 / 12</td><td>Octava − / +</td></tr><tr><td>13 / 14</td><td>Transposición − / +</td></tr>
<tr><td>15 / 16</td><td>Sustain a 70 / a 127</td></tr><tr><td>17</td><td>Pánico</td></tr><tr><td>18</td><td>Grabar acorde en una tecla</td></tr>
<tr><td>19 a 22</td><td>Pantallas: guardar, cargar, modo, efectos</td></tr><tr><td>23</td><td>Navegar la pantalla con las teclas</td></tr><tr><td>24</td><td>CONFIG / LIVE</td></tr>
<tr><td>25 / 26</td><td>GUARDAR / CARGAR (luego una tecla 0 a 15 elige la ranura)</td></tr><tr><td>27</td><td>Metrónomo visual</td></tr><tr><td>28</td><td>Girar el teclado 90º</td></tr>
<tr><td>29</td><td>Mantenida 3 s: reinicia ajustes; 15 s: borra las 16 ranuras</td></tr></table></div></article>
<article><h3>CTRL + tecla</h3><table><tr><th>Tecla</th><th>Función</th></tr>
<tr><td>0 a 10</td><td>Segunda capa de f1 a f11</td></tr><tr><td>11 a 26</td><td>Escalas 1 a 16 (la 11 es la cromática)</td></tr><tr><td>27 / 28 / 29</td><td>Split 1 / 2 / 3</td></tr>
<tr><td>ALT + CTRL + tecla 0 a 14</td><td>Elige el canal 1 a 15 (el 16 con la tecla 15); el 9 y el 10 son batería</td></tr></table></article>
<div class="box"><b>Apagado seguro:</b> mantén ALT + CTRL + UNIFICAR 5 s; aparece un aviso; pulsa MODO; aparece un segundo aviso; pulsa MODO otra vez. Cualquier otra tecla lo cancela.</div>
<h3>Botones f1 a f11 de fábrica por modo</h3>{panel_tables()}
</section>

<section id="carpetas"><h2>Apéndice B: carpetas y archivos</h2>
<p class="lead">Dónde está cada cosa y qué formatos acepta. Los nombres de archivo solo pueden llevar letras, números, espacio, punto, guion y paréntesis; lo demás se cambia por «_».</p>
<h3>Lo que ves en la PC con la microSD puesta</h3>
<p>Windows muestra la unidad pequeña llamada <b>bootfs</b>. Dentro la RP crea sola esta carpeta al encender:</p>
<pre class="tree">bootfs
└─ RP-MIDI
   ├─ estilos        .sty  .prs  .sst
   ├─ soundfonts     .sf2  .sf3
   ├─ midi           .mid  .midi
   └─ audio          .mp3  .wav</pre>
<p>En la RP la misma carpeta es <code>/boot/firmware/RP-MIDI</code>. Lo que dejes ahí se copia a la RP al encender o con «Traer de la microSD»; «Enviar a la microSD» hace lo contrario. No se pisa un archivo que ya está con el mismo nombre y tamaño.</p>
<h3>Dentro de la RP (partición de Linux; Windows no la ve)</h3>
<pre class="tree">/var/lib/midistudio/
├─ config.json                 todos los ajustes (se guarda sola)
├─ soundfonts/                 .sf2  .sf3        (GeneralUser-GS.sf2 viene de fábrica)
├─ styles/                     .sty  .prs  .sst
├─ midi/                       .mid  .midi
├─ audio/                      .mp3  .wav
├─ presets/                    &lt;nombre&gt;.json    (Inicio → Presets → «A la microSD»)
├─ recordings/                 &lt;nombre&gt;.mid     (Grabador; también .wav del audio de entrada)
├─ loops/
│  ├─ slot1/ … slot8/          t0.wav … t7.wav y loops.json  (Looper guardado)
│  └─ &lt;nombre&gt;.wav / .mid       pistas exportadas del Looper
└─ kits/
   └─ &lt;nombre del kit&gt;/        pad0.wav … pad10.wav y kit.json  (Sampler)</pre>
<h3>Formatos</h3>
<table class="tbl"><tr><th>Archivo</th><th>Formatos</th><th>Para qué</th></tr>
<tr><td>Estilos</td><td>.sty .prs .sst</td><td>Pestañas Estilos y Pads</td></tr>
<tr><td>SoundFonts</td><td>.sf2 .sf3</td><td>Sonidos de los canales (máximo 400 MB en total)</td></tr>
<tr><td>MIDI</td><td>.mid .midi</td><td>Guardarlos y llevarlos a la PC; el Grabador y el Looper exportan en .mid</td></tr>
<tr><td>Audio</td><td>.wav .mp3</td><td>.wav se carga en un pad del Sampler; .mp3 solo se guarda por ahora</td></tr>
<tr><td>Presets</td><td>.json</td><td>Ajustes completos de sonido (Inicio)</td></tr></table>
<div class="box"><b>Recuerda:</b> grabar una imagen nueva borra la tarjeta. Antes de actualizar usa «Enviar a la microSD» y copia la carpeta RP-MIDI a la PC.</div>
</section>

<section id="apendice"><h2>Apéndice A: lista de acciones</h2>
<p class="lead">Estas son todas las acciones que se pueden asignar a una tecla, un botón MIDI o un botón del panel (Controles, Panel). El nombre es el que ves en los desplegables.</p>
{apx}</section>
</main>
<script>
document.addEventListener("click", function (ev) {{
  var a = ev.target.closest("a.go");
  if (!a || window.parent === window) return;
  ev.preventDefault();
  window.parent.postMessage({{ rpGo: {{ tab: a.dataset.tab, card: +a.dataset.card }} }}, location.origin);
}});
</script></body></html>"""
    return doc


if __name__ == "__main__":
    out = sys.argv[1]
    with open(out, "w", encoding="utf-8") as f:
        f.write(build())
    print("ok", len(build()))
