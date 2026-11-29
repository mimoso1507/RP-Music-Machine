"""Enlace UART con las dos Pico (Pico 2 -> Pico 1 -> RP).

Cada trama: A5, destino, origen, tipo, largo, datos..., crc8 (de destino a datos). Destinos: 0 RP, 1 Pico 1, 2 Pico 2.
Las 30 teclas del panel van de la 0 (abajo a la izquierda, nota 60) a la 29. Las Pico mandan las notas ya calculadas
(escalas, acordes, octava, giro del teclado). Con ALT o CTRL las teclas no suenan: las funciones propias de la Pico
(octava, sustain, split, ranuras...) las resuelve ella y las de la RP (f1 a f11, pantallas, CONFIG / LIVE, metrónomo
visual) llegan en una trama F con la tecla y el modificador. ALT, CTRL y el pedido de apagado también llegan por aquí.
"""
import logging
import os
import select
import threading
import time

log = logging.getLogger("picolink")

SYNC = 0xA5
T_PAD, T_NOTA, T_MODS, T_COMUN, T_ORDEN, T_ESTADO, T_AVISO, T_LATIDO, T_FUN, T_GIRO = (ord(c) for c in "DNKPCTAHFR")
MAX_DATOS = 16
DEVICES = {1: "RP-PICO-A", 2: "RP-PICO-B"}
N_KEYS = 30                        # teclas del panel
AV_APAGAR = 30                     # aviso: ALT + CTRL + UNIFICAR sostenidos 5 s
BAUD_DEFAULT = 230400

# Aviso de la Pico -> (patrón del zumbador, color del LED de estado)
AVISOS = {
    1: ("click", None), 2: ("error", None),
    10: (None, (0, 255, 0)), 11: (None, (255, 0, 0)), 12: (None, (255, 255, 255)), 13: (None, (255, 255, 0)),
    14: (None, (0, 0, 255)), 15: (None, (0, 255, 255)), 16: (None, (170, 255, 195)), 17: (None, (255, 0, 255)),
    18: (None, (50, 205, 50)), 19: (None, (255, 165, 0)), 20: (None, (128, 0, 128)), 21: ("error", (255, 0, 0)),
}


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def encode(dst, src, tipo, data=b""):
    data = bytes(data)
    body = bytes([dst, src, tipo, len(data)]) + data
    return bytes([SYNC]) + body + bytes([crc8(body)])


class Parser:
    """Reensambla tramas de un flujo de bytes; descarta lo dañado."""

    def __init__(self):
        self.buf = bytearray()

    def feed(self, chunk):
        out = []
        self.buf += chunk
        while self.buf:
            if self.buf[0] != SYNC:
                del self.buf[0]
                continue
            if len(self.buf) < 5:
                break
            n = self.buf[4]
            if n > MAX_DATOS:
                del self.buf[0]
                continue
            if len(self.buf) < 6 + n:
                break
            body = bytes(self.buf[1:5 + n])
            if crc8(body) == self.buf[5 + n]:
                out.append((body[0], body[1], body[2], bytes(self.buf[5:5 + n])))
                del self.buf[:6 + n]
            else:
                del self.buf[0]
        return out


def open_serial(path, baud):
    """Abre el puerto 8N1 sin necesitar pyserial."""
    import termios
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        attrs = termios.tcgetattr(fd)
        speed = getattr(termios, f"B{baud}", None)
        attrs[0] = 0                                   # iflag
        attrs[1] = 0                                   # oflag
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0                                   # lflag
        attrs[4] = attrs[5] = speed if speed else termios.B115200
        attrs[6][termios.VMIN] = 0
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
    except Exception:
        os.close(fd)
        raise
    return fd


class PicoLink:
    def __init__(self, studio, path="/dev/serial0", baud=BAUD_DEFAULT):
        self.s = studio
        self.path = path
        self.baud = baud
        self.fd = None
        self.parser = Parser()
        self.running = False
        self.last_rx = 0.0
        self.state = {}                 # origen (1/2) -> último estado recibido
        self.frames = 0
        self.rot_cmd_t = 0.0            # cuándo se pidió el último giro desde la web

    # --- ciclo de vida --------------------------------------------------
    @property
    def alive(self):
        return time.monotonic() - self.last_rx < 3.0 and self.last_rx > 0

    def start(self):
        self.fd = open_serial(self.path, self.baud)
        self.running = True
        threading.Thread(target=self._read_loop, daemon=True, name="picolink").start()
        threading.Thread(target=self._beat_loop, daemon=True, name="picolink-beat").start()

    def stop(self):
        self.running = False
        fd, self.fd = self.fd, None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass

    def send(self, dst, tipo, data=b""):
        if self.fd is None:
            return
        try:
            os.write(self.fd, encode(dst, 0, tipo, data))
        except OSError as e:
            log.debug("UART: %s", e)

    def _beat_loop(self):
        while self.running:
            rot = 1 if self.s.cfg["panel"].get("keys_rot") else 0
            self.send(1, T_LATIDO, bytes([1, rot]))     # la Pico 1 sabe que la RP está viva (manda todo por UART) y cómo va el giro
            time.sleep(1.0)

    def _read_loop(self):
        fd = self.fd
        while self.running and fd is not None:
            try:
                r, _, _ = select.select([fd], [], [], 0.5)
                if not r:
                    continue
                chunk = os.read(fd, 256)
            except (OSError, ValueError, TypeError):
                break
            if chunk:
                self.feed(chunk)

    def feed(self, chunk):
        for dst, src, tipo, data in self.parser.feed(chunk):
            self.frames += 1
            self.last_rx = time.monotonic()
            try:
                self.handle(dst, src, tipo, data)
            except Exception:
                log.exception("Trama de la Pico no atendida")

    # --- atención de cada tipo -------------------------------------------
    def set_rot(self, on):
        """La web cambió el giro del teclado: la Pico 1 lo copia a la Pico 2."""
        self.rot_cmd_t = time.monotonic()
        self.send(1, T_GIRO, bytes([1 if on else 0]))

    def handle(self, dst, src, tipo, d):
        s = self.s
        if tipo == T_NOTA and len(d) >= 4:
            status, d1, d2 = d[1], d[2], d[3]
            ch, kind = status & 15, status & 0xF0
            if kind == 0x90 and d2 > 0:
                t = "note_on"
            elif kind in (0x80, 0x90):
                t, d2 = "note_off", 0
            elif kind == 0xB0:
                t = "cc"
            else:
                return
            s.inject_midi(DEVICES.get(src, "RP-PICO"), {"type": t, "ch": ch, "num": d1, "val": d2}, True)
        elif tipo == T_PAD and len(d) >= 2:
            g, down = d[0], bool(d[1])                  # la tecla se ilumina en la miniatura
            if g < N_KEYS:
                (s.leds.matrix_down.add if down else s.leds.matrix_down.discard)(g)
        elif tipo == T_FUN and len(d) >= 3:
            s.panel.fn_key(d[0], bool(d[1]), d[2])
        elif tipo == T_AVISO and len(d) >= 1:
            if d[0] == AV_APAGAR:
                s.panel.shutdown_request()
                return
            beep, color = AVISOS.get(d[0], (None, None))
            if beep:
                s.buzzer.play(beep)
            if color:
                s.leds.flash(0, color)
        elif tipo == T_ESTADO and len(d) >= 10:
            rot = bool(d[10]) if len(d) >= 11 else None
            self.state[src] = {"mods": d[1], "grabando": bool(d[2] & 1), "espera_canal": bool(d[2] & 2), "sustain": bool(d[2] & 4),
                               "escala": d[3], "canal": d[4], "octava": d[5] - 8, "transp": d[6] - 64, "split": d[7],
                               "union": d[8], "grabando_pad": d[9] - 1, "rot": rot}
            if src == 1:
                s.leds.link_state = d[8]
                s.panel.pico_mods(d[1])
            if rot is not None and time.monotonic() - self.rot_cmd_t > 3 and rot != bool(s.cfg["panel"].get("keys_rot")):
                s.cfg["panel"]["keys_rot"] = rot       # se giró con ALT + tecla 28: la RP lo recuerda
                s.cfg.save()

    def view(self):
        return {"alive": self.alive, "frames": self.frames, "state": {str(k): v for k, v in self.state.items()}}
