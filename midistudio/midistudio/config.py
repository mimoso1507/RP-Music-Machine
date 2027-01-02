"""Configuración persistente de MIDI Studio (JSON en /var/lib/midistudio)."""
import copy
import json
import os
import threading

DATA_DIR = os.environ.get("MIDISTUDIO_DATA", "/var/lib/midistudio")
SF_DIR = os.path.join(DATA_DIR, "soundfonts")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_SF = "GeneralUser-GS.sf2"
PRESET_SLOTS = 16
REC_DIR = os.path.join(DATA_DIR, "recordings")        # tomas del Grabador viejo (se importan, no se borran)
MP_DIR = os.path.join(DATA_DIR, "multipistas")
STYLE_DIR = os.path.join(DATA_DIR, "styles")
LOOP_DIR = os.path.join(DATA_DIR, "loops")
KIT_DIR = os.path.join(DATA_DIR, "kits")
PRESET_DIR = os.path.join(DATA_DIR, "presets")
SAMPLE_DIR = os.path.join(DATA_DIR, "samples")


# Efectos por canal (Mezcla → «…» de cada canal). 64 = sin cambio en los que van de 0 a 127 con centro.
CHANNEL_FX = {
    "expr": 127,      # expresión (CC11)
    "bright": 64,     # brillo: frecuencia del filtro (generador SF2 por NRPN)
    "reso": 0,        # resonancia del filtro (0 = la del instrumento)
    "atk": 64,        # ataque de la envolvente de volumen
    "dec": 64,        # decaimiento
    "rel": 64,        # liberación (cuánto tarda en apagarse al soltar)
    "mod": 0,         # vibrato (rueda de modulación, CC1)
    "pbr": 2,         # rango del pitch bend en semitonos (RPN 0)
    "fine": 0,        # afinación fina en centésimas, -100 a +100 (RPN 1)
    "coarse": 0,      # transposición del canal en semitonos, -24 a +24 (RPN 2)
}


def _default_channels():
    chans = []
    for i in range(16):
        chans.append({
            "sf": DEFAULT_SF,
            "bank": 128 if i == 9 else 0,   # canal 10 = batería
            "prog": 0,
            "vol": 100,
            "pan": 64,
            "rev": 40,
            "cho": 0,
            "lock_prog": False,
            **CHANNEL_FX,
        })
    return chans


# Teclas del panel: 6 columnas por 5 filas (30), la tecla 0 abajo a la izquierda y se sube por filas de 6.
KEY_COLS, KEY_ROWS, N_KEYS = 6, 5, 30
KEYCAP_WHITE, KEYCAP_BLACK = [255, 255, 255], [110, 100, 255]
# Un LED por tecla, en los huecos entre filas, encadenados en serpiente. La cadena empieza arriba a la derecha
# (tecla 29) y el ÚLTIMO LED es el de la tecla 0, el primer Do (abajo a la izquierda).
MATRIX_FIRST = 24


def keycap_color(g):
    """Los keycaps están puestos como un piano (vertical): las notas naturales blancas y los sostenidos negros."""
    return KEYCAP_BLACK if (g % 12) in (1, 3, 6, 8, 10) else KEYCAP_WHITE


def matrix_cells():
    cells = []
    for g in range(N_KEYS):
        r, c = divmod(g, KEY_COLS)
        pos = r * KEY_COLS + (c if r % 2 == 0 else KEY_COLS - 1 - c)
        cells.append(MATRIX_FIRST + N_KEYS - 1 - pos)
    return cells


MATRIX_COLORS = [keycap_color(g) for g in range(N_KEYS)]
# Posiciones de la cadena de LEDs que cambian con la versión de la caja (se renuevan al actualizar)
LED_LAYOUT_KEYS = ("count", "modes", "metro", "ring", "buttons", "matrix", "matrix_colors", "status", "link", "onoff", "tracks")
LED_LAYOUT_VERSION = 5

# Perfiles de la imagen. «organeta»: la RP va por USB a una organeta (Yamaha PSR-E363) y se maneja solo por la web
# del teléfono: sin Pico, LEDs, pantalla, zumbador ni botones, siempre con el Wi-Fi encendido.
PROFILE_PATH = "/opt/midistudio/PERFIL"
PROFILES = {
    "organeta": {
        "boot_mode": "config",
        "gpio": {"enabled": False},
        "combo": {"enabled": False},
        "panel": {"enabled": False, "hardware": {"buttons": False, "leds": False},
                  "buzzer": {"enabled": False}},
        "display": {"enabled": False},
        "metro4": {"enabled": False},
        "rp_buzzer": {"enabled": False},
        "limits": {"sf_mb": 400},
        "audio": {"rate": 44100},      # la PSR-E363 es una tarjeta USB de 44,1 kHz / 16 bits / estéreo
    },
}


# Desde la 0.21.0 hay una sola imagen: el perfil de hardware se cambia en Ajustes y se guarda aquí
# («completo» u «organeta»); si no existe, manda el archivo /opt/midistudio/PERFIL de la imagen.
PROFILE_OVERRIDE = "/var/lib/midistudio/PERFIL"
HW_PROFILES = {"": "Completo (pantalla, panel de 30 teclas, LEDs)", "organeta": "Organeta (solo USB y la web)"}


def read_profile(override=None):
    """Perfil de hardware: variable MIDISTUDIO_PERFIL, el que elegiste en Ajustes o el de la imagen (vacío = completo)."""
    name = os.environ.get("MIDISTUDIO_PERFIL", "")
    if not name:
        for path in (override or PROFILE_OVERRIDE, PROFILE_PATH):
            try:
                with open(path) as f:
                    name = f.read().strip()
                break
            except OSError:
                name = ""
    if name == "completo":
        return ""
    return name if name in PROFILES else ""


def write_profile(name, override=None):
    path = override or PROFILE_OVERRIDE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write((name or "completo") + "\n")


# Módulos de producción que se encienden o apagan por perfil (el sintetizador va siempre)
MODULES = {"styles": "Estilos", "looper": "Looper", "sampler": "Sampler", "recorder": "Multipistas",
           "drums": "Caja de ritmos", "player": "Reproductor de música"}
MODULE_DEFAULTS = {"styles": True, "looper": True, "sampler": True, "recorder": True, "drums": True, "player": False}
MODULE_PROFILES = [
    {"name": "Completo", "modules": {k: k != "player" for k in MODULES}},
    {"name": "Organeta", "modules": {k: k == "recorder" for k in MODULES}},
    {"name": "Panel en vivo", "modules": {k: k in ("styles", "drums") for k in MODULES}},
    {"name": "Looper + ritmos", "modules": {k: k in ("looper", "drums") for k in MODULES}},
]

# Mapa de acordes del panel de 30 teclas en Estilos (tecla 0 = abajo a la izquierda, filas de 6)
_ROOTS_A = [0, 2, 4, 5, 7, 9]           # Do Re Mi Fa Sol La
_ROOTS_B = [10, 3, 8, 6, 1, 11]         # Si♭ Mi♭ La♭ Fa# Do# Si
PANEL_CHORDS = ([[r, "M"] for r in _ROOTS_A] + [[r, "m"] for r in _ROOTS_A] + [[r, "7"] for r in _ROOTS_A]
                + [[r, "M"] for r in _ROOTS_B] + [[r, "m"] for r in _ROOTS_B])


DEFAULTS = {
    "limits": {"sf_mb": 600},     # tamaño máximo de un SoundFont que se sube por la web
    "boot_mode": "last",          # config | live | last
    "last_mode": "config",
    "audio": {
        "device": "auto",         # auto = según «order»: la organeta, otra tarjeta USB y al final el DAC I2S
        "order": ["organeta", "usb", "dac"],
        "dac": False,             # DAC I2S (PCM5102A) opcional: solo si lo soldaste (Panel → Qué hardware tiene tu RP)
        "rate": 48000,
        "period": 64,             # 64 muestras x 3 periodos = 4 ms a 48 kHz
        "periods": 3,
        "polyphony": 64,
        "cpu_cores": 2,
        "card_volume": 90,
    },
    "gain": 0.6,
    "transpose": -12,         # de fábrica una octava más abajo (0.29.0)
    "reverb": {"on": True, "room": 0.4, "damp": 0.3, "width": 0.8, "level": 0.6},
    "chorus": {"on": False, "nr": 3, "level": 1.2, "speed": 0.3, "depth": 4.0},
    "channels": _default_channels(),
    # Zonas: cada una manda un canal de entrada (0 = todos) a un canal de salida
    # (0 = el mismo), en un rango de notas y con transposición. Sirve para split y layer.
    "zones": [{"in": 0, "out": 0, "lo": 0, "hi": 127, "tr": 0, "on": True}],
    "midi": {"ignored": [], "controllers_only": []},
    "bluetooth": {"devices": {}},
    "mappings": [],
    "combo": {"enabled": True, "notes": [36, 96], "hold_ms": 1000, "action": "mode_toggle"},
    "gpio": {"enabled": False, "pin": 17, "long_ms": 1000,
             "short_action": "none", "long_action": "mode_toggle"},
    # Entradas que se comportan como botones del panel (mantener apretado vale: SHIFT, CTRL).
    # Botones: shift, ctrl, f1..f11, sustain, pa1..pa23, pb1..pb23, joy_up/down/left/right.
    "inputs": {
        "keys": {"KEY_SPACE": "sustain"},
        # {"device": "", "type": "note|cc|pc", "ch": 0 (todos), "num": 36, "button": "f1"}
        "midi": [],
    },
    "hid": {"enabled": True, "keys": {
        "KEY_F12": {"action": "mode_toggle", "arg": 0},
        "KEY_F1": {"action": "preset", "arg": 1},
        "KEY_F2": {"action": "preset", "arg": 2},
        "KEY_F3": {"action": "preset", "arg": 3},
        "KEY_F4": {"action": "preset", "arg": 4},
        "KEY_R": {"action": "reverb_toggle", "arg": 0},
        "KEY_C": {"action": "chorus_toggle", "arg": 0},
        "KEY_KPPLUS": {"action": "gain_up", "arg": 0},
        "KEY_KPMINUS": {"action": "gain_down", "arg": 0},
        "KEY_ESC": {"action": "panic", "arg": 0},
    }},
    "presets": [None] * PRESET_SLOTS,
    "release": 64,                # CC72 (tiempo de release) de todos los canales
    # --- Panel del todo en uno (v0.2) ---
    "panel": {
        "enabled": True,
        # Qué hardware hay conectado a la Pi. Sin botones soldados: teclado HID y MIDI USB.
        # Restos de cajas viejas (antes de la 0.26.0): botones soldados y tira de LEDs. El cartucho actual no los tiene.
        "hardware": {"buttons": False, "leds": False, "mode_buttons": False},
        "mode": "synth",          # synth | styles | looper | sampler | recorder
        # Pines GPIO (numeración BCM) de los 13 botones directos
        "pins": {"shift": 17, "ctrl": 4, "f1": 2, "f2": 6, "f3": 14, "f4": 15, "f5": 16, "f6": 18,
                 "f7": 19, "f8": 20, "f9": 21, "f10": 23, "f11": 24,
                 "sustain": 22},
        # Con los dos botones soldados (MODO y ENTER): MODO recorre los 5 modos, ENTER confirma
        "mode_pins": {"mode_btn": 17, "sustain": 22, "matrix_btn": 2, "buzzer_btn": 4, "leds_btn": 6,
                      "screen_btn": 16, "pedal1": 23, "pedal2": 24},
        # ALT + tecla (de la 19 a la 24 y la 27) para las funciones de la RP; las teclas 0 a 10 son f1 a f11 del modo
        "alt_keys": {"19": "screen_save", "20": "screen_load", "21": "screen_mode", "22": "screen_effects",
                     "23": "nav_toggle", "24": "mode_toggle", "27": "metro_visual_toggle"},
        "keys_rot": False,            # teclado girado 90º en sentido horario (solo cambia el orden de las notas)
        "mode_pick_ms": 6000,     # sin confirmar en este tiempo, se cancela la elección
        "mode_hold_ms": 2500,     # mantener el botón MODO este tiempo = entrar al modo elegido
        "nav_hold_ms": 1500,      # SHIFT sostenido = navegar la pantalla con el joystick
        "wifi_hold_ms": 1000,     # SHIFT + CTRL sostenidos = cambiar CONFIG / LIVE
        # Con SHIFT, estos botones abren las pantallas (SALVAR, CARGAR, MODO, EFECTO)
        "shift_map": {"f8": "screen_save", "f9": "screen_load", "f10": "screen_mode", "f11": "screen_effects"},
        # Acción de cada botón sin SHIFT, por modo. "*" vale para todos los modos.
        # Los botones de las Pico se llaman pa1..pa23 y pb1..pb23.
        "buttons": {
            "synth": {"f1": "prog_prev", "f2": "prog_next", "f3": "transpose_down", "f4": "transpose_up",
                      "f5": "reverb_toggle", "f6": "chorus_toggle", "f7": "panic", "f8": "arp_toggle",
                      "f9": "metro_toggle", "f10": "rec_toggle", "f11": "fav_toggle"},
            "styles": {"f1": "style_play", "f2": "style_sync", "f3": "style_main_a", "f4": "style_main_b",
                       "f5": "style_main_c", "f6": "style_intro_a", "f7": "style_intro_b",
                       "f8": "style_end_a", "f9": "style_end_b", "f10": "rec_toggle", "f11": "panic"},
            "looper": {"f1": "loop_1", "f2": "loop_2", "f3": "loop_3", "f4": "loop_4", "f5": "loop_5",
                       "f6": "loop_6", "f7": "loop_7", "f8": "loop_8", "f9": "loop_undo",
                       "f10": "loop_stop_all", "f11": "panic"},
            "sampler": {f"f{i}": f"pad_{i}" for i in range(1, 12)},
            "recorder": {"f1": "mp_1", "f2": "mp_2", "f3": "mp_3", "f4": "mp_4", "f5": "mp_5", "f6": "mp_6",
                         "f7": "mp_7", "f8": "mp_8", "f9": "mp_9", "f10": "mp_play", "f11": "mp_stop"},
            "*": {},
        },
        # CTRL + botón: segunda capa de cada modo
        "ctrl_buttons": {
            "synth": {"f1": "sf_prev", "f2": "sf_next", "f3": "octave_down", "f4": "octave_up",
                      "f5": "split_toggle", "f6": "layer_toggle", "f7": "sustain_latch",
                      "f8": "arp_pattern", "f9": "arp_rate", "f10": "tap_tempo", "f11": "fav_next"},
            "styles": {"f1": "style_break", "f2": "style_main_d", "f3": "style_prev", "f4": "style_next",
                       "f5": "style_fav", "f6": "style_chord_mode", "f7": "style_intro_c",
                       "f8": "style_end_c", "f9": "tap_tempo", "f10": "style_quantize", "f11": "style_stop"},
            "looper": {"f1": "loop_mute:1", "f2": "loop_mute:2", "f3": "loop_mute:3", "f4": "loop_mute:4",
                       "f5": "loop_mute:5", "f6": "loop_mute:6", "f7": "loop_mute:7", "f8": "loop_mute:8",
                       "f9": "loop_redo", "f10": "loop_clear_all", "f11": "loop_double"},
            "sampler": {"f1": "pad_rec", "f2": "pad_rec_level", "f3": "pad_mode", "f4": "pad_reverse",
                        "f5": "pad_normalize", "f6": "pad_loop_xfade", "f7": "pad_chromatic",
                        "f8": "pad_undo", "f9": "kit_prev", "f10": "kit_next", "f11": "pad_stop_all"},
            "recorder": {"f1": "mp_prev", "f2": "mp_next", "f3": "mp_mute", "f4": "mp_solo", "f5": "mp_undo",
                         "f6": "mp_click", "f7": "mp_count_in", "f8": "mp_bpm_down", "f9": "mp_bpm_up",
                         "f10": "mp_export", "f11": "panic"},
            "*": {},
        },
        "leds": {                     # posición de cada LED dentro de la cadena WS2812B
            # Cadena de 54 LED: 5 de modo, 4 de metrónomo, 1 de estado general, 2 del enlace de las Pico (junto a UNIFICAR),
            # 4 de encendido (miniatura, zumbador, LEDs, pantalla), 8 de pistas del Looper y 30 LED de las teclas (uno por tecla).
            "layout": LED_LAYOUT_VERSION,
            "count": 54, "brightness": 0.3, "main_on": True, "matrix_on": True, "metro_visual": True,
            "modes": [0, 1, 2, 3, 4], "shift": None,
            "metro": [5, 6, 7, 8],
            "metro_colors": [[255, 0, 0], [0, 255, 0], [0, 255, 0], [0, 255, 0]],   # color de cada tiempo
            "ring": [],
            "buttons": [],
            "status": [9],               # estado general: acciones, avisos de las Pico, errores y aprender
            "link": [10, 11],            # izquierdo = Pico 1, derecho = Pico 2, los dos = unidas
            "onoff": [12, 13, 14, 15],   # miniatura, zumbador, LEDs principales y pantalla: encendido si la función está activa
            "tracks": list(range(16, 24)),   # 1 LED por pista (Looper y Sampler): estado en color, avance del bucle y pulso del tiempo
            "matrix": matrix_cells(),
            "matrix_colors": MATRIX_COLORS,
        },
        "metro_leds": 4,              # 4 u 8
        "buzzer": {"enabled": False, "pin": 27},
        "led_pin": 13,
        "backlight_pin": 12,
    },
    # Sliders y potenciómetros (MIDI de un ESP32 u otro). Clave "dispositivo:cc". Vacío por defecto.
    "sliders": {},
    "joystick": {"x_cc": 25, "y_cc": 26, "center": 64, "dead": 12, "invert_x": False,
                 "invert_y": False, "repeat_first_ms": 500, "repeat_ms": 250},
    "styles": {"tempo": 120, "key": 0, "quantize": "beat", "split": 59, "file": "", "sf": "",
               "chord_mode": "fingered", "favorites": [], "volume": 1.0, "mutes": [], "vols": {},
               "last": "",
               # Solo acordes: todo el teclado manda acordes al estilo y las teclas no suenan (solo el acompañamiento)
               "chord_only": True,
               "panel_chords": [list(c) for c in PANEL_CHORDS],   # [raíz 0-11, tipo] por tecla del panel
               "key_chords": {}},                                  # tecla HID -> [raíz, tipo]
    "recorder": {"count_in": 0, "click": True, "quant": "instant", "preroll_s": 0.0, "audio_in": False,
                 "auto_render": True, "grid": "1/16", "style_track": True},
    # Multipistas (0.29.0): proyecto abierto. Lo demás (BPM, platos, cuenta, clic) va en cada proyecto.
    "multipistas": {"proyecto": "", "teclas": []},   # 0.36.0: teclas del panel ([] = las de fábrica)
    "panel30": {"brillo_abajo": 127},                # 0.38.0: brillo de los 8 LEDs de abajo del panel (0-127)
    "led_afuera": {"brillo": 100},                   # 0.39.0: brillo del LED verde de afuera (5-100 %; 100 = de fábrica)
    "looper": {"bars": 0, "count_in": 0, "kind": "audio", "quant": "bar", "latency_ms": 12, "mem_mb": 100,
               "parar_al_salir": True},
    "sampler": {"quant": "instant", "threshold": 0.08, "auto_trim": True, "auto_norm": True, "kit": ""},
    "audio_in": {"device": "", "channels": 1, "latency_ms": 12},
    "arp": {"on": False, "pattern": "up", "rate": "1/8", "octaves": 1, "gate": 0.6, "hold": False, "ch": 0},
    "metronome": {"on": False, "volume": 100, "accent": True, "seguir_reloj": True,
                  "luces": False},   # 0.39.0: luces del metrónomo del panel (marcan el compás sin que suene)
    "favorites": [],
    # Asignaciones directas por modo: una tecla HID o un evento MIDI a una acción, solo en un modo
    # {"id", "kind": "key|midi", "key", "device", "type", "ch", "num", "mode": "*|synth|styles|...", "action", "arg"}
    "direct": [],
    "sustain_latch": False,
    # Sustain automático: mantiene las notas «time» segundos después de soltar la última tecla
    "auto_sustain": {"on": False, "time": 2.0},
    # «Todo junto»: lo que tocas por el canal «in» suena también en todos los canales activos (no silenciados)
    # «chans»: canales que suenan juntos (casillas «Junto» de la Mezcla)
    "layer_all": {"on": False, "in": 1, "chans": list(range(16))},
    # Presets de «Todo junto»: [{"name", "channels", "chans", "in", "reverb", "chorus"}]
    "layer_presets": [],
    # «Bloquear volumen de los estilos»: ignora el CC7 que mandan los estilos y deja mandar los faders de la Mezcla
    "layer_lock_vol": False,
    "display": {"enabled": True, "rotation": 0x28, "dc": 25, "rst": 26, "touch_cs": 1,
                "touch_irq": 5, "mhz": 32,
                "touch": {"calibrated": False, "swap_xy": True, "inv_x": False, "inv_y": False,
                          "x_min": 200, "x_max": 3900, "y_min": 200, "y_max": 3900}},
    "wifi": {"country": "MX", "ssid": "RP-MIDI-STUDIO", "password": "midistudio",
             # mode «ap»: la RP crea su propia red; «client»: se conecta a tu red (si falla, vuelve a la propia)
             "mode": "ap", "client_ssid": "", "client_password": ""},
    "web": {"port": 80},
    # Conexión USB con la app: el puerto USB de la RP se conecta a la PC o al teléfono (red por cable, 10.55.0.1)
    "usb_app": {"on": False},
    # --- 0.21.0 ---
    "modules": dict(MODULE_DEFAULTS),
    "module_profiles": [],               # perfiles de módulos guardados por ti: [{"name", "modules"}]
    "module_profile": "Completo",
    # Metrónomo de 4 LEDs WS2812B en el cartucho (GPIO13) y su botón de brillo (GPIO16)
    "metro4": {"enabled": True, "pin": 13, "btn_pin": 16, "level": 1,
               "colors": ["#ff0000", "#00ff00", "#00ff00", "#00ff00"]},
    # Zumbador activo de la RP (GPIO27): avisos del sistema
    "rp_buzzer": {"enabled": True, "pin": 27},
    # Caja de ritmos: 8 instrumentos x 16 pasos, patrones A y B
    "drums": {"pattern": "A", "fill": False, "volume": 100, "swing": 0, "patterns": {}},
    # Reproductor de música
    "player": {"mode": "normal", "folder": "", "volume": 80, "output": "bt"},   # bt = audífonos/bocina Bluetooth si hay
    # Pantallita: tema de color y qué muestra cuando alguien usa la web
    "screen": {"theme": "azul", "split_view": True, "hdmi": "off"},
    # Atajo único de apagado seguro (Inicio): tecla HID o botón/tecla MIDI que hay que mantener «hold_s» segundos
    "power_shortcut": {"kind": "", "key": "", "device": "", "type": "note", "ch": 0, "num": 0, "hold_s": 3},
    "cfg_version": 29,
}

# Teclas HID que la 0.25 y anteriores mandaban a los botones viejos (SHIFT, CTRL, f1-f11, joystick)
_OLD_INPUT_KEYS = {"KEY_LEFTSHIFT", "KEY_RIGHTSHIFT", "KEY_LEFTCTRL", "KEY_RIGHTCTRL", "KEY_1", "KEY_2", "KEY_3",
                   "KEY_4", "KEY_5", "KEY_6", "KEY_7", "KEY_8", "KEY_9", "KEY_0", "KEY_MINUS",
                   "KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT"}


def migrate_026(data, profile=""):
    """0.26.0: se quita lo que no coincide con el cartucho actual (botones soldados, tira de LEDs, enlace UART,
    SHIFT/CTRL/f1-f11) y se encienden de fábrica la pantallita, el metrónomo de 4 LEDs y el zumbador."""
    if data.get("cfg_version", 0) >= 26:
        return data
    pc = data.get("panel", {})
    pc["hardware"] = {"buttons": False, "leds": False, "mode_buttons": False}
    pc.pop("picolink", None)
    data.get("gpio", {})["enabled"] = False
    keys = data.get("inputs", {}).get("keys", {})
    for k in list(keys):
        if k in _OLD_INPUT_KEYS:
            del keys[k]
    data.get("inputs", {})["midi"] = [m for m in data.get("inputs", {}).get("midi", [])
                                      if m.get("button") in ("sustain",)]
    if not profile:
        data.setdefault("display", {})["enabled"] = True
        data.setdefault("metro4", {})["enabled"] = True
        data.setdefault("rp_buzzer", {})["enabled"] = True
    data.setdefault("audio", {}).setdefault("dac", False)
    data["cfg_version"] = 26
    return data


# Acciones del Grabador viejo → las del Multipistas (0.29.0). Las que ya no existen quedan sin asignar.
OLD_REC_ACTIONS = {"rec_play": "mp_play", "rec_stop_play": "mp_stop", "rec_overdub": "rec_toggle",
                   "rec_count_in": "mp_count_in", "rec_click": "mp_click", "rec_track_mute": "mp_mute",
                   "rec_prev": "mp_prev", "rec_next": "mp_next", "rec_new": "mp_new", "rec_delete": "none",
                   "rec_marker": "none", "rec_audio": "none", "rec_quantize": "none", "rec_quantize_now": "none", "rec_punch": "none",
                   "rec_render": "mp_export"}


def _swap_action(a):
    if not isinstance(a, str):
        return a
    name, sep, arg = a.partition(":")
    if name in OLD_REC_ACTIONS:
        new = OLD_REC_ACTIONS[name]
        return new
    return a


def _old_rec_actions(data):
    """Cambia las acciones rec_* del Grabador viejo en botones, atajos y teclas por las del Multipistas."""
    panel = data.get("panel") or {}
    for key in ("buttons", "ctrl_buttons"):
        if isinstance(panel.get(key), dict):            # el modo Multipistas trae su mapa nuevo
            panel[key]["recorder"] = copy.deepcopy(DEFAULTS["panel"][key]["recorder"])
        for mode, m in (panel.get(key) or {}).items():
            if isinstance(m, dict):
                for k in list(m):
                    m[k] = _swap_action(m[k])
    for key in ("shift_map", "alt_keys"):
        m = panel.get(key)
        if isinstance(m, dict):
            for k in list(m):
                m[k] = _swap_action(m[k])
    for sec in ("direct", "mappings"):
        for d in data.get(sec) or []:
            if isinstance(d, dict) and "action" in d:
                d["action"] = _swap_action(d["action"])
    for v in ((data.get("hid") or {}).get("keys") or {}).values():
        if isinstance(v, dict) and "action" in v:
            v["action"] = _swap_action(v["action"])
    data["direct"] = [d for d in data.get("direct") or [] if not isinstance(d, dict) or d.get("action") != "none"]


def migrate_029(data):
    """0.29.0: de fábrica lo que tocas suena una octava más abajo (transposición -12) y se olvida el multiarranque."""
    if data.get("cfg_version", 0) >= 29:
        return data
    if int(data.get("transpose", 0)) == 0:
        data["transpose"] = -12
    _old_rec_actions(data)
    data["cfg_version"] = 29
    return data


def _merge(base, extra):
    """Mezcla lo guardado sobre los valores por defecto (para versiones nuevas)."""
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in ("devices", "keys", "midi", "sliders", "buttons", "ctrl_buttons", "shift_map", "alt_keys"):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    def __init__(self, path=CONFIG_PATH):
        self.path = path
        self.lock = threading.RLock()
        self.profile = read_profile()
        self.base = _merge(DEFAULTS, PROFILES[self.profile]) if self.profile else DEFAULTS
        self.data = copy.deepcopy(self.base)
        self._timer = None
        try:
            with open(path) as f:
                saved = json.load(f)
            old_leds = saved.get("panel", {}).get("leds") if isinstance(saved.get("panel"), dict) else None
            if isinstance(old_leds, dict) and old_leds.get("layout") != LED_LAYOUT_VERSION:
                for k in LED_LAYOUT_KEYS:                   # cadena de LEDs de una caja anterior: se usa la nueva
                    old_leds.pop(k, None)
            saved.setdefault("cfg_version", 0)
            self.data = migrate_029(migrate_026(_merge(self.base, saved), self.profile))
            for k, v in (PROFILES.get(self.profile) or {}).items():
                if k in ("boot_mode", "limits"):
                    self.data[k] = copy.deepcopy(v)        # el perfil manda sobre lo guardado
        except FileNotFoundError:
            pass
        except (ValueError, OSError):
            # Archivo dañado: se guarda una copia y se empieza de cero.
            try:
                os.replace(path, path + ".roto")
            except OSError:
                pass
        while len(self.data["channels"]) < 16:
            self.data["channels"].append(_default_channels()[len(self.data["channels"])])
        for ch in self.data["channels"]:             # canales guardados por versiones sin efectos por canal
            for k, v in CHANNEL_FX.items():
                ch.setdefault(k, v)
        while len(self.data["presets"]) < PRESET_SLOTS:
            self.data["presets"].append(None)

    def __getitem__(self, key):
        return self.data[key]

    def save_now(self):
        with self.lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self.data, f, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)

    def save(self, delay=3.0):
        """Guarda con retraso para no gastar la microSD con cada movimiento de un slider."""
        with self.lock:
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(delay, self.save_now)
            self._timer.daemon = True
            self._timer.start()
