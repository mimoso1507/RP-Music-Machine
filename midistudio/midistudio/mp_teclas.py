"""Multipistas con las 30 teclas del panel (0.36.0, firmware v10.4 o más nuevo).

Por defecto (se cambia en la web, Multipistas → Teclas del panel):
  - Teclas 1-18 (las 3 filas de abajo) = platos 1-18. Mientras se graba un plato MIDI son el instrumento.
  - Fila 19-24: Platos/Teclas, Tocar todo, Loop, Copiar, Sonido, MIDI/Voz.
  - Fila 25-30: Grabar, Stop, Solo, Mute, Deshacer, Vaciar.

La regla es «primero la orden, después el plato»: Mute y luego el plato 3 calla el plato 3. Tocar la misma orden
otra vez la cancela. Grabar → plato: las 18 de abajo pasan a ser instrumento y graba desde la primera nota; Grabar
otra vez termina y guarda. Copiar → plato de origen → plato vacío. Sonido → plato → una de las 18 (instrumento).
Vaciar se mantiene 2 s y luego el plato. Tocar un plato sin orden antes solo lo elige.

El panel manda cada tecla como nota del canal 16 (0-29) y no suena; la RP le dice qué hacen las 18 de abajo con el
CC 120 (1 = platos, 2 = teclas), le pide pitidos con el CC 121 (no pita mientras graba) y muestra la espera en la
tira de estado (CC 117 = 4). El audio y las notas del instrumento no pasan por Python: solo las órdenes.
"""
import logging
import threading
import time

log = logging.getLogger("mp_teclas")

N_TECLAS = 30
N_ABAJO = 18
CC_ROL, CC_PITIDO = 120, 121
LARGO = 10                       # CC 121 = 10: pitido largo
VACIAR_SEG = 2.0

# Órdenes que esperan un plato y órdenes de un solo toque
CON_PLATO = ("grabar", "solo", "mute", "loop", "deshacer", "tipo", "copiar", "sonido", "vaciar")
UN_TOQUE = ("stop", "tocar", "clic", "teclas")
ACCIONES = {
    "nada": "Nada",
    **{f"p{i}": f"Plato {i}" for i in range(1, N_ABAJO + 1)},
    "grabar": "Grabar (empieza / termina)", "stop": "Stop", "solo": "Solo", "mute": "Mute",
    "deshacer": "Deshacer", "vaciar": "Vaciar (mantener 2 s)", "teclas": "Platos / Teclas",
    "tocar": "Tocar todo", "loop": "Loop", "copiar": "Copiar", "sonido": "Sonido", "tipo": "MIDI / Voz",
    "clic": "Clic",
}
DEFAULT = [f"p{i}" for i in range(1, N_ABAJO + 1)] + [
    "teclas", "tocar", "loop", "copiar", "sonido", "tipo",
    "grabar", "stop", "solo", "mute", "deshacer", "vaciar"]

# Sonido → plato → una de las 18 teclas de abajo (SoundFont de fábrica, General MIDI)
SONIDOS = [
    ("Piano", 0, 0), ("Piano eléctrico", 0, 4), ("Órgano", 0, 16), ("Guitarra acústica", 0, 24),
    ("Guitarra eléctrica", 0, 27), ("Bajo", 0, 33), ("Bajo sintético", 0, 38), ("Violín", 0, 40),
    ("Cuerdas", 0, 48), ("Coro", 0, 52), ("Trompeta", 0, 56), ("Saxo", 0, 65),
    ("Flauta", 0, 73), ("Sintetizador", 0, 80), ("Pad", 0, 88), ("Marimba", 0, 12),
    ("Acordeón", 0, 21), ("Batería", 128, 0)]


def teclas_validas(lst):
    """Lista de 30 acciones (las desconocidas quedan como las de fábrica)."""
    out = list(DEFAULT)
    for i, a in enumerate((lst or [])[:N_TECLAS]):
        if a in ACCIONES:
            out[i] = a
    return out


class MpTeclas:
    def __init__(self, studio):
        self.s = studio
        self.pend = None              # orden esperando el plato
        self.pend_src = None          # Copiar: plato de origen; Sonido: plato elegido
        self.manual = False           # «Platos / Teclas» a mano: las 18 de abajo tocan sin grabar
        self.rol_sent = None
        self.rol_t = 0.0
        self._hold = {}               # tecla de Vaciar apretada: su temporizador
        self.lock = threading.RLock()

    # --- ayudas ----------------------------------------------------------------------------------
    @property
    def mp(self):
        return self.s.multi

    def mapa(self):
        return teclas_validas(self.s.cfg["multipistas"].get("teclas"))

    def activo(self):
        return self.s.pmode == "recorder" and self.s.panel30.present()

    def grabando(self):
        return self.mp.state in ("rec", "count")

    def rol(self):
        """0 = el panel normal, 1 = las 18 de abajo son platos, 2 = son el instrumento."""
        if self.s.pmode != "recorder":
            return 0
        if self.pend:
            return 1
        mp = self.mp
        if mp.state in ("armed", "count", "rec") and mp.rec_i is not None and mp.want_kind(mp.rec_i) == "midi":
            return 2
        return 2 if self.manual else 1

    def enviar_rol(self, force=False):
        r = self.rol()
        now = time.monotonic()
        if force or r != self.rol_sent or now - self.rol_t > 3:      # se repite cada 3 s por si se perdió
            if self.s.panel30.cc(CC_ROL, r):
                self.rol_sent = r
                self.rol_t = now

    def pitido(self, n):
        """Zumbador del panel: 1 = orden tocada, 2 = hecho, 4 = no se puede, LARGO = vaciado. No pita grabando."""
        if self.grabando():
            return
        threading.Thread(target=self.s.panel30.cc, args=(CC_PITIDO, n), daemon=True).start()

    def estado_luz(self):
        """Para la tira de estado (CC 117): 4 = esperando el plato, 5 = Loop en el plato elegido, None = nada."""
        if self.s.pmode != "recorder":
            return None
        if self.pend:
            return 4
        p = self.mp.platos[self.mp.sel]
        return 5 if p.loop and not p.empty else None

    def _listo(self):
        self.enviar_rol()
        try:
            self.s.apply_router()                # el instrumento del plato elegido suena en vivo
        except Exception:
            log.exception("Router")
        self.mp.on_state()
        self.s.ui.dirty = True

    # --- entrada del panel -------------------------------------------------------------------------
    def tecla(self, n, abajo):
        if not 0 <= n < N_TECLAS:
            return
        with self.lock:
            a = self.mapa()[n]
            if not abajo:
                t = self._hold.pop(n, None)
                if t:
                    t.cancel()
                return
            try:
                self._tecla(n, a)
            except Exception:
                log.exception("Tecla %d del Multipistas", n + 1)
                self.pend = self.pend_src = None
                self.pitido(4)
            self._listo()

    def _tecla(self, n, a):
        mp = self.mp
        # Sonido: después del plato, una de las 18 de abajo elige el instrumento (por su lugar, no por su acción)
        if self.pend == "sonido" and self.pend_src is not None and a != "sonido":
            if n < N_ABAJO:
                name, bank, prog = SONIDOS[n]
                mp.set_plato(self.pend_src, sf="", bank=bank, prog=prog)
                self.s.note(f"Multipistas: plato {self.pend_src + 1} con {name}")
                self.pitido(2)
            else:
                self.pitido(4)
            self.pend = self.pend_src = None
            return
        if a.startswith("p") and a[1:].isdigit():
            return self._plato(int(a[1:]) - 1)
        if a == "grabar" and mp.state in ("armed", "count", "rec"):
            self.pend = self.pend_src = None
            saved = mp.stop_rec()
            self.manual = False
            self.pitido(2 if saved else 1)
            return
        if a in CON_PLATO:
            if self.grabando():
                return                            # grabando solo valen Grabar (terminar) y Stop
            if self.pend == a:                    # la misma orden otra vez: se cancela
                self.pend = self.pend_src = None
                self.pitido(1)
                return
            if a == "vaciar":                     # hay que mantenerla 2 s
                t = threading.Timer(VACIAR_SEG, self._vaciar_listo, args=(n,))
                t.daemon = True
                self._hold[n] = t
                t.start()
                return
            self.pend, self.pend_src = a, None
            self.pitido(1)
            return
        if a == "stop":
            self.pend = self.pend_src = None
            self.manual = False
            mp.stop()
            self.pitido(1)
        elif a == "tocar":
            if mp.state == "armed":
                # 0.39.0: con la cajita lista (rojo intermitente), Tocar todo empieza a grabar y a sonar lo ya grabado
                # sin tocar una tecla del instrumento: cuenta de un compás (o la que elegiste en la web) y graba.
                self.pend = self.pend_src = None
                ci = mp.count_in
                if not ci:
                    mp.count_in = 1
                try:
                    mp.record_now()
                finally:
                    mp.count_in = ci
                return
            if mp.state != "idle":
                return
            self.pend = self.pend_src = None
            mp.play_pause()
            self.pitido(1)
        elif a == "clic":
            self.clic()
        elif a == "teclas":
            if mp.state != "idle":
                return
            self.pend = self.pend_src = None
            self.manual = not self.manual
            self.pitido(1 if self.manual else 2)

    def _vaciar_listo(self, n):
        with self.lock:
            if self._hold.pop(n, None) is None:
                return
            self.pend, self.pend_src = "vaciar", None
            self.pitido(1)
            self._listo()

    def clic(self):
        """Clic sí/no (tecla Clic si se remapea, o el botón METRÓNOMO del panel en Multipistas: CC 107)."""
        mp = self.mp
        mp.click = not mp.click
        try:
            mp.save_meta()
        except OSError:
            pass
        self.s.note("Multipistas: clic " + ("sí" if mp.click else "no"))
        self.pitido(1 if mp.click else 2)
        mp.on_state()

    def _plato(self, i):
        mp = self.mp
        f, self.pend = self.pend, None
        if f is None:                              # sin orden: solo se elige
            if mp.state == "idle":
                mp.sel = i
            elif mp.state == "armed" and i == mp.rec_i and mp.want_kind(i) == "voz":
                mp.record_now()                    # 0.36.1: la voz empieza al tocar otra vez su cajita
            return
        p = mp.platos[i]
        if f != "copiar" and mp.state == "idle":
            mp.sel = i                             # la orden deja elegido ese plato
        if f == "grabar":
            if mp.state != "idle":
                mp.disarm()
            if mp.want_kind(i) == "voz":
                self.s._ensure_capture()
            mp.sel = i
            ok = mp.arm(i)
            self.pitido(1 if ok else 4)
        elif f in ("solo", "mute"):
            mp.toggle(i, f)
            self.pitido(2)
        elif f == "loop":
            if p.empty or p.kind != "midi":
                self.pitido(4)                     # el Loop es para platos MIDI grabados
            else:
                mp.set_plato(i, loop=not p.loop)
                self.pitido(2)
        elif f == "deshacer":
            self.pitido(2 if mp.undo(i) else 4)
        elif f == "tipo":
            if not p.empty:
                self.pitido(4)                     # el tipo se cambia con el plato vacío
            else:
                mp.set_plato(i, kind="voz" if mp.want_kind(i) == "midi" else "midi")
                self.s.note(f"Multipistas: plato {i + 1} para {mp.want_kind(i).upper()}")
                self.pitido(2)
        elif f == "copiar":
            if self.pend_src is None:
                if p.empty:
                    self.pitido(4)
                    return
                self.pend, self.pend_src = "copiar", i     # ahora el plato vacío de destino
                self.pitido(1)
                return
            src, self.pend_src = self.pend_src, None
            if mp.copy_plato(src, i):
                self.s.note(f"Multipistas: plato {src + 1} copiado al {i + 1}")
                self.pitido(2)
            else:
                self.pitido(4)                     # destino lleno (no se pisa) o el mismo plato
        elif f == "sonido":
            self.pend, self.pend_src = "sonido", i         # ahora una de las 18: el instrumento
            mp.sel = i
            self.pitido(1)
        elif f == "vaciar":
            if p.empty:
                self.pitido(4)
            else:
                mp.clear_plato(i)
                self.pitido(LARGO)
        if f != "copiar":
            self.pend_src = None if self.pend != "sonido" else self.pend_src

    def salir(self):
        """Al salir del Multipistas."""
        with self.lock:
            self.pend = self.pend_src = None
            self.manual = False
            for t in self._hold.values():
                t.cancel()
            self._hold.clear()
