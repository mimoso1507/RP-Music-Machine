import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "midistudio"))

from midistudio import alsaseq, synth  # noqa: E402
from midistudio.bluetooth import classify, parse_info  # noqa: E402

CLIENTS = """Client info
  cur  clients : 4
  peak clients : 5
  max  clients : 192

Client   0 : "System" [Kernel]
  Port   0 : "Timer" (Rwe-)
  Port   1 : "Announce" (R-e-)
    Connecting To: 15:0
Client  14 : "Midi Through" [Kernel]
  Port   0 : "Midi Through Port-0" (RWe-)
Client  20 : "Digital Keyboard" [Kernel]
  Port   0 : "Digital Keyboard MIDI 1" (RWeX)
    Connecting To: 128:0, 129:0
    Connected From: 128:0
Client 128 : "FLUID Synth (812)" [User]
  Port   0 : "Synth input port (812:0)" (-We-)
    Connected From: 20:0
Client 129 : "aseqdump" [User]
  Port   0 : "aseqdump" (-We-)
Client 130 : "ESP32 MIDI" [User]
  Port   0 : "ESP32 MIDI Bluetooth" (RWe-)
"""


def test_parse_clients():
    cl = alsaseq.parse_clients(CLIENTS)
    assert [c["id"] for c in cl] == [0, 14, 20, 128, 129, 130]
    kb = cl[2]
    assert kb["ports"][0]["to"] == {(128, 0), (129, 0)}
    sources = [(c["name"]) for c in cl for p in c["ports"] if alsaseq.is_source(c, p)]
    assert sources == ["Digital Keyboard", "ESP32 MIDI"]
    assert alsaseq.find_client(cl, "FLUID Synth")["id"] == 128


@pytest.mark.parametrize("line,expected", [
    (" 20:0   Note on                 0, note 60, velocity 100", ("note_on", 0, 60, 100)),
    (" 20:0   Note on                 0, note 60, velocity 0", ("note_off", 0, 60, 0)),
    (" 20:0   Note off                0, note 60", ("note_off", 0, 60, 0)),
    ("130:0   Control change          3, controller 20, value 127", ("cc", 3, 20, 127)),
    (" 20:0   Program change         15, program 5", ("pc", 15, 5, 0)),
    (" 20:0   Pitch bend              0, value -100", ("bend", 0, 0, -100)),
])
def test_parse_aseqdump(line, expected):
    ev = alsaseq.parse_aseqdump(line)
    assert (ev["type"], ev["ch"], ev["num"], ev["val"]) == expected


def test_parse_aseqdump_ignores_other_lines():
    assert alsaseq.parse_aseqdump("Waiting for data. Press Ctrl+C to end.") is None
    assert alsaseq.parse_aseqdump("Source  Event                  Ch  Data") is None
    assert alsaseq.parse_aseqdump(" 20:0   Channel aftertouch       0, value 100") is None


def chans(lock=()):
    return [{"lock_prog": i in lock} for i in range(16)]


def test_router_passthrough():
    rules = synth.build_router_rules([{"in": 0, "out": 0, "lo": 0, "hi": 127, "tr": 0}], chans())
    assert rules[0] == "router_clear"
    assert rules.count("router_end") == 16 * 6
    assert "router_chan 0 0 0 0" in rules and "router_chan 15 15 0 15" in rules


def test_router_split_transpose_and_lock():
    zones = [{"in": 1, "out": 2, "lo": 0, "hi": 59, "tr": -12}, {"in": 1, "out": 1, "lo": 60, "hi": 127, "tr": 0}]
    rules = synth.build_router_rules(zones, chans(lock={1}), transpose=2)
    text = "\n".join(rules)
    assert "router_chan 0 0 0 1\nrouter_par1 0 59 1 -10" in text
    assert "router_chan 0 0 0 0\nrouter_par1 60 127 1 2" in text
    # canal 2 bloqueado: sin regla de programa hacia él
    progs = [rules[i + 1] for i, r in enumerate(rules) if r == "router_begin prog"]
    assert progs == ["router_chan 0 0 0 0"]


def test_router_drums_not_transposed():
    rules = synth.build_router_rules([{"in": 0, "out": 0, "lo": 0, "hi": 127, "tr": 0}], chans(), transpose=5)
    i = rules.index("router_chan 9 9 0 9")
    assert rules[i + 1] == "router_par1 0 127 1 0"


def test_bluetooth_classify():
    info = parse_info("""Device 24:0A:C4:00:00:01 (public)
\tName: ESP32 MIDI
\tAlias: ESP32 MIDI
\tPaired: no
\tConnected: yes
\tUUID: Vendor specific           (03b80e5a-ede8-4b33-a751-6ce34ec4c700)
""")
    assert info["connected"] and classify(info) == "midi"
    kb = parse_info("\tName: K380\n\tIcon: input-keyboard\n\tPaired: yes\n")
    assert classify(kb) == "teclado"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def studio(monkeypatch, tmp_path):
    port = free_port()
    monkeypatch.setattr(synth, "SHELL_PORT", port)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "fluidsynth").symlink_to(os.path.join(ROOT, "tests", "fake_fluidsynth.py"))
    monkeypatch.setenv("PATH", f"{bindir}:{os.environ['PATH']}")
    from midistudio.config import Config, DEFAULT_SF
    from midistudio.studio import Studio
    sfdir = tmp_path / "sf"
    sfdir.mkdir()
    (sfdir / DEFAULT_SF).write_bytes(b"RIFF")
    cfg = Config(str(tmp_path / "config.json"))
    st = Studio(cfg, str(sfdir))
    assert st.synth.start("plughw:CARD=Prueba,DEV=0")
    st.apply_all()
    yield st
    st.synth.stop()


def test_synth_talks_to_shell(studio):
    path = studio.sf_path("GeneralUser-GS.sf2")
    assert studio.synth.load_sf(path) == 1
    insts = studio.synth.instruments(path)
    assert insts[1] == {"bank": 0, "prog": 1, "name": "Piano brillante"}


def test_actions_and_presets(studio):
    studio.do("prog_next", 1)
    assert studio.cfg["channels"][0]["prog"] == 1
    studio.do("prog_prev", 1)
    studio.do("prog_prev", 1)
    assert studio.cfg["channels"][0]["prog"] == 4          # da la vuelta
    studio.do("reverb_toggle")
    assert studio.cfg["reverb"]["on"] is False
    studio.save_preset(0, "Balada")
    studio.do("reverb_toggle")
    studio.load_preset(0)
    assert studio.cfg["reverb"]["on"] is False
    studio.do("transpose_up")
    assert studio.cfg["transpose"] == 1


def test_midi_mapping_and_combo(studio, monkeypatch):
    fired = []
    orig = studio.do
    monkeypatch.setattr(studio, "set_mode", lambda m: fired.append(m))
    studio.cfg.data["mappings"] = [{"id": "a", "src": "midi", "device": "", "type": "cc", "ch": 0, "num": 20,
                                    "action": "chorus_toggle", "arg": 0}]
    before = studio.cfg["chorus"]["on"]
    studio.on_midi({"src": (130, 0), "type": "cc", "ch": 0, "num": 20, "val": 127})
    studio.on_midi({"src": (130, 0), "type": "cc", "ch": 0, "num": 20, "val": 127})   # repetido: no
    studio.on_midi({"src": (130, 0), "type": "cc", "ch": 0, "num": 20, "val": 0})
    assert studio.cfg["chorus"]["on"] is (not before)
    studio.cfg.data["combo"].update(hold_ms=200)
    studio.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": 36, "val": 90})
    studio.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": 96, "val": 90})
    time.sleep(0.4)
    assert fired == ["live"]
    studio.on_midi({"src": (20, 0), "type": "note_off", "ch": 0, "num": 96, "val": 0})
    assert orig


def test_web_api(studio, monkeypatch):
    from midistudio import hardware
    from midistudio.web import create_app, safe_name
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    app = create_app(studio)
    c = app.test_client()
    assert c.get("/").status_code == 200
    j = c.get("/api/config").get_json()
    assert j["config"]["wifi"]["password"] == "" and "mode_toggle" in j["actions"]
    assert c.post("/api/gain", json={"value": 0.9}).get_json()["ok"]
    assert studio.cfg["gain"] == 0.9
    assert c.post("/api/channel/0", json={"bank": 0, "prog": 4, "vol": 90}).get_json()["ok"]
    assert c.post("/api/zones", json={"zones": [{"in": 1, "out": 2, "lo": 0, "hi": 59}]}).get_json()["ok"]
    r = c.post("/api/mappings", json={"type": "note", "num": 40, "action": "preset", "arg": 2}).get_json()
    assert r["ok"] and studio.cfg["mappings"][-1]["arg"] == 2
    assert c.get("/api/soundfonts/GeneralUser-GS.sf2/instruments").get_json()[0]["name"] == "Piano de prueba"
    import io
    r = c.post("/api/soundfonts", data={"file": (io.BytesIO(b"RIFF"), "Mi Piano (v2).sf2")},
               content_type="multipart/form-data").get_json()
    assert r["name"] == "Mi_Piano_v2.sf2"
    assert c.delete("/api/soundfonts/Mi_Piano_v2.sf2").get_json()["ok"]
    assert c.delete("/api/soundfonts/GeneralUser-GS.sf2").status_code == 400
    assert c.post("/api/settings", json={"wifi": {"password": "corta"}}).status_code == 400
    assert safe_name("../../etc/passwd.sf2") == "passwd.sf2"
    assert c.get("/api/status").get_json()["mode"] in ("config", "live")


def test_synth_without_echo(studio, monkeypatch):
    studio.synth.stop()
    monkeypatch.setenv("FAKE_NO_ECHO", "1")
    studio.synth.has_echo = None
    assert studio.synth.start("plughw:CARD=Prueba,DEV=0")
    t = time.time()
    studio.synth.inst_cache.clear()
    insts = studio.synth.instruments(studio.sf_path("x.sf2"))
    assert studio.synth.has_echo is False
    assert len(insts) == 4
    studio.synth.cmd("gain 0.5")
    assert time.time() - t < 6


def test_mixer_piano_and_preset_files(studio, monkeypatch, tmp_path):
    import io
    from midistudio import hardware, web
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    monkeypatch.setattr("midistudio.config.PRESET_DIR", str(tmp_path / "presets"))
    c = web.create_app(studio).test_client()
    assert c.post("/api/note", json={"ch": 2, "note": 64, "on": True}).get_json()["ok"]
    assert c.post("/api/note", json={"ch": 2, "note": 64, "on": False}).get_json()["ok"]
    assert c.post("/api/action", json={"action": "channel_mute", "arg": 3}).get_json()["ok"]
    assert 2 in c.get("/api/status").get_json()["muted"]
    # presets: a la microSD, bajar, subir
    assert c.post("/api/presets/0/tofile", json={}).status_code == 400            # casilla vacía
    c.post("/api/presets/0/save", json={"name": "Mi mezcla"})
    assert c.post("/api/presets/0/tofile", json={}).get_json()["name"] == "Mi mezcla"
    assert c.get("/api/presetfiles").get_json()["files"] == ["Mi mezcla"]
    assert c.post("/api/presets/4/fromfile", json={"name": "Mi mezcla"}).get_json()["ok"]
    assert studio.cfg["presets"][4]["name"] == "Mi mezcla"
    dl = c.get("/api/presets/0/download")
    assert dl.status_code == 200 and "attachment" in dl.headers["Content-Disposition"]
    up = c.post("/api/presets/7/upload", data={"file": (io.BytesIO(dl.data), "x.json")},
                content_type="multipart/form-data")
    assert up.get_json()["ok"] and studio.cfg["presets"][7]["name"] == "Mi mezcla"
    bad = c.post("/api/presets/8/upload", data={"file": (io.BytesIO(b'{"a":1}'), "x.json")},
                 content_type="multipart/form-data")
    assert bad.status_code == 400
    assert c.post("/api/presets/0/deletefile", json={"name": "Mi mezcla"}).get_json()["ok"]
    assert c.get("/api/presetfiles").get_json()["files"] == []
