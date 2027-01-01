"""Multipistas (0.29.0): platos, voz, deshacer, mezcla, importación del Grabador viejo y pantallas."""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "midistudio"))

from midistudio import audioio, midifile, multipistas as mpmod  # noqa: E402
from midistudio.config import Config, migrate_029  # noqa: E402
from midistudio.transport import Transport  # noqa: E402


class FakeSynth:
    def __init__(self):
        self.out = []
        self.loaded = []

    def running(self):
        return True

    def send(self, lines):
        self.out += [lines] if isinstance(lines, str) else list(lines)

    def select(self, ch, path, bank, prog):
        self.out.append(f"select {ch} {path} {bank} {prog}")

    def load_sf(self, path):
        self.loaded.append(path)
        return 7

    def unload_sf(self, path):
        pass

    def __getattr__(self, name):                   # router, cmds, gain… no hacen falta aquí
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **k: ""


class FakeCapture:
    running = True
    recording = False
    level = 0.3

    def start(self):
        return True

    def begin(self):
        self.recording = True
        self.t0 = time.monotonic()
        return self.t0

    def end(self):
        self.recording = False
        return np.full(4800, 0.25, dtype=np.float32), self.t0


def make(tmp_path):
    mp = mpmod.Multipistas(str(tmp_path / "mp"), FakeSynth(), Transport(bpm=120))
    mp.open()
    return mp


def note(mp, n, on=True):
    mp.note_in({"type": "note_on" if on else "note_off", "ch": 0, "num": n, "val": 100 if on else 0})


def test_sync_with_first_note_then_undo(tmp_path):
    mp = make(tmp_path)
    assert mp.tap_plato(2) == "armed" and mp.rec_i == 2
    note(mp, 60)                                   # la primera nota arranca la grabación
    assert mp.state == "rec"
    time.sleep(0.05)
    note(mp, 60, False)
    mp.tap_plato(2)                                # tocar el que graba = parar y guardar
    p = mp.platos[2]
    assert mp.state == "idle" and p.kind == "midi" and len(p.events) == 2 and p.events[0][1][:2] == bytes([0x90, 60])
    # segunda toma encima; «Deshacer» devuelve la primera
    mp.tap_plato(2)
    mp.tap_plato(2)                                # segundo toque = grabar ya
    assert mp.state == "rec"
    note(mp, 64)
    mp.stop_rec()
    assert mp.platos[2].events[0][1][1] == 64
    assert mp.undo(2) and mp.platos[2].events[0][1][1] == 60
    # todo quedó en la microSD: al abrir de nuevo sigue ahí
    mp2 = mpmod.Multipistas(mp.root, FakeSynth(), Transport())
    mp2.open(mp.project)
    assert mp2.platos[2].kind == "midi" and mp2.platos[2].events[0][1][1] == 60


def test_held_notes_are_closed_and_drums_not_transposed(tmp_path):
    mp = make(tmp_path)
    mp.transpose = lambda: -12
    mp.set_plato(0, bank=128, prog=0)
    mp.tap_plato(0)
    note(mp, 36)
    mp.stop_rec()                                   # la nota quedó apretada: se cierra sola
    evs = mp.platos[0].events
    assert evs[0][1][1] == 36 and evs[-1][1][0] == 0x80
    mp.tap_plato(1)
    note(mp, 60)
    mp.stop_rec()
    assert mp.platos[1].events[0][1][1] == 48       # lo que suena: una octava abajo


def test_voice_take_is_saved_and_aligned(tmp_path):
    mp = make(tmp_path)
    cap = FakeCapture()
    mp.get_capture = lambda: cap
    mp.set_plato(4, kind="voz", fx="ninguno")
    assert mp.want_kind(4) == "voz"
    assert mp.tap_plato(4) == "armed"
    mp.tap_plato(4)                                 # la voz no espera nota: segundo toque graba
    assert mp.state == "rec" and cap.recording
    time.sleep(0.02)
    assert mp.stop_rec()
    p = mp.platos[4]
    assert p.kind == "voz" and os.path.isfile(mp._file(4, "wav")) and p.length > 0.09
    data, rate = audioio.read_wav(mp._file(4, "wav"))
    assert rate == audioio.RATE and len(data) >= 4800
    path = mp._voice_sf2(p, 0.0)
    assert path and os.path.isfile(path)


def test_mute_solo_mix_and_playback(tmp_path):
    mp = make(tmp_path)
    for i in (0, 1):
        mp.tap_plato(i)
        note(mp, 60 + i)
        time.sleep(0.02)
        note(mp, 60 + i, False)
        mp.stop_rec()
    mp.toggle(1, "solo")
    assert mp.audible(mp.platos[1]) and not mp.audible(mp.platos[0])
    mp.synth.out.clear()
    mp.play()
    time.sleep(0.15)
    assert any(x == "cc 48 7 0" for x in mp.synth.out) and any(x.startswith("noteon 49 61") for x in mp.synth.out)
    mp.pause()
    assert not mp.playing and mp.pos > 0
    mp.stop()
    assert mp.pos == 0.0


def test_projects_and_import_of_old_takes(tmp_path):
    old = tmp_path / "recordings"
    old.mkdir()
    midifile.write_smf(str(old / "toma1.mid"), [("Piano", [(0.0, bytes([0x90, 60, 90])), (1.0, bytes([0x80, 60, 0]))]),
                                                ("Bajo", [(0.0, bytes([0x91, 40, 90])), (2.0, bytes([0x81, 40, 0]))])],
                       bpm=100)
    mp = mpmod.Multipistas(str(tmp_path / "mp"), FakeSynth(), Transport())
    assert mp.import_old(str(old)) == 1
    assert mp.import_old(str(old)) == 0               # solo una vez
    assert os.path.isfile(old / "toma1.mid")           # las tomas viejas no se borran
    mp.open("Grabador toma1")
    assert mp.bpm == 100 and [p.name for p in mp.platos[:2]] == ["Piano", "Bajo"]
    assert abs(mp.platos[1].length - 1.2) < 0.01        # 2 pulsos a 100 BPM
    name = mp.new_project()
    assert name == "Cancion 2" and set(mp.projects()) >= {"Grabador toma1", "Cancion 2"}
    with open(os.path.join(mp.project_dir(), "proyecto.json")) as f:
        assert len(json.load(f)["platos"]) == 18


def test_old_recorder_actions_are_migrated():
    data = {"cfg_version": 28, "transpose": 0,
            "panel": {"buttons": {"synth": {"f10": "rec_toggle"}, "recorder": {"f1": "rec_marker"}},
                      "ctrl_buttons": {"recorder": {"f1": "rec_render"}}},
            "direct": [{"action": "rec_play"}, {"action": "rec_punch"}],
            "hid": {"keys": {"KEY_P": {"action": "rec_stop_play"}}}}
    out = migrate_029(data)
    assert out["panel"]["buttons"]["synth"]["f10"] == "rec_toggle"
    assert out["panel"]["buttons"]["recorder"]["f1"] == "mp_1"
    assert out["direct"] == [{"action": "mp_play"}]
    assert out["hid"]["keys"]["KEY_P"]["action"] == "mp_stop"


def test_pantallita_multipistas(tmp_path):
    from midistudio.studio import Studio
    cfg = Config(str(tmp_path / "config.json"))
    s = Studio(cfg, sf_dir=str(tmp_path / "sf"))
    s.multi.root = str(tmp_path / "mp")
    s.cfg.save = lambda *a, **k: None
    s.synth = s.multi.synth = FakeSynth()
    s.synth.inst_cache = {}
    s.instruments = lambda sf: [{"bank": 0, "prog": n, "name": f"Inst {n}"} for n in range(10)]
    s.set_panel_mode("recorder", quiet=True)
    ui = s.ui
    assert ui.render().size == (320, 240)
    ui.tap(50, 60)                                   # plato 1, toque corto = esperar la primera nota
    ui.release()
    assert s.multi.state == "armed" and s.multi.rec_i == 0
    assert ui.render().size == (320, 240)
    s.multi.disarm()
    ui._tap_cell("mp:4")
    ui._hold_fire(ui.hold)                            # mantener 2 s = opciones del plato
    assert ui.screen == "mpplato" and s.multi.sel == 4
    for screen in ("mpplato", "mpmas", "mpinst"):
        ui.open(screen)
        assert ui.render().size == (320, 240)
    ui.open("mpinst")
    ui._activate({"id": "mpi:3"})
    assert s.multi.platos[4].prog == 3 and ui.screen == "mpplato"
    ui._activate({"id": "mpp:kind"})
    assert s.multi.want_kind(4) == "voz"
    zones = s.router_zones()                          # plato de voz: el teclado suena normal
    assert all(z["out"] != 53 for z in zones)
    ui._activate({"id": "mpp:kind"})
    assert any(z["out"] == 53 for z in s.router_zones())
    ui._tap_cell("mpc:mas")
    assert ui.screen == "mpmas"
    ui._activate({"id": "mpm:bpm+"})
    assert s.multi.bpm == 101
    s.transport.stop()


def test_midi_clock_from_the_yamaha_sets_tempo_and_beat():
    from midistudio.alsaseq import parse_aseqdump
    from midistudio.midiclock import ClockFollower
    assert parse_aseqdump(" 20:0   Clock")["type"] == "clock"
    assert parse_aseqdump(" 20:0   Start")["type"] == "start"
    now = [100.0]
    tr = Transport(bpm=100, clock=lambda: now[0])
    f = ClockFollower(tr, clock=lambda: now[0])
    f.event("start")
    spt = 60.0 / 90 / 24                            # la Yamaha a 90 BPM
    for k in range(24 * 3 + 1):
        f.event("clock", now[0])
        now[0] += spt
    assert abs(tr.bpm - 90) < 0.5 and tr.running and f.playing
    assert abs(tr.now_beat() - 3.0 - spt * 90 / 60) < 0.05     # el transporte va en el mismo tiempo
    f.event("stop")
    assert not f.playing
    tr.stop()
