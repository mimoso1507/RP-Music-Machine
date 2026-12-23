import os
import struct
import sys
import tempfile
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "midistudio"))

from midistudio import midifile as recorder  # noqa: E402
from midistudio.chord import detect_chord  # noqa: E402
from midistudio.transport import Transport  # noqa: E402
from midistudio.config import Config  # noqa: E402
from midistudio.leds import FakeStrip, Leds  # noqa: E402
from midistudio.studio import Studio  # noqa: E402
from midistudio.styles import StyleState  # noqa: E402
from midistudio.tft import map_touch, rgb565  # noqa: E402
from midistudio.ui import solve_calibration  # noqa: E402


@pytest.fixture
def st():
    d = tempfile.mkdtemp()
    cfg = Config(os.path.join(d, "config.json"))
    cfg.data["transpose"] = 0            # las pruebas parten sin transposición
    cfg.data["panel"]["buzzer"]["enabled"] = True
    cfg.data["panel"]["nav_hold_ms"] = 80
    cfg.data["panel"]["wifi_hold_ms"] = 80
    cfg.data["joystick"].update(repeat_first_ms=60, repeat_ms=40)
    s = Studio(cfg, sf_dir=os.path.join(d, "sf"))
    s.multi.root = os.path.join(d, "mp")
    s.looper.dir = os.path.join(d, "loops")
    s.sampler.dir = os.path.join(d, "kits")
    s.cfg.save = lambda *a, **k: None
    s.set_mode = lambda m: setattr(s, "mode", m)       # sin tocar el Wi-Fi
    s.leds.strip = FakeStrip(s.leds.count)
    return s


def press(s, name):
    s.panel.button(name, True)
    s.panel.button(name, False)


# --- botones y SHIFT -----------------------------------------------------------
def test_shift_and_ctrl_do_nothing_alone(st):
    press(st, "shift")
    press(st, "ctrl")
    assert st.ui.screen == "home"
    assert not st.multi.active


def test_function_buttons_follow_the_mode(st):
    st.set_panel_mode("styles", quiet=True)
    press(st, "f4")                       # Main B (parado: solo la elige)
    assert st.style.main == "main_b"
    st.set_panel_mode("synth", quiet=True)
    t0 = st.cfg["transpose"]
    press(st, "f4")                       # en Sintetizador: transponer +1
    assert st.cfg["transpose"] == t0 + 1


def test_shift_layer_opens_screens_and_back(st):
    st.panel.button("shift", True)
    st.panel.button("f8", True)
    st.panel.button("f8", False)
    st.panel.button("shift", False)
    assert st.ui.screen == "save"         # soltar SHIFT no cierra la pantalla recién abierta
    press(st, "shift")                    # SHIFT corto = volver
    assert st.ui.screen == "home"
    for btn, screen in (("f9", "load"), ("f10", "mode"), ("f11", "effects")):
        st.panel.button("shift", True)
        st.panel.button(btn, True)
        st.panel.button(btn, False)
        st.panel.button("shift", False)
        assert st.ui.screen == screen
        press(st, "shift")


def test_buttons_are_ignored_while_a_screen_is_open(st):
    st.ui.open("effects")
    press(st, "f1")
    assert st.ui.screen == "effects"
    assert not st.multi.active


def test_shift_hold_toggles_joystick_navigation(st):
    st.panel.button("shift", True)
    time.sleep(0.2)
    st.panel.button("shift", False)
    assert st.ui.nav is True
    press(st, "shift")
    assert st.ui.nav is False


def test_shift_ctrl_hold_toggles_wifi_mode(st):
    st.mode = "config"
    st.set_mode = lambda m: setattr(st, "mode", m)
    st.panel.button("shift", True)
    st.panel.button("ctrl", True)
    time.sleep(0.2)
    st.panel.button("ctrl", False)
    st.panel.button("shift", False)
    assert st.mode == "live"


def test_pico_buttons_are_mappable(st):
    st.cfg.data["panel"]["buttons"]["*"]["pb3"] = "panic"
    st.cfg.data["panel"]["buttons"]["synth"]["pa1"] = "transpose_up"
    st.panel.pico_event("RP-PICO-A", {"type": "note_on", "num": 36, "val": 100, "ch": 0})
    assert st.cfg["transpose"] == 1


# --- modos y preset ---------------------------------------------------------------
def test_mode_screen_selects_with_joystick_and_ctrl(st):
    st.ui.open("mode")
    assert st.leds.mode_blink
    st.ui.move(0, -1)                     # abajo -> Estilos
    st.panel.button("ctrl", True)
    st.panel.button("ctrl", False)
    assert st.pmode == "styles"
    assert st.ui.screen == "home" and not st.leds.mode_blink
    assert st.leds.mode_index == 1


def test_save_and_load_preset_with_name_keyboard(st):
    st.cfg.data["transpose"] = 3
    st.ui.open("save")
    st.ui.tap(*[(w["r"][0] + 5, w["r"][1] + 5) for w in st.ui.widgets() if w["id"] == "slot:5"][0])
    assert st.ui.phase == "name"
    for ch in ("<",) * 16 + tuple("RUN"):
        st.ui._activate({"id": "k:" + ch})
    st.ui._activate({"id": "k:>"})
    assert st.cfg["presets"][5]["name"] == "RUN"
    assert len(st.cfg["presets"]) == 16
    st.cfg.data["transpose"] = 0
    st.ui.open("load")
    st.ui.tap(*[(w["r"][0] + 5, w["r"][1] + 5) for w in st.ui.widgets() if w["id"] == "slot:5"][0])
    assert st.cfg["transpose"] == 3
    assert st.ui.screen == "home"


def test_empty_slot_does_not_load(st):
    st.ui.open("load")
    st.ui.tap(5, 40)
    assert st.ui.screen == "load"
    assert ("error", 1) in st.buzzer.log


def test_preset_keeps_style_and_mode(st):
    st.set_panel_mode("styles", quiet=True)
    st.style.set_tempo(95)
    st.save_preset(0, "ESTILO")
    st.style.set_tempo(140)
    st.set_panel_mode("synth", quiet=True)
    st.load_preset(0)
    assert st.style.tempo == 95 and st.pmode == "styles"


# --- sliders y joystick ------------------------------------------------------------
def test_pico_sliders_move_effects(st):
    assert st.cfg["sliders"] == {}                      # sin sliders por defecto
    st.cfg.data["sliders"].update({"RP-PICO-A:21": "reverb", "RP-PICO-A:23": "release", "RP-PICO-B:24": "volume"})
    st.panel.pico_event("RP-PICO-A", {"type": "cc", "num": 21, "val": 127, "ch": 0})
    assert st.cfg["reverb"]["level"] == 1.0
    st.panel.pico_event("RP-PICO-A", {"type": "cc", "num": 23, "val": 10, "ch": 0})
    assert st.cfg["release"] == 10
    st.panel.pico_event("RP-PICO-B", {"type": "cc", "num": 24, "val": 127, "ch": 0})
    assert st.cfg["gain"] == 1.5
    assert st.get_fx() == {"reverb": 127, "chorus": st.get_fx()["chorus"], "release": 10, "volume": 127}


def test_slider_assignment_can_change(st):
    st.cfg.data["sliders"]["RP-PICO-A:21"] = "chorus"
    st.panel.pico_event("RP-PICO-A", {"type": "cc", "num": 21, "val": 127, "ch": 0})
    assert st.cfg["chorus"]["level"] == 5.0 and st.cfg["chorus"]["on"]


def test_effects_screen_slider_by_touch(st):
    st.ui.open("effects")
    w = [w for w in st.ui.widgets() if w["id"] == "fx:release"][0]
    st.ui.tap(w["r"][0] + 4, w["r"][1] + 5)
    assert st.cfg["release"] == 0
    st.ui.drag(w["r"][2] - 4, w["r"][1] + 5)
    assert st.cfg["release"] == 127


def test_joystick_styles_tempo_and_key_with_repeat(st):
    st.set_panel_mode("styles", quiet=True)
    t0 = st.style.tempo
    st.panel.joystick("y", 127)
    assert st.style.tempo == t0 + 1
    time.sleep(0.25)                      # mantenido: avanza despacio
    st.panel.joystick("y", 64)
    n = st.style.tempo
    assert n > t0 + 1
    time.sleep(0.15)
    assert st.style.tempo == n            # al soltar se detiene
    st.panel.joystick("x", 0)
    assert st.style.key == -1
    st.panel.joystick("x", 64)


def test_joystick_synth_bends_and_wahs(st):
    calls = []
    st.synth.cmds = lambda lines: calls.append(list(lines))
    st.panel.joystick("y", 127)
    assert any("pitch_bend 0 16383" in x for x in calls[-1])
    st.panel.joystick("y", 64)
    assert any("pitch_bend 0 8192" in x for x in calls[-1])
    st.panel.joystick("x", 127)
    assert any(x.startswith("cc 0 74 ") for x in calls[-1])


def test_joystick_in_a_screen_navigates_instead(st):
    st.ui.open("mode")
    calls = []
    st.synth.cmds = lambda lines: calls.append(lines)
    st.panel.joystick("y", 0)             # hacia abajo: baja el cursor, sin pitch bend
    assert st.ui.cursor == 1 and not calls
    st.panel.joystick("y", 64)


# --- Estilos ------------------------------------------------------------------------
def play_ticks(style, n, start=0):
    for i in range(start, start + n):
        style.tick(i % 8, i % 8 == 0)


def test_style_main_change_goes_through_fill_on_next_bar():
    s = StyleState(quantize="bar")
    s.press("play")
    assert s.section == "main_a"
    play_ticks(s, 3)
    s.press("main_b")
    assert s.pending == ("main", "main_b") and s.section == "main_a"
    play_ticks(s, 6, 3)                   # llega el inicio del compás siguiente (tick 8)
    assert s.section == "fill"
    play_ticks(s, 8, 8)
    assert s.section == "main_b" and s.main == "main_b"


def test_style_same_main_repeats_fill_and_stays():
    s = StyleState(quantize="beat")
    s.press("play")
    s.press("main_a")
    play_ticks(s, 1)
    assert s.section == "fill"
    play_ticks(s, 8, 1)
    assert s.section == "main_a"


def test_style_instant_quantize_applies_now():
    s = StyleState(quantize="instant")
    s.press("play")
    s.press("main_c")
    assert s.section == "fill"


def test_style_missing_part_has_no_effect():
    s = StyleState()
    s.available.discard("main_c")
    s.press("play")
    assert s.press("main_c") is False and s.pending is None


def test_style_intro_then_main_and_ending_stops():
    s = StyleState(quantize="beat")
    s.press("intro_b")
    assert s.playing and s.section == "intro_b" and s.main == "main_b"
    play_ticks(s, 9)
    assert s.section == "main_b"
    s.press("end_a")
    play_ticks(s, 1)
    assert s.section == "end_a"
    play_ticks(s, 9, 1)
    assert not s.playing and s.section == "stopped"


def test_style_sync_start_waits_for_chord():
    s = StyleState()
    s.press("sync")
    assert s.waiting_sync and not s.playing
    s.chord_in("Am")
    assert s.playing and s.chord == "Am"


def test_chord_input_from_keyboard_starts_sync(st):
    st.set_panel_mode("styles", quiet=True)
    st.style.press("sync")
    for n in (48, 52, 55):
        st.on_midi({"src": (0, 0), "type": "note_on", "num": n, "val": 90, "ch": 0})
    assert st.style.playing and st.style.chord == "C"
    st.style.press("play")
    st.transport.stop()


def test_chord_detection():
    assert detect_chord([60, 64, 67])[2] == "C"
    assert detect_chord([57, 60, 64])[2] == "Am"
    assert detect_chord([55, 59, 62, 65])[2] == "G7"
    assert detect_chord([60]) is None


def test_transport_ticks_on_time():
    got = []
    t = Transport(bpm=600)                       # 50 ms por corchea
    t.listeners.append(lambda pos, bar: got.append((pos, bar, time.monotonic())))
    t.start()
    time.sleep(0.45)
    t.stop()
    assert len(got) >= 8
    assert got[0][:2] == (0, True) and got[1][:2] == (1, False) and got[2][:2] == (2, False)
    gaps = [b[2] - a[2] for a, b in zip(got, got[1:])]
    assert all(abs(g - 0.05) < 0.02 for g in gaps)


# --- LEDs ---------------------------------------------------------------------------
def test_leds_only_active_mode_green_30_percent(st):
    st.set_panel_mode("looper", quiet=True)
    f = st.leds.compose(0)
    cfg = st.leds.cfg
    assert f[cfg["modes"][2]] == (0, 76, 0)
    assert all(f[i] == (0, 0, 0) for k, i in enumerate(cfg["modes"]) if k != 2)


def test_leds_mode_screen_blinks_all_five(st):
    st.leds.mode_blink = True
    on = st.leds.compose(0.0)
    off = st.leds.compose(0.4)
    assert all(on[i] == (0, 76, 0) for i in st.leds.cfg["modes"])
    assert all(off[i] == (0, 0, 0) for i in st.leds.cfg["modes"])


def test_shift_led_blinks_blue(st):
    st.leds.cfg.update(count=40, shift=5)
    st.leds.count = 40
    st.leds.shift = "blink"
    assert st.leds.compose(0.0)[st.leds.cfg["shift"]] == (0, 0, 76)
    assert st.leds.compose(0.4)[st.leds.cfg["shift"]] == (0, 0, 0)


def test_metronome_colors_distinguish_downbeat(st):
    st.leds.metro = (0, 8)
    a = st.leds.compose(0)[st.leds.cfg["metro"][0]]
    st.leds.metro = (2, 8)
    b = st.leds.compose(0)[st.leds.cfg["metro"][2]]
    assert a[0] > 0 and a[1] == 0 and b[1] > 0 and b[0] == 0


def test_ring_fraction(st):
    st.leds.ring = (0.5, (255, 0, 0))
    f = st.leds.compose(0)
    ring = st.leds.cfg["ring"]
    assert sum(1 for i in ring if f[i][0] > 20) == len(ring) // 2


# --- multipistas -----------------------------------------------------------------------
def test_multipistas_records_from_any_mode_and_exports_midi(st):
    st.set_panel_mode("looper", quiet=True)
    st.do("rec_toggle")                                   # pasa al Multipistas y el plato 1 espera la primera nota
    assert st.pmode == "recorder" and st.multi.state == "armed"
    st.on_midi({"src": (0, 0), "type": "note_on", "num": 60, "val": 100, "ch": 0})
    time.sleep(0.05)
    st.on_midi({"src": (0, 0), "type": "note_off", "num": 60, "val": 0, "ch": 0})
    st.do("rec_toggle")
    p = st.multi.platos[0]
    assert p.kind == "midi" and len(p.events) == 2
    assert os.path.isfile(st.multi._file(0, "json"))      # guardado en la microSD al terminar
    st.multi._export("midi", None)
    mid = [f for f in st.multi.exported() if f.endswith(".mid")]
    data = open(os.path.join(st.multi.project_dir(), "exportado", mid[0]), "rb").read()
    assert data[:4] == b"MThd" and b"MTrk" in data
    assert struct.unpack(">H", data[12:14])[0] == recorder.PPQ
    assert b"\x3c\x64" in data


def test_multipistas_ignores_empty_take(st):
    st.do("rec_toggle")
    st.do("rec_toggle")                                   # segundo toque: graba ya
    st.do("rec_toggle")                                   # tercero: para (sin notas no se guarda)
    assert st.multi.platos[0].empty and st.multi.state == "idle"


def test_vlq():
    assert recorder.vlq(0) == b"\x00" and recorder.vlq(480) == b"\x83\x60" and recorder.vlq(0x3FFF) == b"\xff\x7f"


# --- pantalla -----------------------------------------------------------------------
@pytest.mark.parametrize("screen", ["home", "save", "load", "mode", "effects", "calib"])
def test_every_screen_renders(st, screen):
    for m in ("synth", "styles", "looper", "recorder"):
        st.set_panel_mode(m, quiet=True)
        st.ui.open(screen)
        img = st.ui.render()
        assert img.size == (320, 240)
        st.ui.back()
    assert st.ui.png()[:4] == b"\x89PNG"


def test_rgb565_and_touch_mapping():
    from PIL import Image
    im = Image.new("RGB", (2, 1))
    im.putpixel((0, 0), (255, 0, 0))
    im.putpixel((1, 0), (0, 0, 255))
    assert rgb565(im) == b"\xf8\x00\x00\x1f"
    t = {"swap_xy": False, "inv_x": False, "inv_y": False, "x_min": 0, "x_max": 4000, "y_min": 0, "y_max": 4000}
    assert map_touch(2000, 4000, t) == (160, 239)
    assert map_touch(0, 0, dict(t, inv_x=True)) == (319, 0)
    assert map_touch(4000, 0, dict(t, swap_xy=True)) == (0, 239)


def test_touch_calibration_solver_detects_swapped_axes(st):
    res = solve_calibration((300, 3700), (310, 400), (3600, 3690))
    assert res["swap_xy"] and res["inv_x"] and not res["inv_y"]
    t = dict(res)
    assert map_touch(3600, 3690, t)[1] > 200 and map_touch(300, 3700, t)[0] < 40
    assert solve_calibration((100, 100), (110, 120), (105, 110)) is None


def test_calibration_flow_saves_result(st):
    st.ui.open("calib")
    for raw in ((300, 3700), (310, 400), (3600, 3690)):
        st.ui.calib_raw(*raw)
    assert st.cfg["display"]["touch"]["calibrated"] and st.ui.screen == "home"


# --- web -----------------------------------------------------------------------------
@pytest.fixture
def client(st):
    from midistudio.web import create_app
    app = create_app(st)
    return app.test_client()


def test_web_panel_roundtrip(client, st):
    j = client.get("/api/panel").get_json()
    assert j["buttons"]["styles"]["f1"] == "style_play" and j["metro_leds"] == 4
    r = client.post("/api/panel", json={"buttons": {"synth": {"f1": "preset:4", "f2": "inventada"}},
                                        "sliders": {"RP-PICO-A:21": "chorus", "malo": "reverb"},
                                        "metro_leds": 4, "quantize": "bar"})
    assert r.get_json()["ok"]
    assert st.cfg["panel"]["buttons"]["synth"] == {"f1": "preset:4"}
    assert st.cfg["sliders"] == {"RP-PICO-A:21": "chorus"}
    assert st.leds.metro_n == 4 and st.style.quantize == "bar"


def test_web_virtual_button_and_screen(client, st):
    assert client.post("/api/panel/button", json={"name": "f4"}).get_json()["ok"]
    assert st.cfg["transpose"] == 1
    assert client.post("/api/panel/button", json={"name": "rm -rf"}).status_code == 400
    r = client.get("/api/screen.png")
    assert r.mimetype == "image/png" and r.data[:4] == b"\x89PNG"
    assert client.post("/api/action", json={"action": "panel_mode", "arg": 2}).get_json()["ok"]
    assert st.pmode == "styles"


def test_web_multipistas_projects_and_export(client, st, monkeypatch):
    st.do("rec_toggle")
    st.on_midi({"src": (0, 0), "type": "note_on", "num": 60, "val": 100, "ch": 0})
    st.do("rec_toggle")
    projects = client.get("/api/recordings").get_json()
    assert [p["name"] for p in projects] == ["Cancion 1"] and projects[0]["open"]
    assert client.post("/api/multipistas/nuevo", json={"name": "Tema 2"}).get_json()["ok"]
    assert st.multi.project == "Tema 2" and st.multi.platos[0].empty
    assert client.post("/api/multipistas/abrir", json={"name": "Cancion 1"}).get_json()["ok"]
    assert st.multi.platos[0].kind == "midi"
    assert client.post("/api/multipistas/bpm", json={"bpm": 90}).get_json()["state"]["bpm"] == 90
    st.multi._export("midi", None)
    name = [f for f in st.multi.exported() if f.endswith(".mid")][0]
    assert client.get("/api/multipistas/archivo/" + name).data[:4] == b"MThd"
    assert client.post("/api/multipistas/borrar", json={"name": "Tema 2"}).status_code == 400   # pide confirmar
    assert client.post("/api/multipistas/borrar", json={"name": "Tema 2", "confirmar": "Tema 2"}).get_json()["ok"]
    assert [p["name"] for p in client.get("/api/recordings").get_json()] == ["Cancion 1"]


def test_any_button_cancels_calibration(st):
    st.ui.open("calib")
    press(st, "f3")
    assert st.ui.screen == "home"


def test_sustain_pedal(st):
    calls = []
    st.synth.cmds = lambda lines: calls.append(list(lines))
    st.panel.button("sustain", True)
    assert "cc 0 64 127" in calls[-1] and "cc 9 64 127" not in calls[-1]
    st.panel.button("sustain", False)
    assert "cc 0 64 0" in calls[-1]


# --- sin botones soldados: teclado HID y MIDI USB --------------------------------------
def key(st, name, down):
    st.on_key("Teclado", name, down)


def test_default_has_no_soldered_buttons(st):
    st.setup_gpio()
    assert st.pbuttons is None and st.cfg["panel"]["hardware"]["buttons"] is False


def test_keyboard_space_is_sustain(st):
    calls = []
    st.synth.cmds = lambda lines: calls.append(list(lines))
    key(st, "KEY_SPACE", True)
    assert "cc 0 64 127" in calls[-1]
    key(st, "KEY_SPACE", False)
    assert "cc 0 64 0" in calls[-1]


def test_hid_old_shortcuts_still_work(st):
    key(st, "KEY_F12", True)
    assert st.mode == "live" or st.mode == "config"
    t = st.cfg["hid"]["keys"]["KEY_ESC"]["action"]
    assert t == "panic"


def test_usb_midi_device_notes_become_buttons(st):
    st.cfg.data["inputs"]["midi"] = [
        {"device": "Pedalera", "type": "note", "ch": 0, "num": 40, "button": "shift"},
        {"device": "Pedalera", "type": "cc", "ch": 1, "num": 20, "button": "f8"},
    ]
    st.midi_devices = [{"client": 20, "port": 0, "name": "Pedalera"}]

    def ev(t, num, val=100, ch=0):
        st.on_midi({"src": (20, 0), "type": t, "num": num, "val": val, "ch": ch})
    ev("note_on", 40)
    assert st.panel.shift
    ev("cc", 20, 127)                       # SHIFT + botón 8 = guardar
    ev("cc", 20, 0)
    assert st.ui.screen == "save"
    ev("note_off", 40, 0)
    assert not st.panel.shift
    ev("note_on", 40, 100, ch=3)            # otro dispositivo o canal no cuenta
    st.midi_devices = [{"client": 21, "port": 0, "name": "Otro"}]
    ev("note_on", 41)


def test_pico_notes_can_map_to_panel_buttons_too(st):
    st.cfg.data["panel"]["buttons"]["synth"]["pb2"] = "transpose_down"
    st.panel.pico_event("RP-PICO-B", {"type": "note_on", "num": 37, "val": 100, "ch": 0})
    assert st.cfg["transpose"] == -1


def test_web_hardware_del_cartucho(client, st, monkeypatch, tmp_path):
    """0.26.0: solo lo que tiene el cartucho: pantallita, metrónomo de 4 LEDs, zumbador y DAC opcional."""
    cfgtxt = tmp_path / "config.txt"
    cfgtxt.write_text("dtparam=spi=on\ndtoverlay=disable-bt\n")
    monkeypatch.setenv("MIDISTUDIO_BOOT_CONFIG", str(cfgtxt))
    j = client.get("/api/panel").get_json()
    assert j["metro4"] is True and j["rp_buzzer"] is True and j["dac"] is False
    assert j["inputs"]["keys"] == {"KEY_SPACE": "sustain"}
    r = client.post("/api/panel", json={"dac": True}).get_json()
    assert r["ok"] and r["reboot_needed"] and "dtoverlay=hifiberry-dac" in cfgtxt.read_text()
    client.post("/api/panel", json={"dac": False, "metro4": False})
    # 0.31.0: «disable-bt» se quita (el Bluetooth interno sirve para el jugador 2 del modo mando Bluetooth)
    assert "hifiberry" not in cfgtxt.read_text() and "disable-bt" not in cfgtxt.read_text()
    assert st.cfg["metro4"]["enabled"] is False


# --- teclas de las Pico con ALT y CTRL (v0.9) ------------------------------------
def test_alt_and_ctrl_keys_run_functions_of_the_mode(st):
    st.set_panel_mode("styles", quiet=True)
    st.panel.fn_key(3, True, 1)                       # ALT + tecla 3 = f4 = Main B
    st.panel.fn_key(3, False, 0)
    assert st.style.main == "main_b"
    st.set_panel_mode("synth", quiet=True)
    t0 = st.cfg["transpose"]
    st.panel.fn_key(3, True, 1)                       # ALT + tecla 3 en Sintetizador: transponer +1
    st.panel.fn_key(3, False, 0)
    assert st.cfg["transpose"] == t0 + 1
    st.panel.fn_key(3, True, 2)                       # CTRL + tecla 3 = segunda capa (octava +)
    st.panel.fn_key(3, False, 0)
    assert st.cfg["transpose"] == t0 + 1 + 12 and st.cfg["panel"]["ctrl_buttons"]["synth"]["f4"] == "octave_up"
    st.panel.fn_key(3, True, 3)                       # ALT + CTRL juntas no hacen funciones
    assert st.cfg["transpose"] == t0 + 1 + 12


def test_alt_keys_open_screens_and_toggle_things(st):
    st.panel.fn_key(19, True, 1)
    assert st.ui.screen == "save"
    st.panel.fn_key(19, False, 0)
    st.ui.back()
    st.panel.fn_key(21, True, 1)
    assert st.ui.screen == "mode"
    st.panel.fn_key(21, False, 0)
    st.ui.back()
    st.panel.fn_key(23, True, 1)                      # navegar la pantalla con el joystick
    assert st.ui.nav
    st.panel.fn_key(23, False, 0)
    st.ui.back()
    assert not st.ui.nav
    on = st.cfg["panel"]["leds"].get("metro_visual", True)
    st.panel.fn_key(27, True, 1)
    st.panel.fn_key(27, False, 0)
    assert st.cfg["panel"]["leds"]["metro_visual"] is (not on)
    st.panel.fn_key(17, True, 1)                      # 17 no es función de la RP (es pánico de la Pico): no hace nada
    assert st.ui.screen == "home"


def test_pico_alt_ctrl_navigation(st):
    st.ui.open("mode")
    st.panel.pico_mods(2)                             # CTRL = aceptar mientras hay una pantalla abierta
    st.panel.pico_mods(0)
    assert st.ui.screen == "home"
    st.ui.open("effects")
    st.panel.pico_mods(1)                             # ALT corto = volver
    st.panel.pico_mods(0)
    assert st.ui.screen == "home"


def test_safe_shutdown_needs_two_confirmations_with_mode(st):
    calls = []
    st.power_off = lambda: calls.append("off")
    st.panel.shutdown_request()
    assert st.ui.alert and "Apagar" in st.ui.alert[0]
    st.ui.render()                                    # la alerta se dibuja sin errores
    st.panel.button("mode_btn", True)
    st.panel.button("mode_btn", False)
    assert st.panel.shutdown_stage == 2 and not calls and "Confirma" in st.ui.alert[0]
    st.panel.button("mode_btn", True)
    st.panel.button("mode_btn", False)
    assert calls == ["off"] and st.panel.shutdown_stage == 0


def test_safe_shutdown_cancels_with_another_key_or_timeout(st):
    calls = []
    st.power_off = lambda: calls.append("off")
    st.panel.shutdown_request()
    st.panel.fn_key(2, True, 1)                       # otra tecla cancela
    assert st.ui.alert is None and st.panel.shutdown_stage == 0
    st.panel.shutdown_request()
    st.panel.button("mode_btn", True)
    st.panel.button("mode_btn", False)
    st.panel.button("f1", True)                       # también en la segunda alerta
    assert st.ui.alert is None and not calls
    from midistudio import panel as panel_mod
    old = panel_mod.SHUTDOWN_MS
    panel_mod.SHUTDOWN_MS = 60
    try:
        st.panel.shutdown_request()
        time.sleep(0.25)
        assert st.panel.shutdown_stage == 0 and st.ui.alert is None and not calls
    finally:
        panel_mod.SHUTDOWN_MS = old


def test_config_migrates_old_led_chain(tmp_path):
    import json
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"panel": {"leds": {"count": 62, "matrix": [1, 2], "brightness": 0.1, "main_on": False}}}))
    leds = Config(str(p)).data["panel"]["leds"]
    assert leds["count"] == 54 and len(leds["matrix"]) == 30 and leds["onoff"] == [12, 13, 14, 15]
    assert leds["brightness"] == 0.1 and leds["main_on"] is False                     # lo que eligió el usuario se queda


def test_web_usb_app_toggle(client, st, tmp_path, monkeypatch):
    boot = tmp_path / "config.txt"
    boot.write_text("[all]\ndtparam=audio=off\n")
    monkeypatch.setenv("MIDISTUDIO_BOOT_CONFIG", str(boot))
    j = client.post("/api/usb_app", json={"on": True}).get_json()
    assert j["ok"] and j["reboot"] and st.cfg["usb_app"]["on"] is True
    assert "dtoverlay=dwc2,dr_mode=peripheral" in boot.read_text()
    s = client.get("/api/status").get_json()["usb_app"]
    assert s["on"] and s["reboot"] and s["ip"] == "10.55.0.1"
    assert client.post("/api/usb_app", json={"on": False}).get_json()["reboot"]
    assert "peripheral" not in boot.read_text()


# --- Mezcla 0.20: «Todo junto» con casillas, presets, efectos por canal y sustain que se desvanece ----------
def test_web_lock_vol_toggle(client, st):
    assert client.post("/api/layer_all", json={"lock_vol": True}).get_json()["ok"]      # antes daba «Error»
    assert st.cfg["layer_lock_vol"] is True


def test_layer_all_only_checked_channels(client, st):
    assert client.post("/api/layer_all", json={"on": True, "in": 1, "chans": [0, 2, 9, 99]}).get_json()["ok"]
    assert st.cfg["layer_all"]["chans"] == [0, 2, 9]
    z = st.router_zones()
    outs = sorted(x["out"] for x in z if x.get("layer"))
    assert outs == [3, 10]                                  # canales 3 y 10 (batería) además del 1
    assert any(x["in"] == 0 and x["out"] == 0 for x in z)   # el canal 1 está marcado: suena por sí mismo
    client.post("/api/layer_all", json={"chans": [2]})
    z = st.router_zones()
    assert not any(x["in"] == 0 for x in z) and not any(x["in"] == 1 and x["out"] == 1 for x in z)
    assert [x["out"] for x in z if x.get("layer")] == [3]


def test_layer_presets_roundtrip(client, st):
    client.post("/api/layer_all", json={"on": True, "chans": [0, 1]})
    st.cfg["channels"][1].update(prog=48, vol=90, rev=70, bright=100)
    st.cfg["reverb"]["room"] = 0.9
    assert client.post("/api/layer_presets", json={"name": "Cuerdas"}).get_json()["ok"]
    assert client.post("/api/layer_presets", json={"name": ""}).status_code == 400
    st.cfg["channels"][1].update(prog=0, vol=10, rev=0, bright=64)
    st.cfg["reverb"]["room"] = 0.1
    client.post("/api/layer_all", json={"on": False, "chans": list(range(16))})
    assert client.get("/api/layer_presets").get_json()["presets"] == ["Cuerdas"]
    assert client.post("/api/layer_presets/load", json={"name": "Cuerdas"}).get_json()["ok"]
    ch = st.cfg["channels"][1]
    assert (ch["prog"], ch["vol"], ch["rev"], ch["bright"]) == (48, 90, 70, 100)
    assert st.cfg["reverb"]["room"] == 0.9
    assert st.cfg["layer_all"]["on"] and st.cfg["layer_all"]["chans"] == [0, 1]
    client.post("/api/layer_presets/delete", json={"name": "Cuerdas"})
    assert client.get("/api/layer_presets").get_json()["presets"] == []


def test_channel_effects_commands(client, st):
    from midistudio.studio import channel_fx_cmds
    calls = []
    st.synth.cmds = lambda lines: calls.append(list(lines))
    r = client.post("/api/channel/2", json={"bright": 127, "atk": 0, "pbr": 12, "fine": 50, "coarse": -3, "expr": 100})
    assert r.get_json()["ok"]
    sent = [c for batch in calls for c in batch]
    assert "cc 2 11 100" in sent
    i = sent.index("cc 2 98 8")                             # brillo: generador 8 (filtro) por NRPN
    assert sent[i - 1] == "cc 2 99 120"
    assert sent[i + 1] == f"cc 2 6 {round((8192 + (127 - 64) * 75 / 2) / 128)}"   # solo byte alto, sin CC 38
    assert not any(x.startswith("cc 2 38 ") for x in sent[i - 1:i + 2])
    j = sent.index("cc 2 98 34")                            # ataque más corto: dato por debajo del centro
    assert int(sent[j + 1].split()[-1]) < 64
    assert sent[-2:] == ["cc 2 101 127", "cc 2 100 127"]
    # canal sin cambios: todo en el centro
    plain = channel_fx_cmds(0, {})
    assert "cc 0 11 127" in plain and "cc 0 6 64" in plain


def test_auto_sustain_fades_within_the_time(st):
    calls = []
    st.synth.cmds = lambda lines: calls.append(list(lines))
    st.auto_sustain_set(on=True, time_s=0.4)
    on = lambda n: st.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": n, "val": 90})   # noqa: E731
    off = lambda n: st.on_midi({"src": (20, 0), "type": "note_off", "ch": 0, "num": n, "val": 0})  # noqa: E731
    on(60)
    calls.clear()
    t0 = time.time()
    off(60)                                                  # mientras se mantiene la tecla no cuenta el tiempo
    while st._as_down and time.time() - t0 < 3:
        time.sleep(0.02)
    took = time.time() - t0
    assert 0.35 <= took < 0.8                                # suena y se desvanece en el tiempo elegido
    expr = [int(c.split()[-1]) for b in calls for c in b if c.startswith("cc 0 11 ")]
    assert expr and expr[0] < 127 and expr[-1] == 0 and expr == sorted(expr, reverse=True)
    time.sleep(0.8)
    assert any(c == "cc 0 11 127" for b in calls for c in b)  # al terminar, la expresión vuelve a la normal
    # una nota nueva durante el desvanecimiento lo corta y devuelve el volumen al instante
    on(60)
    off(60)
    time.sleep(0.15)
    calls.clear()
    on(62)
    assert st._as_down and ["cc 0 11 127"] in calls


def test_aviso_de_abajo_se_quita_solo(st):
    """0.25.1: el aviso amarillo tapaba la fila Guardar/Cargar/Modo/Efectos/Táctil para siempre."""
    ui = st.ui
    ui.toast("Táctil calibrado")
    ui._expire_msg(now=100.0)
    assert ui.msg == "Táctil calibrado"
    ui._expire_msg(now=100.0 + ui.MSG_SECONDS + 1)
    assert ui.msg == ""
    ui.toast("Instalando Batocera (3 de 3), no apagues")
    ui._expire_msg(now=200.0)
    ui._expire_msg(now=900.0)
    assert "no apagues" in ui.msg


def test_nombre_de_preset_se_puede_cancelar(st):
    ui = st.ui
    ui.open("save")
    ui._activate({"id": "slot:11"})
    assert ui.phase == "name"
    ids = [w["id"] for w in ui.widgets()]
    assert "k:cancel" in ids and ids.count("k:>") == 2
    antes = len([p for p in st.cfg["presets"] if p])
    ui._activate({"id": "k:cancel"})
    assert ui.screen == "home" and len([p for p in st.cfg["presets"] if p]) == antes
    ui.render()


def test_tocar_el_titulo_vuelve_al_inicio(st):
    for sc in ("effects", "mixer", "styles", "load", "mode", "info"):
        st.ui.open(sc)
        assert st.ui.screen == sc
        st.ui.tap(40, 10)
        assert st.ui.screen == "home", sc
    st.ui.tap(40, 10)                       # en el inicio no hace nada raro
    assert st.ui.screen == "home"


def test_pantallita_mezcla_1_a_4_baja_a_mute(st):
    st.ui.open("mode")
    assert "menu:mix14" in [w["id"] for w in st.ui.widgets()]
    st.ui.open("mix14")
    w = st.ui.widgets()[1]                                   # canal 2
    cx = (w["r"][0] + w["r"][2]) // 2
    st.ui.tap(cx, st.ui.STRIP4_TOP)
    assert st.cfg["channels"][1]["vol"] == 127
    st.ui.drag(cx, st.ui.STRIP4_BOT + 10)                    # hasta abajo = MUTE
    assert st.cfg["channels"][1]["vol"] == 0
    st.ui.move(0, 1)                                         # perilla / joystick arriba sube
    assert st.cfg["channels"][1]["vol"] == 8
    st.ui.render()
    st.ui.tap(10, 10)                                        # título «‹» = volver
    assert st.ui.screen == "home"


# --- 0.31.0: versión cajón (Batocera en la misma microSD y modo mando Bluetooth) ------------
def _pt(*parts):
    return {"sectorsize": 512, "partitions": [{"node": f"/dev/mmcblk0p{n}", "start": a, "size": b}
                                              for n, a, b in parts]}


def test_plan_particiones_batocera():
    from midistudio import batocera
    gib = 2 * 1024 * 1024
    pt = _pt((1, 16384, 1048576), (2, 1064960, 16 * gib))
    plan = batocera.plan_particiones(pt, 64 * gib, 3 * 1024 ** 3)
    (n3, s3, c3, t3), (n4, s4, c4, t4) = plan
    assert (n3, t3, n4, t4) == (3, "c", 4, "83")
    assert s3 >= 1064960 + 16 * gib and s3 % 2048 == 0 and c3 == 3 * gib
    assert s4 == s3 + c3 and s4 + c4 <= 64 * gib
    with pytest.raises(RuntimeError, match="No hay espacio"):     # SD llena por la raíz vieja
        batocera.plan_particiones(_pt((1, 16384, 1048576), (2, 1064960, 60 * gib)), 64 * gib, 3 * 1024 ** 3)
    full = _pt((1, 16384, 1048576), (2, 1064960, 16 * gib), (3, 34619392, 6291456), (4, 40910848, gib))
    with pytest.raises(RuntimeError, match="otras particiones"):
        batocera.plan_particiones(full, 64 * gib, 3 * 1024 ** 3)
    assert batocera.plan_particiones(full, 64 * gib, 3 * 1024 ** 3, reinstalar=True) == plan


def test_imager_find_batocera_pi3():
    import io
    import json
    from midistudio import batocera
    listas = {
        "raiz": {"os_list": [{"name": "Raspberry Pi OS", "url": "x"},
                             {"name": "Emulation and game OS", "subitems_url": "juegos"}]},
        "juegos": {"os_list": [{"name": "Batocera (Pi 5)", "url": "b5", "devices": ["pi5-64bit"]},
                               {"name": "Batocera (Pi 3)", "url": "b3", "devices": ["pi3-64bit"]}]},
    }
    opener = lambda u, timeout=0: io.BytesIO(json.dumps(listas[u]).encode())  # noqa: E731
    assert batocera.imager_find("raiz", opener) == ("Batocera (Pi 3)", "b3")
    # 0.31.1: la lista real de dic. 2026 trae «Batocera.linux» vacía → se busca en las páginas de Batocera
    vacia = {"os_list": [{"name": "Emulation and game OS", "subitems": [{"name": "Batocera.linux", "subitems": []}]}]}
    assert batocera.imager_find("v", lambda u, timeout=0: io.BytesIO(json.dumps(vacia).encode())) is None
    paginas = {"https://a/": None,
               "https://b/": b'<a href="boot.tar.xz">x</a><a href="batocera-bcm2837-44-20261115.img.gz">y</a>'}

    def web(u, timeout=0):
        if paginas[u] is None:
            raise OSError("404")
        return io.BytesIO(paginas[u])
    assert batocera.web_find(("https://a/", "https://b/"), web) == (
        "batocera-bcm2837-44-20261115", "https://b/batocera-bcm2837-44-20261115.img.gz")


def test_mando_bt_reports_y_botones(st):
    from midistudio import mandobt
    assert mandobt.report(0x8001) == bytes([1, 0x80, 8, 0, 0])
    assert mandobt.parse_line("1 1f") == (1, 0x1F) and mandobt.parse_line("5 1") is None
    escritos = []

    class Proc:
        class stdin:
            write = staticmethod(escritos.append)
            flush = staticmethod(lambda: None)
        stdout = iter(())
        poll = staticmethod(lambda: None)

    c = mandobt.Control(st)
    c.proc = Proc()
    c.on = True
    st.mando = c
    st.panel30.handle({"type": "note_on", "num": 2, "val": 127, "ch": 15})      # jugador 1, botón 3
    st.panel30.handle({"type": "note_on", "num": 16 + 14, "val": 127, "ch": 15})  # jugador 2, botón 15
    st.panel30.handle({"type": "note_off", "num": 2, "val": 0, "ch": 15})
    assert escritos == ["0 4\n", "1 4000\n", "0 0\n"]


def test_panel30_cc104_enciende_el_modo_mando(st):
    pedidos = []
    st.mando.set = pedidos.append
    assert st.panel30.handle({"type": "cc", "num": 104, "val": 1, "ch": 15})
    assert st.panel30.handle({"type": "cc", "num": 104, "val": 0, "ch": 15})
    assert pedidos == [True, False]


def test_web_batocera(client, st, monkeypatch):
    from midistudio import batocera
    monkeypatch.setattr(batocera, "imagenes_usb", lambda: [])
    j = client.get("/api/batocera").get_json()
    assert j["instalada"] is False and j["corriendo"] is False and j["mando_bt"] is False
    assert client.post("/api/batocera/instalar", json={"origen": "/media/x/batocera.img.xz"}).status_code == 400
    assert client.post("/api/batocera/arrancar", json={}).status_code == 400   # no instalada


def test_batocera_monta_memorias_usb(tmp_path):
    """0.31.2: «Instalar desde USB» monta solo las memorias (antes nada las montaba)."""
    import json
    from midistudio import batocera
    lsblk = {"blockdevices": [
        {"name": "/dev/mmcblk0", "fstype": None, "mountpoint": None, "tran": None,
         "children": [{"name": "/dev/mmcblk0p1", "fstype": "vfat", "mountpoint": "/boot/firmware", "tran": None}]},
        {"name": "/dev/sda", "fstype": None, "mountpoint": None, "tran": "usb",
         "children": [{"name": "/dev/sda1", "fstype": "exfat", "mountpoint": None, "tran": None},
                      {"name": "/dev/sda2", "fstype": "swap", "mountpoint": None, "tran": None}]}]}
    calls = []

    def runner(*c):
        calls.append(c)
        return json.dumps(lsblk) if c[0] == "lsblk" else ""
    out = batocera.montar_usb(runner, base=str(tmp_path))
    assert out == [str(tmp_path / "sda1")]
    assert ("mount", "-o", "ro", "/dev/sda1", str(tmp_path / "sda1")) in calls
    assert not any("mmcblk0p1" in " ".join(c) for c in calls if c[0] == "mount")


def test_batocera_aviso_de_leds_caduca():
    from midistudio import batocera
    sent = []
    ins = batocera.Instalador.__new__(batocera.Instalador)
    ins.avisar_panel = sent.append
    ins._ultimo_led = (121, 0.0)
    ins._led_nada(121)
    assert sent == [127]
    ins._led_nada(121)              # ya cambió: no se repite
    assert sent == [127]
