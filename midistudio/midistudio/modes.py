"""Lógica de los cinco modos (estilos, looper, sampler, grabador y extras del sintetizador).

Es un mixin de Studio: reúne las acciones de los botones y conecta los motores entre sí
(transporte compartido, captura de audio, arpegiador, metrónomo).
"""
import logging
import os
import threading
import time

from . import arp as arpmod, audioio, chord as chordmod, looper as loopmod, sampler as sampmod
from . import hardware, stylefile
from .config import KIT_DIR, LOOP_DIR, SAMPLE_DIR, STYLE_DIR
from .recorder import GRIDS, Recorder, safe_base
from .styleplayer import CH_NAMES, StylePlayer
from .styles import MAINS, StyleState
from .transport import SUBS, Transport

log = logging.getLogger("modes")

STYLE_EXT = (".sty", ".prs", ".sst")
QUANT_ORDER = ("instant", "beat", "bar")
MODE_STOP_ORDER = ("styles", "looper", "sampler", "recorder")


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


# acciones que se ejecutan también al soltar el botón
RELEASE_ACTIONS = ("pad_",)

ACTIONS_MODES = {
    # estilos
    "style_break": "Estilo: Break", "style_main_d": "Estilo: Main D", "style_intro_c": "Estilo: Intro C",
    "style_end_c": "Estilo: Ending C", "style_stop": "Estilo: parar", "style_next": "Estilo: siguiente",
    "style_prev": "Estilo: anterior", "style_fav": "Estilo: favorito sí/no",
    "style_chord_mode": "Estilo: acordes completos / un dedo", "style_vol_up": "Estilo: volumen +",
    "style_vol_down": "Estilo: volumen -", "style_mute": "Estilo: silenciar canal (8-15)",
    "style_solo": "Estilo: solo canal (8-15)", "style_mixer": "Pantalla: mezcla del estilo",
    "style_list": "Pantalla: lista de estilos", "style_split_up": "Estilo: punto de división +",
    "style_split_down": "Estilo: punto de división -", "style_split_here": "Estilo: división en la última nota",
    # looper
    **{f"loop_{i}": f"Looper: pista {i}" for i in range(1, 9)},
    "loop_undo": "Looper: deshacer", "loop_redo": "Looper: rehacer", "loop_clear": "Looper: borrar pista",
    "loop_clear_all": "Looper: borrar todo", "loop_mute": "Looper: silenciar pista", "loop_solo": "Looper: solo pista",
    "loop_double": "Looper: duplicar largo", "loop_bounce": "Looper: mezclar pistas", "loop_pause": "Looper: pausa pista",
    "loop_stop_all": "Looper: parar todo", "loop_count_in": "Looper: cuenta previa", "loop_kind": "Looper: audio / MIDI",
    "loop_quant": "Looper: cuantización", "loop_save": "Looper: guardar", "loop_load": "Looper: cargar",
    "loop_up": "Looper: pista siguiente", "loop_down": "Looper: pista anterior",
    "loop_transpose_up": "Looper MIDI: transponer +1", "loop_transpose_down": "Looper MIDI: transponer -1",
    "loop_quantize": "Looper MIDI: cuantizar notas", "loop_export": "Looper: exportar pista",
    "loop_bars": "Looper: largo fijo (compases)",
    # sampler
    **{f"pad_{i}": f"Sampler: pad {i}" for i in range(1, 12)},
    "pad_rec": "Sampler: grabar muestra", "pad_rec_level": "Sampler: grabar al sonar", "pad_stop_all": "Sampler: parar todo",
    "pad_mode": "Sampler: modo del pad", "pad_reverse": "Sampler: invertir", "pad_normalize": "Sampler: normalizar",
    "pad_loop_xfade": "Sampler: bucle suave", "pad_chromatic": "Sampler: tocar en el teclado",
    "pad_undo": "Sampler: deshacer", "pad_trim": "Sampler: recortar silencio", "pad_clear": "Sampler: borrar pad",
    "pad_next": "Sampler: pad siguiente", "pad_prev": "Sampler: pad anterior", "pad_group": "Sampler: grupo de corte",
    "pad_tune_up": "Sampler: afinar +", "pad_tune_down": "Sampler: afinar -", "pad_quant": "Sampler: cuantización",
    "kit_next": "Sampler: kit siguiente", "kit_prev": "Sampler: kit anterior", "kit_save": "Sampler: guardar kit",
    # grabador
    "rec_play": "Grabador: reproducir", "rec_stop_play": "Grabador: parar reproducción",
    "rec_overdub": "Grabador: sobregrabar pista", "rec_marker": "Grabador: marcador", "rec_count_in": "Grabador: cuenta previa",
    "rec_click": "Grabador: clic", "rec_audio": "Grabador: audio de la tarjeta", "rec_quantize": "Grabador: cuantización de inicio",
    "rec_quantize_now": "Grabador: cuantizar notas", "rec_punch": "Grabador: punch in/out", "rec_track_mute": "Grabador: silenciar pista",
    "rec_render": "Grabador: convertir a WAV", "rec_delete": "Grabador: borrar", "rec_new": "Grabador: proyecto nuevo",
    "rec_prev": "Grabador: toma anterior", "rec_next": "Grabador: toma siguiente",
    # sintetizador
    "arp_toggle": "Arpegiador sí/no", "arp_pattern": "Arpegiador: patrón", "arp_rate": "Arpegiador: velocidad",
    "arp_octaves": "Arpegiador: octavas", "arp_hold": "Arpegiador: mantener", "metro_toggle": "Metrónomo sí/no",
    "tap_tempo": "Tempo con toques", "fav_toggle": "Instrumento favorito sí/no", "fav_next": "Favorito siguiente",
    "fav_prev": "Favorito anterior", "sf_next": "SoundFont siguiente", "sf_prev": "SoundFont anterior",
    "octave_up": "Octava +", "octave_down": "Octava -", "layer_toggle": "Layer (2 sonidos) sí/no",
    "split_toggle": "Split (2 zonas) sí/no", "sustain_latch": "Sustain fijo / momentáneo",
    "screen_info": "Pantalla: sistema", "home_page": "Inicio: cambiar página (resumen / teclado)",
}


class ModesMixin:
    # --- creación ------------------------------------------------------------
    def init_modes(self):
        cfg = self.cfg
        st = cfg["styles"]
        self.transport = Transport(st["tempo"], 4.0)
        self.player = StylePlayer(self.synth, self.transport)
        self.style = StyleState(st["tempo"], st["key"], st["quantize"], transport=self.transport, player=self.player)
        self.style.on_change = self._style_changed
        self.style.on_stop = self._style_stopped
        self.style.on_start = self._style_started
        self.transport.listeners.append(self._on_tick)
        self.capture = None
        rc = cfg["recorder"]
        self.recorder = Recorder(self.rec_dir, self.transport, self.synth)
        self.recorder.on_click = self._click
        self.recorder.on_state = self._engine_changed
        self.recorder.sf_paths = self._used_sf_paths
        self.recorder.voice_of = self._voice_of
        self.player.tap = self.recorder.tap
        self.looper = loopmod.Looper(LOOP_DIR, self.transport, self.synth)
        self.looper.on_click = self._click
        self.looper.on_state = self._engine_changed
        self.sampler = sampmod.Sampler(KIT_DIR, self.transport, self.synth)
        self.sampler.on_state = self._engine_changed
        self.arp = arpmod.Arp(self.synth, self.transport)
        self.arp.on_change = lambda: (setattr(self.ui, "dirty", True), self.apply_router())
        self.loop_sel = 0
        self.pad_sel = 0
        self.rec_sel = 0
        self.taps = []
        self.last_note = 60
        self.sustain_down = False
        self.sustain_on = False
        self.style_cache = []
        self.apply_mode_config()

    def apply_mode_config(self):
        c = self.cfg
        rc, lc, sc = c["recorder"], c["looper"], c["sampler"]
        r = self.recorder
        r.count_in, r.click, r.start_quant = int(rc["count_in"]), bool(rc["click"]), rc["quant"]
        r.preroll_s, r.audio_in, r.auto_render = float(rc["preroll_s"]), bool(rc["audio_in"]), bool(rc["auto_render"])
        r.style_rec = bool(rc.get("style_track", True))
        lp = self.looper
        lp.bars, lp.count_in, lp.default_kind, lp.start_quant = int(lc["bars"]), int(lc["count_in"]), lc["kind"], lc["quant"]
        lp.latency_s = float(lc["latency_ms"]) / 1000
        lp.mem_limit = int(lc["mem_mb"]) * 2 ** 20
        sp = self.sampler
        sp.quant, sp.threshold, sp.auto_trim, sp.auto_norm = sc["quant"], float(sc["threshold"]), bool(sc["auto_trim"]), bool(sc["auto_norm"])
        a = c["arp"]
        self.arp.configure(a)
        self.arp.on = bool(a["on"])

    @property
    def rec_dir(self):
        from .config import REC_DIR
        return REC_DIR

    def get_capture(self):
        """Entrada de audio de la tarjeta USB (se crea al primer uso)."""
        if self.capture is None:
            ai = self.cfg["audio_in"]
            dev = ai["device"]
            if not dev:
                cap = hardware.pick_capture(self.cfg["audio"].get("order") or ("organeta", "usb", "dac"))
                if cap:                                    # la organeta primero, luego la tarjeta USB
                    dev = f"plughw:CARD={cap['id']},DEV=0"
                elif self.card:
                    dev = f"plughw:CARD={self.card['id']},DEV=0"
            self.capture = audioio.Capture(dev or "default", channels=int(ai["channels"]),
                                           latency=float(ai["latency_ms"]) / 1000)
            for obj in (self.recorder, self.looper, self.sampler):
                obj.capture = self.capture
            self.looper.input_level = lambda: self.capture.level
        return self.capture

    def _ensure_capture(self):
        cap = self.get_capture()
        if not cap.running:
            cap.start()
        return cap

    def _voice_of(self, ch):
        try:
            c = self.cfg["channels"][ch]
        except IndexError:
            return None
        return (c["bank"], c["prog"])

    def _used_sf_paths(self):
        paths = []
        for c in self.cfg["channels"]:
            p = self.sf_path(c["sf"])
            if p not in paths:
                paths.append(p)
        sf = self.cfg["styles"].get("sf")
        if sf:
            p = self.sf_path(sf)
            if p not in paths:
                paths.append(p)
        return paths

    # --- transporte compartido ---------------------------------------------------
    def _transport_users(self):
        return (self.style.playing or self.looper.any_playing() or self.recorder.active or self.recorder.playing
                or self.cfg["metronome"]["on"] or self.arp.running or self.drums.playing)

    def _engine_changed(self):
        self.ui.dirty = True
        self._maybe_stop_transport()

    def _maybe_stop_transport(self):
        if self.transport.running and not self._transport_users():
            self.transport.stop()
            self.metro4.stopped()
            self.leds.metro = None
            self.leds.ring_dot = None
            self.leds.ring_cells = None
            self.recorder.pre.clear()

    def _click(self, accent):
        self.buzzer.play("click")
        self.synth.send(f"noteon 9 {76 if accent else 77} 100")

    def _on_tick(self, pos, bar_start):
        self.style.tick(pos, bar_start)
        n = self.leds.metro_n
        beat, sub = pos // SUBS, pos % SUBS
        idx = pos if n == 8 else beat
        if n == 8 or sub == 0:
            self.leds.metro = (idx % n, n)
        m = self.cfg["metronome"]
        if m["on"] and sub == 0:
            vol = int(clamp(m["volume"], 1, 127))
            accent = beat == 0 and m["accent"]
            self.synth.send(f"noteon 9 {76 if accent else 77} {vol}")
            if self.cfg["panel"].get("metro_click"):
                self.buzzer.play("click")
        self._update_ring()

    def button_leds(self):
        """Color de cada LED junto a los botones f1..f11 según el modo: (rgb, parpadea) o None."""
        GRN, RED, ORG, YEL, BLU, WHT = (0, 255, 0), (255, 0, 0), (255, 110, 0), (255, 255, 0), (0, 80, 255), (255, 255, 255)
        out = [None] * 11
        pm = self.pmode
        rc = self.recorder
        cfg = self.cfg
        rec = (RED, False) if rc.active and rc.state == "rec" else (ORG, True) if rc.active else None
        if pm == "synth":
            out[4] = (BLU, False) if cfg["reverb"]["on"] else None
            out[5] = (BLU, False) if cfg["chorus"]["on"] else None
            out[7] = (ORG, False) if cfg["arp"]["on"] else None
            out[8] = (WHT, False) if cfg["metronome"]["on"] else None
            out[9] = rec
        elif pm == "styles":
            st = self.style
            out[0] = (GRN, False) if st.playing else None
            out[1] = (YEL, False) if getattr(st, "sync", False) else None
            for k, m in enumerate(("main_a", "main_b", "main_c")):
                if st.main == m:
                    out[2 + k] = (GRN, False) if st.section == m else (GRN, True)
            if st.pending:
                out[7] = (YEL, True)
            out[9] = rec
        elif pm == "looper":
            col = {"rec": (RED, False), "over": (ORG, False), "armed": (YEL, True),
                   "play": (GRN, False), "paused": (BLU, False)}
            for i, t in enumerate(self.looper.tracks[:8]):
                out[i] = (BLU, False) if t.muted and t.state != "empty" else col.get(t.state)
            out[9] = (GRN, False) if self.looper.any_playing() else None
        elif pm == "sampler":
            for i in range(min(11, sampmod.N_PADS)):
                if i in self.sampler.playing:
                    out[i] = (GRN, False)
                elif self.sampler.pads[i].audio is not None:
                    out[i] = (BLU, False)
        elif pm == "recorder":
            out[0] = rec
            out[1] = (GRN, False) if rc.playing else None
            out[5] = (WHT, False) if rc.click else None
            out[6] = (BLU, False) if rc.audio_in else None
            out[9] = (GRN, False) if rc.playing else None
        return out

    def track_leds(self):
        """Un LED por pista (8 pistas). Looper: color = estado, el brillo de fondo avanza con el bucle y late con cada tiempo del
        metrónomo visual (más fuerte en el primer tiempo del compás; blanco al empezar el bucle). Sampler: pad con audio en
        azul tenue y sonando en verde."""
        GRN, RED, ORG, YEL, BLU = (0, 255, 0), (255, 0, 0), (255, 110, 0), (255, 255, 0), (0, 80, 255)
        pm = self.pmode
        out = [None] * 8
        if pm == "looper":
            lp = self.looper
            tr = self.transport
            col = {"rec": RED, "over": ORG, "armed": YEL, "play": GRN, "paused": BLU}
            beat = tr.now_beat() if tr.running else 0.0
            pulse = max(0.0, 1.0 - (beat % 1.0) * 3.0) if tr.running else 0.0     # destello corto, se apaga en 1/3 de tiempo
            bar = max(1, int(tr.bar_beats))
            for i, t in enumerate(lp.tracks[:8]):
                if t.state == "empty":
                    continue
                frac = lp.pos_of(t) if t.beats > 0 else 1.0       # grabando sin largo aún: brillo fijo
                loop_start = t.beats > 0 and tr.running and frac * t.beats < 1.0 and pulse > 0
                out[i] = {"color": BLU if t.muted else col.get(t.state, GRN), "frac": frac, "pulse": pulse,
                          "accent": tr.running and int(beat) % bar == 0, "start": loop_start,
                          "blink": t.state == "armed"}
        elif pm == "sampler":
            for i in range(min(8, sampmod.N_PADS)):
                if i in self.sampler.playing:
                    out[i] = {"color": GRN, "frac": 1.0, "pulse": 1.0, "accent": False}
                elif self.sampler.pads[i].audio is not None:
                    out[i] = {"color": BLU, "frac": 0.2, "pulse": 0.0, "accent": False}
        return out

    def _update_ring(self):
        pm = self.pmode
        if pm == "looper":
            lp = self.looper
            colors = {"rec": (255, 0, 0), "over": (255, 150, 0), "armed": (255, 255, 0)}
            state = "play"
            col = (0, 220, 60)
            for t in lp.tracks:
                if t.state in colors:
                    col = colors[t.state]
                    break
            if lp.loop_beats:
                self.leds.ring_dot = (lp.position(), col)
        elif pm == "sampler":
            cells = [None] * len(self.leds.cfg["ring"])
            for i in range(sampmod.N_PADS):
                if i < len(cells):
                    cells[i] = (0, 80, 255) if self.sampler.pads[i].audio is not None else None
            for i in self.sampler.playing:
                if i < len(cells):
                    cells[i] = (0, 255, 90)
            self.leds.ring_cells = cells
        else:
            self.leds.ring_dot = None
            self.leds.ring_cells = None

    # --- estilos ----------------------------------------------------------------------
    def _style_changed(self):
        self.ui.dirty = True

    def _style_started(self):
        if not self.transport.running:
            self.transport.start(0.0)

    def _style_stopped(self):
        self.leds.metro = None
        self._maybe_stop_transport()

    def style_files(self):
        out = []
        base = STYLE_DIR
        if os.path.isdir(base):
            for root, dirs, files in os.walk(base):
                depth = os.path.relpath(root, base).count(os.sep)
                if depth > 1:
                    dirs[:] = []
                    continue
                for f in files:
                    if f.lower().endswith(STYLE_EXT):
                        out.append(os.path.relpath(os.path.join(root, f), base))
        out.sort(key=lambda s: s.lower())
        self.style_cache = out
        return out

    def style_path(self, name):
        p = os.path.normpath(os.path.join(STYLE_DIR, name))
        if not p.startswith(os.path.normpath(STYLE_DIR) + os.sep) or not os.path.isfile(p):
            return None
        return p

    def load_style(self, name, quiet=False):
        path = self.style_path(name)
        if not path:
            return False
        try:
            sf = stylefile.load(path)
        except (ValueError, IndexError, OSError) as e:
            self.note(f"Estilo no válido: {name} ({e})")
            self.buzzer.play("error")
            return False
        st = self.cfg.data["styles"]
        font = st.get("sf") or self.cfg["channels"][0]["sf"]
        self.style.set_file(sf, os.path.splitext(os.path.basename(name))[0], self.sf_path(font))
        st["file"] = name
        st["last"] = name
        st["tempo"] = self.style.tempo
        self.cfg.save()
        if not quiet:
            self.note(f"Estilo: {self.style.name}")
            self.buzzer.play("ok")
        return True

    def style_step(self, d):
        files = self.style_files()
        if not files:
            self.ui.toast("No hay estilos")
            self.buzzer.play("error")
            return
        cur = self.cfg["styles"].get("file")
        i = files.index(cur) if cur in files else -1
        self.load_style(files[(i + d) % len(files)])

    def style_toggle_fav(self):
        favs = self.cfg.data["styles"]["favorites"]
        cur = self.cfg["styles"].get("file")
        if not cur:
            return
        if cur in favs:
            favs.remove(cur)
            self.ui.toast("Quitado de favoritos")
        else:
            favs.append(cur)
            self.ui.toast("Favorito ★")

    def _chord_input(self):
        st = self.cfg["styles"]
        if self.chord_only_active():
            # Solo acordes: todo el teclado da el acorde y queda retenido hasta el siguiente
            notes = sorted(self.held)
            if st.get("chord_mode") == "single":
                found = chordmod.single_finger(notes) if notes else None
            else:
                found = self.chord_from_notes(notes)
            if found and found[2] != self.chord_last:
                self.chord_last = found[2]
                ctype = stylefile.SUFFIX_TYPE.get(found[1], 0)
                self.style.chord_in(found[2], found[0], ctype)
            return
        split = int(st["split"])
        notes = [n for n in self.held if n <= split]
        if st.get("chord_mode") == "single":
            found = chordmod.single_finger(notes) if notes else None
        else:
            found = chordmod.detect_chord(notes) if len(notes) >= 2 else None
        if found and found[2] != self.chord_last:
            self.chord_last = found[2]
            ctype = stylefile.SUFFIX_TYPE.get(found[1], 0)
            self.style.chord_in(found[2], found[0], ctype)

    # --- eventos MIDI para los modos -------------------------------------------------------
    def modes_midi(self, ev):
        """Se llama con cada evento de un teclado (no de las Pico)."""
        if ev["type"] == "note_on":
            self.last_note = ev["num"]
        self.recorder.add(ev)
        if self.pmode == "looper":
            self.looper.add(ev)
        if self.arp.on and ev["type"] in ("note_on", "note_off"):
            self.arp.note(ev["num"] + self.cfg["transpose"], ev["val"], ev["type"] == "note_on")

    # --- acciones ---------------------------------------------------------------------------
    def do_mode_action(self, action, arg):
        """Devuelve True si la acción era de estos modos."""
        if action.startswith("style_"):
            return self._act_style(action[6:], arg)
        if action.startswith(("loop_", )):
            return self._act_loop(action[5:], arg)
        if action.startswith("pad_") or action.startswith("kit_"):
            return self._act_pad(action, arg)
        if action.startswith("rec_") and action != "rec_toggle":
            return self._act_rec(action[4:], arg)
        return self._act_synth(action, arg)

    def do_release(self, action, arg):
        if action.startswith("pad_") and action[4:].isdigit():
            if self.pmode == "sampler":
                self.sampler.trigger(int(action[4:]) - 1, release=True)

    # estilos
    def _act_style(self, part, arg):
        st = self.style
        ui = self.ui
        if self.pmode != "styles":
            self.buzzer.play("error")
            return True
        if part in ("tempo_up", "tempo_down"):
            st.set_tempo(st.tempo + (1 if part == "tempo_up" else -1))
            self.cfg.data["styles"]["tempo"] = st.tempo
        elif part in ("key_up", "key_down"):
            st.set_key(st.key + (1 if part == "key_up" else -1))
            self.cfg.data["styles"]["key"] = st.key
        elif part == "quantize":
            st.quantize = QUANT_ORDER[(QUANT_ORDER.index(st.quantize) + 1) % 3]
            self.cfg.data["styles"]["quantize"] = st.quantize
            ui.toast("Cambios: " + st.quantize)
        elif part == "next":
            self.style_step(1)
        elif part == "prev":
            self.style_step(-1)
        elif part == "fav":
            self.style_toggle_fav()
        elif part == "chord_mode":
            s = self.cfg.data["styles"]
            s["chord_mode"] = "single" if s["chord_mode"] != "single" else "fingered"
            ui.toast("Acordes: " + ("un dedo" if s["chord_mode"] == "single" else "completos"))
        elif part in ("vol_up", "vol_down"):
            s = self.cfg.data["styles"]
            s["volume"] = round(clamp(s["volume"] + (0.1 if part == "vol_up" else -0.1), 0, 1.5), 2)
            self.player.set_master(s["volume"])
        elif part in ("mute", "solo"):
            ch = clamp(arg or 10, 8, 15)
            if part == "mute":
                self.player.set_mute(ch, ch not in self.player.muted)
            else:
                self.player.solo(ch)
            self.cfg.data["styles"]["mutes"] = sorted(self.player.muted)
            ui.dirty = True
        elif part == "mixer":
            ui.open("mixer")
        elif part == "list":
            ui.open("styles")
        elif part == "split_up":
            self.cfg.data["styles"]["split"] = clamp(int(self.cfg["styles"]["split"]) + 1, 0, 127)
            ui.toast(f"División: {self.cfg['styles']['split']}")
        elif part == "split_down":
            self.cfg.data["styles"]["split"] = clamp(int(self.cfg["styles"]["split"]) - 1, 0, 127)
            ui.toast(f"División: {self.cfg['styles']['split']}")
        elif part == "split_here":
            self.cfg.data["styles"]["split"] = self.last_note
            ui.toast(f"División: {self.last_note}")
        else:
            st.press(part)
        self.cfg.data["styles"].update(tempo=st.tempo, key=st.key)
        return True

    # looper
    def _stop_loops(self):
        """Pausa todas las pistas (las que grababan se cancelan) y deja callado lo que sonaba."""
        lp = self.looper
        for t in lp.tracks:
            if t.state in ("play", "over", "rec", "armed"):
                if t.state in ("rec", "armed"):
                    t.gen += 1
                    t.state = "play" if t.audio is not None or t.events else "empty"
                    if t.state == "play":
                        lp.pause(t.i)
                else:
                    lp.pause(t.i)
        self.synth.send([f"cc {c} 123 0" for c in range(16)])
        lp.on_state()

    def _act_loop(self, name, arg):
        lp = self.looper
        ui = self.ui
        if self.pmode != "looper":
            self.buzzer.play("error")
            return True
        if name.isdigit():
            i = clamp(int(name), 1, 8) - 1
            self.loop_sel = i
            if lp.tracks[i].kind == "audio" or (lp.tracks[i].kind is None and lp.default_kind == "audio"):
                self._ensure_capture()
                lp.capture = self.capture
            lp.press(i)
            return True
        sel = clamp(arg, 1, 8) - 1 if arg else self.loop_sel
        if name == "undo":
            lp.undo(sel)
        elif name == "redo":
            lp.redo(sel)
        elif name == "clear":
            lp.clear(sel)
        elif name == "clear_all":
            lp.clear_all()
        elif name == "mute":
            lp.mute(sel)
        elif name == "solo":
            lp.solo_track(sel)
        elif name == "double":
            lp.double(sel)
        elif name == "bounce":
            ui.toast("Mezclado" if lp.bounce() else "Hacen falta 2 pistas de audio")
        elif name == "pause":
            lp.pause(sel)
        elif name == "stop_all":
            self._stop_loops()
        elif name == "count_in":
            lp.count_in = (lp.count_in + 1) % 3
            self.cfg.data["looper"]["count_in"] = lp.count_in
            ui.toast(f"Cuenta previa: {lp.count_in} compás(es)")
        elif name == "kind":
            lp.default_kind = "midi" if lp.default_kind == "audio" else "audio"
            self.cfg.data["looper"]["kind"] = lp.default_kind
            ui.toast("Pistas nuevas: " + lp.default_kind.upper())
        elif name == "quant":
            lp.start_quant = "beat" if lp.start_quant == "bar" else "bar"
            self.cfg.data["looper"]["quant"] = lp.start_quant
            ui.toast("Entrada: " + ("compás" if lp.start_quant == "bar" else "pulso"))
        elif name == "bars":
            lp.bars = (0, 1, 2, 4, 8)[((0, 1, 2, 4, 8).index(lp.bars) + 1) % 5 if lp.bars in (0, 1, 2, 4, 8) else 0]
            self.cfg.data["looper"]["bars"] = lp.bars
            ui.toast("Largo: libre" if not lp.bars else f"Largo: {lp.bars} compás(es)")
        elif name in ("up", "down"):
            self.loop_sel = (self.loop_sel + (1 if name == "up" else -1)) % 8
        elif name in ("transpose_up", "transpose_down"):
            lp.transpose(sel, 1 if name == "transpose_up" else -1)
        elif name == "quantize":
            lp.quantize(sel, self.cfg["recorder"]["grid"])
        elif name == "save":
            lp.save(clamp(arg or 1, 1, 16))
            ui.toast("Loops guardados")
        elif name == "load":
            ui.toast("Loops cargados" if lp.load(clamp(arg or 1, 1, 16)) else "Sin loops en ese espacio")
        elif name == "export":
            p = lp.export(sel, f"loop{sel + 1}-{time.strftime('%H%M%S')}")
            ui.toast("Exportado" if p else "Nada que exportar")
        else:
            return False
        ui.dirty = True
        return True

    # sampler
    def _act_pad(self, action, arg):
        sp = self.sampler
        ui = self.ui
        if self.pmode != "sampler":
            self.buzzer.play("error")
            return True
        name = action
        if name.startswith("pad_") and name[4:].isdigit():
            i = clamp(int(name[4:]), 1, sampmod.N_PADS) - 1
            self.pad_sel = i
            if sp.pads[i].audio is None:
                self.buzzer.play("error")
            sp.trigger(i)
            return True
        sel = clamp(arg, 1, sampmod.N_PADS) - 1 if arg else self.pad_sel
        p = sp.pads[sel]
        if name in ("pad_rec", "pad_rec_level"):
            if sp.cap_state != "idle":
                done = sp.capture_stop()
                ui.toast("Muestra guardada" if done is not None else "Cancelado")
            else:
                self._ensure_capture()
                sp.capture = self.capture
                ok = sp.capture_start(sel, level=name == "pad_rec_level")
                ui.toast(("Esperando sonido…" if name == "pad_rec_level" else "Grabando…") if ok else sp.warning)
        elif name == "pad_stop_all":
            sp.stop_all()
        elif name == "pad_mode":
            sp.set_param(sel, mode=sampmod.MODES[(sampmod.MODES.index(p.mode) + 1) % 4])
            ui.toast(f"Pad {sel + 1}: {sampmod.MODE_LABELS[sp.pads[sel].mode]}")
        elif name == "pad_reverse":
            sp.edit(sel, "reverse")
        elif name == "pad_normalize":
            sp.edit(sel, "normalize")
        elif name == "pad_loop_xfade":
            sp.edit(sel, "loop_xfade")
        elif name == "pad_chromatic":
            r = sp.set_chromatic(sel)
            ui.toast("Teclado = pad " + str(sel + 1) if r is not None else "Teclado = pads")
            self.apply_router()
        elif name == "pad_undo":
            sp.undo(sel)
        elif name == "pad_trim":
            sp.edit(sel, "silence_trim")
        elif name == "pad_clear":
            sp.edit(sel, "clear")
        elif name in ("pad_next", "pad_prev"):
            self.pad_sel = (self.pad_sel + (1 if name == "pad_next" else -1)) % sampmod.N_PADS
        elif name == "pad_group":
            sp.set_param(sel, group=(p.group + 1) % 5)
        elif name in ("pad_tune_up", "pad_tune_down"):
            sp.set_param(sel, tune=p.tune + (10 if name == "pad_tune_up" else -10))
        elif name == "pad_quant":
            sp.quant = QUANT_ORDER[(QUANT_ORDER.index(sp.quant) + 1) % 3]
            self.cfg.data["sampler"]["quant"] = sp.quant
            ui.toast("Disparo: " + sp.quant)
        elif name in ("kit_next", "kit_prev"):
            kits = sp.kits()
            if kits:
                i = kits.index(sp.kit) if sp.kit in kits else -1
                sp.load_kit(kits[(i + (1 if name == "kit_next" else -1)) % len(kits)])
                self.cfg.data["sampler"]["kit"] = sp.kit
                ui.toast("Kit: " + sp.kit)
        elif name == "kit_save":
            sp.kit = sp.save_kit(sp.kit if sp.kit != "Kit nuevo" else time.strftime("Kit-%m%d-%H%M"))
            self.cfg.data["sampler"]["kit"] = sp.kit
            ui.toast("Kit guardado: " + sp.kit)
        else:
            return False
        ui.dirty = True
        return True

    # grabador
    def _act_rec(self, name, arg):
        r = self.recorder
        ui = self.ui
        rc = self.cfg.data["recorder"]
        if name == "play":
            if r.playing:
                r.stop_play()
            elif r.tracks or self._pick_take():
                r.play()
        elif name == "stop_play":
            r.stop_play()
        elif name == "overdub":
            if r.active:
                self.do("rec_toggle")
            else:
                if not r.tracks:
                    self._pick_take()
                if self.recorder.audio_in:
                    self._ensure_capture()
                r.start(overdub=True)
                self.buzzer.play("rec")
        elif name == "marker":
            r.add_marker()
            ui.toast("Marcador")
        elif name == "count_in":
            r.count_in = rc["count_in"] = (r.count_in + 1) % 3
            ui.toast(f"Cuenta previa: {r.count_in} compás(es)")
        elif name == "click":
            r.click = rc["click"] = not r.click
            ui.toast("Clic " + ("sí" if r.click else "no"))
        elif name == "audio":
            r.audio_in = rc["audio_in"] = not r.audio_in
            if r.audio_in:
                self._ensure_capture()
            ui.toast("Audio de la tarjeta " + ("sí" if r.audio_in else "no"))
        elif name == "quantize":
            r.start_quant = rc["quant"] = QUANT_ORDER[(QUANT_ORDER.index(r.start_quant) + 1) % 3]
            ui.toast("Inicio: " + r.start_quant)
        elif name == "quantize_now":
            r.quantize(rc["grid"])
            ui.toast("Notas cuantizadas " + rc["grid"])
        elif name == "punch":
            if r.punch:
                r.punch = None
                ui.toast("Punch apagado")
            else:
                b = r.pos_beats() if r.active else 0.0
                r.punch = (b, b + 8 * 4)
                ui.toast("Punch: 8 compases desde aquí")
        elif name == "track_mute":
            if r.tracks:
                i = clamp(arg - 1, 0, len(r.tracks) - 1) if arg else self.rec_sel % len(r.tracks)
                r.set_track(i, muted=not r.tracks[i].muted)
                self.rec_sel = (i + 1) % len(r.tracks)
        elif name == "render":
            if r.project:
                threading.Thread(target=r.render, args=(r.project,), daemon=True).start()
                ui.toast("Convirtiendo a WAV…")
        elif name == "delete":
            if r.project and r.delete(r.project):
                r.tracks = []
                ui.toast("Borrado")
        elif name == "new":
            r.tracks, r.project = [], None
            ui.toast("Proyecto nuevo")
        elif name in ("prev", "next"):
            files = r.files()
            if files:
                names = [f["name"][:-4] for f in files]
                i = names.index(r.project) if r.project in names else -1
                r.load(names[(i + (1 if name == "next" else -1)) % len(names)])
                ui.toast("Toma: " + r.project)
        else:
            return False
        ui.dirty = True
        return True

    def _pick_take(self):
        files = self.recorder.files()
        if not files:
            return False
        try:
            self.recorder.load(files[0]["name"][:-4])
            return True
        except (OSError, ValueError, IndexError):
            return False

    # sintetizador y extras
    def _act_synth(self, action, arg):
        c = self.cfg.data
        ui = self.ui
        if action == "arp_toggle":
            on = not self.arp.on
            c["arp"]["on"] = on
            self.arp.set_on(on)
            self.apply_router()
            ui.toast("Arpegiador " + ("sí" if on else "no"))
            self._maybe_stop_transport()
        elif action == "arp_pattern":
            i = (arpmod.PATTERNS.index(self.arp.pattern) + 1) % len(arpmod.PATTERNS)
            self.arp.pattern = c["arp"]["pattern"] = arpmod.PATTERNS[i]
            ui.toast("Arp: " + arpmod.PATTERN_LABELS[self.arp.pattern])
        elif action == "arp_rate":
            rates = list(arpmod.RATES)
            self.arp.rate = c["arp"]["rate"] = rates[(rates.index(self.arp.rate) + 1) % len(rates)]
            ui.toast("Arp: " + self.arp.rate)
        elif action == "arp_octaves":
            self.arp.octaves = c["arp"]["octaves"] = self.arp.octaves % 4 + 1
            ui.toast(f"Arp: {self.arp.octaves} octava(s)")
        elif action == "arp_hold":
            self.arp.hold = c["arp"]["hold"] = not self.arp.hold
            ui.toast("Arp mantener " + ("sí" if self.arp.hold else "no"))
        elif action == "metro_toggle":
            m = c["metronome"]
            m["on"] = not m["on"]
            if m["on"] and not self.transport.running:
                self.transport.start(0.0)
            ui.toast("Metrónomo " + ("sí" if m["on"] else "no"))
            self._maybe_stop_transport()
        elif action == "tap_tempo":
            now = time.monotonic()
            self.taps = [t for t in self.taps if now - t < 2.5] + [now]
            if len(self.taps) >= 3:
                gaps = [b - a for a, b in zip(self.taps, self.taps[1:])]
                bpm = int(round(60.0 / (sum(gaps) / len(gaps))))
                self.style.set_tempo(bpm)
                c["styles"]["tempo"] = self.style.tempo
                ui.toast(f"Tempo {self.style.tempo}")
        elif action in ("fav_toggle", "fav_next", "fav_prev"):
            self._favorites(action)
        elif action in ("sf_next", "sf_prev"):
            self._step_soundfont(1 if action == "sf_next" else -1)
        elif action in ("octave_up", "octave_down"):
            self.set_transpose(c["transpose"] + (12 if action == "octave_up" else -12))
        elif action == "layer_toggle":
            self._layer()
        elif action == "split_toggle":
            self._split()
        elif action == "sustain_latch":
            c["sustain_latch"] = not c["sustain_latch"]
            self.sustain_on = False
            ui.toast("Sustain " + ("fijo (toque/toque)" if c["sustain_latch"] else "momentáneo"))
        elif action == "home_page":
            ui.page ^= 1
            ui.dirty = True
        else:
            return False
        return True

    def _favorites(self, action):
        favs = self.cfg.data["favorites"]
        ch = self.cfg["channels"][0]
        cur = {"sf": ch["sf"], "bank": ch["bank"], "prog": ch["prog"]}
        name = self.screen_info()["instrument"]
        if action == "fav_toggle":
            for f in favs:
                if all(f[k] == cur[k] for k in cur):
                    favs.remove(f)
                    self.ui.toast("Quitado de favoritos")
                    return
            favs.append(dict(cur, name=name))
            self.ui.toast("Favorito ★ " + name)
        elif favs:
            idx = next((i for i, f in enumerate(favs) if all(f[k] == cur[k] for k in cur)), -1)
            f = favs[(idx + (1 if action == "fav_next" else -1)) % len(favs)]
            ch.update(sf=f["sf"], bank=f["bank"], prog=f["prog"])
            self.apply_channel(0)
            self.ui.toast("★ " + f.get("name", ""))
        else:
            self.ui.toast("Sin favoritos")

    def _step_soundfont(self, d):
        names = sorted(f for f in os.listdir(self.sf_dir) if f.lower().endswith(".sf2")) if os.path.isdir(self.sf_dir) else []
        if not names:
            return
        ch = self.cfg.data["channels"][0]
        i = names.index(ch["sf"]) if ch["sf"] in names else -1
        ch["sf"] = names[(i + d) % len(names)]
        insts = self.instruments(ch["sf"])
        if insts:
            first = next((x for x in insts if x["bank"] == 0), insts[0])
            ch["bank"], ch["prog"] = first["bank"], first["prog"]
        self.apply_channel(0)
        self.ui.toast("SF: " + ch["sf"][:24])

    def _layer(self):
        c = self.cfg.data
        zones = c["zones"]
        if len(zones) > 1 and any(z.get("out") == 2 and z["lo"] == 0 and z["hi"] == 127 for z in zones):
            c["zones"] = [{"in": 0, "out": 0, "lo": 0, "hi": 127, "tr": 0, "on": True}]
            self.ui.toast("Layer no")
        else:
            c["zones"] = [{"in": 0, "out": 1, "lo": 0, "hi": 127, "tr": 0, "on": True},
                          {"in": 0, "out": 2, "lo": 0, "hi": 127, "tr": 0, "on": True}]
            c["channels"][1].update(sf=c["channels"][0]["sf"], bank=0, prog=48)
            self.apply_channel(1)
            self.ui.toast("Layer: piano + cuerdas")
        self.synth.cmds([f"cc {i} 123 0" for i in range(16)])
        self.apply_router()

    def _split(self):
        c = self.cfg.data
        sp = int(c["styles"]["split"])
        zones = c["zones"]
        if len(zones) > 1 and any(z["hi"] == sp for z in zones):
            c["zones"] = [{"in": 0, "out": 0, "lo": 0, "hi": 127, "tr": 0, "on": True}]
            self.ui.toast("Split no")
        else:
            c["zones"] = [{"in": 0, "out": 2, "lo": 0, "hi": sp, "tr": 0, "on": True},
                          {"in": 0, "out": 1, "lo": sp + 1, "hi": 127, "tr": 0, "on": True}]
            c["channels"][1].update(sf=c["channels"][0]["sf"])
            c["channels"][2].update(sf=c["channels"][0]["sf"], bank=0, prog=32)
            self.apply_channel(1)
            self.apply_channel(2)
            self.ui.toast(f"Split en {sp}: bajo + piano")
        self.synth.cmds([f"cc {i} 123 0" for i in range(16)])
        self.apply_router()

    def set_sustain(self, down):
        """Pedal de sustain. Con 'sustain_latch' cada pulsación lo enciende o lo apaga."""
        if self.cfg["sustain_latch"]:
            if not down:
                return
            self.sustain_on = not self.sustain_on
            val = self.sustain_on
        else:
            val = down
        self.synth.cmds([f"cc {ch} 64 {127 if val else 0}" for ch in self.active_channels()])

    # --- ajustes por modo al cambiar -------------------------------------------------------
    def leave_mode(self, old, new):
        if old == new:
            return
        if old == "styles" and self.style.playing:
            self.style.press("stop")
        elif old == "sampler":
            self.sampler.stop_all()
            self.leds.ring_cells = None
        elif old == "looper":
            self.leds.ring_dot = None
            if self.cfg["looper"].get("parar_al_salir", True):
                self._stop_loops()                 # al salir del Looper se paran (decidido por Ilmer)
        if self.recorder.active and old == "recorder":
            pass
        self.apply_router()
        self._maybe_stop_transport()

    def router_zones(self):
        """Zonas del router: en el sampler el teclado va al canal del sampler."""
        if self.pmode == "sampler":
            return [{"in": 0, "out": sampmod.CH + 1, "lo": 0, "hi": 127, "tr": 0, "on": True}]
        la = self.cfg["layer_all"]
        if la["on"]:
            # Lo que entra por el canal «in» se copia a cada canal que suena (sin silenciar, respetando el solo,
            # batería incluida); los demás canales de entrada (estilos de la organeta) siguen a su canal.
            # Solo los canales con la casilla «Junto» marcada entran en la mezcla.
            src = int(la["in"])
            chans = set(la.get("chans", range(16)))
            if src - 1 in chans:
                zones = [{"in": 0, "out": 0, "lo": 0, "hi": 127, "tr": 0, "on": True}]
            else:                           # el canal de entrada no suena por sí mismo; los demás siguen a su canal
                zones = [{"in": c + 1, "out": c + 1, "lo": 0, "hi": 127, "tr": 0, "on": True}
                         for c in range(16) if c != src - 1]
            for c in range(16):
                if c != src - 1 and c in chans and not self.silent(c):
                    zones.append({"in": src, "out": c + 1, "lo": 0, "hi": 127, "tr": 0, "on": True, "layer": True})
            return zones
        return self.cfg["zones"]
