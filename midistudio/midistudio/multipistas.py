"""Multipistas (0.29.0): grabador de canciones completas con 18 platos (pistas; 9 hasta la 0.35), en lugar del
Grabador viejo.

- Cada plato es una pista MIDI (lo que tocas, con su propio instrumento) o de voz (micrófono de una tarjeta USB).
- Un toque en un plato vacío o grabado lo deja esperando (rojo intermitente): la grabación empieza sola con la
  primera nota. Un segundo toque graba de inmediato. Tocarlo mientras graba lo para.
- Al grabar suena todo lo ya grabado que no esté en MUTE (o solo lo que esté en SOLO).
- Cada toma se guarda en la microSD apenas termina; nada se borra si no lo pides. «Deshacer» devuelve la toma
  anterior del plato.
- 0.36.0: un plato en Loop se repite hasta que termina la canción (lo más largo que no está en Loop). «Copiar»
  pasa un plato grabado a uno vacío. Un plato vacío toma el instrumento del canal con que se graba (el del panel).
- Las pistas MIDI se tocan por FluidSynth (canales 48-65, uno por plato). La voz se convierte en un SoundFont de una
  sola muestra que FluidSynth toca desde el principio (como el Looper): el audio nunca sale por Python.
- Efectos de voz y masterizado se hacen después de grabar, con ffmpeg (prioridad baja).
"""
import json
import logging
import os
import shutil
import subprocess
import threading
import time
import zipfile

from .lazynp import np

from . import audioio, sf2
from .midifile import event_bytes, read_smf, safe_base, write_smf

log = logging.getLogger("multipistas")

N_PLATOS = 18
BASE_CH = 48                      # canales de FluidSynth de los platos (48-65)
MIN_FREE_MB = 80
NAMES = ["Piano", "Bajo", "Batería", "Guitarra", "Cuerdas", "Voz", "Coros", "Melodía", "Acordes", "Teclado", "Pads"]
# Cadena de efectos de ffmpeg por estilo de voz (después de grabar)
FX = {
    "ninguno": "",
    "natural": "highpass=f=80,afftdn=nf=-25,acompressor=threshold=-18dB:ratio=3:attack=10:release=150:makeup=2,"
               "alimiter=limit=0.9",
    "calida": "highpass=f=70,afftdn=nf=-25,equalizer=f=220:t=q:w=1:g=3,equalizer=f=6500:t=q:w=1:g=-2,"
              "acompressor=threshold=-20dB:ratio=3:attack=12:release=180:makeup=2,alimiter=limit=0.9",
    "radio": "highpass=f=160,lowpass=f=7500,afftdn=nf=-25,equalizer=f=3000:t=q:w=1:g=4,"
             "acompressor=threshold=-22dB:ratio=6:attack=5:release=120:makeup=3,alimiter=limit=0.9",
    "sala": "highpass=f=80,afftdn=nf=-25,acompressor=threshold=-18dB:ratio=3:attack=10:release=150:makeup=2,"
            "aecho=0.8:0.85:55|95:0.25|0.18,alimiter=limit=0.9",
}
FX_NAMES = {"ninguno": "Sin efecto", "natural": "Natural", "calida": "Cálida", "radio": "Radio", "sala": "Sala"}
MASTER = "acompressor=threshold=-16dB:ratio=2.5:attack=20:release=250:makeup=1.5,alimiter=limit=0.95"


class Plato:
    def __init__(self, i):
        self.i = i
        self.name = ""
        self.kind = None              # None (vacío), "midi" o "voz"
        self.sf = ""                  # SoundFont ("" = el de fábrica)
        self.bank = 0
        self.prog = 0
        self.vol = 100
        self.pan = 64
        self.mute = False
        self.solo = False
        self.fx = "natural"
        self.events = []              # [(segundos, bytes)] sin canal (canal 0)
        self.length = 0.0             # segundos
        self.audio = None             # voz: numpy (en memoria solo mientras hace falta)
        self.has_undo = False
        self.want = "midi"            # tipo que tendrá cuando se grabe (si está vacío)
        self.loop = False             # 0.36.0: se repite hasta que termina la canción
        self.src_ch = 0               # 0.36.0: canal (1-16) con que se grabó
        self.sound_set = False        # 0.36.0: el instrumento se eligió a mano (no se copia el del canal)

    @property
    def ch(self):
        return BASE_CH + self.i

    @property
    def drums(self):
        return self.bank == 128

    @property
    def empty(self):
        return self.kind is None

    def label(self):
        return self.name or (f"Plato {self.i + 1}")

    KEYS = ("name", "kind", "want", "sf", "bank", "prog", "vol", "pan", "mute", "solo", "fx", "length", "loop",
            "src_ch", "sound_set")

    def meta(self):
        return {k: getattr(self, k) for k in self.KEYS}

    def load_meta(self, d):
        if "sound_set" not in d:                # proyecto de antes de la 0.36: un instrumento distinto del de fábrica
            d = dict(d, sound_set=bool(d.get("sf") or d.get("bank") or d.get("prog")))   # se eligió a mano
        for k, v in d.items():
            if k in self.KEYS:
                setattr(self, k, v)


class Multipistas:
    def __init__(self, root, synth, transport):
        self.root = root
        self.synth = synth
        self.transport = transport
        self.lock = threading.RLock()
        self.platos = [Plato(i) for i in range(N_PLATOS)]
        self.project = ""
        self.bpm = 100.0
        self.count_in = 0             # compases de cuenta previa al grabar sin esperar la primera nota
        self.click = True             # clic audible mientras graba
        self.monitor = False          # escuchar la voz en vivo por los audífonos de la tarjeta del micrófono
        self.state = "idle"           # idle | armed (espera la primera nota) | count | rec
        self.rec_i = None
        self.sel = 0
        self.playing = False
        self.pos = 0.0                # posición en pausa (s)
        self.t0 = 0.0                 # time.monotonic() del segundo 0 de la canción mientras suena
        self.gen = 0
        self.warning = ""
        self.export_state = ""
        self.export_files = []
        self._new_events = []
        self._rec_from = 0.0
        self._loop_proc = None
        self.capture = None
        # Ganchos que pone el estudio
        self.sf_path = lambda name: name
        self.transpose = lambda: 0
        self.channel_sound = lambda: None   # 0.36.0: (canal 1-16, sf, banco, programa) con que se va a grabar
        self.get_capture = lambda: None
        self.capture_latency = lambda: 0.0
        self.on_state = lambda: None
        self.on_play = lambda playing: None
        self.mic_card = lambda: None
        self.out_card = lambda: None
        # Compatibilidad con lo que usaba el Grabador viejo
        self.pre = []
        self.audio_in = False
        self.last_file = None

    # --- compatibilidad ---------------------------------------------------------------------
    @property
    def active(self):
        return self.state != "idle"

    @property
    def dir(self):
        return self.project_dir()

    def tap(self, data):                     # la salida de los estilos ya no se graba aparte
        return None

    def elapsed(self):
        return self.position() if self.state == "rec" else 0.0

    # --- carpetas y proyectos -----------------------------------------------------------------
    def project_dir(self, name=None):
        return os.path.join(self.root, safe_base(name or self.project or "Cancion 1"))

    def projects(self):
        try:
            names = [n for n in os.listdir(self.root) if os.path.isfile(os.path.join(self.root, n, "proyecto.json"))]
        except OSError:
            names = []
        return sorted(names, key=str.lower)

    def open(self, name=None):
        """Abre un proyecto (o el primero, o uno nuevo «Cancion 1»)."""
        self.stop()
        names = self.projects()
        name = safe_base(name) if name else (names[0] if names else "Cancion 1")
        with self.lock:
            self.project = name
            self.platos = [Plato(i) for i in range(N_PLATOS)]
            self.pos = 0.0
            d = self.project_dir()
            try:
                with open(os.path.join(d, "proyecto.json")) as f:
                    meta = json.load(f)
            except (OSError, ValueError):
                meta = {}
            self.bpm = float(meta.get("bpm", self.bpm))
            self.count_in = int(meta.get("count_in", self.count_in))
            self.click = bool(meta.get("click", self.click))
            self.monitor = bool(meta.get("monitor", self.monitor))
            for p, m in zip(self.platos, meta.get("platos", [])):
                p.load_meta(m)
                if p.kind == "midi":
                    p.events = self._read_events(p.i)
                p.has_undo = os.path.exists(self._file(p.i, "anterior.json"))
            if not meta:
                self.save_meta()
        self.apply_instruments()
        self.on_state()
        return self.project

    def new_project(self, name=""):
        names = self.projects()
        if not name:
            n = len(names) + 1
            while f"Cancion {n}" in names:
                n += 1
            name = f"Cancion {n}"
        name = safe_base(name)
        if name in names:
            raise ValueError("Ya hay un proyecto con ese nombre")
        os.makedirs(self.project_dir(name), exist_ok=True)
        self.stop()
        with self.lock:
            self.project = name
            self.platos = [Plato(i) for i in range(N_PLATOS)]
            self.pos = 0.0
            self.save_meta()
        self.apply_instruments()
        self.on_state()
        return name

    def rename_project(self, new):
        new = safe_base(new)
        if not new or new in self.projects():
            raise ValueError("Nombre no válido o repetido")
        self.stop()
        os.rename(self.project_dir(), self.project_dir(new))
        self.project = new
        self.on_state()
        return new

    def delete_project(self, name):
        """Borra un proyecto completo (solo si lo pides desde la web o la pantallita, con confirmación)."""
        name = safe_base(name)
        if name == self.project:
            self.stop()
        shutil.rmtree(self.project_dir(name), ignore_errors=True)
        if name == self.project:
            self.open()
        self.on_state()

    def step_project(self, delta):
        names = self.projects()
        if not names:
            return self.open()
        i = names.index(self.project) if self.project in names else -1
        return self.open(names[(i + delta) % len(names)])

    def _file(self, i, suffix):
        return os.path.join(self.project_dir(), f"p{i + 1}.{suffix}")

    def save_meta(self):
        d = self.project_dir()
        os.makedirs(d, exist_ok=True)
        meta = {"bpm": self.bpm, "count_in": self.count_in, "click": self.click, "monitor": self.monitor,
                "platos": [p.meta() for p in self.platos], "guardado": time.strftime("%Y-%m-%d %H:%M:%S")}
        tmp = os.path.join(d, "proyecto.json.tmp")
        with open(tmp, "w") as f:
            json.dump(meta, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())                # que sobreviva a un apagón
        os.replace(tmp, os.path.join(d, "proyecto.json"))

    def _write_events(self, i, events, suffix="json"):
        path = self._file(i, suffix)
        with open(path + ".tmp", "w") as f:
            json.dump([[round(t, 4), list(d)] for t, d in events], f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + ".tmp", path)

    def _read_events(self, i, suffix="json"):
        try:
            with open(self._file(i, suffix)) as f:
                return [(float(t), bytes(d)) for t, d in json.load(f)]
        except (OSError, ValueError, TypeError):
            return []

    # --- instrumentos y mezcla -----------------------------------------------------------------
    def apply_instruments(self):
        """Instrumento, volumen y paneo de cada plato en FluidSynth (también después de reiniciar el sonido)."""
        if not self.synth.running():
            return
        for p in self.platos:
            if p.kind != "voz":
                try:
                    self.synth.select(p.ch, self.sf_path(p.sf), p.bank, p.prog)
                except Exception:
                    log.exception("No se pudo poner el instrumento del plato %d", p.i + 1)
        self.apply_mix()

    def audible(self, p):
        if p.mute:
            return False
        if any(q.solo for q in self.platos):
            return p.solo
        return True

    def apply_mix(self):
        if not self.synth.running():
            return
        lines = []
        for p in self.platos:
            lines += [f"cc {p.ch} 7 {int(p.vol) if self.audible(p) else 0}", f"cc {p.ch} 10 {int(p.pan)}"]
        self.synth.send(lines)

    def set_plato(self, i, **kw):
        with self.lock:
            p = self.platos[i]
            for k in ("name", "sf", "bank", "prog", "vol", "pan", "mute", "solo", "fx", "loop"):
                if k in kw and kw[k] is not None:
                    setattr(p, k, kw[k])
            if any(kw.get(k) is not None for k in ("sf", "bank", "prog")):
                p.sound_set = True           # elegido a mano: ya no se copia el del canal al grabar
            if kw.get("kind") in ("midi", "voz") and p.empty:
                p.want = kw["kind"]          # el tipo se elige mientras el plato está vacío
            self.save_meta()
        if any(k in kw for k in ("sf", "bank", "prog")):
            self.apply_instruments()
        else:
            self.apply_mix()
        if "fx" in kw and self.platos[i].kind == "voz":
            threading.Thread(target=self.apply_fx, args=(i,), daemon=True, name="fx-voz").start()
        self.on_state()

    def want_kind(self, i):
        p = self.platos[i]
        return p.kind or p.want

    def toggle(self, i, what):
        p = self.platos[i]
        setattr(p, what, not getattr(p, what))
        self.save_meta()
        self.apply_mix()
        self.on_state()

    # --- tiempo ----------------------------------------------------------------------------------
    def position(self):
        if self.playing or self.state == "rec":
            return max(0.0, time.monotonic() - self.t0)
        return self.pos

    def length(self):
        """Largo de la canción: lo más largo que no está en Loop (si todo está en Loop, el Loop más largo)."""
        fijos = [p.length for p in self.platos if not p.empty and not self.loops(p)]
        return max(fijos or [p.length for p in self.platos if not p.empty] or [0.0])

    @staticmethod
    def loops(p):
        return bool(p.loop) and p.kind == "midi" and p.length > 0.05

    def set_bpm(self, bpm):
        self.bpm = max(30.0, min(300.0, float(bpm)))
        self.save_meta()
        if self.playing or self.state == "rec":
            self.transport.bpm = self.bpm
        self.on_state()

    # --- plato: tocar ---------------------------------------------------------------------------
    def tap_plato(self, i):
        """Un toque: esperar la primera nota (sync). Otro toque: grabar ya. Tocar el que graba: parar."""
        with self.lock:
            if self.state == "rec":
                if i == self.rec_i:
                    self.stop_rec()
                return self.state
            if self.state in ("armed", "count") and i == self.rec_i:
                if self.state == "armed":
                    self.record_now()
                return self.state
            if self.state != "idle":
                self.disarm()
            self.sel = i
            self.arm(i)
            return self.state

    def arm(self, i):
        if not self.project:
            self.project = "Cancion 1"
        try:
            os.makedirs(self.project_dir(), exist_ok=True)
        except OSError as e:
            self.warning = f"No se puede escribir en la microSD: {e}"
            self.on_state()
            return False
        free = shutil.disk_usage(self.root if os.path.isdir(self.root) else "/").free
        if free < MIN_FREE_MB * 2 ** 20:
            self.warning = "Poco espacio en la microSD"
            self.on_state()
            return False
        self.warning = ""
        self.stop_play()
        self.rec_i = i
        self.state = "armed"
        self._take_channel_sound(i)
        if self.want_kind(i) == "voz":
            cap = self.get_capture()
            if cap is None:
                self.warning = "No hay micrófono (tarjeta USB con entrada)"
                self.state, self.rec_i = "idle", None
                self.on_state()
                return False
            if not cap.running:
                cap.start()
            self._monitor(True)
        self.on_state()
        return True

    def _take_channel_sound(self, i):
        """0.36.0: un plato vacío MIDI suena (y queda) con el instrumento del canal con que se graba, por ejemplo la
        batería del canal 10 del panel. Si el instrumento se eligió a mano, se respeta."""
        p = self.platos[i]
        if self.want_kind(i) != "midi":
            return
        try:
            cs = self.channel_sound()
        except Exception:
            cs = None
        if not cs:
            return
        ch, sf, bank, prog = cs
        p.src_ch = int(ch)
        if p.empty and not p.sound_set:
            p.sf, p.bank, p.prog = sf or "", int(bank), int(prog)
            self.apply_instruments()

    def copy_plato(self, src, dst):
        """0.36.0: copia un plato grabado a un plato vacío (nunca pisa uno lleno). Devuelve True si copió."""
        if src == dst or not (0 <= src < N_PLATOS and 0 <= dst < N_PLATOS):
            return False
        with self.lock:
            a, b = self.platos[src], self.platos[dst]
            if a.empty or not b.empty or self.state != "idle":
                return False
            self._backup(dst)
            q = Plato(dst)
            q.load_meta(a.meta())
            q.mute = q.solo = False
            q.name = a.name
            if a.kind == "midi":
                q.events = list(a.events)
                self._write_events(dst, q.events)
            else:
                for suf in ("wav", "fx.wav"):
                    if os.path.exists(self._file(src, suf)):
                        shutil.copyfile(self._file(src, suf), self._file(dst, suf))
            q.has_undo = True
            self.platos[dst] = q
            self.save_meta()
        self.apply_instruments()
        self.on_state()
        return True

    def disarm(self):
        with self.lock:
            if self.state in ("armed", "count"):
                self.state, self.rec_i = "idle", None
                self.gen += 1
                self._monitor(False)
                self._stop_transport()
        self.on_state()

    def record_now(self):
        """Segundo toque: grabar sin esperar la primera nota (con cuenta previa si está puesta)."""
        with self.lock:
            if self.state != "armed":
                return
            if self.count_in:
                self.state = "count"
                beats = int(self.count_in) * 4
                spb = 60.0 / self.bpm
                start = time.monotonic() + 0.05
                self.gen += 1
                gen = self.gen
                for k in range(beats):
                    threading.Timer(start - time.monotonic() + k * spb, self._click_now,
                                    args=(gen, k % 4 == 0)).start()
                threading.Timer(start - time.monotonic() + beats * spb, self._begin_if, args=(gen,)).start()
                self._start_transport(-beats * 1.0, at=start)
                self.on_state()
            else:
                self._begin(time.monotonic())

    def _click_now(self, gen, accent):
        if gen == self.gen and self.state == "count":
            self.synth.send(f"noteon 9 {76 if accent else 77} 110")

    def _begin_if(self, gen):
        with self.lock:
            if gen == self.gen and self.state == "count":
                self._begin(time.monotonic(), keep_transport=True)

    def note_in(self, ev):
        """Eventos del teclado: el primero arranca la grabación en espera; durante la grabación se guardan."""
        t = ev.get("type")
        if t not in ("note_on", "note_off", "cc", "bend"):
            return
        with self.lock:
            if self.state == "armed" and t == "note_on" and ev.get("val", 0) > 0 and self.want_kind(self.rec_i) == "midi":
                self._begin(time.monotonic())
            if self.state != "rec" or self.want_kind(self.rec_i) != "midi":
                return
            p = self.platos[self.rec_i]
            e = dict(ev, ch=0)
            if t in ("note_on", "note_off") and not p.drums:
                e["num"] = max(0, min(127, ev["num"] + int(self.transpose())))
            data = event_bytes(e)
            if data:
                self._new_events.append((time.monotonic() - self.t0, data))

    def _begin(self, now, keep_transport=False):
        i = self.rec_i
        self.state = "rec"
        self._rec_from = self.pos
        self.t0 = now - self.pos
        self._new_events = []
        if self.want_kind(i) == "voz":
            cap = self.get_capture()
            if cap is not None:
                if not cap.running:
                    cap.start()
                self._cap_t0 = cap.begin()
        self._play_others(exclude=i, start=now)
        if not keep_transport:
            self._start_transport(self.pos * self.bpm / 60.0, at=now)
        self.on_state()

    def stop_rec(self):
        """Termina la toma, la guarda en la microSD y deja todo listo para escucharla."""
        with self.lock:
            if self.state != "rec":
                self.disarm()
                return None
            i = self.rec_i
            end = time.monotonic()
            p = self.platos[i]
            kind = self.want_kind(i)
            self.state, self.rec_i = "idle", None
            self.gen += 1
            self._monitor(False)
        self._all_off()
        self._stop_transport()
        saved = False
        if kind == "midi":
            evs = self._new_events
            self._new_events = []
            if any((d[0] & 0xF0) == 0x90 for _, d in evs):
                self._backup(i)
                # cierra notas que quedaron apretadas
                held = {}
                for t, d in evs:
                    if d[0] & 0xF0 == 0x90 and d[2] > 0:
                        held[d[1]] = t
                    elif d[0] & 0xF0 == 0x80 or (d[0] & 0xF0 == 0x90 and d[2] == 0):
                        held.pop(d[1], None)
                last = end - self.t0
                evs += [(last, bytes([0x80, n, 0])) for n in held]
                p.events = sorted(evs, key=lambda e: e[0])
                p.kind = "midi"
                p.length = last
                self._write_events(i, p.events)
                saved = True
        else:
            cap = self.get_capture()
            if cap is not None and cap.recording:
                data, t_start = cap.end()
                if len(data):
                    self._backup(i)
                    off = int(round((t_start - self.t0) * audioio.RATE))
                    if off > 0:
                        pad = (off,) + data.shape[1:]
                        data = np.concatenate([np.zeros(pad, dtype=data.dtype), data])
                    elif off < 0:
                        data = data[-off:]
                    audioio.write_wav(self._file(i, "wav"), data)
                    p.kind = "voz"
                    p.length = len(data) / audioio.RATE
                    saved = True
                    threading.Thread(target=self.apply_fx, args=(i,), daemon=True, name="fx-voz").start()
        self.pos = 0.0
        if saved:
            p.has_undo = os.path.exists(self._file(i, "anterior.json"))
            self.save_meta()
            self.last_file = self.project
        self.on_state()
        return saved

    def _backup(self, i):
        """Guarda la toma anterior del plato para «Deshacer»."""
        p = self.platos[i]
        if p.empty:
            for suf in ("anterior.json", "anterior.wav"):
                try:
                    os.remove(self._file(i, suf))
                except OSError:
                    pass
            with open(self._file(i, "anterior.json"), "w") as f:
                json.dump({"vacio": True}, f)
            return
        with open(self._file(i, "anterior.json"), "w") as f:
            json.dump({"meta": p.meta()}, f)
        if p.kind == "midi":
            self._write_events(i, p.events, "anterior.ev")
        elif os.path.exists(self._file(i, "wav")):
            shutil.copyfile(self._file(i, "wav"), self._file(i, "anterior.wav"))

    def undo(self, i=None):
        """Devuelve la toma anterior del plato (la que había antes de la última grabación)."""
        i = self.sel if i is None else i
        path = self._file(i, "anterior.json")
        try:
            with open(path) as f:
                prev = json.load(f)
        except (OSError, ValueError):
            return False
        self.stop()
        with self.lock:
            p = Plato(i)
            if not prev.get("vacio"):
                p.load_meta(prev.get("meta", {}))
                if p.kind == "midi":
                    p.events = self._read_events(i, "anterior.ev")
                    self._write_events(i, p.events)
                elif os.path.exists(self._file(i, "anterior.wav")):
                    os.replace(self._file(i, "anterior.wav"), self._file(i, "wav"))
            else:
                for suf in ("json", "wav", "fx.wav", "sf2"):
                    try:
                        os.remove(self._file(i, suf))
                    except OSError:
                        pass
            for suf in ("anterior.json", "anterior.ev"):
                try:
                    os.remove(self._file(i, suf))
                except OSError:
                    pass
            self.platos[i] = p
            self.save_meta()
        if p.kind == "voz":
            self.apply_fx(i)
        self.apply_instruments()
        self.on_state()
        return True

    def clear_plato(self, i):
        """Vacía un plato (con «Deshacer» se recupera)."""
        self.stop()
        with self.lock:
            self._backup(i)
            p = self.platos[i]
            keep = {k: getattr(p, k) for k in ("name", "sf", "bank", "prog", "vol", "pan", "fx", "want")}
            self.platos[i] = Plato(i)
            for k, v in keep.items():
                setattr(self.platos[i], k, v)
            self.platos[i].has_undo = True
            for suf in ("json", "wav", "fx.wav", "sf2"):
                try:
                    os.remove(self._file(i, suf))
                except OSError:
                    pass
            self.save_meta()
        self.on_state()

    # --- reproducir ----------------------------------------------------------------------------
    def play(self):
        with self.lock:
            if self.state != "idle" or self.playing:
                return
            if self.pos >= self.length():
                self.pos = 0.0
            now = time.monotonic() + 0.05
            self.t0 = now - self.pos
            self.playing = True
            self._play_others(exclude=None, start=now)
            self._start_transport(self.pos * self.bpm / 60.0, at=now)
        self.on_play(True)
        self.on_state()

    def pause(self):
        with self.lock:
            if not self.playing:
                return
            self.pos = self.position()
            self.playing = False
            self.gen += 1
        self._all_off()
        self._stop_transport()
        self.on_play(False)
        self.on_state()

    def play_pause(self):
        self.pause() if self.playing else self.play()

    def stop_play(self):
        with self.lock:
            was = self.playing
            self.playing = False
            self.gen += 1
            self.pos = 0.0
        self._all_off()
        if was:
            self._stop_transport()
            self.on_play(False)

    def stop(self):
        """Stop general: para la grabación (guardándola), la espera y la reproducción, y vuelve al principio."""
        if self.state == "rec":
            self.stop_rec()
        elif self.state != "idle":
            self.disarm()
        self.stop_play()
        self.on_state()

    def _looped(self, p, end):
        """Eventos de un plato en Loop repetidos hasta «end» segundos (cada vuelta cierra sus notas)."""
        L = p.length
        out, r = [], 0
        while r * L < end and r < 2000:
            base = r * L
            held = set()
            for t, d in p.events:
                tt = base + t
                if tt >= end:
                    break
                out.append((tt, d))
                if d[0] & 0xF0 == 0x90 and d[2] > 0:
                    held.add(d[1])
                elif d[0] & 0xF0 == 0x80 or d[0] & 0xF0 == 0x90:
                    held.discard(d[1])
            cut = min(base + L, end) - 0.002
            out += [(cut, bytes([0x80, n, 0])) for n in held]
            r += 1
        return out

    def _play_others(self, exclude, start):
        gen = self.gen
        pos = self.pos
        evs = []
        song = self.length()
        if self.state != "idle":                 # grabando: los Loops siguen sin fin hasta que pares
            song = max(song, 3600.0)
        for p in self.platos:
            if p.i == exclude or p.empty:
                continue
            if p.kind == "midi" and self.loops(p):
                evs += [(t, p.ch, d) for t, d in self._looped(p, song) if t >= pos]
            elif p.kind == "midi":
                evs += [(t, p.ch, d) for t, d in p.events if t >= pos]
            elif p.kind == "voz":
                threading.Thread(target=self._start_voice, args=(p, pos, start, gen), daemon=True,
                                 name="voz").start()
        evs.sort(key=lambda e: e[0])
        self.apply_mix()
        threading.Thread(target=self._run_midi, args=(evs, gen), daemon=True, name="mp-play").start()

    def _run_midi(self, evs, gen):
        k = 0
        end = self.length()
        while gen == self.gen:
            now = time.monotonic() - self.t0
            lines = []
            while k < len(evs) and evs[k][0] <= now:
                _, ch, d = evs[k]
                lines.append(_cmd(ch, d))
                k += 1
            if lines:
                self.synth.send([x for x in lines if x])
            if k >= len(evs):
                if self.playing and self.state == "idle" and now > end + 0.5:
                    threading.Thread(target=self._auto_end, args=(gen,), daemon=True).start()
                    return
                time.sleep(0.05)
                continue
            time.sleep(min(0.01, max(0.0, evs[k][0] - now)))

    def _auto_end(self, gen):
        if gen == self.gen and self.playing:
            self.stop_play()
            self.on_state()

    def _start_voice(self, p, pos, start, gen):
        path = self._voice_sf2(p, pos)
        if not path or gen != self.gen:
            return
        try:
            sfid = self.synth.load_sf(path)
        except Exception:
            sfid = None
        if sfid is None:
            return
        delay = start - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        if gen != self.gen:
            return
        self.synth.send([f"select {p.ch} {sfid} 0 0", f"cc {p.ch} 7 {int(p.vol) if self.audible(p) else 0}",
                         f"cc {p.ch} 10 {int(p.pan)}", f"noteon {p.ch} 60 127"])

    def _voice_wav(self, p):
        fx = self._file(p.i, "fx.wav")
        return fx if p.fx != "ninguno" and os.path.exists(fx) else self._file(p.i, "wav")

    def _voice_sf2(self, p, pos):
        """SoundFont con la voz (desde «pos» segundos). El de pos=0 se guarda; los demás son temporales."""
        src = self._voice_wav(p)
        if not os.path.exists(src):
            return None
        cache = self._file(p.i, "sf2")
        if pos <= 0.01 and os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(src):
            return cache
        try:
            data, rate = audioio.read_wav(src)
        except (OSError, ValueError):
            return None
        a = data[int(pos * rate):]
        if not len(a):
            return None
        if a.ndim == 2:
            zones = [dict(name="L", data=a[:, 0], pan=-500), dict(name="R", data=a[:, 1], pan=500)]
        else:
            zones = [dict(name="M", data=a)]
        for z in zones:
            z.update(rate=rate, root=60, loop=None, attack=0.002, release=0.05)
        out = cache if pos <= 0.01 else os.path.join(self.project_dir(), f".p{p.i + 1}-desde.sf2")
        try:
            self.synth.unload_sf(out)
        except Exception:
            pass
        sf2.build_sf2(out, [{"name": f"Voz{p.i + 1}", "program": 0, "zones": zones}])
        return out

    def _all_off(self):
        lines = []
        for p in self.platos:
            lines += [f"cc {p.ch} 64 0", f"cc {p.ch} 123 0", f"noteoff {p.ch} 60"]
        try:
            self.synth.send(lines)
        except Exception:
            pass

    # --- metrónomo (LEDs y clic) ---------------------------------------------------------------
    def _start_transport(self, beat, at=None):
        tr = self.transport
        tr.stop()
        tr.bpm = self.bpm
        tr.start(beat)
        if at is not None:                                  # alinea el pulso con el segundo 0 de la canción
            with tr.cv:
                tr.anchor_t = at
                tr.anchor_b = beat
                tr.next_sub = int(-(-beat * 2 // 1))

    def _stop_transport(self):
        if not self.playing and self.state not in ("rec", "count"):
            self.transport.stop()

    def tick(self, pos, bar_start):
        """Clic audible en cada tiempo mientras graba (lo llama el transporte en cada corchea)."""
        if self.click and self.state == "rec" and pos % 2 == 0:
            self.synth.send(f"noteon 9 {76 if bar_start else 77} 100")

    # --- monitoreo de la voz ---------------------------------------------------------------------
    def _monitor(self, on):
        """Escuchar el micrófono en vivo por los audífonos de su misma tarjeta USB (sin pasar por Python)."""
        if self._loop_proc:
            try:
                self._loop_proc.terminate()
            except OSError:
                pass
            self._loop_proc = None
        if not (on and self.monitor):
            return
        mic, out = self.mic_card(), self.out_card()
        if not mic:
            return
        if out and out.get("id") == mic.get("id"):
            self.warning = "El micrófono y la salida son la misma tarjeta: usa el monitoreo de tu tarjeta"
            return
        dev = f"plughw:CARD={mic['id']},DEV=0"
        try:
            self._loop_proc = subprocess.Popen(["alsaloop", "-C", dev, "-P", dev, "-t", "20000", "-S", "0"],
                                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            self.warning = f"Sin monitoreo: {e}"

    # --- efectos de voz y masterizado ------------------------------------------------------------
    def apply_fx(self, i):
        p = self.platos[i]
        src = self._file(i, "wav")
        dst = self._file(i, "fx.wav")
        if p.kind != "voz" or not os.path.exists(src):
            return False
        chain = FX.get(p.fx, "")
        if not chain:
            try:
                os.remove(dst)
            except OSError:
                pass
            return True
        ok = _ffmpeg(["-i", src, "-af", chain, "-ar", str(audioio.RATE), dst])
        if not ok:
            self.warning = "No se pudo aplicar el efecto (falta ffmpeg)"
        self.on_state()
        return ok

    def export(self, what="todo", render_offline=None, sf_paths=None):
        """Exporta el proyecto: MIDI de todas las pistas, WAV de cada plato, la mezcla masterizada (WAV y MP3) y un
        ZIP con todo. Corre en segundo plano; el estado se ve en export_state."""
        with self.lock:
            if self.export_state.startswith("Exportando"):
                return False
            self.export_state = "Exportando…"
        threading.Thread(target=self._export, args=(what, render_offline), daemon=True, name="exportar").start()
        return True

    def _export(self, what, render_offline):
        from . import synth as synthmod
        render_offline = render_offline or synthmod.render_offline
        out = os.path.join(self.project_dir(), "exportado")
        os.makedirs(out, exist_ok=True)
        base = safe_base(self.project)
        files = []
        try:
            # MIDI con todas las pistas MIDI (canal = plato; la batería en el 10)
            tracks = []
            for n, p in enumerate(x for x in self.platos if x.kind == "midi"):
                ch = 9 if p.drums else (n if n < 9 else n + 1)
                tracks.append((p.label(), self._smf_events(p, ch)))
            if tracks:
                mid = os.path.join(out, base + ".mid")
                write_smf(mid, tracks, bpm=self.bpm)
                files.append(mid)
            if what == "midi":
                return
            # Cada plato a WAV
            stems = []
            for p in self.platos:
                if p.empty or not self.audible(p):
                    continue
                self.export_state = f"Exportando: plato {p.i + 1}…"
                self.on_state()
                wav = os.path.join(out, f"{base} - {p.i + 1} {safe_base(p.label())}.wav")
                if p.kind == "midi":
                    tmp = os.path.join(out, f".p{p.i + 1}.mid")
                    write_smf(tmp, [(p.label(), self._smf_events(p, 9 if p.drums else 0))], bpm=self.bpm)
                    if render_offline([self.sf_path(p.sf)], tmp, wav):
                        stems.append((p, wav))
                    os.remove(tmp)
                else:
                    src = self._voice_wav(p)
                    if os.path.exists(src):
                        shutil.copyfile(src, wav)
                        stems.append((p, wav))
            files += [w for _, w in stems]
            # Mezcla masterizada
            if stems:
                self.export_state = "Exportando: masterizando…"
                self.on_state()
                master = os.path.join(out, f"{base} - master.wav")
                if _mix(stems, master):
                    files.append(master)
                    mp3 = master[:-4] + ".mp3"
                    if _ffmpeg(["-i", master, "-codec:a", "libmp3lame", "-q:a", "2", mp3]):
                        files.append(mp3)
            # ZIP con todo
            zp = os.path.join(out, f"{base}.zip")
            with zipfile.ZipFile(zp + ".tmp", "w", zipfile.ZIP_STORED) as z:
                for f in files:
                    z.write(f, os.path.basename(f))
            os.replace(zp + ".tmp", zp)
            files.append(zp)
            self.export_files = [os.path.basename(f) for f in files]
            self.export_state = f"Listo: {len(files)} archivo(s)"
        except Exception as e:
            log.exception("Error al exportar")
            self.export_state = f"Falló la exportación: {e}"
        finally:
            self.on_state()

    def _smf_events(self, p, ch):
        k = self.bpm / 60.0
        init = [(0.0, bytes([0xB0 | ch, 0, (p.bank >> 7) & 0x7F if p.bank < 128 else 0])),
                (0.0, bytes([0xB0 | ch, 32, 0])), (0.0, bytes([0xC0 | ch, p.prog & 0x7F])),
                (0.0, bytes([0xB0 | ch, 7, int(p.vol) & 0x7F])), (0.0, bytes([0xB0 | ch, 10, int(p.pan) & 0x7F]))]
        if not p.drums and p.bank:
            init[0] = (0.0, bytes([0xB0 | ch, 0, p.bank & 0x7F]))
        evs = self._looped(p, self.length()) if self.loops(p) else p.events     # 0.36.0: el Loop se exporta repetido
        return init + [(t * k, bytes([(d[0] & 0xF0) | ch]) + d[1:]) for t, d in evs]

    def exported(self):
        d = os.path.join(self.project_dir(), "exportado")
        try:
            return sorted(f for f in os.listdir(d) if not f.startswith("."))
        except OSError:
            return []

    # --- grabaciones del Grabador viejo -------------------------------------------------------------
    def import_old(self, rec_dir, limit=30):
        """Las tomas del Grabador viejo (.mid y .in.wav) pasan a proyectos del Multipistas. No se borran."""
        mark = os.path.join(self.root, ".importado-grabador")
        if os.path.exists(mark):
            return 0
        os.makedirs(self.root, exist_ok=True)
        n = 0
        try:
            mids = sorted(f for f in os.listdir(rec_dir) if f.endswith(".mid"))[:limit]
        except OSError:
            mids = []
        keep = self.project
        for f in mids:
            base = f[:-4]
            name = safe_base("Grabador " + base)
            if os.path.exists(self.project_dir(name)):
                continue
            inw = os.path.join(rec_dir, base + ".in.wav")
            if self._import_smf(os.path.join(rec_dir, f), name, inw if os.path.exists(inw) else None):
                n += 1
        open(mark, "w").close()
        self.project = keep
        return n

    def import_midi(self, path):
        """Abre un archivo .mid como proyecto nuevo (cada pista a un plato) y lo deja listo para reproducir."""
        base = safe_base("MIDI " + os.path.splitext(os.path.basename(path))[0]) or "MIDI"
        name, k = base, 2
        while os.path.exists(self.project_dir(name)):
            name, k = f"{base} {k}", k + 1
        self.stop()
        if not self._import_smf(path, name):
            raise ValueError("Ese archivo MIDI no tiene notas")
        return self.open(name)

    def _import_smf(self, path, name, voice_wav=None):
        try:
            smf = read_smf(path)
        except (OSError, ValueError, IndexError):
            return False
        old = (self.project, self.platos, self.bpm)
        self.project = name
        self.platos = [Plato(i) for i in range(N_PLATOS)]
        self.bpm = float(smf.get("bpm") or 120.0)
        os.makedirs(self.project_dir(), exist_ok=True)
        k = 60.0 / self.bpm
        i = 0
        parts = []                         # una pista por (pista del archivo, canal): los MIDI tipo 0 traen todo junto
        for tname, evs in smf["tracks"]:
            by_ch = {}
            for t, d in evs:
                if d and 0x80 <= d[0] < 0xF0:
                    by_ch.setdefault(d[0] & 0x0F, []).append((t, d))
            for ch in sorted(by_ch):
                if any(d[0] & 0xF0 == 0x90 for _, d in by_ch[ch]):
                    parts.append((tname or "", ch, by_ch[ch]))
        for tname, ch, evs in parts[:N_PLATOS]:
            p = self.platos[i]
            p.kind, p.name = "midi", (tname or f"Canal {ch + 1}")[:20]
            if ch == 9:
                p.bank, p.prog = 128, 0
            for _, d in evs:
                if d[0] & 0xF0 == 0xC0 and not p.drums:
                    p.prog = d[1]
                    break
            p.events = [(b * k, bytes([d[0] & 0xF0]) + d[1:]) for b, d in evs if d[0] & 0xF0 in (0x80, 0x90, 0xB0, 0xE0)
                        and not (d[0] & 0xF0 == 0xB0 and d[1] in (0, 32))]
            p.length = p.events[-1][0] if p.events else 0.0
            self._write_events(i, p.events)
            i += 1
        if voice_wav and i < N_PLATOS:
            shutil.copyfile(voice_wav, self._file(i, "wav"))
            p = self.platos[i]
            p.kind, p.name, p.fx = "voz", "Audio", "ninguno"
            try:
                p.length = len(audioio.read_wav(voice_wav)[0]) / audioio.RATE
            except (OSError, ValueError):
                pass
            i += 1
        if i == 0:
            shutil.rmtree(self.project_dir(), ignore_errors=True)
            self.project, self.platos, self.bpm = old
            return False
        self.save_meta()
        self.project, self.platos, self.bpm = old
        return True

    # --- vista ----------------------------------------------------------------------------------------
    def view(self):
        solo = any(p.solo for p in self.platos)
        return {"project": self.project, "projects": self.projects(), "bpm": self.bpm, "state": self.state,
                "rec_i": self.rec_i, "sel": self.sel, "playing": self.playing, "pos": round(self.position(), 2),
                "length": round(self.length(), 2), "count_in": self.count_in, "click": self.click,
                "monitor": self.monitor, "warning": self.warning, "export": self.export_state,
                "exported": self.exported(), "any_solo": solo, "fx_names": FX_NAMES,
                "level": round(self.capture.level, 2) if self.capture is not None and getattr(self.capture, "running", False) else 0.0,
                "platos": [dict(p.meta(), i=p.i, label=p.label(), empty=p.empty, has_undo=p.has_undo,
                                want=self.want_kind(p.i), audible=self.audible(p)) for p in self.platos]}


def _cmd(ch, d):
    k = d[0] & 0xF0
    if k == 0x90:
        return f"noteon {ch} {d[1]} {d[2]}" if d[2] else f"noteoff {ch} {d[1]}"
    if k == 0x80:
        return f"noteoff {ch} {d[1]}"
    if k == 0xB0:
        return f"cc {ch} {d[1]} {d[2]}"
    if k == 0xE0:
        return f"pitch_bend {ch} {d[1] | (d[2] << 7)}"
    return ""


def _ffmpeg(args, timeout=900):
    if not shutil.which("ffmpeg"):
        return False
    try:
        r = subprocess.run(["nice", "-n", "19", "ffmpeg", "-y", "-loglevel", "error", *args],
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        log.error("ffmpeg falló: %s", e)
        return False
    if r.returncode != 0:
        log.error("ffmpeg falló: %s", r.stderr[-400:])
    return r.returncode == 0


def _mix(stems, out):
    """Junta los platos (volumen y paneo de cada uno) y masteriza: compresor suave y limitador."""
    args, parts = [], []
    for n, (p, wav) in enumerate(stems):
        args += ["-i", wav]
        g = max(0.0, int(p.vol) / 100.0)
        pan = (int(p.pan) - 64) / 64.0
        left, right = g * min(1.0, 1 - pan), g * min(1.0, 1 + pan)
        parts.append(f"[{n}]aresample={audioio.RATE},aformat=channel_layouts=stereo,"
                     f"pan=stereo|c0={left:.3f}*c0|c1={right:.3f}*c1[a{n}]")
    mix = "".join(f"[a{n}]" for n in range(len(stems)))
    graph = ";".join(parts) + f";{mix}amix=inputs={len(stems)}:normalize=0:duration=longest,{MASTER}[out]"
    return _ffmpeg(args + ["-filter_complex", graph, "-map", "[out]", "-ar", str(audioio.RATE), out])
