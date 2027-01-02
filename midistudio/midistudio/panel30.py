"""Enlace con el panel de 30 teclas (firmware Pico v9.1, un solo USB: «RP-PANEL-30»).

El panel resuelve solo casi todo (octava, transpose, escalas, acordes, split, layer...). Con la RP habla por
el canal 16 del mismo USB MIDI:

  Panel -> RP   CC 102 = 65 / 63   volumen general + / −
                CC 103 = 127       apagado seguro (APAGAR 10 s)
                CC 104             (firmware v9.3–v9.8: modo mando Bluetooth, quitado en la 0.32.0; se ignora)
                CC 105 = 127       siguiente modo (CONFIG + tecla 6, firmware v10.3+)
                CC 106 = 0-15      canal del panel (v10.4+, al entrar a Multipistas y al cambiarlo)
                CC 107 = 127       botón METRÓNOMO en Multipistas = Clic sí/no (v10.4+)
                CC 109 = 1/2/3     botón METRÓNOMO en los demás modos (v10.7+): 1 toque = solo luces, 2 toques = luces y
                                   sonido (otra vez = solo sonido), 3 = mantenido 3 s, todo apagado. La RP contesta con
                                   pitidos: 1 solo luces, 2 luces y sonido, 3 solo sonido, largo apagado
                CC 108 = 127       un golpe de TAP TEMPO: CONFIG + METRÓNOMO (v10.5+); con 4 golpes, tempo general
                Nota (canal 16)    en Multipistas (v10.4+): número de tecla 0-29 = plato u orden (mp_teclas.py)
                Nota (canal 16)    en Estilos: número de tecla 0–29 (la RP pone el acorde de esa tecla)
                SysEx F0 7D 02 ... respaldo de acordes y memorias (respuesta a una petición)
  RP -> Panel   CC 110 = 127 / 0   Estilos «solo acordes» encendido / apagado
                CC 111 / 112       tempo (MSB / LSB, en décimas de BPM) para el arpegiador
                CC 116             modo de la RP para los LEDs de modo (v9.4+): 0 Sintetizador,
                                   1 Estilos, 2 Looper, 3 Sampler, 4 Multipistas, 5 Caja de ritmos (0.33.1: el
                                   Sintetizador con la caja de ritmos sonando)
                CC 117             grabación (0.33.1, firmware v10.3+, en los LEDs del metrónomo si no marca):
                                   0 nada, 1 listo para grabar, 2 grabando, 3 reproduciendo
                CC 114 = 1-4       tiempo del compás (0.39.0: siempre que corra el reloj; tira del metrónomo)
                CC 120             Multipistas (v10.4+): 0 normal, 1 las 18 de abajo son platos, 2 son el instrumento
                CC 121             zumbador del panel (v10.4+): 1-9 pitidos, 10 pitido largo
                CC 122 = 0-127     brillo de los 8 LEDs de abajo (v10.6+, desde la web, se ve al instante)
                CC 117 (v10.4+)    además 4 = esperando el plato (naranja), 5 = Loop en el plato elegido (morado)
                CC 115             barra de los 8 LEDs de abajo (0–100; 127 = nada): la RP la llena al recibir APAGAR
                CC 118 = 127       0.34.0, solo por el UART, cada 2 s: «lista para tocar» (FluidSynth con SoundFont y
                                   el panel conectado a él). Al empezar a llegar, los 8 LEDs de abajo parpadean en blanco.
                CC 119 = 127       0.34.0: «la RP ya se apagó» (lo manda rp-panel-apagada en el último paso del
                                   apagado): las 8 luces de arriba parpadean en rojo = ya se puede quitar la corriente
                SysEx F0 7D 01 F7  pedir respaldo · F0 7D 03 ... F7 restaurar respaldo
"""
import logging
import os
import re
import subprocess
import threading
import time

log = logging.getLogger("panel30")

PREFIX = "RP-PANEL"
CH = 15                       # canal 16
CC_VOL, CC_OFF, CC_STYLES, CC_TEMPO_MSB, CC_TEMPO_LSB = 102, 103, 110, 111, 112
CC_MANDO, CC_PROGRESO, CC_MODO = 104, 115, 116
CC_LISTA, CC_APAGADA = 118, 119
LATIDO_SEG = 2
CC_MANDO, CC_SIG_MODO, CC_PROGRESO, CC_MODO = 104, 105, 115, 116
CC_CANAL, CC_CLIC = 106, 107  # 0.36.0 (panel v10.4): canal del panel y Clic del Multipistas
CC_TAP = 108                  # 0.37.0 (panel v10.5): golpe de TAP TEMPO
CC_METRO = 109                # 0.39.0 (panel v10.7): botón METRÓNOMO: 1 toque, 2 dos toques, 3 mantenido 3 s
CC_BRILLO = 122               # 0.38.0 (panel v10.6): brillo de los 8 LEDs de abajo (0-127)
CC_GRABA = 117                # 0 nada, 1 listo para grabar, 2 grabando, 3 reproduciendo
MODO_CAJA = 5                 # CC 116 para «Caja de ritmos» (Sintetizador con la caja sonando)
MODOS_PANEL = ["synth", "styles", "looper", "sampler", "recorder"]   # orden del CC 116
SYSEX_REQ = bytes([0xF0, 0x7D, 0x01, 0xF7])


# 0.33.0: panel por UART. rp-uart-midi pasa los bytes del GPIO15 a un puerto MIDI virtual del kernel (snd-virmidi),
# que ALSA llama «Virtual Raw MIDI N-0». Se muestra y se trata como el panel (canal 16: APAGAR, volumen).
UART_NAME = "RP-PANEL-30 (UART)"


def uart_alias(client_name):
    return UART_NAME if (client_name or "").startswith("Virtual Raw MIDI") else client_name


def is_panel(devname):
    return (devname or "").upper().replace(" ", "-").startswith(PREFIX)


def find_port(listing=None):
    """Puerto rawmidi (hw:X,Y,Z) del panel en la salida de «amidi -l»."""
    if listing is None:
        try:
            listing = subprocess.run(["amidi", "-l"], capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
    for line in listing.splitlines():
        m = re.match(r"\s*IO\s+(hw:\d+,\d+(?:,\d+)?)\s+(.*)$", line)
        if m and is_panel(m.group(2).strip()):
            return m.group(1)
    return None


def tempo_cc(bpm):
    v = max(0, min(16383, int(round(float(bpm) * 10))))
    return [(CC_TEMPO_MSB, v >> 7), (CC_TEMPO_LSB, v & 127)]


def encode_nibbles(data):
    """Bytes de 8 bits a nibbles para SysEx (cada byte en dos datos de 4 bits)."""
    out = bytearray()
    for b in data:
        out += bytes([b >> 4, b & 15])
    return bytes(out)


def decode_nibbles(data):
    return bytes(((data[i] & 15) << 4) | (data[i + 1] & 15) for i in range(0, len(data) - 1, 2))


class Panel30:
    def __init__(self, studio, runner=subprocess.run):
        self.s = studio
        self.runner = runner
        self.port = None
        self.styles_on = None
        self.canal = 0                # 0.36.0: canal (1-16) que tiene elegido el panel (0 = no se sabe)

    # --- salida -------------------------------------------------------------
    UART_TTY = "/dev/serial0"

    def present(self):
        """Hay un panel conectado (por USB o por el UART)."""
        return any(is_panel(d.get("name", "")) for d in getattr(self.s, "midi_devices", []) or [])

    def uart_on(self):
        return any(d.get("name") == UART_NAME for d in getattr(self.s, "midi_devices", []) or [])

    def _send_uart(self, data):
        """0.33.0: luces y avisos al panel por el UART (GPIO14 TX, pin 8 -> GP18 de la Pico 1). rp-uart-midi ya
        dejó el puerto a 115200 en modo crudo; aquí solo se escriben los bytes."""
        try:
            fd = os.open(self.UART_TTY, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError:
            return False
        try:
            os.write(fd, data)
            return True
        except OSError:
            return False
        finally:
            os.close(fd)

    def _send(self, data):
        ok = self._send_uart(data) if self.uart_on() else False
        port = self.port or find_port()
        if not port:
            return ok
        self.port = port
        try:
            self.runner(["amidi", "-p", port, "-S", data.hex().upper()], capture_output=True, timeout=3)
            return True
        except (OSError, subprocess.TimeoutExpired):
            self.port = None
            return ok

    def cc(self, num, val):
        return self._send(bytes([0xB0 | CH, num & 127, val & 127]))

    def sync(self, force=False):
        """Avisa al panel si Estilos «solo acordes» está activo y el tempo."""
        st = self.s.cfg["styles"]
        on = self.s.pmode == "styles" and bool(st.get("chord_only", True)) and self.s.module_on("styles")
        if force or on != self.styles_on:
            if self.cc(CC_STYLES, 127 if on else 0):
                self.styles_on = on
        for num, val in tempo_cc(self.s.transport.bpm):
            self.cc(num, val)
        modo = MODOS_PANEL.index(self.s.pmode) if self.s.pmode in MODOS_PANEL else 0
        if modo == 0 and self.s.drums_mode_on():
            modo = MODO_CAJA
        if force or modo != getattr(self, "modo_sent", None):
            if self.cc(CC_MODO, modo):
                self.modo_sent = modo
        mt = getattr(self.s, "mp_teclas", None)
        if mt:
            mt.enviar_rol(force=True)               # 0.36.0: Multipistas con las teclas (CC 120)
        if force:
            self.brillo()                           # 0.38.0: brillo de los LEDs de abajo (CC 122)

    def brillo(self, valor=None):
        """0.38.0: brillo de los 8 LEDs de abajo del panel (0-127). Con valor lo guarda y lo manda al instante."""
        p = self.s.cfg.data.setdefault("panel30", {"brillo_abajo": 127})
        if valor is not None:
            p["brillo_abajo"] = max(0, min(127, int(valor)))
        return self.cc(CC_BRILLO, int(p.get("brillo_abajo", 127)))

    def lista(self):
        """0.34.0: la RP puede sonar con el panel del UART: FluidSynth corre con un SoundFont cargado y el puerto del
        panel está conectado a él."""
        synth = getattr(self.s, "synth", None)
        if not synth or not synth.running() or not getattr(synth, "sf_ids", None):
            return False
        return any(d.get("name") == UART_NAME and d.get("to_synth")
                   for d in getattr(self.s, "midi_devices", []) or [])

    def latido(self, now=None):
        """0.34.0: cada 2 s, mientras la RP esté lista, manda CC 118 por el UART. El panel parpadea en blanco cuando
        empieza a llegar (al encender la RP, o al conectar el panel con la RP ya encendida)."""
        now = time.monotonic() if now is None else now
        if now - getattr(self, "latido_t", -LATIDO_SEG) < LATIDO_SEG:
            return False
        self.latido_t = now
        if not self.lista():
            return False
        return self._send_uart(bytes([0xB0 | CH, CC_LISTA, 127]))

    def rec_state(self):
        """0.33.1: estado de grabación del Looper, el Multipistas y el Sampler para los LEDs del metrónomo del panel.
        Grabando manda sobre «listo para grabar», y este sobre «reproduciendo»."""
        s = self.s
        states = set()
        lp = getattr(s, "looper", None)
        if lp:
            for t in lp.tracks:
                states.add({"rec": 2, "over": 2, "armed": 1, "play": 3}.get(t.state, 0))
        mp = getattr(s, "multi", None)
        if mp:
            states.add({"rec": 2, "armed": 1, "count": 1}.get(mp.state, 0))
            if mp.playing:
                states.add(3)
        sp = getattr(s, "sampler", None)
        if sp:
            states.add({"rec": 2, "armed": 1}.get(sp.cap_state, 0))
            if sp.playing:
                states.add(3)
        mt = getattr(s, "mp_teclas", None)
        luz = mt.estado_luz() if mt else None       # 0.36.0: 4 = esperando el plato, 5 = Loop
        if luz:
            states.add(luz)
        for v in (2, 1, 4, 3, 5):
            if v in states:
                return v
        return 0

    def send_rec_state(self, force=False):
        v = self.rec_state()
        if force or v != getattr(self, "rec_sent", None):
            if self.cc(CC_GRABA, v):
                self.rec_sent = v

    def connected(self):
        self.port = None
        self.rec_sent = None
        self.styles_on = None
        self.modo_sent = None
        self.octava_panel()
        self.sync(force=True)

    def octava_panel(self):
        """0.36.0: Do central siempre: la primera vez que se conecta el panel desde que se encendió la RP, la
        transposición de la RP vuelve a 0 (el panel v10.4 también pone su octava y transposición en 0 al encender),
        así la tecla 1 suena como la nota 60. Después se respeta lo que se elija (CONFIG o la web) hasta apagar.
        (0.35.0 solo quitaba una vez el -12 de fábrica.)"""
        cfg = getattr(self.s, "cfg", None)
        if cfg is None or getattr(self, "do_central", False):
            return False
        self.do_central = True
        cfg.data["panel_tr_035"] = True
        if int(cfg.data.get("transpose", 0)) != 0:
            self.s.set_transpose(0)
            return True
        return False

    # --- entrada ------------------------------------------------------------
    def handle(self, ev):
        """Eventos del canal 16 del panel. Devuelve True si eran mensajes para la RP."""
        if ev.get("ch") != CH:
            if ev.get("type") == "note_on" and ev.get("val", 0) > 0:
                self.set_canal(int(ev["ch"]) + 1)   # el canal con que toca el panel
            return False
        t = ev["type"]
        if t == "cc" and ev["num"] == CC_CANAL:
            self.set_canal(int(ev["val"]) % 16 + 1)
            return True
        if t == "cc" and ev["num"] == CC_TAP and ev["val"] >= 64:
            self.s.tap_tempo(panel=True)
            return True
        if t == "cc" and ev["num"] == CC_CLIC and ev["val"] >= 64:
            if self.s.pmode == "recorder":
                self.s.mp_teclas.clic()
            return True
        if t == "cc" and ev["num"] == CC_METRO and 1 <= ev["val"] <= 3:
            # 0.39.0 (panel v10.7): METRÓNOMO fuera de Multipistas. 1 = un toque, 2 = dos toques, 3 = mantenido 3 s
            if self.s.pmode == "recorder":
                if ev["val"] == 1:
                    self.s.mp_teclas.clic()
                return True
            self.s.do({1: "metro_luces", 2: "metro_doble", 3: "metro_apagar"}[ev["val"]])
            m = self.s.cfg["metronome"]
            pit = 10 if not (m.get("luces") or m["on"]) else 2 if (m.get("luces") and m["on"]) else 1 if m.get("luces") else 3
            threading.Thread(target=self.cc, args=(121, pit), daemon=True).start()
            return True
        if t in ("note_on", "note_off") and self.s.pmode == "recorder":
            self.s.mp_teclas.tecla(int(ev["num"]), t == "note_on" and ev.get("val", 1) > 0)
            return True
        if t == "cc" and ev["num"] == CC_VOL:
            self.s.do("gain_up" if ev["val"] >= 64 else "gain_down")
            return True
        if t == "cc" and ev["num"] == CC_OFF and ev["val"] >= 64:
            from . import hardware
            log.warning("Panel: APAGAR 10 s recibido, apagando la RP")
            self.s.note("Panel: APAGAR recibido, la RP se apaga")
            # 0.31.2: barra de abajo llena (verde) = la RP recibió la orden; así se distingue de «no le llegó»
            threading.Thread(target=self.cc, args=(CC_PROGRESO, 100), daemon=True).start()
            try:
                self.s.buzzer.play("config_off")
            except Exception:
                log.exception("Zumbador")
            hardware.power("poweroff", note=self.s.note)
            return True
        if t == "cc" and ev["num"] == CC_SIG_MODO and ev["val"] >= 64:
            self.s.panel_next_mode()
            return True
        if t == "cc" and ev["num"] == CC_MANDO:
            if ev["val"] >= 1:                  # 0.32.0: el modo mando Bluetooth se quitó (solo lo musical)
                self.s.note("Panel: el modo mando se quitó en la 0.32.0; graba el firmware v9.9 del panel")
            return True
        if t == "note_on" and ev.get("val", 1) > 0:
            self.s.panel_chord(int(ev["num"]))
            return True
        return t in ("note_on", "note_off")

    def set_canal(self, ch):
        """0.36.0: el panel cambió de canal (CONFIG + tecla 17): en Multipistas el instrumento en vivo lo sigue."""
        if ch == self.canal:
            return
        self.canal = ch
        if self.s.pmode == "recorder" and self.s.multi.state == "idle":
            threading.Thread(target=self.s.apply_router, daemon=True).start()

    # --- respaldo -------------------------------------------------------------
    def backup(self, timeout=4):
        """Pide al panel sus acordes y memorias. Devuelve los bytes o None."""
        port = self.port or find_port()
        if not port:
            return None
        try:
            r = self.runner(["amidi", "-p", port, "-S", SYSEX_REQ.hex().upper(), "-d", "-t", str(timeout)],
                            capture_output=True, text=True, timeout=timeout + 3)
        except (OSError, subprocess.TimeoutExpired):
            return None
        hexes = re.findall(r"[0-9A-Fa-f]{2}", r.stdout or "")
        raw = bytes(int(h, 16) for h in hexes)
        i = raw.find(bytes([0xF0, 0x7D, 0x02]))
        j = raw.find(b"\xF7", i + 3) if i >= 0 else -1
        if i < 0 or j < 0:
            return None
        return decode_nibbles(raw[i + 3:j])

    def restore(self, data):
        return self._send(bytes([0xF0, 0x7D, 0x03]) + encode_nibbles(data) + bytes([0xF7]))
