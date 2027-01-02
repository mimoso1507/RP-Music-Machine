"""Interfaz web (solo en modo CONFIG, por el Wi-Fi RP-MIDI-STUDIO)."""
import copy
import gzip
import hashlib
import logging
import json
import os
import threading
import re
import tempfile
import time
import uuid

from flask import Flask, Response, jsonify, redirect, request, send_file, send_from_directory

from . import hardware, web_modes, web_v21
from .config import DEFAULT_SF
from .panel import parse_action
from .studio import ACTIONS, ACTIONS_WITH_CHANNEL, SLIDER_TARGETS, clamp
from .styles import QUANTIZE
from .ui import MODES

log = logging.getLogger("web")

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
SF_EXT = (".sf2", ".sf3")


def safe_name(name):
    base, ext = os.path.splitext(os.path.basename(name))
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "soundfont"
    return base[:80] + ext.lower()


def num(v, lo, hi, cast=float):
    return clamp(cast(v), lo, hi)


def midi_lines(studio):
    """Líneas del Diagnóstico para los aparatos MIDI (teclados, PAD16, panel de 30): ¿llegan a FluidSynth?"""
    import time
    devs = [d for d in getattr(studio, "midi_devices", []) if d.get("kind") != "app"
            and not d["name"].startswith(("Midi Through", "FLUID", "RP-MIDI-Monitor"))]
    if not devs:
        return ["✘ No hay ningún aparato MIDI conectado (teclado, PAD16 o panel). Si lo tienes enchufado, el sistema "
                "no lo ve: revisa el cable USB o el puerto del hub."]
    out = []
    now = time.time()
    for d in devs:
        last = studio.activity.get(d["name"])
        when = "nunca has tocado desde que arrancó" if not last else (
            f"última nota hace {int(now - last)} s" if now - last < 3600 else "última nota hace más de 1 hora")
        if d.get("ignored"):
            out.append(f"⚠ MIDI {d['name']}: está en la lista de IGNORADOS (MIDI → aparatos). No suena.")
        elif d.get("controller_only"):
            out.append(f"✔ MIDI {d['name']}: conectado como control (no toca notas por sí mismo); {when}.")
        elif d.get("to_synth"):
            out.append(f"✔ MIDI {d['name']}: conectado a FluidSynth; {when}.")
        else:
            out.append(f"✘ MIDI {d['name']}: conectado, pero NO llega a FluidSynth (FluidSynth no está corriendo); {when}.")
    if all(not studio.activity.get(d["name"]) for d in devs):
        out.append("⚠ Toca unas teclas y vuelve a apretar «Diagnóstico»: si sigue en «nunca», el aparato no manda "
                   "notas (firmware o canal).")
    return out


def boot_lines(studio, analyze=None):
    """0.33.1: el arranque por tramos, para saber qué lo retrasa (segundos desde que se encendió la RP)."""
    t = dict(getattr(studio, "boot_times", None) or {})
    if not t:
        return []
    if analyze is None:
        _, analyze = hardware.run("systemd-analyze", "time", timeout=5)
    parts = []
    m = re.search(r"Startup finished in (.*?) = ", analyze or "")
    if m:
        parts.append("Linux " + re.sub(r"([\d.]+)s \((\w+)\)", r"\2 \1 s", m.group(1)).replace("userspace", "servicios"))
    names = [("programa", "programa arrancó"), ("importado", "programa cargado"), ("tarjeta", "tarjeta vista"),
             ("fluidsynth", "FluidSynth listo"), ("sonidos", "instrumentos cargados")]
    if getattr(studio, "first_sound_s", None):
        t.setdefault("fluidsynth", studio.first_sound_s)
    parts += [f"{label} {t[k]:.1f} s" for k, label in names if t.get(k)]
    return ["ℹ Arranque por tramos: " + " · ".join(parts) + "."] if parts else []


def system_lines(studio):
    """Líneas del Diagnóstico: botón de encendido, pantallita, Bluetooth, Wi-Fi, temperatura y espacio."""
    import os
    import shutil
    cfg = studio.cfg
    out = []
    secs = getattr(studio, "first_sound_s", None)
    if secs:
        out.append(f"✔ Arranque: el sonido quedó listo a los {secs} s de encender la RP.")
    out += boot_lines(studio)
    found = getattr(studio, "power_button_found", None)
    presses = getattr(studio, "power_presses", 0)
    if found is False:
        out.append("✘ Botón de encendido (GPIO3): el sistema no lo tiene registrado (falta la línea gpio-shutdown en "
                   "config.txt).")
    elif found:
        out.append(f"✔ Botón de encendido (GPIO3) listo: apretado {presses} veces desde que arrancó. "
                   "Para verlo en vivo: Inicio → Sistema → Probar botones.")
    disp = studio.display
    if not cfg["display"].get("enabled"):
        out.append("✘ Pantallita desactivada (Panel → Qué hardware tiene tu RP).")
    elif getattr(disp, "ok", False):
        t = (f"táctil listo, {getattr(disp, 'touches', 0)} toques desde que arrancó" if getattr(disp, "tspi", None)
             else "táctil NO disponible: " + (getattr(disp, "touch_error", "") or "error desconocido"))
        out.append(f"✔ Pantallita funcionando; {t}.")
    else:
        out.append("✘ Pantallita no arrancó: " + (getattr(disp, "error", "") or
                                                "no se intentó (toca «Guardar y reiniciar el programa»)"))
    if os.path.isdir("/sys/class/bluetooth"):
        hcis = sorted(os.listdir("/sys/class/bluetooth"))
        if hcis:
            try:
                con = [d["name"] for d in studio.bt.devices() if d.get("connected")]
            except Exception:
                con = []
            out.append("✔ Bluetooth (dongle) listo" + (": conectados " + ", ".join(con) if con else
                                                      ", sin aparatos conectados") + ".")
        else:
            out.append("✘ No hay adaptador Bluetooth: el dongle USB no está conectado o no lo detecta.")
    w = cfg["wifi"]
    try:
        ips = hardware.ip_addresses()
    except Exception:
        ips = []
    err = getattr(studio, "wifi_error", None) or {}
    if w.get("mode") == "client" and getattr(studio, "wifi_fallback", False):
        out.append(f"✘ Wi-Fi: no se pudo conectar a «{err.get('ssid') or w.get('client_ssid', '')}»: "
                   f"{err.get('why') or 'sin motivo'}. Está en su red propia (192.168.4.1) y la vuelve a buscar sola.")
    elif w.get("mode") == "client":
        net = getattr(studio, "wifi_net", None) or w.get("client_ssid", "")
        out.append(f"✔ Wi-Fi conectado a «{net}»: " + (", ".join(ips) or "sin IP"))
    else:
        out.append("✔ Wi-Fi: la RP crea su propia red (192.168.4.1)" + (" — IP: " + ", ".join(ips) if ips else ""))
    info = hardware.system_info()
    t = info.get("temp")
    if t is not None:
        out.append(("✘" if t >= 80 else "⚠" if t >= 70 else "✔") + f" Temperatura del chip: {t} °C"
                   + (" (muy caliente: se frena)" if t >= 80 else " (caliente)" if t >= 70 else "."))
    try:
        free = shutil.disk_usage("/").free // 1_000_000
        out.append(("✘" if free < 300 else "✔") + f" Espacio libre en la microSD: {free} MB"
                   + (" (casi lleno: borra grabaciones o soundfonts)" if free < 300 else "."))
    except OSError:
        pass
    m = info.get("mem_free_mb")
    if m is not None and m < 60:
        out.append(f"⚠ Memoria casi llena ({m} MB libres): un soundfont muy grande puede no cargar.")
    return out


def audio_lines(studio):
    """Líneas del Diagnóstico para FluidSynth y los soundfonts (si no carga el .sf2 no suena nada)."""
    import os
    from .config import DEFAULT_SF
    out = []
    syn = studio.synth
    if syn.running():
        out.append(f"✔ FluidSynth sonando por {getattr(studio, 'card', None) and studio.card.get('name') or syn.device}.")
    else:
        out.append("✘ FluidSynth NO está corriendo: sin tarjeta de audio que abrir, no hay sonido.")
    try:
        files = sorted(f for f in os.listdir(studio.sf_dir) if f.lower().endswith((".sf2", ".sf3")))
    except OSError:
        files = []
    sizes = {f: os.path.getsize(os.path.join(studio.sf_dir, f)) for f in files}
    if DEFAULT_SF not in files:
        out.append(f"✘ Falta el soundfont de fábrica {DEFAULT_SF} en la RP: súbelo en Archivos → Soundfonts.")
    elif sizes[DEFAULT_SF] < 1_000_000:
        out.append(f"✘ El soundfont {DEFAULT_SF} está dañado ({sizes[DEFAULT_SF]} bytes): súbelo de nuevo.")
    else:
        out.append(f"✔ Soundfont {DEFAULT_SF} presente ({sizes[DEFAULT_SF] // 1_000_000} MB).")
    missing = sorted({c.get("sf") for c in studio.cfg["channels"] if c.get("sf") and c.get("sf") not in files})
    if missing:
        out.append("⚠ Canales con un soundfont que ya no está (usan el de fábrica): " + ", ".join(missing))
    card = getattr(studio, "card", None)
    if syn.running() and card:
        out += output_lines(card, syn)
    if syn.running():
        loaded = [os.path.basename(p) for p in syn.sf_ids]
        if loaded:
            out.append("✔ Cargados en FluidSynth: " + ", ".join(loaded))
        else:
            out.append("✘ FluidSynth corre pero NO tiene ningún soundfont cargado: por eso no suena.")
    return out


def output_lines(card, syn, wait=0.4):
    """¿Le llegan de verdad las muestras a la tarjeta? Mira si el puntero de la salida avanza, el volumen y el mute."""
    out = []
    a = hardware.pcm_state(card["num"])
    time.sleep(wait)
    b = hardware.pcm_state(card["num"])
    moving = a["hw_ptr"] is not None and b["hw_ptr"] is not None and b["hw_ptr"] != a["hw_ptr"]
    if b["state"] == "RUNNING" and moving:
        out.append(f"✔ La RP SÍ está mandando sonido a «{card['name']}» (la salida corre).")
    elif b["state"] == "RUNNING":
        out.append(f"✘ La salida de «{card['name']}» está abierta pero TRABADA (no avanza): la tarjeta no recibe el "
                   "sonido por USB.")
    elif b["state"] == "XRUN":
        out.append(f"✘ La salida de «{card['name']}» se cortó (XRUN): el buffer es muy chico para esa tarjeta. "
                   "Prueba un buffer más grande en Ajustes → Audio.")
    else:
        out.append(f"✘ La salida de «{card['name']}» está «{b['state']}»: FluidSynth no la está usando.")
    if b["params"]:
        p = dict(re.findall(r"^(\w+):\s*(.+)$", b["params"], re.M))
        out.append(f"   ↳ Formato: {p.get('format', '?')}, {p.get('rate', '?')}, periodo {p.get('period_size', '?')} "
                   f"x {p.get('buffer_size', '?')}.")
    levels = hardware.mixer_levels(card["num"])
    muted = [n for n, _, sw in levels if sw == "off"]
    low = [f"{n} {pct}" for n, pct, _ in levels if pct and int(pct.rstrip("%")) < 20]
    if muted:
        out.append("✘ Control de volumen de la tarjeta en SILENCIO (mute): " + ", ".join(muted))
    if low:
        out.append("⚠ Volumen de la tarjeta muy bajo: " + ", ".join(low))
    if levels and not muted and not low:
        out.append("✔ Volumen de la tarjeta: " + ", ".join(f"{n} {pct}".strip() for n, pct, _ in levels))
    elif not levels:
        out.append("⚠ La tarjeta no tiene control de volumen (normal en algunos adaptadores).")
    errs = [ln for ln in syn.stderr_tail if re.search(r"error|warn|underrun|xrun|fail", ln, re.I)]
    if errs:
        out.append("⚠ Avisos de FluidSynth: " + " | ".join(errs[-4:]))
    return out


def level_lines(studio):
    """Volúmenes de la RP que podrían dejar el sonido en cero (ganancia, canal 1, mute/solo de la Mezcla)."""
    c = studio.cfg.data
    out = []
    g = c.get("gain", 0.6)
    out.append(("✘" if g < 0.05 else "✔") + f" Volumen general (ganancia) de FluidSynth: {g}.")
    ch = c["channels"][0] if c.get("channels") else {}
    vol = ch.get("volume", ch.get("vol"))
    if vol is not None:
        out.append(("✘" if not vol else "✔") + f" Volumen del canal 1: {vol}.")
    if 0 in getattr(studio, "muted", set()):
        out.append("✘ El canal 1 está en silencio (M) en la Mezcla.")
    if getattr(studio, "solo", None) and 0 not in studio.solo:
        out.append("✘ Hay otro canal en solo (S) en la Mezcla: el canal 1 queda callado.")
    return out


def _tone_wav(path, freq, seconds, rate):
    """Escribe un WAV estéreo de 16 bits con un tono."""
    import math
    import struct
    import wave
    frames = int(seconds * rate)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        data = bytearray()
        for i in range(frames):
            v = int(16000 * math.sin(2 * math.pi * freq * i / rate))
            data += struct.pack("<hh", v, v)
        w.writeframes(bytes(data))


# Tres pitidos distintos (grave, medio, agudo), cada uno abriendo la tarjeta de otra manera: el que se oiga dice cuál
# camino sirve.
TONE_STEPS = (
    ("1 (grave)", 220, 48000, "plughw", "200000"),
    ("2 (medio)", 440, 44100, "plughw", "200000"),
    ("3 (agudo)", 880, 48000, "hw", "500000"),
)


def tone_test(card, seconds=2.0):
    """Toca 3 pitidos directo a la tarjeta con aplay (sin FluidSynth) y dice cuáles se pudieron mandar."""
    out = [f"♪ Sonaron 3 pitidos de {int(seconds)} s directo a «{card['name']}», SIN FluidSynth: "
           "grave, medio y agudo. ¿Cuáles oíste?"]
    for name, freq, rate, kind, buf in TONE_STEPS:
        path = os.path.join(tempfile.gettempdir(), f"rp-pitido-{freq}.wav")
        _tone_wav(path, freq, seconds, rate)
        dev = f"{kind}:CARD={card['id']},DEV=0"
        code, txt = hardware.run("aplay", "-q", "-D", dev, f"--buffer-time={buf}", path, timeout=seconds + 8)
        if code == 0:
            out.append(f"✔ Pitido {name}: {freq} Hz, {rate} Hz, {kind}, buffer {int(buf) // 1000} ms: mandado.")
        else:
            out.append(f"✘ Pitido {name}: no se pudo mandar ({(txt or '').strip()[-200:] or 'error ' + str(code)}).")
        time.sleep(0.4)
    out.append("   Si oíste alguno: la tarjeta sirve y se ajusta FluidSynth a ese modo.")
    out.append("   Si no oíste ninguno: la tarjeta recibe el sonido pero no lo saca en la RP.")
    return out


def chord_midi(path, notes=(60, 64, 67, 72), seconds=1.5, setup=True):
    """Archivo MIDI mínimo (tipo 0) con un acorde de piano en el canal 1."""
    import struct

    def vlq(n):
        out = [n & 0x7F]
        n >>= 7
        while n:
            out.insert(0, (n & 0x7F) | 0x80)
            n >>= 7
        return bytes(out)
    ticks = int(seconds * 960)                      # 480 por negra a 120 BPM = 960 por segundo
    ev = bytearray(b"\x00\xc0\x00" + b"\x00\xb0\x07\x7f" if setup else b"")   # piano y volumen al máximo
    for n in notes:
        ev += b"\x00" + bytes([0x90, n, 110])
    for i, n in enumerate(notes):
        ev += vlq(ticks if i == 0 else 0) + bytes([0x80, n, 0])
    ev += vlq(480) + b"\xff\x2f\x00"
    with open(path, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, 0, 1, 480) + b"MTrk" + struct.pack(">I", len(ev)) + bytes(ev))


def wav_peak(path):
    """Pico del WAV (0 a 100 %): 0 quiere decir que FluidSynth sacó puro silencio."""
    import array
    import wave
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            return None
        a = array.array("h", w.readframes(w.getnframes()))
    return round(100 * max((abs(x) for x in a), default=0) / 32768, 1)


def fluidsynth_test(card, sf, rate=48000):
    """Separa si falla la síntesis o la salida de FluidSynth: A) graba el acorde a un archivo y lo toca con aplay;
    B) FluidSynth sencillo (sin las opciones de la RP) tocando directo a la tarjeta."""
    tmp = tempfile.gettempdir()
    mid, wav = os.path.join(tmp, "rp-acorde.mid"), os.path.join(tmp, "rp-acorde.wav")
    chord_midi(mid)
    out = [f"♪ Prueba de FluidSynth en «{card['name']}» con {os.path.basename(sf)}. Suenan 2 acordes de piano, "
           "uno tras otro. ¿Cuáles oíste, el 1, el 2, los dos o ninguno?"]
    try:
        os.remove(wav)
    except OSError:
        pass
    code, txt = hardware.run("fluidsynth", "-ni", "-q", "-F", wav, "-T", "wav", "-O", "s16", "-r", str(rate),
                             "-g", "0.5", sf, mid, timeout=60)
    peak = wav_peak(wav) if os.path.isfile(wav) else None
    if peak is None:
        out.append(f"✘ Acorde 1: FluidSynth no pudo crear el archivo ({(txt or '').strip()[-200:] or 'error ' + str(code)}).")
    else:
        out.append(("✔" if peak > 1 else "✘") + f" Acorde 1: FluidSynth lo grabó a un archivo con volumen máximo "
                   f"{peak} %" + ("" if peak > 1 else " (¡silencio! el problema está en el soundfont o la síntesis)") + ".")
        dev = f"plughw:CARD={card['id']},DEV=0"
        code, txt = hardware.run("aplay", "-q", "-D", dev, "--buffer-time=200000", wav, timeout=20)
        out.append("   ↳ tocado con aplay: " + ("mandado." if code == 0 else
                                               f"no se pudo ({(txt or '').strip()[-200:] or 'error ' + str(code)})."))
    time.sleep(0.5)
    dev = f"plughw:CARD={card['id']},DEV=0"
    t0 = time.time()
    code, txt = hardware.run("fluidsynth", "-ni", "-a", "alsa", "-o", f"audio.alsa.device={dev}",
                             "-r", str(rate), "-z", "512", "-c", "4", "-g", "0.5", sf, mid, timeout=60)
    dur = time.time() - t0
    if code == 0 and dur < 1.5:                 # sin tarjeta abierta FluidSynth termina enseguida y sin error
        code, txt = 1, f"terminó en {dur:.1f} s sin tocar: " + " ".join(
            x for x in (txt or "").splitlines() if "rror" in x or "arn" in x)[-200:]
    out.append(("✔ Acorde 2: FluidSynth sencillo tocó directo a la tarjeta." if code == 0 else
                "✘ Acorde 2: FluidSynth sencillo no pudo abrir la tarjeta ("
                + (" ".join(x for x in (txt or "").splitlines() if "rror" in x)[-250:] or (txt or "").strip()[-200:]
                   or "error " + str(code)) + ")."))
    out.append("   Si oíste el 1 y no el 2: la síntesis sirve y falla la salida de FluidSynth a la tarjeta.")
    out.append("   Si oíste los dos: FluidSynth sirve; falla algo de cómo lo arranca la RP.")
    out.append("   Si no oíste ninguno: revisa el volumen máximo del acorde 1.")
    return out


def rp_commands(studio):
    """Los comandos de consola con que la RP ajusta FluidSynth al arrancar (apply_all), sin mandarlos."""
    from .synth import Synth

    class Rec(Synth):
        def __init__(self):
            self.lines, self.fonts, self.lock = [], {}, threading.RLock()

        def cmd(self, line, timeout=3.0):
            if line:
                self.lines.append(line)
            return ""

        def cmds(self, lines):
            self.lines += [x for x in lines if x]

        def load_sf(self, path):
            if path not in self.fonts:
                self.fonts[path] = len(self.fonts) + 1
                self.lines.append(f"load {path} 0")
            return self.fonts[path]
    real, rec = studio.synth, Rec()
    studio.synth = rec
    try:
        studio.apply_all()
    finally:
        studio.synth = real
    return rec.lines


def rp_options(studio, device):
    """Las opciones de arranque de FluidSynth de la RP, sin consola TCP (para correrlo aparte)."""
    cmd = studio.synth.command_line(device)
    cmd = cmd[cmd.index("fluidsynth") + 1:]                 # sin «taskset -c …» ni el nombre del programa
    out, i = [], 0
    while i < len(cmd):
        if cmd[i] in ("-is", "-s", "-i"):
            i += 1
            continue
        if cmd[i] == "-o" and cmd[i + 1].startswith("shell."):
            i += 2
            continue
        out.append(cmd[i])
        i += 1
    return out


# Tres acordes de Do (grave, medio, agudo): cada uno con una parte distinta de cómo arranca la RP a FluidSynth.
RP_STEPS = (
    ("1 (grave)", (48, 52, 55, 60), True, True, "opciones de la RP + ajustes de la RP"),
    ("2 (medio)", (60, 64, 67, 72), True, False, "opciones de la RP, sin sus ajustes"),
    ("3 (agudo)", (72, 76, 79, 84), False, True, "FluidSynth sencillo + ajustes de la RP"),
)


def rp_start_test(studio, card, sf):
    """Encuentra qué parte del arranque de la RP deja mudo a FluidSynth."""
    tmp = tempfile.gettempdir()
    dev = f"plughw:CARD={card['id']},DEV=0"
    lines = rp_commands(studio)
    cfgfile = os.path.join(tmp, "rp-ajustes.txt")
    with open(cfgfile, "w") as f:
        f.write("\n".join(lines) + "\n")
    a = studio.cfg["audio"]
    out = [f"♪ Prueba del arranque de la RP en «{card['name']}»: suenan 3 acordes de Do, grave, medio y agudo. "
           "¿Cuáles oíste?"]
    for name, notes, rp_opts, rp_cmds, what in RP_STEPS:
        mid = os.path.join(tmp, f"rp-acorde-{notes[0]}.mid")
        chord_midi(mid, notes, setup=not rp_cmds)
        if rp_opts:
            opts = rp_options(studio, dev)
            if "-z" in opts:                   # buffer grande: aquí no importa la latencia
                opts[opts.index("-z") + 1] = "512"
            if "-c" in opts:
                opts[opts.index("-c") + 1] = "4"
        else:
            opts = ["-a", "alsa", "-o", f"audio.alsa.device={dev}", "-r", str(a.get("rate", 48000)),
                    "-z", "512", "-c", "4"]
        cmd = ["fluidsynth", "-ni"] + opts
        cmd += ["-f", cfgfile] if rp_cmds else [sf]
        cmd.append(mid)
        t0 = time.time()
        code, txt = hardware.run(*cmd, timeout=90)
        dur = time.time() - t0
        errs = " ".join(x for x in (txt or "").splitlines() if "rror" in x)[-250:]
        if code == 0 and dur >= 1.5:
            out.append(f"✔ Acorde {name}: {what}: tocado.")
        else:
            out.append(f"✘ Acorde {name}: {what}: no se pudo ({errs or (txt or '').strip()[-200:] or 'error ' + str(code)}).")
        time.sleep(0.5)
    out.append("   Si oíste los 3: el arranque está bien y falla algo que la RP manda después.")
    out.append("   Si faltan el 1 y el 3: los ajustes de la RP lo dejan mudo.")
    out.append("   Si faltan el 1 y el 2: las opciones de arranque de la RP lo dejan mudo.")
    vals = [x for x in lines if x.startswith(("gain", "select 0 ", "cc 0 7 ", "cc 0 11 "))]
    out.append("Ajustes del canal 1: " + " | ".join(vals[:6]))
    return out


def find_mute(studio, rate=48000):
    """Busca solo (sin oír) cuál ajuste de la RP deja mudo a FluidSynth: graba el acorde a un archivo con los primeros
    N ajustes y mide el volumen; con búsqueda binaria encuentra la primera línea que lo calla."""
    tmp = tempfile.gettempdir()
    lines = rp_commands(studio)
    mid, wav, cfgfile = (os.path.join(tmp, n) for n in ("rp-busca.mid", "rp-busca.wav", "rp-busca.txt"))
    chord_midi(mid, setup=False)
    nload = sum(1 for x in lines if x.startswith("load "))

    def peak(k):
        with open(cfgfile, "w") as f:
            f.write("\n".join(lines[:k]) + "\n")
        try:
            os.remove(wav)
        except OSError:
            pass
        hardware.run("fluidsynth", "-ni", "-q", "-F", wav, "-T", "wav", "-O", "s16", "-r", str(rate),
                     "-f", cfgfile, mid, timeout=90)
        return wav_peak(wav) if os.path.isfile(wav) else None
    full, base = peak(len(lines)), peak(nload)
    out = [f"🔎 Busqué el ajuste que calla a FluidSynth grabando el acorde a un archivo ({len(lines)} ajustes)."]
    out.append(f"   Sin ajustes: volumen {base} %. Con todos los ajustes: volumen {full} %.")
    if base is None or full is None:
        return out + ["✘ FluidSynth no pudo grabar el archivo de prueba."]
    if base <= 1:
        return out + ["✘ Ni sin ajustes suena: el problema es el soundfont."]
    if full > 1:
        return out + ["✔ Con todos los ajustes también suena grabado a archivo: el silencio pasa solo en vivo."]
    lo, hi = nload, len(lines)          # con lo suena, con hi no
    while hi - lo > 1:
        m = (lo + hi) // 2
        p = peak(m)
        if p is not None and p > 1:
            lo = m
        else:
            hi = m
    culpa = lines[hi - 1]
    out.append(f"✘ El ajuste que lo calla es la línea {hi}: «{culpa}».")
    ctx = lines[max(0, hi - 4):hi + 2]
    out.append("   Alrededor: " + " | ".join(ctx))
    return out


def metro4_lines(enabled, v):
    """Líneas del Diagnóstico para los 4 LEDs y el botón de brillo."""
    if not enabled:
        return ["✘ Los 4 LEDs y el botón de brillo están desactivados (Panel → Qué hardware tiene tu RP)."]
    out = []
    if v["listos"]:
        out.append(f"✔ LEDs del metrónomo listos (brillo {v['level']}). Prenden con el metrónomo en marcha; "
                   "«Probar LEDs» en Panel los prende uno por uno.")
    elif not v["started"]:
        out.append("⚠ Los LEDs están activados pero el programa no los ha arrancado: toca «Guardar y reiniciar el programa».")
    else:
        out.append("✘ Los LEDs no arrancaron: " + (v["error"] or "error desconocido"))
    if v["button"]:
        out.append(f"✔ Botón de brillo (GPIO16) listo: apretado {v['presses']} veces desde que arrancó el programa. "
                   "Si lo aprietas y este número no sube, el botón no llega a la RP (cable o pin).")
    elif v["started"]:
        out.append("✘ Botón de brillo no disponible: " + (v["button_error"] or "error desconocido"))
    return out


def create_app(studio):
    app = Flask(__name__, static_folder=None)
    cfg = studio.cfg
    sf_mb = int(cfg.data.get("limits", {}).get("sf_mb", 600))
    app.config["MAX_CONTENT_LENGTH"] = (sf_mb + 20) * 1024 * 1024

    def ok(**kw):
        return jsonify(ok=True, **kw)

    def body():
        return request.get_json(silent=True) or {}

    _gz_cache = {}

    @app.after_request
    def comprimir(resp):
        """0.32.0: la web carga más rápido por Wi-Fi: HTML, JS, CSS y JSON van comprimidos (gzip). Los archivos de
        static/ se comprimen una sola vez y se guardan en memoria."""
        try:
            estatico = request.path == "/" or request.path.startswith("/static/")
            if (resp.status_code != 200 or (resp.direct_passthrough and not estatico)
                    or "gzip" not in request.headers.get("Accept-Encoding", "") or resp.headers.get("Content-Encoding")):
                return resp
            ctype = resp.mimetype or ""
            if not (ctype.startswith("text/") or ctype in ("application/json", "application/javascript", "image/svg+xml")):
                return resp
            resp.direct_passthrough = False
            data = resp.get_data()
            if len(data) < 1024:
                return resp
            key = (request.path, hashlib.md5(data).digest()) if request.path.startswith("/static/") else None
            gz = _gz_cache.get(key) if key else None
            if gz is None:
                gz = gzip.compress(data, compresslevel=5)
                if key:
                    _gz_cache[key] = gz
            resp.set_data(gz)
            resp.headers["Content-Encoding"] = "gzip"
            resp.headers["Content-Length"] = str(len(gz))
            resp.headers.add("Vary", "Accept-Encoding")
        except Exception:
            logging.getLogger("web").exception("gzip")
        return resp

    # 0.35.0: las pruebas de conexión del teléfono reciben «conectado». Antes se desviaban a la página de la RP y el
    # teléfono la abría en su ventanita «Acceder a RP-MIDI-STUDIO», que no abre el selector de archivos (no se podían
    # subir SoundFonts ni estilos). Ahora el teléfono se queda en la red sin esa ventanita y la web se abre en Chrome.
    PRUEBAS = {"/generate_204": ("", 204, "text/plain"), "/gen_204": ("", 204, "text/plain"),
               "/hotspot-detect.html": ("<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>", 200,
                                        "text/html"),
               "/library/test/success.html": ("<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>",
                                              200, "text/html"),
               "/connecttest.txt": ("Microsoft Connect Test", 200, "text/plain"),
               "/ncsi.txt": ("Microsoft NCSI", 200, "text/plain"),
               "/success.txt": ("success\n", 200, "text/plain"),
               "/canonical.html": ('<meta http-equiv="refresh" content="0;url=https://support.mozilla.org/kb/captive-portal"/>',
                                   200, "text/html")}

    @app.before_request
    def captive_portal():
        """En la red propia de la RP todo nombre lleva a la RP (DNS). Las pruebas de conexión (Android, iPhone,
        Windows, Firefox) reciben la respuesta de «conectado»; cualquier otro sitio se manda a la página de la RP."""
        host = request.host.split(":")[0].lower()
        if (re.fullmatch(r"[\d.]+", host) or host in ("localhost", "midistudio") or host.endswith(".local")
                or host == "midi.studio" or cfg["wifi"].get("mode", "ap") != "ap"):
            return None
        if request.path in PRUEBAS:
            body_, code, mime = PRUEBAS[request.path]
            return Response(body_, status=code, mimetype=mime, headers={"Cache-Control": "no-cache"})
        port = cfg["web"]["port"]
        return redirect(f"http://192.168.4.1{'' if port == 80 else ':' + str(port)}/", 302)

    @app.get("/atajo.url")
    def shortcut_url():
        """Acceso directo de Windows (.url) a la dirección con la que estás entrando ahora."""
        body_ = f"[InternetShortcut]\r\nURL=http://{request.host}/\r\n"
        return Response(body_, mimetype="application/octet-stream",
                        headers={"Content-Disposition": 'attachment; filename="RP MIDI Studio.url"'})

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/static/<path:p>")
    def static_file(p):
        return send_from_directory(STATIC, p)

    # --- estado ----------------------------------------------------------
    @app.get("/api/diagnostico")
    def diagnostico():
        from . import __version__
        d = hardware.diagnose()
        d["resumen"] += midi_lines(studio)
        try:
            d["resumen"] += hardware.uart_lines()
        except Exception:
            log.exception("Diagnóstico del UART")
        try:
            d["resumen"] += hardware.act_led_lines()
        except Exception:
            log.exception("Diagnóstico del LED")
        d["resumen"] += audio_lines(studio)
        d["resumen"] += metro4_lines(cfg["metro4"].get("enabled"), studio.metro4.view())
        d["resumen"] += system_lines(studio)
        d["resumen"].append(f"ℹ Versión de RP MIDI Studio: {__version__}")
        return jsonify(d)

    @app.post("/api/probar_sonido")
    def probar_sonido():
        """Toca un acorde de Do en el canal 1 y revisa a la vez si la salida de audio corre."""
        syn, card = studio.synth, getattr(studio, "card", None)
        if not syn.running() or not card:
            return jsonify(ok=False, lineas=["✘ FluidSynth no está corriendo: no hay tarjeta de audio abierta."])
        notes = (60, 64, 67, 72)
        for n in notes:
            syn.noteon(0, n, 110)
        try:
            lineas = output_lines(card, syn, wait=0.6)
        finally:
            time.sleep(0.6)
            for n in notes:
                syn.noteoff(0, n)
        lineas.insert(0, f"♪ Sonó un acorde de Do en el canal 1 por «{card['name']}». ¿Lo oíste?")
        lineas += level_lines(studio)
        try:                                   # lo que FluidSynth tiene de verdad en el canal 1 y su ganancia
            ch1 = [x.strip() for x in syn.cmd("channels").splitlines() if x.strip().startswith(("chan 0,", "chan 0 "))]
            g = [x.strip() for x in syn.cmd("get synth.gain").splitlines() if x.strip()]
            lineas.append("FluidSynth por dentro: " + " | ".join(ch1[:1] + g[:1]))
        except Exception:                      # noqa: BLE001 — es solo información extra
            pass
        return jsonify(ok=True, lineas=lineas)

    @app.post("/api/probar_tarjeta")
    def probar_tarjeta():
        """Pita 2 s directo a la tarjeta, sin FluidSynth: separa si falla la tarjeta o el sintetizador."""
        card = getattr(studio, "card", None) or hardware.pick_card("auto")
        if not card:
            return jsonify(ok=False, lineas=["✘ No hay ninguna tarjeta de audio."])
        studio.audio_hold = True
        try:
            studio.synth.stop()
            time.sleep(0.5)
            lineas = tone_test(card)
        finally:
            studio.audio_hold = False
            studio.restart_wanted = True
        return jsonify(ok=True, lineas=lineas)

    @app.post("/api/probar_fluidsynth")
    def probar_fluidsynth():
        """Dos acordes con FluidSynth aparte (a archivo y directo a la tarjeta) con el sintetizador de la RP parado."""
        card = getattr(studio, "card", None) or hardware.pick_card("auto")
        if not card:
            return jsonify(ok=False, lineas=["✘ No hay ninguna tarjeta de audio."])
        sf = studio.sf_path(cfg["channels"][0]["sf"])
        studio.audio_hold = True
        try:
            studio.synth.stop()
            time.sleep(0.5)
            lineas = fluidsynth_test(card, sf, int(cfg["audio"].get("rate", 48000)))
        finally:
            studio.audio_hold = False
            studio.restart_wanted = True
        return jsonify(ok=True, lineas=lineas)

    @app.post("/api/probar_arranque")
    def probar_arranque():
        """Tres acordes con FluidSynth aparte, con y sin las opciones y los ajustes de la RP."""
        card = getattr(studio, "card", None) or hardware.pick_card("auto")
        if not card:
            return jsonify(ok=False, lineas=["✘ No hay ninguna tarjeta de audio."])
        sf = studio.sf_path(cfg["channels"][0]["sf"])
        studio.audio_hold = True
        try:
            studio.synth.stop()
            time.sleep(0.5)
            lineas = rp_start_test(studio, card, sf)
        finally:
            studio.audio_hold = False
            studio.restart_wanted = True
        return jsonify(ok=True, lineas=lineas)

    @app.post("/api/buscar_silencio")
    def buscar_silencio():
        """Encuentra solo cuál ajuste de la RP deja mudo a FluidSynth (no hace falta oír nada)."""
        studio.audio_hold = True
        try:
            studio.synth.stop()
            time.sleep(0.5)
            lineas = find_mute(studio, int(cfg["audio"].get("rate", 48000)))
        finally:
            studio.audio_hold = False
            studio.restart_wanted = True
        return jsonify(ok=True, lineas=lineas)

    @app.get("/api/ping")
    def ping():
        """Respuesta instantánea para que las apps encuentren la RP rápido (sin leer nada del sistema)."""
        from . import __version__
        return jsonify(rp_midi_studio=True, version=__version__)

    @app.get("/api/status")
    def status():
        studio.web_seen = time.time()          # alguien usa la web: la pantallita puede mostrar otra vista
        return jsonify(studio.status())

    @app.get("/api/activity")
    def activity():
        """Canales que suenan ahora: lo consulta la pestaña Mezcla varias veces por segundo."""
        return jsonify(active=studio.sounding_channels(), muted=sorted(studio.muted), solo=sorted(studio.solo))

    @app.get("/api/config")
    def config():
        d = dict(cfg.data)
        d["profile"] = cfg.profile
        d["wifi"] = dict(d["wifi"], password="", client_password="",      # no se mandan las claves
                         known=[n["ssid"] for n in studio.known_networks()])
        bo, ro = getattr(studio.synth, "buf_override", None), getattr(studio.synth, "rate_override", None)
        bo = bo if isinstance(bo, (tuple, list)) else None
        ro = ro if isinstance(ro, int) else None
        d["audio_real"] = {"period": bo[0] if bo else cfg["audio"]["period"],
                           "periods": bo[1] if bo else cfg["audio"]["periods"],
                           "rate": ro or cfg["audio"]["rate"], "auto": bool(bo or ro),
                           "buf_auto": bool(bo), "rate_auto": bool(ro)}
        # 0.38.0: lo que la tarjeta abrió de verdad (hw_params) y, si no abre, lo que dijo FluidSynth
        running = studio.synth.running()
        card = getattr(studio, "card", None)
        running = running if isinstance(running, bool) else False
        d["audio_real"]["running"] = running
        d["audio_real"]["hw"] = hardware.pcm_hw_params(card["num"]) if (running and card and "num" in card) else None
        le = getattr(studio.synth, "last_error", "")
        d["audio_real"]["error"] = "" if running or not isinstance(le, str) else le[-300:]
        return jsonify(config=d, actions=ACTIONS, actions_with_channel=ACTIONS_WITH_CHANNEL,
                       cards=hardware.sound_cards(), soundfonts=list_sf())

    # --- sonido ----------------------------------------------------------
    @app.post("/api/gain")
    def gain():
        cfg.data["gain"] = round(num(body().get("value", 0.6), 0, 2), 3)
        studio.synth.gain(cfg["gain"])
        cfg.save()
        return ok()

    @app.post("/api/reverb")
    def reverb():
        b, r = body(), cfg["reverb"]
        r["on"] = bool(b.get("on", r["on"]))
        for k in ("room", "damp", "width", "level"):
            if k in b:
                r[k] = round(num(b[k], 0, 1), 3)
        studio.synth.reverb(r)
        cfg.save()
        return ok()

    @app.post("/api/chorus")
    def chorus():
        b, c = body(), cfg["chorus"]
        c["on"] = bool(b.get("on", c["on"]))
        limits = {"nr": (0, 99), "level": (0, 10), "speed": (0.1, 5), "depth": (0, 256)}
        for k, (lo, hi) in limits.items():
            if k in b:
                c[k] = round(num(b[k], lo, hi), 3)
        studio.synth.chorus(c)
        cfg.save()
        return ok()

    @app.post("/api/channel/<int:i>")
    def channel(i):
        if not 0 <= i < 16:
            return jsonify(ok=False, error="canal inválido"), 400
        b, ch = body(), cfg["channels"][i]
        if "sf" in b:
            ch["sf"] = os.path.basename(b["sf"])
        for k, lo, hi in (("bank", 0, 128), ("prog", 0, 127), ("vol", 0, 127), ("pan", 0, 127),
                          ("rev", 0, 127), ("cho", 0, 127), ("expr", 0, 127), ("bright", 0, 127), ("reso", 0, 127),
                          ("atk", 0, 127), ("dec", 0, 127), ("rel", 0, 127), ("mod", 0, 127), ("pbr", 0, 24),
                          ("fine", -100, 100), ("coarse", -24, 24)):
            if k in b:
                ch[k] = int(num(b[k], lo, hi, int))
        relock = "lock_prog" in b and bool(b["lock_prog"]) != ch["lock_prog"]
        if "lock_prog" in b:
            ch["lock_prog"] = bool(b["lock_prog"])
        studio.apply_channel(i)
        if relock:
            studio.apply_router()
        cfg.save()
        return ok()

    @app.post("/api/zones")
    def zones():
        out = []
        for z in body().get("zones", [])[:16]:
            out.append({"in": int(num(z.get("in", 0), 0, 16, int)), "out": int(num(z.get("out", 0), 0, 16, int)),
                        "lo": int(num(z.get("lo", 0), 0, 127, int)), "hi": int(num(z.get("hi", 127), 0, 127, int)),
                        "tr": int(num(z.get("tr", 0), -36, 36, int)), "on": bool(z.get("on", True))})
        cfg.data["zones"] = out or [{"in": 0, "out": 0, "lo": 0, "hi": 127, "tr": 0, "on": True}]
        studio.synth.cmds([f"cc {i} 123 0" for i in range(16)])
        studio.apply_router()
        cfg.save()
        return ok()

    @app.post("/api/transpose")
    def transpose():
        studio.set_transpose(int(body().get("value", 0)))
        return ok()

    @app.post("/api/action")
    def action():
        b = body()
        if b.get("action") not in ACTIONS:
            return jsonify(ok=False, error="acción desconocida"), 400
        studio.do(b["action"], b.get("arg", 0))
        return ok()

    # --- SoundFonts ------------------------------------------------------
    def list_sf():
        out = []
        for f in sorted(os.listdir(studio.sf_dir)) if os.path.isdir(studio.sf_dir) else []:
            if f.lower().endswith(SF_EXT):
                size = os.path.getsize(os.path.join(studio.sf_dir, f))
                out.append({"name": f, "mb": round(size / 1048576, 1), "default": f == DEFAULT_SF})
        return out

    @app.get("/api/soundfonts")
    def soundfonts():
        return jsonify(list_sf())

    @app.post("/api/soundfonts")
    def upload_sf():
        f = request.files.get("file")
        if not f or not f.filename.lower().endswith(SF_EXT):
            return jsonify(ok=False, error="Sube un archivo .sf2 o .sf3"), 400
        if (request.content_length or 0) > sf_mb * 1024 * 1024:
            return jsonify(ok=False, error=f"El SoundFont pesa más de {sf_mb} MB"), 413
        name = safe_name(f.filename)
        dest = os.path.join(studio.sf_dir, name)
        tmp = dest + ".subiendo"
        f.save(tmp)
        os.replace(tmp, dest)
        studio.synth.inst_cache.pop(dest, None)
        studio.synth.unload_sf(dest)
        studio.note(f"SoundFont subido: {name}")
        return ok(name=name)

    @app.put("/api/soundfonts/subir")
    def upload_sf_raw():
        """Subida en flujo (0.29.0): el archivo va directo a la microSD mientras llega, en pedazos de 1 MB, sin
        pasar por el lector de formularios ni copiarse dos veces."""
        import shutil
        name = safe_name(request.args.get("name", ""))
        if not name.lower().endswith(SF_EXT):
            return jsonify(ok=False, error="Sube un archivo .sf2 o .sf3"), 400
        size = request.content_length or 0
        if size > sf_mb * 1024 * 1024:
            return jsonify(ok=False, error=f"El SoundFont pesa más de {sf_mb} MB"), 413
        free = shutil.disk_usage(studio.sf_dir).free
        if size + 50 * 1024 * 1024 > free:
            return jsonify(ok=False, error=f"No hay espacio en la microSD (quedan {free // 1048576} MB)"), 507
        dest = os.path.join(studio.sf_dir, name)
        tmp = dest + ".subiendo"
        got = 0
        try:
            with open(tmp, "wb") as f:
                while True:
                    chunk = request.stream.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
            if size and got != size:
                raise OSError(f"llegaron {got // 1048576} de {size // 1048576} MB")
            os.replace(tmp, dest)
        except OSError as e:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return jsonify(ok=False, error=f"La subida se cortó: {e}"), 500
        studio.synth.inst_cache.pop(dest, None)
        studio.synth.unload_sf(dest)
        studio.note(f"SoundFont subido: {name} ({got // 1048576} MB)")
        return ok(name=name)

    @app.delete("/api/soundfonts/<name>")
    def delete_sf(name):
        name = os.path.basename(name)
        if name == DEFAULT_SF:
            return jsonify(ok=False, error="El SoundFont de fábrica no se borra"), 400
        path = os.path.join(studio.sf_dir, name)
        studio.synth.unload_sf(path)
        studio.synth.inst_cache.pop(path, None)
        if os.path.isfile(path):
            os.remove(path)
        changed = False
        for i, ch in enumerate(cfg["channels"]):
            if ch["sf"] == name:
                ch.update(sf=DEFAULT_SF, bank=128 if i == 9 else 0, prog=0)
                changed = True
        if changed:
            studio.apply_all()
        cfg.save()
        return ok()

    @app.get("/api/soundfonts/<name>/instruments")
    def instruments(name):
        return jsonify(studio.instruments(os.path.basename(name)))

    # --- dispositivos MIDI -----------------------------------------------
    @app.post("/api/midi/device")
    def midi_device():
        b = body()
        name = b.get("name", "")
        m = cfg["midi"]
        for key in ("ignored", "controllers_only"):
            if key in b:
                lst = [x for x in m[key] if x != name]
                if b[key]:
                    lst.append(name)
                m[key] = lst
        cfg.save()
        return ok()

    # --- Bluetooth -------------------------------------------------------
    @app.get("/api/bluetooth")
    def bt_list():
        return jsonify(studio.bt.devices())

    @app.get("/api/bluetooth/diag")
    def bt_diag():
        return jsonify(text=hardware.bt_diagnostic())

    @app.post("/api/bluetooth/scan")
    def bt_scan():
        studio.bt.scan(int(num(body().get("seconds", 12), 3, 30, int)))
        return ok()

    @app.post("/api/bluetooth/<mac>/<op>")
    def bt_op(mac, op):
        if not re.fullmatch(r"[0-9A-F:]{17}", mac):
            return jsonify(ok=False, error="MAC inválida"), 400
        b = body()
        if op == "connect":
            studio.bt.connect(mac, b.get("name", ""), b.get("kind", ""))
        elif op == "disconnect":
            studio.bt.disconnect(mac)
        elif op == "forget":
            studio.bt.forget(mac)
        elif op == "settings" and mac in studio.bt.saved:
            studio.bt.saved[mac].update({k: b[k] for k in ("autoconnect", "kind") if k in b})
        cfg.save()
        return ok()

    # --- controles -------------------------------------------------------
    @app.post("/api/inject")
    def inject():
        """La app Android reenvía lo que toca un controlador Bluetooth conectado al teléfono."""
        b = body()
        t = b.get("type")
        if t not in ("note_on", "note_off", "cc", "pc", "bend"):
            return jsonify(ok=False, error="tipo desconocido"), 400
        try:
            ev = {"type": t, "ch": int(b.get("ch", 0)), "num": int(b.get("num", 0)), "val": int(b.get("val", 0))}
        except (TypeError, ValueError):
            return jsonify(ok=False, error="datos no válidos"), 400
        studio.inject_midi(str(b.get("device", "teléfono")), ev, bool(b.get("play", True)))
        return ok()

    @app.get("/api/botones")
    def botones():
        return jsonify(botones=studio.buttons_live())

    @app.get("/api/apagado")
    def get_apagado():
        return jsonify(studio.power_sc.view())

    @app.post("/api/apagado")
    def set_apagado():
        b = body()
        c = cfg.data["power_shortcut"]
        if b.get("borrar"):
            c.update({"kind": "", "key": "", "device": "", "num": 0})
        else:
            kind = b.get("kind", c.get("kind", ""))
            if kind not in ("", "key", "midi"):
                return jsonify(ok=False, error="tipo desconocido"), 400
            c["kind"] = kind
            for k in ("key", "device"):
                if k in b:
                    c[k] = str(b[k])[:80]
            if "type" in b and b["type"] in ("note", "cc", "pc"):
                c["type"] = b["type"]
            for k, lo, hi in (("ch", 0, 16), ("num", 0, 127)):
                if k in b:
                    c[k] = int(num(b[k], lo, hi, int))
            if "hold_s" in b:
                c["hold_s"] = float(num(b["hold_s"], 0.5, 15, float))
        studio.apply_router()                  # la tecla MIDI elegida deja de sonar (o vuelve a sonar)
        cfg.save()
        return ok(**studio.power_sc.view())

    @app.post("/api/learn")
    def learn():
        kind = body().get("kind", "midi")
        return jsonify(result=studio.learn_wait("key" if kind == "key" else "midi"))

    @app.post("/api/mappings")
    def add_mapping():
        b = body()
        if b.get("action") not in ACTIONS:
            return jsonify(ok=False, error="acción desconocida"), 400
        if b.get("type") not in ("note", "cc", "pc"):
            return jsonify(ok=False, error="tipo inválido"), 400
        m = {"id": uuid.uuid4().hex[:8], "src": "midi", "device": b.get("device", ""),
             "type": b["type"], "ch": int(num(b.get("ch", 0), 0, 16, int)),
             "num": int(num(b.get("num", 0), 0, 127, int)), "action": b["action"],
             "arg": int(num(b.get("arg", 0), 0, 128, int))}
        cfg.data["mappings"].append(m)
        cfg.save()
        return ok(mapping=m)

    @app.delete("/api/mappings/<mid>")
    def del_mapping(mid):
        cfg.data["mappings"] = [m for m in cfg["mappings"] if m["id"] != mid]
        cfg.save()
        return ok()

    @app.post("/api/direct")
    def add_direct():
        """Tecla HID o evento MIDI → acción, solo en un modo del panel (o en todos con "*")."""
        b = body()
        act = parse_action(str(b.get("action", "")))[0]
        if act not in ACTIONS or act == "none":
            return jsonify(ok=False, error="acción desconocida"), 400
        mode = b.get("mode", "*")
        if mode not in ("*", *[k for k, _ in MODES]):
            return jsonify(ok=False, error="modo desconocido"), 400
        m = {"id": uuid.uuid4().hex[:8], "mode": mode, "action": str(b["action"]).split(":")[0],
             "arg": int(num(b.get("arg", 0), 0, 128, int))}
        if b.get("kind") == "key":
            key = str(b.get("key", ""))
            if not re.fullmatch(r"(KEY|BTN)_[A-Z0-9_]+|\d+", key):
                return jsonify(ok=False, error="tecla inválida"), 400
            m.update(kind="key", key=key, device=str(b.get("device", ""))[:80])
        elif b.get("kind") == "midi" and b.get("type") in ("note", "cc", "pc"):
            m.update(kind="midi", device=str(b.get("device", ""))[:80], type=b["type"],
                     ch=int(num(b.get("ch", 0), 0, 16, int)), num=int(num(b.get("num", 0), 0, 127, int)))
        else:
            return jsonify(ok=False, error="tipo inválido"), 400
        cfg.data["direct"] = [x for x in cfg["direct"] if not (
            x.get("kind") == m["kind"] and x.get("mode") == mode and x.get("key") == m.get("key") and
            x.get("type") == m.get("type") and x.get("num") == m.get("num") and x.get("device") == m.get("device"))]
        cfg.data["direct"].append(m)
        cfg.save()
        studio.apply_router()                     # la tecla MIDI del atajo deja de sonar en su modo
        return ok(mapping=m)

    @app.delete("/api/direct/<mid>")
    def del_direct(mid):
        cfg.data["direct"] = [m for m in cfg["direct"] if m["id"] != mid]
        cfg.save()
        studio.apply_router()
        return ok()

    @app.post("/api/hid/key")
    def hid_key():
        b = body()
        key = str(b.get("key", ""))
        if not re.fullmatch(r"(KEY|BTN)_[A-Z0-9_]+|\d+", key):
            return jsonify(ok=False, error="tecla inválida"), 400
        if b.get("action") in (None, "", "none"):
            cfg["hid"]["keys"].pop(key, None)
        elif b["action"] in ACTIONS:
            cfg["hid"]["keys"][key] = {"action": b["action"], "arg": int(num(b.get("arg", 0), 0, 128, int))}
        cfg.save()
        return ok()

    @app.post("/api/controls")
    def controls():
        b = body()
        if "combo" in b:
            c = b["combo"]
            notes = sorted({int(num(n, 0, 127, int)) for n in c.get("notes", [])})[:4]
            cfg["combo"].update(enabled=bool(c.get("enabled", True)), notes=notes,
                                hold_ms=int(num(c.get("hold_ms", 1000), 200, 5000, int)),
                                action=c.get("action") if c.get("action") in ACTIONS else "mode_toggle")
        if "gpio" in b:
            g = b["gpio"]
            cfg["gpio"].update(enabled=bool(g.get("enabled", True)), pin=int(num(g.get("pin", 17), 2, 27, int)),
                               long_ms=int(num(g.get("long_ms", 1000), 300, 5000, int)),
                               short_action=g.get("short_action") if g.get("short_action") in ACTIONS else "none",
                               long_action=g.get("long_action") if g.get("long_action") in ACTIONS else "mode_toggle")
            studio.setup_gpio()
        if "hid_enabled" in b:
            cfg["hid"]["enabled"] = bool(b["hid_enabled"])
        cfg.save()
        return ok()

    # --- panel (botones, sliders, joystick, pantalla, grabaciones) -------
    def clean_map(d):
        out = {}
        for key, act in (d or {}).items():
            key = str(key)
            if not re.fullmatch(r"[a-z0-9*]{1,8}", key):
                continue
            if isinstance(act, dict):
                out[key] = clean_map(act)
            elif parse_action(str(act))[0] in ACTIONS:
                out[key] = str(act)
        return out

    BTN_RE = r"(shift|ctrl|sustain|mode_btn|enter_btn|matrix_btn|buzzer_btn|leds_btn|screen_btn|pedal[12]|f\d{1,2}|p[ab]\d{1,2}|joy_up|joy_down|joy_left|joy_right)"
    INPUT_BUTTONS = ["shift", "ctrl"] + [f"f{i}" for i in range(1, 12)] + \
        ["joy_up", "joy_down", "joy_left", "joy_right", "sustain", "mode_btn", "enter_btn", "pedal1", "pedal2",
                     "matrix_btn", "buzzer_btn", "leds_btn", "screen_btn"]

    @app.get("/api/panel")
    def panel_get():
        pc = cfg["panel"]
        return jsonify(buttons=pc["buttons"], ctrl_buttons=pc["ctrl_buttons"], shift_map=pc["shift_map"],
                       pins=pc["pins"], metro_leds=pc["metro_leds"], buzzer=pc["buzzer"]["enabled"],
                       mode=pc["mode"], modes=MODES, sliders=cfg["sliders"], slider_targets=SLIDER_TARGETS,
                       joystick=cfg["joystick"], quantize=cfg["styles"]["quantize"],
                       enabled=pc["enabled"], hardware=pc["hardware"], inputs=cfg["inputs"],
                       display_enabled=cfg["display"]["enabled"], metro_colors=pc["leds"].get("metro_colors", []),
                       mode_pins=pc["mode_pins"], brightness=pc["leds"]["brightness"],
                       main_on=pc["leds"].get("main_on", True), matrix_on=pc["leds"].get("matrix_on", True),
                       input_buttons=INPUT_BUTTONS, reboot_needed=bool(studio.boot_reboot),
                       dac=bool(cfg["audio"].get("dac")), metro4=bool(cfg["metro4"].get("enabled")),
                       rp_buzzer=bool(cfg["rp_buzzer"].get("enabled")), keys_rot=bool(pc.get("keys_rot")))

    @app.post("/api/panel")
    def panel_set():
        b, pc = body(), cfg["panel"]
        for key in ("buttons", "ctrl_buttons"):
            if key in b:
                pc[key] = clean_map(b[key])
        if "shift_map" in b:
            pc["shift_map"] = clean_map(b["shift_map"])
        if "sliders" in b:
            cfg.data["sliders"] = {k: v for k, v in b["sliders"].items()
                                   if v in SLIDER_TARGETS and re.fullmatch(r"[A-Za-z0-9_ -]+:\d{1,3}", k)}
        if "joystick" in b:
            j = cfg["joystick"]
            for k in ("x_cc", "y_cc", "dead", "repeat_first_ms", "repeat_ms"):
                if k in b["joystick"]:
                    j[k] = int(num(b["joystick"][k], 0, 5000, int))
            for k in ("invert_x", "invert_y"):
                if k in b["joystick"]:
                    j[k] = bool(b["joystick"][k])
        if "metro_leds" in b:
            pc["metro_leds"] = 4 if int(b["metro_leds"]) == 4 else 8
            studio.leds.metro_n = pc["metro_leds"]
        if "buzzer" in b:
            pc["buzzer"]["enabled"] = studio.buzzer.enabled = bool(b["buzzer"])
        if "metro_colors" in b:
            cols = []
            for c in (b["metro_colors"] or [])[:8]:
                m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(c))
                if m:
                    h = m.group(1)
                    cols.append([int(h[i:i + 2], 16) for i in (0, 2, 4)])
            if cols:
                pc["leds"]["metro_colors"] = cols
        for k in ("main_on", "matrix_on"):
            if k in b:
                pc["leds"][k] = bool(b[k])
        if "brightness" in b:
            pc["leds"]["brightness"] = round(num(b["brightness"], 0.02, 1.0, float), 2)
        if "display_enabled" in b:
            cfg.data["display"]["enabled"] = bool(b["display_enabled"])
        if b.get("quantize") in QUANTIZE:
            cfg.data["styles"]["quantize"] = studio.style.quantize = b["quantize"]
        if "inputs" in b:
            inp = b["inputs"] or {}
            if "keys" in inp:
                cfg.data["inputs"]["keys"] = {str(k)[:40]: v for k, v in inp["keys"].items()
                                              if re.fullmatch(BTN_RE, str(v)) and re.fullmatch(r"[A-Za-z0-9_]+", str(k))}
            if "midi" in inp:
                lst = []
                for m in inp["midi"][:256]:
                    if m.get("type") in ("note", "cc", "pc") and re.fullmatch(BTN_RE, str(m.get("button"))):
                        lst.append({"device": str(m.get("device", ""))[:80], "type": m["type"],
                                    "ch": int(num(m.get("ch", 0), 0, 16, int)),
                                    "num": int(num(m.get("num", 0), 0, 127, int)), "button": m["button"]})
                cfg.data["inputs"]["midi"] = lst
        if "rp_buzzer" in b:
            cfg.data["rp_buzzer"]["enabled"] = bool(b["rp_buzzer"])
        if "metro4" in b:
            cfg.data["metro4"]["enabled"] = bool(b["metro4"])
        if "dac" in b and bool(b["dac"]) != bool(cfg["audio"].get("dac")):
            cfg.data["audio"]["dac"] = bool(b["dac"])
            reboot = studio.setup_boot_hw()
            cfg.save_now()
            return jsonify(ok=True, reboot_needed=bool(reboot))
        cfg.save_now()
        return ok()

    @app.post("/api/panel/button")
    def panel_button():
        """Pulsa un botón del panel desde la web (para probar sin soldar nada)."""
        b = body()
        name = str(b.get("name", ""))
        if not re.fullmatch(BTN_RE, name):
            return jsonify(ok=False, error="botón desconocido"), 400
        pressed = b.get("pressed")           # sin "pressed": pulsar y soltar
        if pressed is None:
            studio.virtual(name, True)
            studio.virtual(name, False)
        else:
            studio.virtual(name, bool(pressed))
        return ok()

    @app.post("/api/panel/joystick")
    def panel_joystick():
        b = body()
        if b.get("axis") in ("x", "y"):
            studio.panel.joystick(b["axis"], int(num(b.get("value", 64), 0, 127, int)))
        return ok()

    @app.get("/api/screen.png")
    def screen_png():
        return Response(studio.ui.png(), mimetype="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/recordings")
    def recordings():
        """Proyectos del Multipistas (reemplaza la lista de tomas del Grabador viejo)."""
        mp = studio.multi
        return jsonify([{"name": n, "open": n == mp.project} for n in mp.projects()])

    @app.post("/api/note")
    def note():
        """Piano en pantalla de la pestaña Mezcla: toca una nota directo en un canal."""
        b = body()
        ch = int(num(b.get("ch", 0), 0, 15, int))
        n = int(num(b.get("note", 60), 0, 127, int))
        if b.get("on", True):
            studio.synth.noteon(ch, n, int(num(b.get("vel", 100), 1, 127, int)))
        else:
            studio.synth.noteoff(ch, n)
        return ok()

    @app.post("/api/autosustain")
    def autosustain():
        b = body()
        studio.auto_sustain_set(b.get("on"), b.get("time"))
        cfg.save()
        return ok()

    @app.get("/api/net/scan")
    def net_scan():
        """Redes Wi-Fi cercanas para elegir la de tu casa (?rescan=1 vuelve a buscar)."""
        return jsonify(networks=hardware.wifi_scan(bool(request.args.get("rescan"))))

    @app.post("/api/net")
    def net():
        """Red Wi-Fi (propia o la tuya) y puerto de la web. Se aplica a los 2 segundos para que la respuesta salga."""
        b, w = body(), cfg["wifi"]
        mode = b.get("mode", w.get("mode", "ap"))
        if mode not in ("ap", "client"):
            return jsonify(ok=False, error="modo inválido"), 400
        ssid = str(b.get("ssid", w.get("client_ssid", "")))[:32]
        pw = b.get("password")
        if pw in (None, ""):
            # 0.38.1: clave vacía = la que ya tenía guardada esa red (antes, al cambiar de red se guardaba vacía)
            pw = next((n.get("password", "") for n in studio.known_networks() if n["ssid"] == ssid), "")
        pw = str(pw or "")
        if mode == "client" and not ssid:
            return jsonify(ok=False, error="Escribe el nombre (SSID) de tu red"), 400
        if pw and not 8 <= len(pw) <= 63:
            return jsonify(ok=False, error="La clave debe tener de 8 a 63 caracteres"), 400
        port = int(num(b.get("port", cfg["web"]["port"]), 1, 65535, int))
        if port != 80 and port < 1024:
            return jsonify(ok=False, error="El puerto debe ser 80 o un número entre 1024 y 65535"), 400
        changed_port = port != cfg["web"]["port"]
        w.update(mode=mode, client_ssid=ssid, client_password=pw)
        if ssid:
            studio.remember_network(ssid, pw)
        cfg.data["web"]["port"] = port
        cfg.save_now()
        if changed_port:
            threading.Timer(2.0, lambda: os._exit(0)).start()      # el servicio arranca de nuevo con el puerto nuevo
        else:
            threading.Timer(2.0, studio.apply_wifi).start()
        return jsonify(ok=True, restart=changed_port, port=port)

    @app.delete("/api/net/known/<path:ssid>")
    def net_forget(ssid):
        """0.38.1: olvidar una red guardada (no se puede olvidar la que está elegida)."""
        w = cfg.data["wifi"]
        if ssid == w.get("client_ssid"):
            return jsonify(ok=False, error="Es la red elegida: elige otra antes de olvidarla"), 400
        w["known"] = [n for n in studio.known_networks() if n["ssid"] != ssid]
        cfg.save_now()
        return ok()

    @app.post("/api/usb_app")
    def usb_app():
        """Conexión USB con la app: encender o apagar. Hay que reiniciar la RP para que el puerto USB cambie de papel."""
        cfg["usb_app"]["on"] = bool(body().get("on"))
        cfg.save_now()
        reboot = studio.setup_usb_app()
        return jsonify(ok=True, reboot=reboot)

    # --- archivos: estilos, SoundFonts, MIDI y audio (+ carpeta de la microSD) ---------------------
    from . import files as filesmod

    @app.get("/api/files")
    def files_all():
        return jsonify(kinds={k: filesmod.list_files(k) for k in filesmod.KINDS},
                       sd={"dir": filesmod.SD_DIR, "ok": filesmod.sd_available(),
                           "pending": {k: [f["name"] for f in filesmod.list_files(k, os.path.join(filesmod.SD_DIR, k))]
                                       for k in filesmod.KINDS} if os.path.isdir(filesmod.SD_DIR) else {}})

    @app.post("/api/files/<kind>")
    def files_upload(kind):
        if kind not in filesmod.KINDS:
            return jsonify(ok=False, error="tipo desconocido"), 404
        f = request.files.get("file")
        name = filesmod.clean_name(f.filename if f else "")
        if not f or not name or not filesmod.allowed(kind, name):
            return jsonify(ok=False, error="Tipo de archivo no permitido: " + ", ".join(filesmod.KINDS[kind][1])), 400
        base = filesmod.kind_dir(kind)
        os.makedirs(base, exist_ok=True)
        path = os.path.join(base, name)
        f.save(path)
        if kind == "estilos":
            try:
                from . import stylefile
                stylefile.load(path)
            except Exception as e:
                os.remove(path)
                return jsonify(ok=False, error=f"No es un estilo válido: {e}"), 400
        if kind == "audio" and name.lower().endswith(".mp3"):
            return ok(name=name, wav=filesmod.convert_mp3(name))       # el Sampler solo lee .wav
        return ok(name=name)

    @app.post("/api/files/audio/<path:name>/convert")
    def files_convert(name):
        wav = filesmod.convert_mp3(name)
        if not wav:
            return jsonify(ok=False, error="No se pudo convertir (¿falta ffmpeg?)"), 400
        return ok(wav=wav)

    @app.post("/api/files/midi/<path:name>/play")
    def files_midi_play(name):
        """Abre un .mid de la carpeta midi como proyecto del Multipistas (una pista por plato) y lo reproduce."""
        p = filesmod.path_of("midi", name)
        if not p:
            return jsonify(ok=False, error="No existe"), 404
        try:
            base = studio.multi.import_midi(p)
        except (OSError, ValueError, IndexError) as e:
            return jsonify(ok=False, error=f"No se pudo abrir ese archivo MIDI: {e}"), 400
        if studio.pmode != "recorder" and studio.mode_allowed("recorder"):
            studio.set_panel_mode("recorder")
        studio.multi.play()
        return ok(name=base)

    @app.get("/api/files/<kind>/<path:name>")
    def files_download(kind, name):
        p = filesmod.path_of(kind, name) if kind in filesmod.KINDS else None
        if not p:
            return jsonify(ok=False, error="No existe"), 404
        return send_file(p, as_attachment=True, download_name=os.path.basename(p))

    @app.delete("/api/files/<kind>/<path:name>")
    def files_delete(kind, name):
        p = filesmod.path_of(kind, name) if kind in filesmod.KINDS else None
        if not p:
            return jsonify(ok=False, error="No existe"), 404
        os.remove(p)
        return ok()

    @app.post("/api/files/sync")
    def files_sync():
        n = filesmod.sync("out" if body().get("dir") == "out" else "in")
        if n is None:
            return jsonify(ok=False, error="No encuentro la partición de arranque de la microSD"), 400
        return ok(copied=n)

    @app.get("/api/backup/groups")
    def backup_groups():
        return jsonify(groups=filesmod.backup_info())

    @app.get("/api/backup")
    def backup_download():
        """Crea el .zip con los grupos marcados (?g=config,estilos,...) y lo baja al dispositivo que lo pidió."""
        groups = [g for g in request.args.get("g", "").split(",") if g in filesmod.BACKUP_GROUPS]
        if not groups:
            return jsonify(ok=False, error="Marca al menos una casilla"), 400
        cfg.save_now()
        path = filesmod.make_backup(groups)
        resp = send_file(path, as_attachment=True, download_name=time.strftime("RP-MIDI-copia-%Y%m%d-%H%M%S.zip"))
        resp.call_on_close(lambda: os.path.exists(path) and os.remove(path))
        return resp

    def _restart_soon():
        if os.environ.get("MIDISTUDIO_NO_RESTART"):
            return
        threading.Timer(2.0, lambda: os._exit(0)).start()      # systemd lo vuelve a levantar con lo restaurado

    def _restore_path():
        """(ruta del .zip, es temporal): el .zip ya subido (?token=…)."""
        token = re.sub(r"[^a-f0-9]", "", request.args.get("token", ""))
        if token:
            return os.path.join(os.environ.get("TMPDIR") or tempfile.gettempdir(), f"restaurar-{token}.zip"), True
        return None, False

    @app.post("/api/backup/inspect")
    def backup_inspect():
        """Paso 1 de restaurar: sube el .zip y devuelve qué trae para elegir qué restaurar."""
        path, tmp = _restore_path()
        token = ""
        f = request.files.get("file")
        if f:
            token = uuid.uuid4().hex
            path = os.path.join(os.environ.get("TMPDIR") or tempfile.gettempdir(), f"restaurar-{token}.zip")
            f.save(path)
        if not path or not os.path.isfile(path):
            return jsonify(ok=False, error="No hay copia para restaurar"), 404
        try:
            found = filesmod.inspect_backup(path)
        except ValueError as e:
            if token:
                os.remove(path)
            return jsonify(ok=False, error=str(e)), 400
        return ok(token=token, groups=[{"id": g, "label": filesmod.BACKUP_GROUPS[g][0], "files": n}
                                       for g, n in found.items()])

    @app.post("/api/backup/restore")
    def backup_restore():
        """Paso 2: restaura solo los grupos elegidos (?g=a,b) del .zip subido (?token)."""
        path, tmp = _restore_path()
        if not path or not os.path.isfile(path):
            return jsonify(ok=False, error="No hay copia para restaurar"), 404
        groups = [g for g in request.args.get("g", "").split(",") if g in filesmod.BACKUP_GROUPS]
        if not groups:
            return jsonify(ok=False, error="Marca al menos una casilla"), 400
        try:
            done = filesmod.restore_backup(path, groups)
        except ValueError as e:
            return jsonify(ok=False, error=str(e)), 400
        finally:
            if tmp and os.path.exists(path):
                os.remove(path)
        _restart_soon()
        return ok(groups=done)

    @app.get("/api/monitor")
    def monitor():
        """Últimos mensajes MIDI recibidos (pantalla MIDI → Monitor)."""
        return jsonify(lines=list(studio.midi_log)[-40:])

    @app.post("/api/layer_all")
    def layer_all():
        """«Todo junto» de la Mezcla: lo que tocas suena en todos los canales activos, cada uno con su volumen."""
        b, la = body(), cfg["layer_all"]
        if "lock_vol" in b:
            cfg.data["layer_lock_vol"] = bool(b["lock_vol"])
        if "on" in b:
            la["on"] = bool(b["on"])
        if "in" in b:
            la["in"] = int(num(b["in"], 1, 16, int))
        if isinstance(b.get("chans"), list):
            la["chans"] = sorted({int(c) for c in b["chans"] if str(c).lstrip("-").isdigit() and 0 <= int(c) < 16})
        studio.synth.cmds([f"cc {i} 123 0" for i in range(16)])      # sin notas colgadas al cambiar el enrutado
        studio.apply_router()
        cfg.save()
        return ok()

    # --- presets de «Todo junto»: canales marcados, instrumentos, volumen, efectos por canal, reverb, chorus y SoundFonts
    LP_MAX = 50

    @app.get("/api/layer_presets")
    def layer_presets():
        return jsonify(presets=[p["name"] for p in cfg["layer_presets"]])

    @app.post("/api/layer_presets")
    def layer_preset_save():
        name = str(body().get("name", "")).strip()[:40]
        if not name:
            return jsonify(ok=False, error="Ponle un nombre"), 400
        snap = {"name": name, "channels": copy.deepcopy(cfg["channels"]), "chans": list(cfg["layer_all"].get("chans", [])),
                "in": cfg["layer_all"]["in"], "reverb": dict(cfg["reverb"]), "chorus": dict(cfg["chorus"])}
        lst = [p for p in cfg["layer_presets"] if p["name"] != name]
        if len(lst) >= LP_MAX:
            return jsonify(ok=False, error=f"Máximo {LP_MAX} presets: borra alguno"), 400
        lst.append(snap)
        cfg.data["layer_presets"] = sorted(lst, key=lambda p: p["name"].lower())
        cfg.save_now()
        return ok()

    @app.post("/api/layer_presets/load")
    def layer_preset_load():
        name = str(body().get("name", ""))
        p = next((p for p in cfg["layer_presets"] if p["name"] == name), None)
        if not p:
            return jsonify(ok=False, error="No existe ese preset"), 404
        for i, ch in enumerate(p["channels"][:16]):
            cfg["channels"][i].update(copy.deepcopy(ch))
        cfg["reverb"].update(p.get("reverb", {}))
        cfg["chorus"].update(p.get("chorus", {}))
        cfg["layer_all"].update(on=True, chans=list(p.get("chans", range(16))), **{"in": p.get("in", cfg["layer_all"]["in"])})
        studio.synth.cmds([f"cc {i} 123 0" for i in range(16)])
        studio.apply_all()
        cfg.save_now()
        return ok()

    @app.post("/api/layer_presets/delete")
    def layer_preset_delete():
        name = str(body().get("name", ""))
        cfg.data["layer_presets"] = [p for p in cfg["layer_presets"] if p["name"] != name]
        cfg.save_now()
        return ok()

    @app.post("/api/cc")
    def cc():
        """Control MIDI suelto desde la web (el sustain del piano virtual)."""
        b = body()
        studio.synth.cc(int(num(b.get("ch", 0), 0, 15, int)), int(num(b.get("num", 64), 0, 127, int)),
                        int(num(b.get("val", 0), 0, 127, int)))
        return ok()

    # --- presets ---------------------------------------------------------
    @app.post("/api/presets/<int:slot>/<op>")
    def preset(slot, op):
        if not 0 <= slot < 16:
            return jsonify(ok=False, error="preset inválido"), 400
        if op == "save":
            studio.save_preset(slot, str(body().get("name", ""))[:40])
        elif op == "load":
            studio.load_preset(slot)
        elif op == "delete":
            cfg["presets"][slot] = None
            cfg.save()
        return ok()


    # --- presets como archivo (microSD, bajar y subir) ---------------------
    from .config import PRESET_DIR

    def preset_file(name):
        name = re.sub(r"[^\w\- ]", "", name or "").strip()[:40]
        return name, os.path.join(PRESET_DIR, name + ".json")

    @app.get("/api/presetfiles")
    def presetfiles():
        os.makedirs(PRESET_DIR, exist_ok=True)
        names = sorted(f[:-5] for f in os.listdir(PRESET_DIR) if f.endswith(".json"))
        return jsonify(files=names, dir=PRESET_DIR)

    @app.post("/api/presets/<int:slot>/tofile")
    def preset_tofile(slot):
        if not 0 <= slot < 16 or not cfg["presets"][slot]:
            return jsonify(ok=False, error="ese preset está vacío"), 400
        name, path = preset_file(body().get("name") or cfg["presets"][slot].get("name"))
        if not name:
            return jsonify(ok=False, error="nombre inválido"), 400
        os.makedirs(PRESET_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"rpmidistudio_preset": 1, "preset": cfg["presets"][slot]}, f, ensure_ascii=False, indent=1)
        return jsonify(ok=True, name=name)

    @app.post("/api/presets/<int:slot>/fromfile")
    def preset_fromfile(slot):
        if not 0 <= slot < 16:
            return jsonify(ok=False, error="preset inválido"), 400
        name, path = preset_file(body().get("name"))
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return jsonify(ok=False, error="no se pudo leer el archivo"), 400
        return store_preset(slot, data)

    @app.post("/api/presets/<int:slot>/deletefile")
    def preset_deletefile(slot):
        name, path = preset_file(body().get("name"))
        if name and os.path.isfile(path):
            os.unlink(path)
        return ok()

    @app.get("/api/presets/<int:slot>/download")
    def preset_download(slot):
        p = cfg["presets"][slot] if 0 <= slot < 16 else None
        if not p:
            return jsonify(ok=False, error="ese preset está vacío"), 404
        name = re.sub(r"[^\w\- ]", "", p.get("name", "")).strip() or f"preset{slot + 1}"
        r = jsonify({"rpmidistudio_preset": 1, "preset": p})
        r.headers["Content-Disposition"] = f'attachment; filename="{name}.json"'
        return r

    def store_preset(slot, data):
        p = data.get("preset") if isinstance(data, dict) else None
        if not isinstance(p, dict) or not isinstance(p.get("channels"), list) or len(p["channels"]) != 16:
            return jsonify(ok=False, error="no es un preset de RP MIDI Studio"), 400
        cfg["presets"][slot] = p
        cfg.save_now()
        return ok()

    @app.post("/api/presets/<int:slot>/upload")
    def preset_upload(slot):
        if not 0 <= slot < 16:
            return jsonify(ok=False, error="preset inválido"), 400
        f = request.files.get("file")
        try:
            data = json.loads(f.read().decode("utf-8")) if f else None
        except ValueError:
            data = None
        return store_preset(slot, data)

    # --- ajustes ---------------------------------------------------------
    @app.post("/api/mode")
    def mode():
        m = body().get("mode")
        if m not in ("config", "live"):
            return jsonify(ok=False), 400
        studio.set_mode(m)
        return ok()

    @app.post("/api/settings")
    def settings():
        b = body()
        if b.get("boot_mode") in ("config", "live", "last"):
            cfg.data["boot_mode"] = b["boot_mode"]
        if "audio" in b:
            a, n = cfg["audio"], b["audio"]
            restart = False
            for k, lo, hi in (("rate", 22050, 96000), ("period", 16, 1024), ("periods", 2, 8),
                              ("polyphony", 8, 256), ("cpu_cores", 1, 4)):
                if k in n and int(n[k]) != a[k]:
                    a[k] = int(num(n[k], lo, hi, int))
                    restart = True
            if "device" in n and n["device"] != a["device"]:
                a["device"] = str(n["device"])
                restart = True
            if "card_volume" in n:
                a["card_volume"] = int(num(n["card_volume"], 0, 100, int))
                if studio.card:
                    hardware.set_card_volume(studio.card["num"], a["card_volume"])
            # 0.33.1: si la RP había subido el buffer sola (512 x 4 cuando la tarjeta no abría o se trababa), ese buffer
            # temporal se quedaba para siempre: guardar Ajustes no lo borraba y se volvía a recordar para el valor
            # nuevo. Ahora guardar el audio lo olvida y se empieza otra vez con el que elegiste.
            if restart or studio.synth.buf_override or a.get("card_buf"):
                if studio.synth.buf_override:
                    log.info("Ajustes de audio: olvido el buffer temporal %s", studio.synth.buf_override)
                studio.synth.buf_override = None
                studio.start_fails = 0
                a["card_buf"] = {}
                restart = True
            if restart:
                studio.restart_wanted = True
        if "wifi" in b:
            w, n = cfg["wifi"], b["wifi"]
            if re.fullmatch(r"[A-Z]{2}", n.get("country", "")):
                w["country"] = n["country"]
                hardware.set_country(w["country"])
            if n.get("ssid"):
                w["ssid"] = str(n["ssid"])[:32]
            if n.get("password"):
                if not 8 <= len(n["password"]) <= 63:
                    return jsonify(ok=False, error="La clave Wi-Fi debe tener de 8 a 63 caracteres"), 400
                w["password"] = n["password"]
        cfg.save_now()
        return ok()

    @app.post("/api/system/<op>")
    def system(op):
        if op == "reboot":
            hardware.power("reboot")
        elif op == "poweroff":
            hardware.power("poweroff")
        elif op == "restart-app":
            # Para aplicar cambios de hardware (pantalla, LEDs, botones): el servicio vuelve a arrancar solo
            cfg.save_now()
            threading.Timer(1.0, lambda: os._exit(0)).start()
        elif op == "restart-synth":
            studio.restart_wanted = True
        elif op == "test":
            studio.do("test_note", 1)
        return ok()

    web_modes.register(app, studio, ok, body, num)
    web_v21.register(app, studio, ok, body, num)
    return app
