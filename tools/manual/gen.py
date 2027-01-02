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
   [("Pasar a modo LIVE", "Apaga el Wi-Fi para dejar la antena al Bluetooth (BLE-MIDI). Esta página deja de responder hasta que vuelvas a CONFIG (combinación de teclas o un atajo de teclado). En la imagen de la organeta no se usa: el Wi-Fi siempre queda encendido."),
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
  ("inicio-4", "Apagado seguro",
   "Pestaña <b>Inicio</b> → «Apagado seguro».",
   [("Aprender tecla del teclado / Aprender MIDI", "Elige UN atajo para apagar la RP: una tecla del teclado USB o Bluetooth, o una tecla o botón de un aparato MIDI (la Yamaha, el panel u otro). Una tecla MIDI usada para esto deja de sonar."),
    ("Mantener apretado", "Cuántos segundos hay que mantenerla (de 0,5 a 15). Mientras la mantienes, la pantallita muestra la cuenta atrás; si la sueltas antes, no pasa nada."),
    ("Quitar", "Borra el atajo.")]),
  ("inicio-5", "Sistema",
   "Pestaña <b>Inicio</b> → «Sistema».",
   [("Temperatura, Carga CPU, RAM libre, Espacio libre", "Estado de la Raspberry Pi."),
    ("Alimentación", "Aparece un aviso si la Pi detecta voltaje bajo o calor: usa una fuente de 5 V 2,5 A."),
    ("Actividad", "Registro de lo último que pasó (SoundFont cargado, dispositivos que se conectan, acciones) con la hora."),
    ("Diagnóstico completo", "Revisa todo en español, con ✔ (bien), ⚠ (ojo) y ✘ (falla): tarjeta de sonido USB, desconexiones y errores USB (cables D+/D−), alimentación, cada aparato MIDI (si llega a FluidSynth y cuándo llegó su última nota), FluidSynth y el soundfont, los 4 LEDs y el botón de brillo, el botón de encendido, la pantallita y el táctil, Bluetooth, Wi-Fi, temperatura, espacio y memoria. «Detalle técnico» trae los datos crudos. Si algo falla, manda una captura de esto. También dice a los cuántos segundos de encender quedó listo el sonido."),
    ("Probar botones", "Durante un minuto muestra en vivo si la RP ve apretado el botón de encendido (GPIO3, pin 5) y el de brillo (GPIO16, pin 36), y cuántas veces. Lo mismo está en la pantallita: Sistema → Probar botones.")]),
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
    ("Subir SoundFont (.sf2 / .sf3)", "Elige un archivo del teléfono o la PC; una barra muestra el avance. Después lo eliges por canal en la pestaña Canales. La imagen de la organeta admite hasta 400 MB por archivo y la completa hasta 600 MB. Con 512 MB de RAM conviene usar SoundFonts de menos de 150 MB; los .sf3 cargan más lento. Desde la 0.29.0 el archivo va directo a la microSD mientras llega: la barra muestra los MB, avisa si no cabe y, si se queda parada 90 s, lo dice. Desde la 0.35.0 el celular ya no abre la ventanita «Acceder a RP-MIDI-STUDIO» (esa ventanita no deja elegir archivos): abre http://192.168.4.1 en Chrome. El botón ya no filtra por tipo, porque Android escondía los .sf2 y .sty; la RP revisa el archivo al recibirlo.")]),
  ("sonidos-2", "Atajos de Sintetizador",
   "Pestaña <b>Sonidos</b> → «Atajos de Sintetizador» (la última tarjeta).",
   [("Aprender tecla (teclado) / Aprender MIDI (Yamaha u otro)", "Toca la tecla y elige la función. Estos atajos solo valen en el modo Sintetizador. Una función puede tener varios atajos. Una tecla MIDI asignada no suena en ese modo."),
    ("Lista / Quitar", "Los atajos de este modo; «Quitar» borra uno.")]),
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
  ("estilos-5", "Solo acordes",
   "Pestaña <b>Estilos</b> → «Solo acordes».",
   [("Todo el teclado solo manda acordes", "Encendido de fábrica. Todo lo que tocas (organeta, teclado USB o Bluetooth, panel de 30 teclas) solo elige el acorde y <b>solo suena el acompañamiento</b>: tus teclas no suenan. No hay punto de división. El acorde queda retenido hasta que tocas otro. Con una nota sola: mayor de esa nota (o el modo «Un dedo» de Ajustes)."),
    ("Acorde grande", "El acorde que está sonando ahora; también sale grande en la pantallita."),
    ("Panel de 30 teclas", "Un acorde por tecla (nota y tipo). La tecla 1 es la de abajo a la izquierda. De fábrica: fila 1 mayores Do-Re-Mi-Fa-Sol-La, fila 2 menores, fila 3 séptimas, filas 4 y 5 las notas con bemol y sostenido. Los cambios se guardan solos y se mandan al panel."),
    ("Teclas del teclado de computadora", "Como en One Man Band: «Aprender tecla» y tocas una tecla (por ejemplo A) en el teclado USB o Bluetooth; luego eliges el acorde. «Quitar» la borra.")]),
  ("estilos-6", "Atajos de Estilos",
   "Pestaña <b>Estilos</b> → «Atajos de Estilos» (la última tarjeta).",
   [("Aprender tecla (teclado) / Aprender MIDI (Yamaha u otro)", "Toca la tecla y elige la función: primero salen las de Estilos, luego las generales. Solo valen en este modo. Puedes poner varios atajos a la misma función; una tecla MIDI asignada no suena en este modo."),
    ("Lista / Quitar", "Los atajos de este modo; «Quitar» borra uno.")]),
 ]),
 ("ritmos", "Ritmos", "Caja de ritmos de 8 sonidos × 16 pasos (módulo «Caja de ritmos»). También se maneja desde la pantallita.", [
  ("ritmos-1", "Caja de ritmos",
   "Pestaña <b>Ritmos</b>.",
   [("▶ Tocar / ■ Parar", "Arranca o detiene el ritmo, al tempo general (el mismo de los estilos, el looper y el metrónomo)."),
    ("Ritmo A / Ritmo B", "Dos patrones. Si ya suena, el cambio entra al terminar el compás (el botón queda marcado con raya mientras espera)."),
    ("Relleno", "Un compás de relleno y vuelve al patrón."),
    ("Borrar A / B", "Vacía el patrón que estás viendo."),
    ("Volumen y Tempo", "Volumen de la batería y tempo en BPM."),
    ("Cuadrícula", "Una fila por sonido (bombo, tarola, aro, hi-hat cerrado y abierto, tom, conga, crash) y 16 pasos; los de borde claro son los tiempos. Toca una casilla: vacía → normal (celeste) → fuerte (rosa) → vacía.")]),
 ]),
 ("musica", "Música", "Reproductor de música (módulo «Reproductor de música», apagado de fábrica: se enciende en Ajustes → Módulos). La web es sencilla: lo demás está en la pantallita.", [
  ("musica-1", "Reproductor",
   "Pestaña <b>Música</b> → primera tarjeta.",
   [("⏮ / ▶ Play / ❚❚ Pausa / ⏭", "Canción anterior, tocar o pausar y siguiente."),
    ("Salida", "Bluetooth (audífonos o bocina emparejados en la pantallita; es lo de fábrica) o la tarjeta de sonido USB. El sintetizador nunca sale por Bluetooth (tendría retraso)."),
    ("En la pantallita", "Carpetas, listas, modos (normal, repetir una, repetir carpeta, aleatorio, una y parar), volumen, búsqueda y emparejar audífonos o bocinas Bluetooth.")]),
  ("musica-2", "Subir música",
   "Pestaña <b>Música</b> → «Subir música».",
   [("Carpeta", "Nombre de la carpeta donde quedan las canciones (de fábrica «Música»)."),
    ("Subir canciones", "Archivos .mp3, .ogg, .flac, .wav, .m4a u .opus. Las listas .m3u de VLC van solas a la carpeta «Listas»."),
    ("Lista", "Cada carpeta y lista con el botón Tocar."),
    ("VLC en el teléfono", "La música de la RP aparece en VLC → Explorar → Red local → «RP MIDI Studio» (DLNA), conectado a la misma red.")]),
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
  ("looper-4", "Atajos de Looper",
   "Pestaña <b>Looper</b> → «Atajos de Looper» (la última tarjeta).",
   [("Aprender tecla (teclado) / Aprender MIDI (Yamaha u otro)", "Toca la tecla y elige la función: primero salen las de Looper, luego las generales. Solo valen en este modo. Puedes poner varios atajos a la misma función; una tecla MIDI asignada no suena en este modo."),
    ("Lista / Quitar", "Los atajos de este modo; «Quitar» borra uno.")]),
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
  ("sampler-5", "Atajos de Sampler",
   "Pestaña <b>Sampler</b> → «Atajos de Sampler» (la última tarjeta).",
   [("Aprender tecla (teclado) / Aprender MIDI (Yamaha u otro)", "Toca la tecla y elige la función: primero salen las de Sampler, luego las generales. Solo valen en este modo. Puedes poner varios atajos a la misma función; una tecla MIDI asignada no suena en este modo."),
    ("Lista / Quitar", "Los atajos de este modo; «Quitar» borra uno.")]),
 ]),
 ("multipistas", "Multipistas", "Grabador de canciones completas con 18 platos (pistas): MIDI con su propio instrumento o voz del micrófono. Reemplaza al Grabador viejo (sus tomas pasaron solas a proyectos). Todo se guarda en la microSD apenas termina cada toma y nada se borra solo.", [
  ("multipistas-1", "Platos y controles",
   "Pestaña <b>Multipistas</b> → arriba (sin desplazar): lo mismo que la pantallita, en grande y táctil.",
   [("Línea de arriba", "Proyecto, tiempo (posición / largo), BPM de la grabación y estado (esperando, grabando, sonando). Con un plato de voz, una barrita muestra el nivel del micrófono."),
    ("Platos 1 a 18", "Toque corto: el plato queda <b>esperando</b> (rojo intermitente) y empieza a grabar con la primera nota. Otro toque: <b>graba ya</b> (con cuenta previa si la pusiste; la voz se graba así). Tocar el que graba: <b>para y guarda</b>. Mantener 2 s: elige el plato y baja a sus opciones. Al grabar suena todo lo grabado que no esté en MUTE (o solo lo que esté en SOLO). Una M roja = MUTE, una S = SOLO."),
    ("▶ Reproducir / ❚❚ Pausa", "Toca todos los platos desde donde quedó."), ("■ Stop", "Para todo (si grababa, guarda) y vuelve al principio."),
    ("SOLO / MUTE", "Del plato elegido (el del borde celeste)."), ("Más ▾", "Baja a Proyecto.")]),
  ("multipistas-2", "Plato",
   "Pestaña <b>Multipistas</b> → «Plato» (el elegido).",
   [("Nombre", "Un indicio corto (Piano, Bajo, Voz…) para reconocerlo."),
    ("Tipo", "MIDI (lo que tocas en la Yamaha o el teclado) o Voz (micrófono de una tarjeta USB). Solo se cambia con el plato vacío."),
    ("SoundFont / Instrumento / Batería", "Con qué suena un plato MIDI. Mientras está elegido, el teclado ya suena con ese instrumento."),
    ("Efecto de la voz", "Natural, Cálida, Radio, Sala o Sin efecto. Se aplica a la toma ya grabada (limpieza de ruido, ecualizador, compresor y reverb según el estilo); la original no se toca."),
    ("Volumen / Paneo", "De ese plato en la mezcla y al exportar."),
    ("● Grabar / Deshacer toma / Vaciar plato", "Deshacer devuelve la toma anterior del plato. Vaciar pide confirmar y también se puede deshacer."),
    ("Loop", "Solo en platos MIDI grabados: se repite hasta que termina la canción (lo más largo que no está en Loop). Una ↻ lo marca."),
    ("Copiar a un plato vacío", "Copia la toma a un plato vacío (nunca pisa uno lleno)."),
    ("1 a 18", "Elegir otro plato.")]),
  ("multipistas-3", "Proyecto",
   "Pestaña <b>Multipistas</b> → «Proyecto».",
   [("Proyecto abierto", "Cambia de canción. Cada proyecto guarda sus 18 platos, su BPM y sus opciones."),
    ("Proyecto nuevo / Renombrar / Borrar proyecto", "Borrar pide escribir el nombre: es lo único que borra grabaciones, además de «Vaciar plato»."),
    ("BPM de esta grabación", "Tempo del clic y de los 4 LEDs del metrónomo mientras grabas o reproduces. Si la Yamaha manda reloj MIDI, se toma el suyo."),
    ("Cuenta previa", "0, 1 o 2 compases de clic antes de grabar (cuando grabas con el segundo toque)."),
    ("Clic mientras graba", "Suena el metrónomo mientras grabas (no queda en la grabación)."),
    ("Escuchar la voz en vivo", "Lo que entra por el micrófono sale en vivo por los audífonos o bocinas de esa misma tarjeta USB.")]),
  ("multipistas-4", "Exportar (teléfono o PC)",
   "Pestaña <b>Multipistas</b> → «Exportar».",
   [("Exportar todo", "Hace un MIDI con todas las pistas, un WAV por plato, la mezcla masterizada en WAV y MP3, y un ZIP con todo. Tarda un poco en la RP."),
    ("Solo MIDI", "Solo el archivo .mid."),
    ("Bajar", "Descarga cada archivo al teléfono o la PC.")]),
  ("multipistas-5", "Teclas del panel de 30",
   "Pestaña <b>Multipistas</b> → «Teclas del panel de 30» (antes de los atajos). Necesita el panel con el firmware v10.4.",
   [("Las 30 casillas", "Como se ve el panel de frente: arriba la fila 25–30, abajo la 1–6. Cada una dice qué hace esa tecla en Multipistas; las cambiadas salen con el número en naranja."),
    ("De fábrica", "Teclas 1–18 = platos 1–18. Fila 19–24: Platos / Teclas, Tocar todo, Loop, Copiar, Sonido, MIDI / Voz. Fila 25–30: Grabar, Stop, Solo, Mute, Deshacer, Vaciar."),
    ("Primero la orden, después el plato", "Mute y luego el plato 3 calla el plato 3 (repetirlo lo vuelve a activar). Tocar la misma orden otra vez la cancela. Un plato sin orden antes solo queda elegido."),
    ("Grabar", "Grabar y luego el plato: las 18 de abajo pasan a ser el instrumento y graba desde tu primera nota (oyes lo ya grabado). Grabar otra vez termina y guarda; las teclas vuelven a ser platos. El plato vacío toma el sonido del canal del panel (CONFIG + tecla 17): en el canal 10 la batería básica en las 18 teclas."),
    ("Copiar / Sonido / Vaciar", "Copiar → plato grabado → plato vacío. Sonido → plato → una de las 18: 1 Piano, 2 Piano eléctrico, 3 Órgano, 4 Guitarra acústica, 5 Guitarra eléctrica, 6 Bajo, 7 Bajo sintético, 8 Violín, 9 Cuerdas, 10 Coro, 11 Trompeta, 12 Saxo, 13 Flauta, 14 Sintetizador, 15 Pad, 16 Marimba, 17 Acordeón, 18 Batería. Vaciar: mantenla 2 s y luego el plato (Deshacer lo recupera)."),
    ("Platos / Teclas · Tocar todo · Stop", "Platos / Teclas cambia a mano lo que hacen las 18 de abajo (tocar sin grabar). Tocar todo reproduce o pausa; con la cajita lista (rojo intermitente) empieza a grabar y a sonar lo ya grabado tras un compás de cuenta, sin tocar ninguna nota (0.39.0). Stop para todo y vuelve al inicio. En Multipistas el botón METRÓNOMO del panel es el Clic."),
    ("Volver a las de fábrica", "Deja las 30 teclas como vienen.")]),
  ("multipistas-6", "Atajos del Multipistas",
   "Pestaña <b>Multipistas</b> → «Atajos del Multipistas» (la última tarjeta).",
   [("Aprender tecla (teclado) / Aprender MIDI (Yamaha u otro)", "Asigna funciones del Multipistas (plato 1 a 18, reproducir, stop, MUTE, SOLO, deshacer, BPM, exportar…) a teclas. Solo valen en este modo; varias por función."),
    ("Lista / Quitar", "Los atajos de este modo.")]),
 ]),
 ("extras", "Extras", "Arpegiador, metrónomo, favoritos y entrada de audio.", [
  ("extras-1", "Arpegiador",
   "Pestaña <b>Extras</b> → «Arpegiador».",
   [("Arpegiador encendido", "Activa el arpegiador."), ("Patrón", "Acorde, Abajo, Como se tocó, Azar, Arriba o Sube y baja."), ("Velocidad", "1/4, 1/8, 1/16, 1/8T o 1/16T."),
    ("Octavas / Duración de la nota", "Cuántas octavas recorre y cuánto dura cada nota."), ("Mantener", "Sigue sonando aunque sueltes las teclas."), ("Canal de salida (0-15)", "Canal al que manda el arpegio.")]),
  ("extras-2", "Metrónomo y tempo",
   "Pestaña <b>Extras</b> → «Metrónomo y tempo».",
   [("Metrónomo", "Enciende el clic."), ("Volumen del clic", "Volumen del metrónomo."), ("Acento en el primer pulso", "Marca el primer tiempo del compás."),
    ("Seguir el reloj MIDI de la Yamaha", "Encendido de fábrica. Si la Yamaha manda reloj MIDI (por ejemplo cuando suena su estilo), el metrónomo, los 4 LEDs y los estilos de la RP toman su tempo y su tiempo. Sin reloj, la RP usa su propio BPM exacto."),
    ("Tempo (BPM)", "Velocidad."), ("Tap tempo (toca 3 veces)", "Marca el tempo con tres toques.")]),
  ("extras-3", "Instrumentos favoritos",
   "Pestaña <b>Extras</b> → «Instrumentos favoritos».",
   [("Lista", "Los instrumentos marcados como favoritos; se marcan desde un botón del panel (botón 11 en Sintetizador).")]),
  ("extras-4", "Entrada de audio",
   "Pestaña <b>Extras</b> → «Entrada de audio».",
   [("Dispositivo / Canales / Latencia de entrada (ms)", "Entrada que usan el Looper, el Sampler y el Multipistas (voz). El audio de la tarjeta se graba y se reproduce, pero no se escucha en vivo por FluidSynth: usa el monitoreo directo de tu tarjeta.")]),
 ]),
 ("panel", "Panel", "La pantallita, el hardware del cartucho y el respaldo del panel de 30 teclas. En el perfil Organeta no hay cartucho y esta pestaña se esconde.", [
  ("panel-1", "Pantalla y modos",
   "Pestaña <b>Panel</b> → primera tarjeta.",
   [("Imagen de la pantalla", "Copia en vivo de lo que muestra la pantallita de la RP."),
    ("Sintetizador · Estilos · Looper · Sampler · Multipistas", "Cambian el modo.")]),
  ("panel-2", "Qué hardware tiene tu RP",
   "Pestaña <b>Panel</b> → «Qué hardware tiene tu RP». De fábrica viene todo marcado menos el DAC: desmarca lo que no tengas.",
   [("Pantallita táctil de 2,8\"", "ILI9341 con táctil XPT2046. Si no la tienes, desmárcala."),
    ("Metrónomo de 4 LEDs (GPIO13) y botón de brillo (GPIO16)", "Cada tiempo del compás enciende su LED mientras suena el metrónomo (estilos, ritmos, looper); quietos quedan apagados. Al arrancar el programa hacen un barrido para que veas que están vivos. El botón cambia el brillo (alto, medio, bajo y apagado) y los 4 prenden un momento con el brillo nuevo. Se apagan solos al apagar la RP."),
    ("Zumbador de la RP (GPIO27)", "Avisos del sistema (arranque, errores)."),
    ("DAC I2S PCM5102A", "Opcional: solo si le soldaste un PCM5102A a los pines 4, 6 y 7 del conector HDMI. Pide reiniciar la RP. Sin DAC, el sonido sale por la tarjeta de sonido USB (o la organeta)."),
    ("Guardar / Guardar y reiniciar el programa", "Los cambios se aplican al reiniciar el programa."),
    ("Probar LEDs", "Prende los 4 LEDs uno por uno y luego juntos, y dice cuántas veces se apretó el botón de brillo. Si no prenden, mira Inicio → Sistema → Diagnóstico completo.")]),
  ("panel-3", "Opciones",
   "Pestaña <b>Panel</b> → «Opciones».",
   [("Cambios de parte en Estilos", "Instantáneo, siguiente beat o siguiente compás.")]),
  ("panel-4", "Grabaciones",
   "Pestaña <b>Panel</b> → «Grabaciones».",
   [("Lista", "Las grabaciones MIDI guardadas, para descargarlas o borrarlas.")]),
  ("panel-5", "Panel de 30 teclas (respaldo)",
   "Pestaña <b>Panel</b> → «Panel de 30 teclas (respaldo)» (la última tarjeta).",
   [("Bajar respaldo", "Le pide a la Pico del panel sus 480 acordes, los de los pedales, las 16 memorias y los ajustes, y los guarda en un archivo .txt."),
    ("Subir respaldo", "Devuelve un respaldo al panel (por ejemplo después de cambiar la Pico).")]),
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
    ("▶ Reproducir", "Abre el archivo como proyecto del Multipistas (una pista por plato, con su instrumento) y lo toca. Ahí puedes cambiar instrumentos, silenciar platos, grabar encima y exportar a WAV y MP3.")]),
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
   [("Tarjeta", "Automática (sigue el orden de «Prioridad del audio»: organeta, tarjeta USB, DAC) o la que elijas."), ("Frecuencia", "44100 o 48000 Hz."),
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
  ("ajustes-7", "Conexión USB con la app",
   "Pestaña <b>Ajustes</b> → «Conexión USB con la app».",
   [("Usar el puerto USB para conectar la app", "Convierte el puerto USB de datos de la RP en una red por cable con la PC o el teléfono (la RP queda en 10.55.0.1). Mientras está encendido, ese puerto no sirve para el hub, teclados ni tarjetas USB.")]),
  ("ajustes-8", "Acceso directo y pantalla completa",
   "Pestaña <b>Ajustes</b> → «Acceso directo y pantalla completa» (la última tarjeta). Los botones ↔ (ancho completo) y ⛶ (pantalla completa) también están arriba a la derecha, en la cabecera.",
   [("Instalar como app", "Aparece solo si el navegador deja instalar la página; crea el icono en el menú de apps o el escritorio."),
    ("Acceso directo de Windows (.url)", "Descarga un archivo que abre la RP con doble clic; arrástralo al escritorio."),
    ("Ancho completo", "Quita el ancho máximo de la página para que use todo el ancho del navegador."),
    ("Pantalla completa", "Oculta las barras del navegador (no existe en el iPhone)."),
    ("Modo TV", "Agranda todo y marca bien dónde está el foco; se activa solo en una smart TV. Control remoto: flechas, OK, botones de colores (rojo Mezcla, verde Piano, amarillo Estilos, azul Efectos), CH+/CH− cambian de pestaña, ⏹ es Pánico y Atrás sube a las pestañas. En la Mezcla, arriba/abajo mueven la perilla elegida; en el Piano, OK toca la tecla."),
    ("Cómo agregarlo", "Pasos para Android, iPhone, Windows, Mac y smart TV. Un icono en el menú principal de apps de la tele necesita una app empaquetada por marca y todavía no viene.")]),
  ("ajustes-9", "Pestañas de hardware",
   "Pestaña <b>Ajustes</b> → «Pestañas de hardware» (solo con el perfil Organeta).",
   [("Mostrar las pestañas de hardware", "La imagen de la organeta esconde la pestaña Panel, el botón «Pasar a modo LIVE» de Inicio y la tarjeta «Botón GPIO» de Controles: son para la caja con botones, luces y pantalla, y con el dongle Bluetooth USB el Wi-Fi y el Bluetooth ya no compiten por la antena. Marca la casilla para volver a verlos. Se recuerda en este dispositivo.")]),
  ("ajustes-10", "Perfil del equipo",
   "Pestaña <b>Ajustes</b> → «Perfil del equipo».",
   [("Perfil", "Completo = caja con pantallita, panel de 30 teclas y LEDs. Organeta = solo la Yamaha por USB y la web. La imagen es una sola: cambiar el perfil reinicia el programa unos segundos.")]),
  ("ajustes-11", "Módulos",
   "Pestaña <b>Ajustes</b> → «Módulos».",
   [("Casillas", "Estilos, Looper, Sampler, Multipistas, Caja de ritmos y Reproductor de música. El Sintetizador siempre está. Un módulo apagado desaparece de la web (su pestaña) y de la pantallita, y no gasta memoria."),
    ("Perfil de módulos / Usar", "Combinaciones guardadas: Completo, Organeta, Panel en vivo, Looper + ritmos y las tuyas."),
    ("Guardar actual como… / Borrar", "Guarda las casillas de ahora con un nombre, o borra el perfil elegido.")]),
  ("ajustes-12", "Prioridad del audio",
   "Pestaña <b>Ajustes</b> → «Prioridad del audio».",
   [("Orden", "▲ y ▼ cambian el orden. De fábrica: 1 la organeta (entrada y salida por su USB), 2 la tarjeta de sonido USB del cartucho, 3 el DAC I2S. La RP usa la primera que esté conectada y cambia sola al conectar o desconectar la organeta. Se usa con Ajustes → Audio → Tarjeta en «Automática». La entrada del Multipistas, el Looper y el Sampler sigue el mismo orden.")]),
  ("ajustes-13", "Metrónomo de 4 LEDs",
   "Pestaña <b>Ajustes</b> → «Metrónomo de 4 LEDs».",
   [("Tengo los 4 LEDs", "4 WS2812B en el GPIO13 del cartucho (5 V en el pin 4). Se aplica al reiniciar el programa."),
    ("Brillo", "Alto, medio, bajo o apagado. El botón del GPIO16 hace lo mismo, en ese orden."),
    ("Beat 1 a 4", "Color de cada tiempo del compás. Se encienden con el tempo general (estilos, ritmos, looper).")]),
  ("ajustes-14", "Zumbador de la RP",
   "Pestaña <b>Ajustes</b> → «Zumbador de la RP».",
   [("Zumbador activo en GPIO27", "Pitidos del sistema: encendido, apagado, errores y dispositivos que se conectan. Pata roja al GPIO27, negra a GND.")]),
  ("ajustes-15", "Pantallita y HDMI",
   "Pestaña <b>Ajustes</b> → «Pantallita y HDMI».",
   [("Tema de colores", "Seis temas para la pantallita (los mismos nombres que los de la web)."),
    ("Vista dividida", "Con la web abierta en un teléfono, la pantallita muestra la vista de escenario: acorde grande, tempo, beat y parte del estilo. Un toque la quita 2 minutos."),
    ("Salida HDMI", "Automática = si hay una pantalla conectada al HDMI se ve lo mismo que en la pantallita, en grande. Si no hay pantalla, todo queda en la pantallita. Apagada de fábrica.")]),
  ("ajustes-16", "Actualizar RP MIDI Studio",
   "Pestaña <b>Ajustes</b> → «Actualizar RP MIDI Studio» (la última tarjeta).",
   [("Buscar actualización", "Pregunta a GitHub cuál es la última versión. La RP necesita internet (conectada a tu red Wi-Fi)."),
    ("Instalar X.Y.Z", "Baja solo el programa (unos 4 MB), revisa que llegó bien y lo cambia. El programa se reinicia solo y la página se recarga. Presets, SoundFonts, grabaciones del Multipistas y ajustes quedan igual: no se vuelve a quemar la microSD."),
    ("Volver a la X.Y.Z", "Regresa a la versión anterior guardada, si la nueva da problemas."),
    ("Subir actualización", "Sin internet en la RP: baja <code>rp-midistudio-programa-X.Y.Z.tar.gz</code> del Release vX.Y.Z en el teléfono o la PC y súbelo aquí.")]),
 ]),
]


TOPICS = """
<section id="problemas"><h2>Si algo no funciona</h2>
<p class="lead">Primero: Inicio → Sistema → <b>Diagnóstico completo</b>. Cada línea dice qué está bien (✔), qué revisar (⚠) y qué falla (✘), y qué hacer.</p>
<article><h3>Casos comunes</h3><table><tr><th>Qué pasa</th><th>Qué revisar</th></tr>
<tr><td>Tocas y no suena</td><td>En el Diagnóstico: «FluidSynth sonando por…» (si dice que no corre, no hay tarjeta de audio), el soundfont cargado y tu aparato MIDI «conectado a FluidSynth». Si su última nota dice «nunca», el aparato no manda notas (firmware o cable).</td></tr>
<tr><td>La tarjeta de sonido aparece y desaparece</td><td>Si el Diagnóstico cuenta desconexiones o errores USB que no hiciste tú, son los cables D+/D− o la soldadura de ese puerto del hub. Si marca voltaje bajo, cambia la fuente (5 V, 2,5 A o más).</td></tr>
<tr><td>Los LEDs no prenden</td><td>Panel → Qué hardware tiene tu RP: marca los LEDs, «Guardar y reiniciar el programa» y luego «Probar LEDs». Recuerda que quietos se quedan apagados: prenden con el metrónomo.</td></tr>
<tr><td>Un botón no hace nada</td><td>El Diagnóstico cuenta cuántas veces llegó cada botón (brillo y encendido). Si aprietas y el número no sube, el botón no llega al pin.</td></tr></table></article></section>
<section id="pantallita"><h2>Pantallita y HDMI</h2>
<p class="lead">La pantalla táctil de 2,8" del cartucho. Lo mismo se ve en grande por HDMI si conectas una pantalla (Ajustes → Pantallita y HDMI → Salida HDMI: Automática).</p>
<article><h3>Cómo se usa</h3><table><tr><th>Pantalla</th><th>Qué tiene</th></tr>
<tr><td>Inicio</td><td>Los botones del modo que estás usando (Sintetizador, Estilos, Looper, Sampler, Multipistas).</td></tr>
<tr><td>Volver</td><td>En Efectos, Mezcla, Estilos, Guardar, Cargar, Elegir modo y Sistema, el título de arriba empieza con «‹»: tócalo para volver al inicio.</td></tr>
<tr><td>Elegir modo</td><td>Lista de 2 columnas con los modos y los módulos encendidos, incluidos Caja de ritmos y Música.</td></tr>
<tr><td>Mezcla 1–4</td><td>En Elegir modo. Volumen de los canales 1 a 4 del teclado: toca o arrastra la barra; hasta abajo = MUTE. Abajo de cada barra sale su instrumento.</td></tr>
<tr><td>Estilos (solo acordes)</td><td>El acorde que suena en grande, tempo, compás y los botones de parte (Intro, Main A-D, Fill, Ending).</td></tr>
<tr><td>Multipistas</td><td>Arriba el proyecto, el tiempo y el BPM; en medio los 18 platos (6 × 3); abajo ▶/❚❚, ■, SOLO, MUTE y «Más ▸». Toque corto en un plato = espera la primera nota (rojo intermitente); otro toque = graba ya; tocar el que graba = para y guarda. <b>Mantener 2 s</b> = opciones del plato (Grabar, Tipo MIDI/Voz, Instrumento ▸ con lista, Batería, Nombre, Deshacer toma, Volumen, MUTE, SOLO, Vaciar, Plato siguiente). «Más ▸»: proyecto anterior/siguiente/nuevo, exportar, BPM, cuenta previa, clic, escuchar la voz, micrófono, deshacer y Stop.</td></tr>
<tr><td>Sistema → Probar botones</td><td>Muestra en vivo si la RP ve apretados el botón de encendido (GPIO3) y el de brillo (GPIO16), y cuántas veces.</td></tr>
<tr><td>Caja de ritmos</td><td>La misma cuadrícula de 8 × 16 de la web: tocas las casillas con el dedo; Tocar, A/B y Relleno abajo.</td></tr>
<tr><td>Música</td><td>Carpetas y listas (▸ entra, ◂ vuelve), canción actual, modos, volumen y Bluetooth: «Buscar» empareja solo los audífonos o la bocina que estén en modo de emparejamiento.</td></tr>
<tr><td>Vista de escenario</td><td>Si alguien usa la web, la pantallita muestra algo complementario: acorde, tempo, beat y parte. Un toque vuelve a los botones por 2 minutos.</td></tr></table>
<div class="box">Sin pantalla en el HDMI, todo queda en la pantallita. El tema de colores se elige en Ajustes → Pantallita y HDMI. <b>HDMI ligero (0.29.0):</b> la salida HDMI va a 640 × 480 y copia la pantallita al doble, así casi no gasta a la RP.</div></article>
</section>

<section id="panel-30"><h2>Panel de 30 teclas (firmware v10.7, versión cajón)</h2>
<p class="lead">La RP va escondida dentro de la caja del panel. Las dos Pico van unidas: la Pico 2 (teclas de arriba y barra de 5 botones) manda todo por UART a la Pico 1, y la Pico 1 le pasa el MIDI a la RP por <b>UART</b> (sin el USB de datos). El panel siempre empieza en el canal 10 y en Do central (la tecla 1 es la nota 60). Todo se maneja con <b>CONFIG</b>: mantenlo apretado y toca una tecla.</p>
<article><h3>Instalar el firmware</h3><ol>
<li>Solo se graba la <b>Pico 1</b>: <code>Pico1_panel_v10.7.uf2</code>. La Pico 2 se queda con la v9.8 (<code>Pico2_panel_v9.9.uf2</code> es idéntica).</li>
<li>Mantén BOOTSEL de la Pico 1 y conéctala a la PC: aparece el disco RPI-RP2. Arrastra el .uf2; el disco se cierra solo.</li>
<li>La v10.7 va con RP MIDI Studio <b>0.39.0</b> o más nueva (las luces de «lista», «apagada», del modo y de grabación las manda la RP).</li></ol>
<div class="scroll"><table><tr><th>Pico 1</th><th>RP Zero 2 W</th></tr>
<tr><td>GP22 (TX)</td><td>GPIO15 (RX): todo el MIDI del panel, también APAGAR y el volumen (canal 16)</td></tr>
<tr><td>GP18 (RX)</td><td>GPIO14 (TX): luces y avisos de la RP (modo, metrónomo, Estilos, «lista», «apagada»)</td></tr>
<tr><td>GND</td><td>GND</td></tr>
<tr><td>VSYS</td><td>5 V de la fuente (el panel no se alimenta del USB)</td></tr></table></div>
<p>El USB de la Pico 1 <b>no</b> va al hub de la RP (cada nota llegaría dos veces). Sí puedes conectarlo a una PC o al celular: sale el mismo MIDI a la vez. Después de actualizar la RP, apágala y enciéndela una vez.</p>
<p><b>LED verde de la RP afuera del cajón (0.38.0):</b> suelda <b>GPIO24</b> (pin 18) → resistencia de <b>330 Ω</b> → pata larga (+) de un LED, y la pata corta (−) → <b>GND</b> (pin 20, justo al lado). La RP pasa ahí su LED verde (el de la placa se queda apagado): fijo = lista, rápido = sin tarjeta de audio, lento = CONFIG. Se activa solo al actualizar: después apaga y enciende la RP una vez.</p>
<p><b>Brillo del LED de afuera (0.39.0):</b> en la web, Panel → «Brillo del LED verde de afuera», barra de 5 a 100 % (100 % = de fábrica). Sin desoldar la resistencia. La primera vez que lo bajas, apaga y enciende la RP una vez; después se ve al instante mientras mueves la barra y queda guardado. Sigue avisando igual y se apaga al terminar de apagarse. Si algún día no cargara, la RP lo deja encendido normal.</p>
<div class="scroll"><table><tr><th>Pico 1</th><th>Uso</th></tr>
<tr><td>GP0–GP14</td><td>teclas 1–15</td></tr>
<tr><td>GP19 / GP20 / GP21 / GP26</td><td>teclas 17 / 28 / 29 / 30 (pasadas desde la Pico 2)</td></tr>
<tr><td>GP15</td><td>GIRAR</td></tr><tr><td>GP16</td><td>16 LEDs WS2812B (330 Ω en DIN, 1000 µF en 5 V)</td></tr>
<tr><td>GP17</td><td>zumbador activo</td></tr><tr><td>GP27 / GP28</td><td>TX / RX con la Pico 2</td></tr></table></div>
<div class="scroll"><table><tr><th>Barra de 5 botones (Pico 2)</th><th>Qué hace</th></tr>
<tr><td>TEMA (GP28)</td><td>Solo = siguiente tema <b>animado</b> (11–30). CONFIG + TEMA = siguiente tema <b>fijo</b> (1–10). TEMA + tecla 1–30 = ese tema (14 = «al tocar»: se prenden los LEDs de abajo más cerca de la tecla). <b>Dos toques seguidos</b> = «al tocar». <b>Mantenido 1 s</b> = apaga los 8 de abajo (un toque los prende). Su brillo se ajusta en la web: Panel → Panel de 30 teclas (v10.6).</td></tr>
<tr><td>GIRAR (GP21, el antiguo BATOCERA)</td><td>Gira el panel 90°; con CONFIG apretado = 2 jugadores. Hace lo mismo que el GIRAR de la Pico 1 (GP15).</td></tr>
<tr><td>CONFIG (GP17)</td><td>Mantener + tecla = función (mapa abajo).</td></tr>
<tr><td>METRÓNOMO (GP15)</td><td>Metrónomo de la RP (v10.7): <b>un toque</b> = solo las luces (1 pitido); <b>dos toques seguidos</b> = luces y sonido (2 pitidos), otra vez dos toques = solo el sonido (3 pitidos); <b>mantenido 3 s</b> = todo apagado (pitido largo). En Multipistas: Clic sí/no. <b>CONFIG + METRÓNOMO</b> golpeado 4 veces al ritmo = <b>TAP TEMPO</b> (tempo general; 2 pitidos al ponerlo).</td></tr>
<tr><td>APAGAR (GP19)</td><td>Mantener 10 s = apagado seguro de la RP (pita cada segundo; soltar antes cancela).</td></tr></table></div></article>
<article><h3>Luces y señales</h3><div class="scroll"><table><tr><th>Luz</th><th>Qué dice</th></tr>
<tr><td><b>8 de abajo parpadean en blanco (5 s)</b></td><td>La RP está lista para sonar: FluidSynth arrancó con el SoundFont y el panel está conectado a él. Ya puedes tocar. Sale al encender, y otra vez si el panel o la RP se reconectan.</td></tr>
<tr><td>8 de abajo se llenan</td><td>La RP recibió la orden de APAGAR.</td></tr>
<tr><td><b>8 de arriba parpadean en rojo</b></td><td>La RP terminó de apagarse: ya puedes quitar la corriente. Siguen parpadeando hasta que la quites (el panel necesita sus 5 V para mostrarlo).</td></tr>
<tr><td>Tira del metrónomo (4)</td><td>Cuando marca: el tiempo del compás, el 1 en rojo y los demás en verde. Cuando no marca: el modo de la RP en azul: Sintetizador 1 · Estilos 1+2 · Looper 1+2+3 · Sampler 1+3 · Multipistas las 4 · Caja de ritmos 1+4.</td></tr>
<tr><td>Tira de estado (las 4 juntas)</td><td>Señales mientras duran: verde con parpadeo rápido = CONFIG apretado · morado parpadeando = grabando acorde · naranja = esperando la tecla de la opción · rojo parpadeando = la RP lista para grabar · rojo fijo = grabando · verde fijo = reproduciendo. En Multipistas además: naranja parpadeando = espera el plato · morado fijo = Loop en el plato elegido.</td></tr>
<tr><td>AVISO (sin señal)</td><td>Verde normal · azul CONFIG · amarillo esperando opción · rojo grabando acorde · rojo rápido al APAGAR · morado bloqueo · cian Estilos · naranja canal 10 · naranja parpadeando = la Pico 2 no contesta.</td></tr>
<tr><td>MUSICAL</td><td>Color del modo de la RP: verde Sintetizador, naranja Estilos, rojo Looper, amarillo Sampler, rosa Multipistas, celeste Caja de ritmos.</td></tr>
<tr><td>8 de abajo (normal)</td><td>El tema elegido con TEMA.</td></tr></table></div>
<p>Las dos señales de la RP (blanco y rojo) salen al máximo de brillo aunque los LEDs estén apagados con Config.</p></article>
<article><h3>Mapa de Config</h3><img loading="lazy" src="/static/manual/panel-30-config.png" alt="Mapa de funciones con Config y baterías">
<div class="scroll"><table><tr><th>Fila</th><th>col 1</th><th>col 2</th><th>col 3</th><th>col 4</th><th>col 5</th><th>col 6</th></tr>
<tr><td>5 (arriba)</td><td>LED</td><td>Zumbador</td><td>Fuerza −</td><td>Fuerza +</td><td>Humanizar</td><td>Bloqueo</td></tr>
<tr><td>4</td><td>Split → 1–10</td><td>Acorde on/off</td><td>Grabar acorde</td><td>Girar</td><td>Guardar → 1–16</td><td>Cargar → 1–16</td></tr>
<tr><td>3</td><td>Volumen −</td><td>Volumen +</td><td>Sustain −</td><td>Sustain +</td><td>Canal → 1–16</td><td>Escala → 1–30</td></tr>
<tr><td>2</td><td>Transp. − izq.</td><td>Transp. + izq.</td><td>Rasgueo → 1–5</td><td>Transp. − der.</td><td>Transp. + der.</td><td>Layer → 1–16</td></tr>
<tr><td>1 (abajo)</td><td>Octava − izq.</td><td>Octava + izq.</td><td>Arpegiador → 1–6</td><td>Octava − der.</td><td>Octava + der.</td><td>Siguiente modo de la RP</td></tr></table></div>
<p>«→» = dos pasos: Config + función, sueltas las dos y tocas la tecla de la opción (tienes 8 s; un toque de Config cancela). Las teclas se cuentan como notas: la 1 es la de abajo a la izquierda.</p></article>
<article><h3>Guía ilustrada</h3><img loading="lazy" src="/static/manual/guia-panel-30.png" alt="Guía ilustrada del panel de 30 teclas"></article>
<article><h3>Detalles</h3><table><tr><th>Función</th><th>Cómo es</th></tr>
<tr><td>Pánico</td><td>Dos toques rápidos de Config.</td></tr>
<tr><td>Apagar la RP</td><td>APAGAR 10 s (pita cada segundo; soltar antes cancela). Cuando la RP termina, las 8 luces de arriba parpadean en rojo.</td></tr>
<tr><td>Split</td><td>1 = 1/2 · 2 = 3/4 · 3 = 5/6 · 4 = 7/8 · 5 = 9/1 · 6 = 11/12 · 7 = 13/14 · 8 = 15/16 (impar a la izquierda). 9 = batería a la izquierda + tu canal; 10 = tu canal + batería a la derecha. La misma tecla otra vez lo quita. Corte físico de 3 + 3 columnas.</td></tr>
<tr><td>Octava y transposición</td><td>Sin split, las de cualquier lado mueven todo el panel; con split, solo su mitad.</td></tr>
<tr><td>Acordes</td><td>30 por canal (480), hasta 4 notas, guardados en la Pico. Grabar → destino → notas; se guarda al llegar a 4 o al tocar otra vez el destino. Destino dos veces sin notas = borrar ese acorde. Config + Grabar 5 s = borrar los del canal. En el canal 10, un acorde son golpes juntos.</td></tr>
<tr><td>Escalas</td><td>30: cromática, mayor, menores (natural, armónica, melódica), pentatónicas, blues, modos griegos, flamenca, árabe, húngara, persa, japonesas, china, pelog, tonos enteros, disminuidas, bebop, lidia dominante, alterada y hexatónica.</td></tr>
<tr><td>Canal 10</td><td>30 percusiones en todo el panel (latinas incluidas); en split, 15 en su mitad. Toms en las teclas 8–12, del más agudo al más grave (el más grave a la derecha).</td></tr>
<tr><td>Modo de la RP</td><td>CONFIG + tecla 6 = siguiente modo: Sintetizador → Estilos → Looper → Sampler → Multipistas → Caja de ritmos (salta los apagados). La tira del metrónomo lo muestra en azul.</td></tr>
<tr><td>Sustain</td><td>De 0 a 10 s en pasos de 0,4 s; se desvanece desde que sueltas la última tecla.</td></tr>
<tr><td>Rasgueo / Arpegiador</td><td>Rasgueo 1 = apagado, 2–5 = 10/20/40/80 ms. Arpegiador 1 = apagado, 2–6 = negras, corcheas, semicorcheas y tresillos, al tempo de la RP.</td></tr>
<tr><td>Memorias</td><td>16, con canal, escala, octavas, transposición, sustain, giro, acorde, split, layer, fuerza, rasgueo y arpegiador.</td></tr>
<tr><td>Estilos</td><td>Con «Solo acordes» encendido, las teclas no suenan: cada una pone su acorde del mapa (Estilos → Solo acordes).</td></tr>
<tr><td>Zumbador</td><td>1 pitido hecho · 2 guardado o apagado · 3 pánico o máximo · 4 no se puede · largo = confirmado. En Multipistas lo maneja la RP: 1 = orden tocada · 2 = hecho o guardado · 4 = no se puede · largo = vaciado; no pita mientras graba.</td></tr>
<tr><td>Canal</td><td>Siempre empieza en el canal 10 (batería). Config + Canal lo cambia mientras esté encendido.</td></tr>
<tr><td>Tempo</td><td>CONFIG + METRÓNOMO, 4 golpes al ritmo: Estilos, metrónomo, arpegiador y la canción del Multipistas (si no está grabando ni sonando).</td></tr>
<tr><td>Do central</td><td>Al encender, octava y transposición en 0: la tecla 1 es la nota 60. Después se cambian con Config.</td></tr>
<tr><td>Multipistas</td><td>Las 18 de abajo son platos (no suenan) y las 12 de arriba órdenes; al grabar, las 18 de abajo son el instrumento. En canal 10: 1–6 bombo, tarola, aro, hi-hat cerrado, pedal y abierto · 7 tarola 2 · 8–12 toms · 13–18 crash 1, crash 2, ride, campana, splash y palmas. Sin split ni 2 jugadores mientras dura. Ver Multipistas → Teclas del panel de 30.</td></tr></table></article>
</section>

<section id="cartucho-esp32"><h2>Cartucho ESP32 (sobre todo batería)</h2>
<p class="lead">Un cartucho más chico con un ESP32-S3 N16R8 y un DAC PCM5102A que entra en el mismo conector HDMI del panel de 30 teclas. Sacas el de la RP, metes este, y el panel suena sin cambiarle nada (con el firmware v9.1 empieza en el canal 10). Es tu proyecto ESP32-REC: el launcher, las apps (hola, grabadora, reproductor, radio, synth y router) y la instalación de cualquier .bin desde la microSD siguen igual; solo cambia la app synth.</p>
<article><h3>Conexiones al conector HDMI</h3><div class="scroll"><table><tr><th>Pin del conector</th><th>ESP32-S3 / PCM5102A</th></tr>
<tr><td>15, 16, 18, 19</td><td>5 V del ESP32 (pin 5V) y VIN del PCM5102A</td></tr>
<tr><td>2, 5, 8, 11, 17</td><td>GND</td></tr>
<tr><td>1 (USB D+)</td><td>GPIO20 del ESP32 (USB nativo)</td></tr>
<tr><td>3 (USB D−)</td><td>GPIO19 del ESP32</td></tr>
<tr><td>9 / 12 / 10</td><td>LOUT / ROUT / AGND del PCM5102A: el jack del panel sirve para los dos cartuchos</td></tr>
<tr><td>14</td><td>KEY del encoder (GPIO39): mantenido al encender abre el launcher</td></tr>
<tr><td>4, 6, 7 y 13</td><td>sin usar</td></tr></table></div>
<p>El PCM5102A va como en ESP32-REC: BCK GPIO5, LRCK GPIO6, DIN GPIO7, SCK a GND. La pantallita de 1,8" y el encoder son opcionales en el cartucho: con la web en el teléfono se maneja todo.</p></article>
<article><h3>La app synth (v0.7)</h3><table><tr><th>Qué</th><th>Cómo es</th></tr>
<tr><td>16 canales</td><td>Cada canal suena con su instrumento; el canal 10 es batería (banco 128). El split, el layer y la batería del panel funcionan igual que con la RP.</td></tr>
<tr><td>Canal 10 al conectar</td><td>Al conectarse el panel, el ESP32 le pide el canal 10. En la web del synth: «Canal que se le pide al panel» (10 de fábrica, o «No pedir»).</td></tr>
<tr><td>Volumen general</td><td>Config + Volumen −/+ del panel cambia el volumen del ESP32.</td></tr>
<tr><td>Instrumento</td><td>El de la pantalla o la web vale para los canales melódicos que no recibieron cambio de programa. La batería no lleva sustain.</td></tr>
<tr><td>SoundFont</td><td>Uno a la vez en la PSRAM (hasta unos 7 MB en .sf2, más en .sf3), carpeta <code>/sf2</code> de la microSD del ESP32. Hasta 32 voces a la vez.</td></tr>
<tr><td>Arranque</td><td>El launcher arranca solo la última app usada: deja elegido el synth y prende directo en él.</td></tr></table></article>
</section>

<section id="cartucho"><h2>Cartucho: RP + pantallita con conector HDMI</h2>
<p class="lead">La RP, la pantalla táctil, el hub USB, el dongle Bluetooth y la tarjeta de sonido USB van fijos en una placa perforada. Un conector HDMI grande (no es video) une el cartucho con cada equipo.</p>
<article><h3>Soldaduras</h3><img loading="lazy" src="/static/manual/soldaduras-cartucho.png" alt="Plano de soldaduras del cartucho">
<div class="scroll"><table><tr><th>Pieza</th><th>Pines de la RP</th></tr>
<tr><td>Pantalla ILI9341</td><td>VCC pin 1, GND pin 6, CS GPIO8, RST GPIO26, DC GPIO25, LED GPIO12, SPI GPIO10/9/11, T_CS GPIO7, T_IRQ GPIO5</td></tr>
<tr><td>Metrónomo de 4 LEDs WS2812B</td><td>DIN GPIO13, 5 V pin 4, GND pin 34; botón de brillo en GPIO16</td></tr>
<tr><td>Zumbador activo</td><td>GPIO27 (roja) y GND (negra)</td></tr>
<tr><td>Botón de encendido y menú</td><td>GPIO3 = <b>pin físico 5</b> (fila de adentro, el tercero desde el pin 1 cuadrado) y GND en el pin 6, al lado. No es el pin 3: ese es GPIO2 y no enciende la RP.</td></tr></table></div>
<div class="box"><b>Probar el botón sin el botón:</b> apaga la RP desde la web, espera unos 20 s y toca un instante el pin 5 y el pin 6 con un cablecito. Si enciende, la RP está bien y el problema es el cable del botón.</div>
<div class="scroll"><table><tr><th>Pin del conector HDMI</th><th>Señal</th></tr>
<tr><td>15, 16, 18, 19</td><td>5 V</td></tr><tr><td>2, 5, 8, 11, 17</td><td>GND</td></tr>
<tr><td>1 / 3</td><td>USB D+ / D− (un puerto del hub hacia el equipo)</td></tr><tr><td>4, 6, 7</td><td>I2S (GPIO18, 19, 21)</td></tr>
<tr><td>9 / 12 / 10</td><td>Audio L / R / GND de audio (de la tarjeta USB)</td></tr><tr><td>14</td><td>botón GPIO3</td></tr><tr><td>13</td><td>libre</td></tr></table></div>
<div class="box">El Bluetooth interno de la RP siempre está apagado en todos los sistemas; el Bluetooth va por el dongle TP-Link UB500.</div>
<div class="box"><b>Corriente:</b> el cartucho no tiene entrada propia: los 5 V le llegan por el conector desde la base. El cartucho completo pide entre 0,6 y 1 A en los picos, así que la base necesita un cargador de 5 V y 2 A o más (el USB de una PC o del piano no alcanza). Con batería de litio usa un elevador a 5 V de 2–3 A y un interruptor que corte de verdad los 5 V: apagada, la RP y los LEDs siguen gastando un poco.</div>
<div class="box"><b>LEDs del metrónomo:</b> se apagan solos al apagar o reiniciar la RP (los WS2812B guardan el último color mientras les llegue corriente).</div></article>
<article><h3>Armado en placa perforada (diseño A, el más compacto)</h3>
<p>Una placa de 36 × 23 agujeros (91 × 58 mm): arriba la pantalla enchufada a un header hembra de 14 pines, los 4 LEDs y los botones; abajo la RP boca abajo, el HDMI, el zumbador, el hub, el dongle y la tarjeta de sonido. Hay dos diseños más (una sola placa de 7 × 9 cm y dos placas tipo libro) en el archivo <code>Cartucho_RP_disenos.html</code>.</p>
<img loading="lazy" src="/static/manual/placa-diseno-a.png" alt="Diseño A en placa perforada, las dos caras"></article>
<article><h3>Caja de acrílico con imanes</h3>
<p>Dos tapas de 97 × 64 mm salen de un pliego de 200 × 120 mm. Se arma con 4 tornillos M3 × 40 por las esquinas de la pantalla, con tuercas como separadores. La tapa de adelante lleva una ventana de 60 × 43 mm (el táctil no funciona a través del acrílico) y agujeros de 8 mm para los botones (pulsadores de 19 mm de alto). Atrás van ventilación y 4 imanes de neodimio de 10 mm pegados con silicón; en el equipo van 4 imanes con el polo contrario.</p>
<img loading="lazy" src="/static/manual/caja-frente.png" alt="Caja armada, de frente">
<img loading="lazy" src="/static/manual/caja-lado.png" alt="Caja de lado, por capas">
<img loading="lazy" src="/static/manual/caja-plantilla.png" alt="Plantilla de corte del acrílico"></article>
</section>

<section id="apps"><h2>Apps: Android, Android TV, Windows y HTML</h2>
<p class="lead">Las apps llevan el mismo número de versión que la imagen y buscan la RP solas (cable USB, última dirección, 192.168.4.1 o tu red).</p>
<article><table><tr><th>App</th><th>Cómo se instala y usa</th></tr>
<tr><td>Android (teléfono)</td><td>Se compila en Android Studio con el ZIP del proyecto (Build → Build APK). Se instala encima de la anterior. Vertical u horizontal, Wi-Fi y controladores Bluetooth o USB.</td></tr>
<tr><td>Android TV / Google TV</td><td>La misma APK. Pásala a la tele con una memoria USB o «Send Files to TV» e instálala (activa «Fuentes desconocidas»). Aparece en el menú de apps con su banner, siempre horizontal; se maneja con las flechas y OK del control y la web abre en modo TV (CH+/CH− cambian de pestaña, Atrás vuelve).</td></tr>
<tr><td>Windows (EXE)</td><td>Release <code>exe-vX.Y.Z</code> → <code>RP-MIDI-Studio-Setup-X.Y.Z.exe</code>. Se actualiza sola.</td></tr>
<tr><td>HTML sin instalar</td><td>Release <code>exe-vX.Y.Z</code> → <code>RP-MIDI-Studio.html</code>. Ábrelo en cualquier navegador (PC, Mac, tablet) conectado al Wi-Fi de la RP o a tu red: prueba las direcciones conocidas y abre su página. Si la RP está en tu red de casa, toca <b>«Buscar en toda la red»</b>: prueba las 254 direcciones de las redes de casa más comunes, o solo la que escribas (los tres primeros números, por ejemplo <code>192.168.40</code>). Tarda hasta un minuto. La IP también sale en la pantallita (pantalla Sistema y la primera página del Sintetizador).</td></tr></table>
<div class="box"><b>Piano y Mezcla</b> se usan en horizontal: en la app de Android la pantalla gira sola al entrar a esas pestañas y vuelve como la tenías al salir. En el navegador del teléfono se intenta con pantalla completa; si el navegador no deja girarla, sale el aviso «Gira el teléfono».</div></article>
</section>

<section id="multiarranque"><h2>Solo RP MIDI Studio (sin multiarranque)</h2>
<p class="lead">Desde la 0.29.0 la microSD lleva <b>solo RP MIDI Studio</b>: se quitó el selector de sistemas, el menú Sistemas y la imagen con Batocera. Así arranca más rápido. Para Batocera u otro sistema usa otra microSD.</p>
<article><table><tr><th>Qué haces</th><th>Qué pasa</th></tr>
<tr><td>Botón de encendido con la RP encendida</td><td>Menú en la pantallita: Apagar, Reiniciar o Cancelar. Sin pantallita apaga como siempre.</td></tr>
<tr><td>Atajo de apagado (Inicio → Apagado seguro)</td><td>Mantén la tecla que elegiste los segundos que pusiste: la pantallita cuenta hacia atrás y apaga.</td></tr>
<tr><td>Arranque</td><td>Primero arranca el sonido (antes que el Wi-Fi, la pantallita y el Bluetooth). Inicio → Sistema → Diagnóstico dice a los cuántos segundos quedó listo.</td></tr></table>
<div class="box"><b>Actualizar:</b> Ajustes → Actualizar RP MIDI Studio. No hace falta volver a quemar la microSD.</div></article>
</section>

<section id="audio"><h2>Audio, Bluetooth y micrófono</h2>
<article><table><tr><th>Tema</th><th>Cómo es</th></tr>
<tr><td>Salida</td><td>Primero la organeta si está conectada (entrada y salida por su USB); si no, la tarjeta de sonido USB fija del cartucho. Cambia sola al conectar o desconectar. El orden se cambia en Ajustes → Prioridad del audio.</td></tr>
<tr><td>DAC I2S (opcional)</td><td>Un PCM5102A soldado a los pines 4, 6 y 7 del conector HDMI (GPIO18, 19 y 21). No viene activado: se marca en Panel → Qué hardware tiene tu RP y pide reiniciar. Sin la placa no se activa, para que el sonido no se vaya a un DAC que no existe.</td></tr>
<tr><td>Entrada (Multipistas, Looper, Sampler)</td><td>La misma prioridad: organeta, luego la tarjeta USB. Un micrófono USB o inalámbrico con receptor USB que sea «class compliant» (funciona sin drivers en una PC) aparece como tarjeta.</td></tr>
<tr><td>Bluetooth</td><td>Solo por el dongle. Teclados y BLE-MIDI en la pestaña Bluetooth; audífonos y bocinas para el reproductor en la pantallita (Música → Bluetooth). El sintetizador nunca sale por Bluetooth.</td></tr>
<tr><td>Reproductor y sintetizador a la vez</td><td>Con el módulo Música encendido, la tarjeta se comparte (dmix): suenan los dos.</td></tr></table></article>
</section>
"""

APX_GROUPS = [("General y pantalla", ("none", "mode_", "reverb", "chorus", "gain", "prog_", "preset", "transpose", "channel_mute", "panic", "test_note", "screen_", "nav_", "metro_visual", "panel_mode", "rec_toggle", "arp_", "metro_toggle", "tap_tempo", "fav_", "sf_", "octave", "layer", "split_toggle", "sustain", "home_page")),
              ("Estilos", ("style_",)), ("Looper", ("loop_",)), ("Sampler", ("pad_", "kit_")), ("Multipistas", ("mp_", "rec_toggle"))]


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
    modes = [("synth", "Sintetizador"), ("styles", "Estilos"), ("looper", "Looper"), ("sampler", "Sampler"), ("recorder", "Multipistas")]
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
    topics = TOPICS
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
<div class="box"><b>Una sola imagen (desde la 0.21.0).</b> Sirve para la organeta y para la caja completa: el <b>perfil del equipo</b> se elige en Ajustes. Además se eligen los <b>módulos</b> (Estilos, Looper, Sampler, Multipistas, Caja de ritmos, Reproductor): los apagados no aparecen. En el perfil Organeta no se usan Pico, LEDs, pantalla ni botones y siempre queda en modo CONFIG. Los SoundFonts se suben hasta 400 MB.</div>
<div class="box"><b>Consejos con la PSR-E363.</b> Un solo cable USB lleva MIDI y audio (según Yamaha, 44,1 kHz, 16 bits, estéreo); en Ajustes → Audio la tarjeta aparece con el nombre de la organeta y la frecuencia queda en 44100. Si oyes dos sonidos a la vez (el de la organeta y el de la RP), apaga el «Local Control» en el menú de funciones de la organeta, si lo tiene: así las teclas solo mandan MIDI y suena lo de la RP. Ajusta el volumen de la RP en Efectos → Volumen general y el de la organeta con su MASTER VOLUME. Si no suena nada, revisa en Ajustes → Audio que la tarjeta elegida sea la organeta.</div>
<h3>Índice</h3>
<p class="lead">Pestañas de la web:</p>
<nav class="toc">{''.join(toc)}</nav>
<p class="lead">Temas:</p>
<nav class="toc"><a href="#problemas">Si algo no funciona</a><a href="#pantallita">Pantallita y HDMI</a><a href="#panel-30">Panel de 30 teclas (Config)</a><a href="#cartucho">Cartucho, soldaduras y caja</a><a href="#multiarranque">Solo RP MIDI Studio (arranque y apagado)</a><a href="#audio">Audio, Bluetooth y micrófono</a><a href="#apps">Apps (Android, TV, Windows, HTML)</a><a href="#cartucho-esp32">Cartucho ESP32 (batería)</a><a href="#carpetas">Carpetas</a><a href="#apendice">Apéndice</a></nav>
</section>
{''.join(body)}
{topics}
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
├─ multipistas/&lt;proyecto&gt;/   proyecto.json, pN.json (MIDI), pN.wav (voz), exportado/ (Multipistas)
├─ recordings/                 tomas del Grabador viejo (ya importadas, no se borran)
├─ loops/
│  ├─ slot1/ … slot8/          t0.wav … t7.wav y loops.json  (Looper guardado)
│  └─ &lt;nombre&gt;.wav / .mid       pistas exportadas del Looper
└─ kits/
   └─ &lt;nombre del kit&gt;/        pad0.wav … pad10.wav y kit.json  (Sampler)</pre>
<h3>Formatos</h3>
<table class="tbl"><tr><th>Archivo</th><th>Formatos</th><th>Para qué</th></tr>
<tr><td>Estilos</td><td>.sty .prs .sst</td><td>Pestañas Estilos y Pads</td></tr>
<tr><td>SoundFonts</td><td>.sf2 .sf3</td><td>Sonidos de los canales (máximo 400 MB en total)</td></tr>
<tr><td>MIDI</td><td>.mid .midi</td><td>Guardarlos y llevarlos a la PC; el Multipistas y el Looper exportan en .mid</td></tr>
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
