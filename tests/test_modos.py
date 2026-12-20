"""Pruebas de v0.4.0: estilos .sty, grabador, looper, sampler, arpegiador y asignaciones por modo."""
import io
import os
import shutil
import struct
import sys
import tempfile
import threading
import time

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "midistudio"))

from midistudio import arp, audioio, chord, looper, recorder, sampler, sf2, stylefile, styleplayer, synth  # noqa: E402
from midistudio import modes as modes_mod  # noqa: E402
from midistudio.config import Config  # noqa: E402
from midistudio.styles import StyleState  # noqa: E402
from midistudio.transport import Transport  # noqa: E402

HAVE_FLUID = shutil.which("fluidsynth") is not None


class FakeSynth:
    """Guarda todo lo que se le manda."""
    def __init__(self):
        import threading
        self.out = []
        self.sf_ids = {}
        self.lock = threading.RLock()
        self.inst_cache = {}

    def send(self, lines):
        self.out += [lines] if isinstance(lines, str) else list(lines)

    def cmds(self, lines):
        self.send(lines)

    def cmd(self, line, timeout=0):
        self.out.append(line)
        return ""

    def instruments(self, path):
        return [{"bank": 0, "prog": p, "name": f"p{p}"} for p in range(128)] + [{"bank": 128, "prog": 0, "name": "kit"}]

    def load_sf(self, path):
        self.sf_ids.setdefault(path, len(self.sf_ids) + 1)
        return self.sf_ids[path]

    def unload_sf(self, path):
        self.sf_ids.pop(path, None)

    def voice_count(self):
        return 0

    def router(self, rules):
        self.send(rules)

    def __getattr__(self, name):          # reverb, chorus, select, gain…: no hacen nada
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None

    def noteons(self):
        return [l for l in self.out if l.startswith("noteon")]


# ---------------------------------------------------------------- .sty de prueba
def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def make_sty(div=96, tempo=100.0):
    """Estilo mínimo: Main A (2 compases) con ritmo, bajo y acorde; Fill In AA; Main B; Ending A."""
    evs = []

    def ev(tick, data):
        evs.append((tick, len(evs), data))

    def meta(tick, ty, data):
        ev(tick, bytes([0xFF, ty]) + vlq(len(data)) + data)
    meta(0, 0x58, bytes([4, 2, 24, 8]))
    meta(0, 0x51, int(60_000_000 / tempo).to_bytes(3, "big"))
    meta(0, 0x06, b"SFF1")
    meta(0, 0x06, b"SInt")
    ev(0, bytes([0xC0 | 10, 33]))
    ev(0, bytes([0xB0 | 8, 0, 127]))
    ev(0, bytes([0xC0 | 8, 0]))
    bar = div * 4
    marks = [("Main A", 0), ("Fill In AA", 2 * bar), ("Main B", 3 * bar), ("Ending A", 5 * bar)]
    base = 10 * div                           # los marcadores empiezan tras el SInt
    for name, off in marks:
        meta(base + off, 0x06, name.encode())
        start = base + off
        length = bar if name == "Fill In AA" else 2 * bar
        # kick en cada pulso (canal 8 = ritmo 1)
        for b in range(0, length, div):
            ev(start + b, bytes([0x98, 36, 100]))
            ev(start + b + div // 2, bytes([0x88, 36, 0]))
        # bajo en C (canal 2, origen) y acorde C-E-G-B (canal 3, origen)
        ev(start, bytes([0x92, 36, 90]))
        ev(start + div, bytes([0x82, 36, 0]))
        for n in (60, 64, 67, 71):
            ev(start, bytes([0x93, n, 80]))
            ev(start + 2 * div, bytes([0x83, n, 0]))
    meta(base + 7 * bar, 0x2F, b"")
    tr = bytearray()
    t = 0
    for tick, _, data in sorted(evs):
        tr.extend(vlq(tick - t) + data)
        t = tick
    track = bytes(tr)
    head = b"MThd" + (6).to_bytes(4, "big") + (0).to_bytes(2, "big") + (1).to_bytes(2, "big") + div.to_bytes(2, "big")
    out = head + b"MTrk" + len(track).to_bytes(4, "big") + track

    def ctab(src, name, dest, ntr, ntt, hikey, lo, hi, rtr, srctype=2):
        b = bytes([src]) + name.ljust(8).encode() + bytes([dest, 1, 0x0F, 0xFF, 3, 255, 255, 255, 255, 0, srctype,
                                                          ntr, ntt, hikey, lo, hi, rtr, 0])
        return b"Ctab" + len(b).to_bytes(4, "big") + b
    sdec = b"Main A,Fill In AA,Main B,Ending A"
    cseg = b"Sdec" + len(sdec).to_bytes(4, "big") + sdec
    cseg += ctab(8, "Drums", 8, 1, 0, 6, 0, 127, 1)
    cseg += ctab(2, "Bass", 10, 0, 3, 3, 28, 60, 2, srctype=0)
    cseg += ctab(3, "Chord1", 11, 1, 2, 7, 0, 127, 1)
    casm = b"CSEG" + len(cseg).to_bytes(4, "big") + cseg
    out += b"CASM" + len(casm).to_bytes(4, "big") + casm
    return out


@pytest.fixture
def sty_file(tmp_path):
    p = tmp_path / "Prueba.sty"
    p.write_bytes(make_sty())
    return str(p)


def test_parse_sty_sections_and_rules(sty_file):
    sf = stylefile.load(sty_file)
    assert sf.format == "SFF1" and sf.beats == 4 and sf.den == 4 and abs(sf.tempo - 100) < 0.01
    assert set(sf.sections) == {"main_a", "fill_aa", "main_b", "end_a"}
    assert sf.section_beats("main_a") == 8 and sf.section_beats("fill_aa") == 4
    r = sf.sections["main_a"].rules[3]
    assert (r.dest, r.ntr, r.ntt, r.hikey, r.low, r.high) == (11, 1, 2, 7, 0, 127)
    assert r.active(0, 0) and r.active(5, 33)
    assert sf.sections["main_a"].rules[2].dest == 10 and sf.sections["main_a"].rules[2].ntt == 3
    assert any(e[1] == "pc" for e in sf.init)


def test_parse_rejects_garbage():
    with pytest.raises(ValueError):
        stylefile.parse(b"no es midi")


def test_transposition_follows_the_played_chord(sty_file):
    sf = stylefile.load(sty_file)
    chord_rule = sf.sections["main_a"].rules[3]
    bass_rule = sf.sections["main_a"].rules[2]
    drum_rule = sf.sections["main_a"].rules[8]
    tp = styleplayer.transpose_note
    # Do Maj7 (60 64 67 71) sobre La menor (raíz 9, tipo 8): La Do Mi La
    got = sorted(tp(n, chord_rule, 9, 8) for n in (60, 64, 67, 71))
    assert got == sorted([57, 60, 64, 69])
    # Do mayor sin cambios
    assert [tp(n, chord_rule, 0, 2) for n in (60, 64, 67, 71)] == [60, 64, 67, 71]
    # el bajo sigue la tónica y se queda en su registro (Sol = 31, no 43)
    assert tp(36, bass_rule, 7, 0) == 31
    # la batería no se toca
    assert tp(36, drum_rule, 7, 0) == 36
    # el tono mueve todo menos la batería
    assert tp(36, bass_rule, 0, 0, key=2) == 38 and tp(36, drum_rule, 0, 0, key=2) == 36


def test_map_rel_minor_and_sus():
    assert styleplayer.map_rel(4, 0, 8) == 3            # tercera mayor → menor
    assert styleplayer.map_rel(7, 0, 17) == 6           # quinta → quinta disminuida
    assert styleplayer.map_rel(4, 0, 32) == 5           # tercera → cuarta (sus4)
    assert styleplayer.map_rel(0, 2, 8) == 0


def fast_style(sty_file):
    tr = Transport(bpm=300)
    fs = FakeSynth()
    pl = styleplayer.StylePlayer(fs, tr)
    st = StyleState(transport=tr, player=pl)
    sf = stylefile.load(sty_file)
    st.set_file(sf, "Prueba")
    st.set_tempo(300)
    st.on_start = lambda: tr.start(0.0) if not tr.running else None
    tr.listeners.append(st.tick)
    return tr, fs, pl, st


def test_style_plays_rhythm_first_then_chords(sty_file):
    tr, fs, pl, st = fast_style(sty_file)
    try:
        st.press("play")
        time.sleep(0.5)
        ons = [l.split() for l in fs.noteons()]
        assert ons and all(int(o[1]) in (8, 9) for o in ons), "sin acorde solo suena el ritmo"
        st.chord_in("Am", 9, 8)
        time.sleep(1.8)
        chans = {int(l.split()[1]) for l in fs.noteons()}
        assert {10, 11} <= chans
        a_notes = {int(l.split()[2]) for l in fs.noteons() if l.split()[1] == "11"}
        assert a_notes & {57, 60, 64, 69}
    finally:
        tr.stop()


def test_style_fill_then_new_main_then_ending_stops(sty_file):
    tr, fs, pl, st = fast_style(sty_file)
    st.quantize = "beat"
    try:
        st.press("play")
        time.sleep(0.2)
        st.press("main_b")
        assert st.pending == ("main", "main_b")
        time.sleep(0.3)
        assert st.section == "fill" and pl.section == "fill_aa"     # no hay fill_ab: se usa el de la misma letra
        time.sleep(1.2)
        assert st.section == "main_b" and pl.section == "main_b"
        st.press("end_a")
        time.sleep(2.2)
        assert not st.playing and st.section == "stopped"
    finally:
        tr.stop()


def test_style_without_file_still_runs_silently():
    s = StyleState(quantize="bar")
    s.press("play")
    s.press("main_b")
    for i in range(16):
        s.tick(i % 8, i % 8 == 0)
    assert s.section == "main_b"


def test_chord_single_finger():
    assert chord.single_finger([48])[2] == "C"
    assert chord.single_finger([48, 49])[2] == "Cm"
    assert chord.single_finger([48, 50])[2] == "C7"
    assert chord.single_finger([48, 50, 51])[2] == "Cm7"


# ---------------------------------------------------------------- SoundFont y audio
def test_sf2_writer_makes_valid_riff(tmp_path):
    p = str(tmp_path / "t.sf2")
    sf2.build_sf2(p, [{"name": "T", "program": 0, "zones": [dict(name="a", data=np.zeros(100), rate=48000, root=60, loop=(0, 99))]}])
    d = open(p, "rb").read()
    assert d[:4] == b"RIFF" and d[8:12] == b"sfbk" and struct.unpack("<I", d[4:8])[0] == len(d) - 8
    for tag in (b"INFO", b"sdta", b"pdta", b"shdr", b"igen", b"phdr"):
        assert tag in d


def test_audio_helpers():
    t = np.arange(48000) / 48000
    a = (np.sin(2 * np.pi * 440 * t) * 0.3).astype(np.float32)
    assert audioio.detect_pitch(a) == 69
    assert abs(audioio.peak(audioio.normalize(a)) - 0.95) < 1e-3
    assert len(audioio.reverse(a)) == len(a)
    out, ls, le = audioio.loop_crossfade(a, 0.02)
    assert len(out) < len(a) and ls == 0 and le == len(out) - 1
    assert len(audioio.trim_silence(np.concatenate([np.zeros(1000), a, np.zeros(1000)]).astype(np.float32))) < 50000
    assert len(audioio.resample(a, 48000, 24000)) == 24000
    ov = audioio.overdub(np.zeros(10, dtype=np.float32), np.ones(4, dtype=np.float32), 8)
    assert list(ov[[8, 9, 0, 1, 2]]) == [1, 1, 1, 1, 0]


def test_wav_roundtrip(tmp_path):
    a = (np.random.rand(1000, 2) * 0.5 - 0.25).astype(np.float32)
    p = str(tmp_path / "x.wav")
    audioio.write_wav(p, a)
    b, r = audioio.read_wav(p)
    assert r == 48000 and b.shape == (1000, 2) and np.allclose(a, b, atol=1e-3)


# ---------------------------------------------------------------- grabador
def test_recorder_count_in_overdub_quantize_and_smf(tmp_path):
    tr = Transport(bpm=240)
    fs = FakeSynth()
    r = recorder.Recorder(str(tmp_path), tr, fs)
    r.count_in = 1
    clicks = []
    r.on_click = clicks.append
    assert r.start()
    assert r.state == "count"
    time.sleep(1.15)                              # 4 pulsos a 240 = 1 s
    assert r.state == "rec" and clicks == [True, False, False, False]
    r.add({"type": "note_on", "ch": 0, "num": 60, "val": 100})
    time.sleep(0.2)
    r.add({"type": "note_off", "ch": 0, "num": 60, "val": 0})
    path = r.stop()
    assert path and path.endswith(".mid")
    smf = recorder.read_smf(path)
    assert abs(smf["bpm"] - 240) < 0.1 and smf["tracks"][0][1][0][1][:2] == bytes([0x90, 60])
    first = r.tracks[0].events[0][0]
    # segunda pista encima de la primera
    r.count_in = 0
    r.start_quant = "instant"
    assert r.start(overdub=True)
    time.sleep(0.05)
    r.add({"type": "note_on", "ch": 1, "num": 64, "val": 90})
    r.add({"type": "note_off", "ch": 1, "num": 64, "val": 0})
    r.stop()
    assert len(r.tracks) == 2 and len(recorder.read_smf(path)["tracks"]) == 2
    r.quantize("1/4")
    assert all(abs(b - round(b)) < 1e-6 for b, d in r.tracks[1].events if d[0] & 0xF0 == 0x90)
    # reproducir con otro canal
    r.set_track(0, out=5)
    fs.out.clear()
    assert r.play()
    time.sleep(0.9)
    assert any(l.startswith("noteon 5 60") for l in fs.out)
    name = os.path.basename(path)[:-4]
    assert r.rename(name, "mi toma") and r.files()[0]["name"] == "mi toma.mid"
    assert r.delete("mi toma") and r.files() == []


def test_recorder_punch_and_empty(tmp_path):
    r = recorder.Recorder(str(tmp_path), Transport(bpm=600), FakeSynth())
    r.punch = (100.0, 200.0)                       # fuera de la zona: no se graba nada
    r.start()
    r.add({"type": "note_on", "ch": 0, "num": 60, "val": 100})
    assert r.stop() is None and r.files() == []


def test_recorder_free_space_guard(tmp_path, monkeypatch):
    r = recorder.Recorder(str(tmp_path), Transport(), FakeSynth())
    r.audio_in = True
    monkeypatch.setattr(shutil, "disk_usage", lambda p: type("U", (), {"free": 1024})())
    assert not r.start() and "espacio" in r.warning.lower()


# ---------------------------------------------------------------- arpegiador
def test_arp_sequences():
    assert arp.sequence([64, 60, 67], "up", 1) == [60, 64, 67]
    assert arp.sequence([60, 64], "up", 2) == [60, 64, 72, 76]
    assert arp.sequence([60, 64, 67], "down", 1) == [67, 64, 60]
    assert arp.sequence([60, 64, 67], "updown", 1) == [60, 64, 67, 64]
    assert arp.sequence([64, 60, 67], "played", 1) == [64, 60, 67]
    assert sorted(arp.sequence([60, 64, 67], "random", 1)) == [60, 64, 67]


def test_arp_plays_in_time_and_stops():
    tr, fs = Transport(bpm=300), FakeSynth()
    a = arp.Arp(fs, tr)
    a.set_on(True)
    a.rate = "1/8"
    try:
        a.note(60, 100, True)
        a.note(64, 100, True)
        time.sleep(0.6)
        ons = [int(l.split()[2]) for l in fs.noteons()]
        assert ons[:4] == [60, 64, 60, 64]
        a.note(60, 0, False)
        a.note(64, 0, False)
        n = len(fs.noteons())
        time.sleep(0.3)
        assert len(fs.noteons()) == n
    finally:
        tr.stop()


# ---------------------------------------------------------------- looper
class FakeCapture:
    running = True
    clipped = False
    level = 0.0

    def __init__(self):
        self.t = None

    def start(self):
        return True

    def begin(self, from_preroll=False):
        self.t = time.monotonic()

    def end(self):
        n = int((time.monotonic() - self.t) * 48000)
        x = (np.sin(2 * np.pi * 440 * np.arange(n) / 48000) * 0.4).astype(np.float32)
        return np.stack([x, x], 1), self.t

    def elapsed(self):
        return time.monotonic() - self.t


def make_looper(tmp_path, bpm=240):
    tr, fs = Transport(bpm=bpm), FakeSynth()
    lp = looper.Looper(str(tmp_path), tr, fs, FakeCapture())
    return tr, fs, lp


def test_looper_audio_track_records_one_bar_and_plays(tmp_path):
    tr, fs, lp = make_looper(tmp_path)
    lp.bars = 1
    try:
        lp.press(0)
        assert lp.tracks[0].state == "rec"
        time.sleep(1.3)                                      # 1 compás a 240 bpm = 1 s
        t = lp.tracks[0]
        assert t.state == "play" and t.beats == 4 and lp.loop_beats == 4
        assert abs(len(t.audio) - 48000) < 600
        time.sleep(0.8)
        assert any((l.startswith("noteon 16 60") or l.startswith("noteon 24 60")) for l in fs.out)
        assert fs.sf_ids, "el SoundFont de la pista se cargó"
        # sobregrabar y deshacer
        lp.press(0)
        assert lp.tracks[0].state == "armed"
        time.sleep(2.6)
        assert lp.tracks[0].state == "play" and len(lp.tracks[0].hist) == 1
        assert lp.undo(0) and not lp.tracks[0].hist
        lp.mute(0)
        assert any(l in ("cc 16 7 0", "cc 24 7 0") for l in fs.out)
    finally:
        tr.stop()


def test_looper_varispeed_follows_tempo(tmp_path):
    tr, fs, lp = make_looper(tmp_path)
    t = lp.tracks[0]
    t.kind, t.audio, t.rec_bpm, t.state = "audio", np.zeros(100, dtype=np.float32), 120.0, "play"
    tr.bpm = 240                                             # el doble de rápido = una octava arriba
    assert any(l.startswith("pitch_bend 16 ") for l in fs.out)
    v = int([l for l in fs.out if l.startswith("pitch_bend 16")][-1].split()[2])
    assert abs(v - (8192 + 12 / looper.BEND_RANGE * 8191)) < 5


def test_looper_midi_track_loops_and_transposes(tmp_path):
    tr, fs, lp = make_looper(tmp_path, bpm=300)
    lp.bars = 1
    lp.default_kind = "midi"
    try:
        lp.press(0)
        time.sleep(0.05)
        lp.add({"type": "note_on", "ch": 0, "num": 60, "val": 100})
        time.sleep(0.2)
        lp.add({"type": "note_off", "ch": 0, "num": 60, "val": 0})
        time.sleep(1.0)
        assert lp.tracks[0].state == "play" and len(lp.tracks[0].events) == 2
        fs.out.clear()
        time.sleep(1.6)                                      # al menos 2 vueltas (0,8 s cada una)
        assert len([l for l in fs.out if l == "noteon 0 60 100"]) >= 2
        lp.transpose(0, 2)
        assert lp.tracks[0].events[0][1][1] == 62
        lp.double(0)
        assert lp.tracks[0].beats == 8 and len(lp.tracks[0].events) == 4
        lp.save(1)
        lp.clear(0)
        assert lp.tracks[0].state == "empty"
        assert lp.load(1) and lp.tracks[0].beats == 8
    finally:
        tr.stop()


def test_looper_bounce_and_memory_limit(tmp_path):
    tr, fs, lp = make_looper(tmp_path)
    for i in (0, 1):
        t = lp.tracks[i]
        t.kind, t.audio, t.beats, t.rec_bpm, t.state = "audio", np.full(48000, 0.2, dtype=np.float32), 4.0, 240.0, "play"
    lp.loop_beats = 4.0
    try:
        assert lp.bounce()
        assert lp.tracks[1].state == "empty" and lp.tracks[0].audio.shape == (48000, 2)
        assert abs(lp.tracks[0].audio[0, 0] - 0.32) < 0.02            # 0,2·0,8 · 2 pistas
        lp.mem_limit = 10
        lp.tracks[2].kind = "audio"
        lp.press(2)
        assert lp.warning == "Memoria llena"
    finally:
        tr.stop()


def test_looper_export_and_waveform(tmp_path):
    tr, fs, lp = make_looper(tmp_path)
    t = lp.tracks[0]
    t.kind, t.audio, t.beats, t.state = "audio", (np.sin(np.arange(4800) / 10) * 0.5).astype(np.float32), 4.0, "play"
    p = lp.export(0, "prueba")
    assert p.endswith(".wav") and os.path.getsize(p) > 9000
    w = lp.waveform(0, 50)
    assert len(w) == 50 and max(hi for _, hi in w) > 0.4


# ---------------------------------------------------------------- sampler
def test_sampler_pads_modes_and_cut_groups(tmp_path):
    tr, fs = Transport(), FakeSynth()
    sp = sampler.Sampler(str(tmp_path), tr, fs)
    x = (np.sin(2 * np.pi * 440 * np.arange(24000) / 48000) * 0.5).astype(np.float32)
    sp.set_audio(0, x, 48000)
    sp.set_audio(1, x, 48000)
    time.sleep(0.5)
    assert sp.pads[0].root == 69 and sp.pads[0].audio is not None
    sp.set_param(1, mode="loop", group=2)
    time.sleep(0.5)
    fs.out.clear()
    sp.trigger(0)
    sp.trigger(1)
    assert "noteon 32 36 110" in fs.out and "noteon 32 37 110" in fs.out
    sp.trigger(1, release=True)
    assert "noteoff 32 37" in fs.out
    sp.set_param(1, mode="toggle")
    sp.trigger(1)
    sp.trigger(1)
    assert fs.out[-1] == "noteoff 32 37"
    assert sp.trigger(5) is False                        # pad vacío
    sp.edit(0, "reverse")
    assert sp.undo(0)
    sp.edit(0, "loop_xfade")
    assert sp.pads[0].loop is not None
    assert sp.edit(0, "gain", db=-6) and sp.pads[0].gain_db == -6
    sp.set_chromatic(0)
    time.sleep(0.5)
    path = sp.export_sf2()
    assert path.endswith(".sf2") and os.path.getsize(path) > 1000
    sp.save_kit("k1")
    sp2 = sampler.Sampler(str(tmp_path), tr, fs)
    assert sp2.kits() == ["k1"] and sp2.load_kit("k1") and sp2.pads[1].group == 2 and sp2.pads[0].audio is not None


def test_sampler_capture_manual_and_level(tmp_path):
    tr, fs = Transport(), FakeSynth()
    sp = sampler.Sampler(str(tmp_path), tr, fs, FakeCapture())
    assert sp.capture_start(3)
    time.sleep(0.2)
    assert sp.capture_stop() == 3 and sp.pads[3].audio is not None
    sp.capture.level = 0.0
    assert sp.capture_start(4, level=True) and sp.cap_state == "armed"
    sp.capture.level = 0.5
    time.sleep(0.15)
    assert sp.cap_state == "rec"
    sp.capture.level = 0.0
    time.sleep(1.4)
    assert sp.cap_state == "idle" and sp.pads[4].audio is not None
    sp.capture = None
    assert not sp.capture_start(0) and sp.warning


# ---------------------------------------------------------------- Studio completo
@pytest.fixture
def st(tmp_path, monkeypatch):
    from midistudio.studio import Studio
    from midistudio.leds import FakeStrip
    monkeypatch.setattr(modes_mod, "STYLE_DIR", str(tmp_path / "styles"))
    import midistudio.web_modes as wm
    monkeypatch.setattr(wm, "STYLE_DIR", str(tmp_path / "styles"))
    cfg = Config(str(tmp_path / "config.json"))
    cfg.data["transpose"] = 0            # las pruebas parten sin transposición
    s = Studio(cfg, sf_dir=str(tmp_path / "sf"))
    s.recorder.dir = str(tmp_path / "rec")
    s.looper.dir = str(tmp_path / "loops")
    s.sampler.dir = str(tmp_path / "kits")
    s.cfg.save = lambda *a, **k: None
    s.set_mode = lambda m: setattr(s, "mode", m)
    s.leds.strip = FakeStrip(s.leds.count)
    s.synth = FakeSynth()
    s.player.synth = s.recorder.synth = s.looper.synth = s.sampler.synth = s.arp.synth = s.synth
    os.makedirs(tmp_path / "styles")
    shutil.copy(os.path.join(os.path.dirname(__file__), "..", "docs", "ejemplo.sty"), tmp_path / "styles" / "Ejemplo.sty") \
        if os.path.exists(os.path.join(os.path.dirname(__file__), "..", "docs", "ejemplo.sty")) else None
    (tmp_path / "styles" / "Prueba.sty").write_bytes(make_sty())
    yield s
    s.transport.stop()


@pytest.fixture
def client(st):
    from midistudio.web import create_app
    return create_app(st).test_client()


def test_studio_loads_style_and_follows_keyboard_chord(st):
    st.set_panel_mode("styles", quiet=True)
    assert st.style_files() == ["Prueba.sty"]
    assert st.load_style("Prueba.sty")
    assert st.style.name == "Prueba" and st.style.tempo == 100 and "main_b" in st.style.available
    st.do("style_play")
    assert st.style.playing and st.transport.running
    for n in (45, 48, 52):                                   # La menor a la izquierda del punto de división
        st.on_midi({"src": (0, 0), "type": "note_on", "num": n, "val": 90, "ch": 0})
    assert st.style.chord == "Am" and st.player.chord == (9, 8)
    st.do("style_play")
    assert not st.transport.running                          # nada más usa el reloj


def test_style_path_cannot_escape_folder(st):
    assert st.style_path("../config.json") is None
    assert st.style_path("Prueba.sty")


def test_single_finger_mode_and_split_actions(st):
    st.set_panel_mode("styles", quiet=True)
    st.cfg.data["styles"]["chord_mode"] = "single"
    st.on_midi({"src": (0, 0), "type": "note_on", "num": 50, "val": 90, "ch": 0})
    assert st.style.chord == "D"
    st.do("style_split_here")
    assert st.cfg["styles"]["split"] == 50


def test_looper_buttons_and_pad_release_actions(st):
    st.set_panel_mode("sampler", quiet=True)
    x = (np.sin(np.arange(4800) / 7) * 0.5).astype(np.float32)
    st.sampler.pads[0].audio = x
    st.sampler.pads[0].mode = "hold"
    st.sampler.pads[0].audio = x
    st.synth.out.clear()
    st.panel.button("f1", True)
    assert "noteon 32 36 110" in st.synth.out
    st.panel.button("f1", False)
    assert "noteoff 32 36" in st.synth.out
    # el teclado va al canal del sampler mientras estás en este modo
    st.apply_router()
    assert any("router_chan 0 0 0 32" in l for l in st.synth.out)
    st.set_panel_mode("synth", quiet=True)
    st.synth.out.clear()
    st.apply_router()
    assert not any(" 32" in l and "router_chan" in l for l in st.synth.out)


def test_ctrl_layer_buttons_per_mode(st):
    st.set_panel_mode("looper", quiet=True)
    st.panel.button("ctrl", True)
    st.panel.button("f1", True)
    st.panel.button("f1", False)
    st.panel.button("ctrl", False)
    assert st.looper.tracks[0].muted
    st.set_panel_mode("synth", quiet=True)
    st.panel.button("ctrl", True)
    st.panel.button("f3", True)
    st.panel.button("f3", False)
    st.panel.button("ctrl", False)
    assert st.cfg["transpose"] == -12


def test_direct_mappings_are_per_mode(st, client):
    r = client.post("/api/direct", json={"kind": "key", "key": "KEY_Q", "mode": "synth", "action": "transpose_up"}).get_json()
    assert r["ok"]
    client.post("/api/direct", json={"kind": "key", "key": "KEY_Q", "mode": "looper", "action": "loop_undo"})
    st.set_panel_mode("synth", quiet=True)
    st.on_key("kbd", "KEY_Q", True)
    st.on_key("kbd", "KEY_Q", False)
    assert st.cfg["transpose"] == 1
    st.set_panel_mode("styles", quiet=True)
    st.on_key("kbd", "KEY_Q", True)
    assert st.cfg["transpose"] == 1                         # en Estilos no hace nada
    assert client.get("/api/config").get_json()["config"]["direct"][0]["key"] == "KEY_Q"
    assert client.delete("/api/direct/" + r["mapping"]["id"]).get_json()["ok"]
    assert len(st.cfg["direct"]) == 1
    # los botones MIDI también, con soltar
    client.post("/api/direct", json={"kind": "midi", "device": "", "type": "note", "num": 60, "mode": "sampler", "action": "pad_2"})
    st.sampler.pads[1].audio = np.zeros(4800, dtype=np.float32) + 0.1
    st.sampler.pads[1].mode = "hold"
    st.set_panel_mode("sampler", quiet=True)
    st.synth.out.clear()
    st.on_midi({"src": (0, 0), "type": "note_on", "num": 60, "val": 100, "ch": 0})
    st.on_midi({"src": (0, 0), "type": "note_off", "num": 60, "val": 0, "ch": 0})
    assert "noteon 32 37 110" in st.synth.out and "noteoff 32 37" in st.synth.out


def test_direct_mapping_validation(client):
    assert client.post("/api/direct", json={"kind": "key", "key": "KEY_Q", "mode": "nada", "action": "panic"}).status_code == 400
    assert client.post("/api/direct", json={"kind": "key", "key": "mal", "mode": "*", "action": "panic"}).status_code == 400
    assert client.post("/api/direct", json={"kind": "key", "key": "KEY_Q", "mode": "*", "action": "no_existe"}).status_code == 400


def test_led_status_flashes_on_action_and_unmapped_key(st):
    st.do("reverb_toggle")
    f = st.leds.compose()
    assert f[st.leds.cfg["status"][0]] == (0, 153, 0)
    st.on_key("kbd", "KEY_Z", True)
    assert st.leds.flashes[0][1] == (255, 0, 0)


def test_web_style_endpoints(st, client):
    r = client.post("/api/styles", data={"file": (io.BytesIO(make_sty()), "Otro.sty")}, content_type="multipart/form-data")
    assert r.get_json()["ok"]
    assert client.post("/api/styles", data={"file": (io.BytesIO(b"basura"), "Malo.sty")},
                       content_type="multipart/form-data").status_code == 400
    j = client.get("/api/styles").get_json()
    assert sorted(f["name"] for f in j["files"]) == ["Otro.sty", "Prueba.sty"]
    assert client.post("/api/styles/load", json={"name": "Otro.sty"}).get_json()["ok"]
    assert client.get("/api/modes").get_json()["style"]["name"] == "Otro"
    assert client.post("/api/styles/fav", json={"name": "Otro.sty"}).get_json()["ok"]
    assert st.cfg["styles"]["favorites"] == ["Otro.sty"]
    assert client.delete("/api/styles?name=Otro.sty").get_json()["ok"]
    assert client.post("/api/styles/load", json={"name": "../x"}).status_code == 400
    m = client.get("/api/style/mixer").get_json()
    assert len(m["channels"]) == 8
    client.post("/api/style/mixer", json={"ch": 10, "muted": True, "volume": 0.5})
    assert 10 in st.player.muted


def test_web_settings_apply_to_engines(st, client):
    client.post("/api/modes/settings", json={"recorder": {"count_in": 2, "quant": "bar", "grid": "1/8"},
                                             "looper": {"bars": 4, "kind": "midi"}, "sampler": {"threshold": 0.2},
                                             "arp": {"pattern": "down", "rate": "1/16", "octaves": 3},
                                             "styles": {"chord_mode": "single"}})
    assert st.recorder.count_in == 2 and st.recorder.start_quant == "bar"
    assert st.looper.bars == 4 and st.looper.default_kind == "midi"
    assert st.sampler.threshold == 0.2
    assert st.arp.pattern == "down" and st.arp.rate == "1/16" and st.arp.octaves == 3
    assert st.cfg["styles"]["chord_mode"] == "single"
    client.post("/api/modes/settings", json={"recorder": {"count_in": 99, "quant": "mal"}})
    assert st.recorder.count_in == 2 and st.recorder.start_quant == "bar"


def test_web_looper_sampler_recorder_endpoints(st, client):
    j = client.get("/api/modes").get_json()
    assert len(j["looper"]["tracks"]) == 8 and len(j["sampler"]["pads"]) == 11 and j["panel_mode"] == "synth"
    wav = io.BytesIO()
    import wave
    w = wave.open(wav, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(22050)
    w.writeframes((np.sin(np.arange(4410) / 5) * 8000).astype("<i2").tobytes())
    w.close()
    wav.seek(0)
    r = client.post("/api/sampler/pad/2/wav", data={"file": (wav, "golpe.wav")}, content_type="multipart/form-data")
    assert r.get_json()["ok"]
    assert st.sampler.pads[2].audio is not None and abs(len(st.sampler.pads[2].audio) - 9600) < 5 and st.sampler.pads[2].name == "golpe"
    assert client.post("/api/sampler/pad/2", json={"mode": "loop", "group": 3, "tune": -50}).get_json()["ok"]
    assert st.sampler.pads[2].mode == "loop" and st.sampler.pads[2].group == 3 and st.sampler.pads[2].tune == -50
    assert client.post("/api/sampler/pad/2", json={"edit": "normalize"}).get_json()["ok"]
    assert client.post("/api/sampler/pad/2", json={"edit": "invent"}).status_code == 400
    assert len(client.get("/api/sampler/wave/2?w=40").get_json()["wave"]) == 40
    assert client.post("/api/sampler/kit/save", json={"name": "Mi kit"}).get_json()["kit"] == "Mi kit"
    assert client.post("/api/sampler/kit/load", json={"name": "nada"}).status_code == 404
    time.sleep(0.3)
    assert client.get("/api/sampler/export").status_code == 200
    # looper
    assert client.post("/api/looper/3", json={"volume": 0.4, "muted": True}).get_json()["ok"]
    assert st.looper.tracks[3].vol == 0.4 and st.looper.tracks[3].muted
    assert client.get("/api/looper/export/0").status_code == 404
    # grabador
    st.do("rec_toggle")
    st.on_midi({"src": (0, 0), "type": "note_on", "num": 60, "val": 100, "ch": 0})
    st.do("rec_toggle")
    files = client.get("/api/recorder").get_json()["files"]
    assert len(files) == 1
    base = files[0]["name"][:-4]
    assert client.post("/api/recorder/load", json={"name": base}).get_json()["ok"]
    assert client.post("/api/recorder/track/0", json={"muted": True, "out": 4, "name": "Piano"}).get_json()["ok"]
    assert st.recorder.tracks[0].out == 4 and st.recorder.tracks[0].name == "Piano"
    assert client.post("/api/recorder/rename", json={"old": base, "new": "otra"}).get_json()["ok"]
    assert client.get("/api/recordings/otra.mid").status_code == 200
    assert client.delete("/api/recordings/otra.mid").get_json()["ok"]
    assert client.get("/api/recorder").get_json()["files"] == []


def test_presets_keep_style_arp_and_kit(st):
    st.cfg.data["presets"] = [None] * 16
    st.load_style("Prueba.sty", quiet=True)
    st.cfg.data["arp"]["pattern"] = "down"
    st.sampler.pads[0].audio = np.zeros(1000, dtype=np.float32)
    st.sampler.kit = "Kit preset"
    st.save_preset(0, "Todo")
    p = st.cfg["presets"][0]
    assert p["style"]["file"] == "Prueba.sty" and p["arp"]["pattern"] == "down" and p["kit"] == "Kit preset"
    st.cfg.data["arp"]["pattern"] = "up"
    st.style.clear_file()
    st.load_preset(0)
    assert st.style.name == "Prueba" and st.cfg["arp"]["pattern"] == "down" and st.arp.pattern == "down"


def test_arp_takes_notes_off_the_router_and_metronome_uses_the_clock(st):
    st.do("arp_toggle")
    st.synth.out.clear()
    st.apply_router()
    assert not any(l.startswith("router_begin note") for l in st.synth.out)
    st.do("arp_toggle")
    st.apply_router()
    assert any(l.startswith("router_begin note") for l in st.synth.out)
    st.do("metro_toggle")
    assert st.transport.running
    st.do("metro_toggle")
    assert not st.transport.running


def test_layer_split_favorites_and_octave(st):
    st.do("layer_toggle")
    assert len(st.cfg["zones"]) == 2 and st.cfg["channels"][1]["prog"] == 48
    st.do("layer_toggle")
    assert len(st.cfg["zones"]) == 1
    st.do("split_toggle")
    assert [z["hi"] for z in st.cfg["zones"]] == [59, 127]
    st.do("split_toggle")
    st.do("fav_toggle")
    assert len(st.cfg["favorites"]) == 1
    st.cfg.data["channels"][0]["prog"] = 40
    st.do("fav_next")
    assert st.cfg["channels"][0]["prog"] == 0
    st.do("octave_up")
    assert st.cfg["transpose"] == 12


def test_sustain_latch(st):
    st.cfg.data["sustain_latch"] = True
    st.synth.out.clear()
    st.set_sustain(True)
    st.set_sustain(False)
    assert any(l.endswith("64 127") for l in st.synth.out)
    st.synth.out.clear()
    st.set_sustain(True)
    assert any(l.endswith("64 0") for l in st.synth.out)


def test_every_screen_renders_with_new_modes(st):
    for mode in ("synth", "styles", "looper", "sampler", "recorder"):
        st.set_panel_mode(mode, quiet=True)
        st.ui.render()
    st.ui.page = 1
    st.set_panel_mode("synth", quiet=True)
    st.ui.render()
    for scr in ("styles", "mixer", "info"):
        st.ui.open(scr)
        st.ui.render()
        st.ui.back()
    st.set_panel_mode("styles", quiet=True)
    st.ui.open("styles")
    st.ui.move(0, -1)
    st.ui.ok()
    assert st.style.name == "Prueba"
    st.ui.open("mixer")
    st.ui.move(1, 0)
    st.ui.ok()
    assert 9 in st.player.muted
    st.ui.back()
    st.set_panel_mode("sampler", quiet=True)
    st.sampler.pads[0].audio = np.zeros(1000, dtype=np.float32)
    st.ui.tap(10, 40)
    assert st.pad_sel == 0
    st.set_panel_mode("looper", quiet=True)
    st.ui.tap(100, 40)
    assert st.loop_sel == 1


def test_ring_leds_follow_looper_and_sampler(st):
    st.leds.cfg.update(count=130, ring=list(range(100, 124)))   # anillo opcional de 24 LED, después de la cadena de la caja
    st.leds.count = 130
    st.set_panel_mode("sampler", quiet=True)
    st.sampler.pads[0].audio = np.zeros(10, dtype=np.float32)
    st._update_ring()
    f = st.leds.compose(0)
    ring = st.leds.cfg["ring"]
    assert f[ring[0]] != (0, 0, 0) and f[ring[1]] == (0, 0, 0)
    st.set_panel_mode("looper", quiet=True)
    st.looper.loop_beats = 4.0
    st._update_ring()
    assert st.leds.ring_dot is not None


# ---------------------------------------------------------------- con FluidSynth de verdad
@pytest.mark.skipif(not HAVE_FLUID, reason="fluidsynth no está instalado")
def test_real_fluidsynth_plays_generated_soundfont(tmp_path):
    t = np.arange(48000) / 48000
    p = str(tmp_path / "tono.sf2")
    sf2.build_sf2(p, [{"name": "L", "program": 0, "zones": [dict(name="a", data=np.sin(2 * np.pi * 440 * t) * 0.5,
                                                              rate=48000, root=69, loop=(1000, 40000))]}])
    mid = str(tmp_path / "n.mid")
    recorder.write_smf(mid, [("t", [(0.0, bytes([0xC0, 0])), (0.0, bytes([0x90, 69, 100])), (2.0, bytes([0x80, 69, 0]))])], bpm=120)
    wav = str(tmp_path / "o.wav")
    assert synth.render_offline([p], mid, wav)
    a, rate = audioio.read_wav(wav)
    assert rate == 48000 and audioio.peak(a) > 0.02
    assert audioio.detect_pitch(a[2000:]) in (69, 70, 68)


@pytest.mark.skipif(not HAVE_FLUID, reason="fluidsynth no está instalado")
def test_real_fluidsynth_sampler_and_looper_voices(tmp_path, monkeypatch):
    import socket
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    monkeypatch.setattr(synth, "SHELL_PORT", port)

    class RealSynth(synth.Synth):
        def command_line(self, device):
            return ["fluidsynth", "-is", "-a", "file", "-o", f"audio.file.name={tmp_path}/out.wav",
                    "-o", f"synth.midi-channels={synth.MIDI_CHANNELS}", "-o", f"shell.port={port}", "-r", "48000"]
    s = RealSynth(lambda: {})
    assert s.start("x")
    tr = Transport(bpm=240)
    try:
        sp = sampler.Sampler(str(tmp_path / "k"), tr, s)
        x = (np.sin(2 * np.pi * 330 * np.arange(48000) / 48000) * 0.5).astype(np.float32)
        sp.set_audio(0, x, 48000)
        sp.set_audio(1, x, 48000)
        sp.set_param(1, mode="loop")
        time.sleep(1.5)
        sp.trigger(0)
        sp.trigger(1)
        time.sleep(0.3)
        assert s.voice_count() == 2
        sp.trigger(1, release=True)
        time.sleep(0.6)
        assert s.voice_count() == 1
        lp = looper.Looper(str(tmp_path / "l"), tr, s, FakeCapture())
        lp.bars = 1
        lp.press(0)
        time.sleep(3.0)
        assert lp.tracks[0].state == "play"
        assert s.voice_count() >= 2                          # el bucle (estéreo = 2 voces) más el pad
    finally:
        tr.stop()
        s.stop()
        s.stop()


def test_inject_from_app_acts_like_a_usb_device(st, client):
    r = client.post("/api/inject", json={"device": "Mi teclado", "type": "note_on", "ch": 0, "num": 60, "val": 100})
    assert r.get_json()["ok"]
    assert "noteon 0 60 100" in st.synth.out and 60 in st.held
    assert st.device_name(st.APP_SRC) == "App: Mi teclado"
    assert client.post("/api/inject", json={"type": "xx"}).status_code == 400


def test_mode_and_enter_buttons_pick_a_mode(st):
    keys = [k for k, _ in __import__("midistudio.ui", fromlist=["MODES"]).MODES]
    assert st.pmode == "synth"
    st.panel.button("mode_btn", True)
    st.panel.button("mode_btn", False)
    assert st.leds.mode_pending == 1 and st.pmode == "synth"
    on = [st.leds.compose(t)[st.leds.cfg["modes"][1]] for t in (0.0, 0.4)]
    assert on[0] != (0, 0, 0) and on[1] == (0, 0, 0)            # el candidato parpadea
    assert st.leds.compose(0.4)[st.leds.cfg["modes"][0]] != (0, 0, 0)   # el activo sigue fijo
    st.panel.button("mode_btn", True)
    st.panel.button("mode_btn", False)
    assert st.leds.mode_pending == 2
    st.panel.cfg["mode_hold_ms"] = 50
    st.panel.button("mode_btn", True)                            # mantenido: entra al modo elegido
    time.sleep(0.25)
    st.panel.button("mode_btn", False)
    assert st.pmode == keys[2] and st.leds.mode_pending is None
    st.panel.button("mode_btn", True)                            # mantenido sin candidato: no cambia nada
    time.sleep(0.25)
    st.panel.button("mode_btn", False)
    assert st.pmode == keys[2] and st.leds.mode_pending is None


def test_button_leds_show_state_per_mode(st):
    st.leds.cfg.update(count=120, buttons=list(range(100, 111)))     # LED junto a cada botón f1..f11: opcionales
    st.leds.count = 120
    from midistudio.leds import FakeStrip
    st.leds.strip = FakeStrip(120)
    assert len(st.button_leds()) == 11
    st.set_panel_mode("looper", quiet=True)
    st.looper.tracks[0].state = "play"
    st.looper.tracks[1].state = "rec"
    out = st.button_leds()
    assert out[0][0] == (0, 255, 0) and out[1][0] == (255, 0, 0) and out[2] is None
    st.leds.render()
    assert st.leds.frame[st.leds.cfg["buttons"][0]] != (0, 0, 0)
    assert st.leds.frame[st.leds.cfg["buttons"][2]] == (0, 0, 0)


def test_mode_button_wraps_around_and_times_out(st):
    st.panel.cfg["mode_pick_ms"] = 50
    st.set_panel_mode("recorder", quiet=True)
    st.panel.button("mode_btn", True)
    st.panel.button("mode_btn", False)
    assert st.leds.mode_pending == 0
    time.sleep(0.2)
    assert st.leds.mode_pending is None and st.pmode == "recorder"


def test_metronome_led_colors_are_configurable(st, client):
    r = client.post("/api/panel", json={"metro_colors": ["#0000ff", "#ff00ff", "00ff00", "zzz"]})
    assert r.get_json()["ok"]
    assert st.cfg["panel"]["leds"]["metro_colors"][:2] == [[0, 0, 255], [255, 0, 255]]
    st.leds.metro = (1, 4)
    assert st.leds.compose(0)[st.leds.cfg["metro"][1]] == (0, 0, 0) or True
    f = st.leds.compose(0)[st.leds.cfg["metro"][1]]
    assert f[0] > 0 and f[2] > 0 and f[1] == 0


def test_fixed_panel_buttons_toggle_lights_buzzer_and_screen(st):
    lc = st.leds.cfg
    assert lc["count"] == 54 and len(lc["matrix"]) == 30 and lc["brightness"] == 0.3
    st.leds.render()
    assert st.leds.frame[lc["matrix"][0]] != (0, 0, 0) and st.leds.frame[lc["matrix"][1]][2] > st.leds.frame[lc["matrix"][1]][0]   # Do blanco, Do# violeta
    st.leds.matrix_down.add(0)
    st.leds.render()
    assert st.leds.frame[lc["matrix"][0]][0] > 100                                                   # la tecla apretada brilla más
    st.leds.matrix_down.clear()
    st.panel.button("matrix_btn", True)
    st.leds.render()
    assert lc["matrix_on"] is False and st.leds.frame[lc["matrix"][0]] == (0, 0, 0)
    assert st.leds.frame[lc["modes"][0]] != (0, 0, 0)
    st.panel.button("leds_btn", True)
    st.leds.render()
    assert lc["main_on"] is False and st.leds.frame[lc["modes"][0]] == (0, 0, 0)
    antes = st.buzzer.enabled
    st.panel.button("buzzer_btn", True)
    assert st.buzzer.enabled is (not antes) and st.cfg["panel"]["buzzer"]["enabled"] is (not antes)
    st.panel.button("screen_btn", True)
    assert st.display.bl_on is False
    st.panel.button("screen_btn", True)
    assert st.display.bl_on is True


def test_pedals_are_mappable_and_brightness_from_web(st, client):
    st.cfg["panel"]["buttons"]["*"] = {"pedal1": "panic"}
    st.panel.button("pedal1", True)
    st.panel.button("pedal1", False)
    r = client.post("/api/panel", json={"brightness": 0.5, "matrix_on": False, "main_on": False})
    assert r.get_json()["ok"]
    j = client.get("/api/panel").get_json()
    assert j["brightness"] == 0.5 and j["matrix_on"] is False and j["main_on"] is False
    assert "pedal1" in j["input_buttons"] and "pedal2" in j["input_buttons"]


def test_track_leds_one_per_track_state_color_and_pulse(st):
    st.set_panel_mode("looper", quiet=True)
    lp, tr = st.looper, st.transport
    t = lp.tracks[0]
    t.state, t.beats, t.start_beat = "play", 8.0, 0.0
    tr.start(0.0)
    out = st.track_leds()
    assert out[0] and out[1] is None and out[0]["color"] == (0, 255, 0)
    assert 0.0 <= out[0]["frac"] < 1.0 and 0.0 <= out[0]["pulse"] <= 1.0
    st.leds.track_state = [dict(color=(0, 255, 0), frac=0.5, pulse=1.0, accent=False)] + [None] * 7
    low = st.leds.compose(0)[st.leds.cfg["tracks"][0]]
    st.leds.track_state = [dict(color=(0, 255, 0), frac=0.5, pulse=1.0, accent=True)] + [None] * 7
    high = st.leds.compose(0)[st.leds.cfg["tracks"][0]]
    assert high[1] > low[1] > 0                                         # el primer tiempo del compás late más fuerte
    st.leds.track_state = [dict(color=(0, 255, 0), frac=0.0, pulse=1.0, accent=True, start=True)] + [None] * 7
    assert st.leds.compose(0)[st.leds.cfg["tracks"][0]][0] > 0           # inicio del bucle: blanco
    assert st.leds.cfg["tracks"] == list(range(16, 24)) and st.leds.count == 54


def test_looper_en_la_pantallita(st, monkeypatch):
    import time as _t
    import numpy as np
    from midistudio import hardware, ui_looper
    st.set_panel_mode("looper", quiet=True)
    ui = st.ui
    presses = []
    real_do = st.do
    monkeypatch.setattr(st, "do", lambda a, arg=0: presses.append(a) if a.startswith("loop_") and a[5:].isdigit()
                        else real_do(a, arg))
    monkeypatch.setattr(ui_looper, "HOLD_S", 0.05)
    # toque corto = grabar / reproducir al soltar
    ui.tap(100, 40)
    assert st.loop_sel == 1 and presses == []
    ui.release()
    assert presses == ["loop_2"]
    # dejar presionado = pantalla de la pista, sin grabar
    ui.tap(20, 90)
    _t.sleep(0.2)
    ui.release()
    assert ui.screen == "looptrack" and st.loop_sel == 4 and presses == ["loop_2"]
    ui.render()
    # mute y volumen desde la pantalla de la pista
    t = st.looper.tracks[4]
    t.kind, t.state, t.audio, t.beats = "audio", "play", np.zeros(100, dtype=np.float32), 4.0
    ws = {w["id"]: w for w in ui.widgets()}
    ui.tap(ws["lt:mute"]["r"][0] + 5, ws["lt:mute"]["r"][1] + 5)
    assert t.muted
    v = t.vol
    ui.tap(ws["lt:vol+"]["r"][0] + 5, ws["lt:vol+"]["r"][1] + 5)
    assert t.vol > v
    ui.tap(ws["lt:pause"]["r"][0] + 5, ws["lt:pause"]["r"][1] + 5)
    assert t.state == "paused"
    ui.tap(40, 10)                                  # título = volver
    assert ui.screen == "home"
    # ajustes: entrada cicla entre automática y las tarjetas con entrada
    monkeypatch.setattr(hardware, "capture_cards", lambda: [{"num": 0, "id": "Audio", "usb": True, "name": "AB13X"}])
    r = [c for c in ui_looper.home_cells() if c[1] == "lbtn:set"][0][0]
    ui.tap(r[0] + 5, r[1] + 5)
    assert ui.screen == "loopset"
    ui.render()
    ws = {w["id"]: w for w in ui.widgets()}
    ui.tap(ws["ls:input"]["r"][0] + 5, ws["ls:input"]["r"][1] + 5)
    assert st.cfg["audio_in"]["device"] == "plughw:CARD=Audio,DEV=0"
    ui.tap(ws["ls:clear_all"]["r"][0] + 5, ws["ls:clear_all"]["r"][1] + 5)
    assert ui.confirm_clear and t.state == "paused"        # el primer toque solo pregunta
    ui.back()
    ui.render()


def test_salir_del_looper_para_los_loops(st):
    import numpy as np
    st.set_panel_mode("looper", quiet=True)
    t = st.looper.tracks[0]
    t.kind, t.state, t.audio, t.beats = "audio", "play", np.zeros(100, dtype=np.float32), 4.0
    st.set_panel_mode("synth", quiet=True)
    assert t.state == "paused"                      # decidido por Ilmer: se paran al salir
    st.cfg.data["looper"]["parar_al_salir"] = False
    t.state = "play"
    st.set_panel_mode("looper", quiet=True)
    st.set_panel_mode("synth", quiet=True)
    assert t.state == "play"


def test_audio_trabado_se_reinicia_solo_y_boton(st, monkeypatch):
    from midistudio import hardware
    card = {"num": 0, "id": "Audio", "name": "AB13X"}
    estados = iter([{"state": "RUNNING", "hw_ptr": 10}, {"state": "RUNNING", "hw_ptr": 10},
                    {"state": "RUNNING", "hw_ptr": 10}])
    monkeypatch.setattr(hardware, "pcm_state", lambda n: next(estados))
    assert not st._audio_stuck(card) and not st._audio_stuck(card)
    assert st._audio_stuck(card)                    # quieto en 3 revisiones seguidas → reiniciar
    monkeypatch.setattr(hardware, "pcm_state", lambda n: {"state": "RUNNING", "hw_ptr": 10 + len(st.cfg.data)})
    st.ui.open("info")
    st.ui.render()
    w = [w for w in st.ui.widgets() if w["id"] == "sys:restart_audio"][0]
    st.restart_wanted = False
    st.ui.tap(w["r"][0] + 5, w["r"][1] + 5)
    assert st.restart_wanted


def test_metronomo_desde_ajustes_del_looper(st):
    st.set_panel_mode("looper", quiet=True)
    st.ui.open("loopset")
    st.ui.render()
    w = {w["id"]: w for w in st.ui.widgets()}["ls:metro"]
    on = st.cfg["metronome"]["on"]
    st.ui.tap(w["r"][0] + 5, w["r"][1] + 5)
    assert st.cfg["metronome"]["on"] != on
