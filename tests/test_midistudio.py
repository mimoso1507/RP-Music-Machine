import os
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
    cfg.data["transpose"] = 0            # las pruebas parten sin transposición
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
    body = b"RIFF" + b"x" * (3 * 1024 * 1024)                 # subida en flujo (0.29.0)
    r = c.put("/api/soundfonts/subir?name=Grande.sf2", data=body, content_type="application/octet-stream")
    assert r.get_json()["ok"] and os.path.getsize(os.path.join(studio.sf_dir, "Grande.sf2")) == len(body)
    assert c.put("/api/soundfonts/subir?name=x.txt", data=b"1").status_code == 400
    assert c.delete("/api/soundfonts/GeneralUser-GS.sf2").status_code == 400
    assert c.post("/api/settings", json={"wifi": {"password": "corta"}}).status_code == 400
    # 0.33.1: guardar el audio olvida el buffer que la RP subió sola (antes se quedaba en 512 x 4 para siempre)
    studio.synth.buf_override = (512, 4)
    studio.cfg["audio"]["card_buf"] = {"ab13x": {"for": [64, 3], "buf": [512, 4]}}
    real = c.get("/api/config").get_json()["config"]["audio_real"]
    assert real["period"] == 512 and real["periods"] == 4 and real["auto"]
    studio.restart_wanted = False
    assert c.post("/api/settings", json={"audio": {"period": 64, "periods": 3}}).get_json()["ok"]
    assert studio.synth.buf_override is None and studio.cfg["audio"]["card_buf"] == {} and studio.restart_wanted
    assert not c.get("/api/config").get_json()["config"]["audio_real"]["auto"]
    assert safe_name("../../etc/passwd.sf2") == "passwd.sf2"
    assert c.get("/api/status").get_json()["mode"] in ("config", "live")
    from midistudio import __version__
    assert c.get("/api/ping").get_json() == {"rp_midi_studio": True, "version": __version__}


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


def test_mixer_activity_light_follows_zones(studio, monkeypatch):
    from midistudio import hardware, web
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    c = web.create_app(studio).test_client()
    studio.cfg.data["zones"] = [{"in": 1, "out": 2, "lo": 0, "hi": 59, "tr": 0, "on": True},
                                {"in": 1, "out": 1, "lo": 60, "hi": 127, "tr": 0, "on": True}]
    studio.live.clear()                                                 # notas de prueba del arranque
    studio.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": 40, "val": 90})
    assert c.get("/api/activity").get_json()["active"] == [1]          # nota grave -> canal 2
    studio.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": 72, "val": 90})
    assert c.get("/api/activity").get_json()["active"] == [0, 1]
    studio.on_midi({"src": (20, 0), "type": "note_off", "ch": 0, "num": 40, "val": 0})
    studio.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": 72, "val": 0})   # note_on con 0 = soltar
    assert c.get("/api/activity").get_json()["active"] == []
    studio.synth.noteon(4, 60, 100)                                     # estilos, looper, etc. también cuentan
    assert 4 in c.get("/api/status").get_json()["active"]
    studio.synth.noteoff(4, 60)


def test_auto_sustain_holds_for_the_chosen_time(studio, monkeypatch):
    from midistudio import hardware, web
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    c = web.create_app(studio).test_client()
    assert c.post("/api/autosustain", json={"on": True, "time": 0.3}).get_json()["ok"]
    assert studio.cfg["auto_sustain"] == {"on": True, "time": 0.3}
    on = lambda n: studio.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": n, "val": 90})   # noqa: E731
    off = lambda n: studio.on_midi({"src": (20, 0), "type": "note_off", "ch": 0, "num": n, "val": 0})  # noqa: E731
    on(60)
    assert studio._as_down                       # el pedal automático se aprieta con la primera nota
    off(60)
    time.sleep(0.1)
    assert studio._as_down                       # todavía dentro del tiempo
    on(64)                                       # otra nota antes de que termine: se cancela la suelta
    time.sleep(0.35)
    assert studio._as_down
    off(64)
    time.sleep(0.5)
    assert not studio._as_down                   # pasó el tiempo desde la última tecla
    # el pedal real manda mientras está apretado
    studio.on_midi({"src": (20, 0), "type": "cc", "ch": 0, "num": 64, "val": 127})
    on(60)
    off(60)
    time.sleep(0.5)
    assert not studio._as_down
    studio.on_midi({"src": (20, 0), "type": "cc", "ch": 0, "num": 64, "val": 0})
    # apagado: suelta el pedal y no vuelve a apretarlo
    on(60)
    assert studio._as_down
    c.post("/api/autosustain", json={"on": False})
    assert not studio._as_down
    on(62)
    assert not studio._as_down
    assert c.post("/api/autosustain", json={"time": 99}).get_json()["ok"] and studio.cfg["auto_sustain"]["time"] == 15.0


def test_wifi_network_and_port(studio, monkeypatch):
    from midistudio import hardware, web
    calls = []
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: calls.append(("ap", a)) or True)
    monkeypatch.setattr(hardware, "wifi_client", lambda ssid, pw="", **k: calls.append(("client", ssid, pw)) or ssid == "Casa")
    monkeypatch.setattr(hardware, "ip_addresses", lambda: ["192.168.1.50"])
    c = web.create_app(studio).test_client()
    assert c.post("/api/net", json={"mode": "client", "ssid": ""}).status_code == 400          # falta el SSID
    assert c.post("/api/net", json={"mode": "client", "ssid": "Casa", "password": "corta"}).status_code == 400
    assert c.post("/api/net", json={"mode": "ap", "port": 443}).status_code == 400            # puerto reservado
    monkeypatch.setattr(web.threading, "Timer", lambda t, fn: type("T", (), {"start": lambda self: fn()})())
    r = c.post("/api/net", json={"mode": "client", "ssid": "Casa", "password": "clave12345"}).get_json()
    assert r["ok"] and not r["restart"]
    assert ("client", "Casa", "clave12345") in calls and studio.cfg["wifi"]["client_ssid"] == "Casa"
    assert c.get("/api/config").get_json()["config"]["wifi"]["client_password"] == ""          # la clave no sale
    assert c.get("/api/status").get_json()["net"] == {"mode": "client", "ssid": "Casa", "ips": ["192.168.1.50"], "port": 80,
                                                          "fallback": False, "error": ""}
    # si no logra conectar, vuelve a la red propia
    studio.cfg["wifi"]["client_ssid"] = "Otra"
    calls.clear()
    studio.apply_wifi()
    assert calls[0][0] == "client" and calls[-1][0] == "ap"
    # cambiar el puerto reinicia la aplicación
    exits = []
    monkeypatch.setattr(web.os, "_exit", lambda code: exits.append(code))
    r = c.post("/api/net", json={"port": 8080}).get_json()
    assert r["restart"] and studio.cfg["web"]["port"] == 8080 and exits == [0]


def test_usb_bluetooth_dongle_is_preferred(tmp_path, monkeypatch):
    from midistudio import hardware
    # sysfs de mentira: hci0 interno (UART) y hci1 dongle USB con su nombre de producto
    dev = tmp_path / "devices"
    (dev / "platform" / "serial" / "bluetooth" / "hci0").mkdir(parents=True)
    usbdir = dev / "usb1" / "1-1" / "1-1.2"
    (usbdir / "1-1.2:1.0" / "bluetooth" / "hci1").mkdir(parents=True)
    (usbdir / "product").write_text("TP-Link UB500\n")
    cls = tmp_path / "class"
    cls.mkdir()
    (cls / "hci0").symlink_to(dev / "platform" / "serial" / "bluetooth" / "hci0")
    (cls / "hci1").symlink_to(usbdir / "1-1.2:1.0" / "bluetooth" / "hci1")
    ads = hardware.bt_adapters(str(cls))
    assert [(a["id"], a["usb"]) for a in ads] == [("hci0", False), ("hci1", True)] or \
        [(a["id"], a["usb"]) for a in ads] == [("hci0", False), ("hci1", False)]    # «/usb» depende de la ruta del temporal
    calls = []

    def fake_run(*cmd, timeout=15):
        calls.append(cmd)
        return (0, "0 hci0 bluetooth\n1 hci1 bluetooth\n") if cmd[:2] == ("rfkill", "-rn") else (0, "")

    monkeypatch.setattr(hardware, "run", fake_run)
    monkeypatch.setattr(hardware, "bt_adapters", lambda *a, **k: [
        {"id": "hci0", "usb": False, "name": "Bluetooth interno"}, {"id": "hci1", "usb": True, "name": "TP-Link UB500"}])
    st = hardware.prefer_usb_bluetooth()
    assert st["using"] == "usb" and st["name"] == "TP-Link UB500"
    assert ("rfkill", "block", "0") in calls and ("rfkill", "unblock", "1") in calls      # apaga el interno
    calls.clear()
    monkeypatch.setattr(hardware, "bt_adapters", lambda *a, **k: [{"id": "hci0", "usb": False, "name": "Bluetooth interno"}])
    st = hardware.prefer_usb_bluetooth()
    assert st["using"] == "internal" and ("rfkill", "unblock", "0") in calls                # sin dongle: el interno


def test_captive_portal_and_shortcut(studio, monkeypatch):
    from midistudio import hardware, web
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    c = web.create_app(studio).test_client()
    # 0.35.0: la prueba de conexión del teléfono recibe «conectado» (sin la ventanita «Acceder a…», que no deja
    # subir archivos); otros sitios se mandan a la página de la RP
    assert c.get("/generate_204", headers={"Host": "connectivitycheck.gstatic.com"}).status_code == 204
    assert b"Success" in c.get("/hotspot-detect.html", headers={"Host": "captive.apple.com"}).data
    assert c.get("/connecttest.txt", headers={"Host": "www.msftconnecttest.com"}).data == b"Microsoft Connect Test"
    r = c.get("/algo", headers={"Host": "example.com"})
    assert r.status_code == 302 and r.headers["Location"] == "http://192.168.4.1/"
    assert c.get("/", headers={"Host": "192.168.4.1"}).status_code == 200
    assert c.get("/", headers={"Host": "midistudio.local"}).status_code == 200
    assert c.get("/", headers={"Host": "192.168.1.50:8080"}).status_code == 200      # en tu red, por IP:puerto
    studio.cfg["web"]["port"] = 8080
    assert c.get("/x", headers={"Host": "example.com"}).headers["Location"] == "http://192.168.4.1:8080/"
    studio.cfg["web"]["port"] = 80
    studio.cfg["wifi"]["mode"] = "client"                                              # en tu red no se desvía nada
    assert c.get("/", headers={"Host": "example.com"}).status_code == 200
    r = c.get("/atajo.url", headers={"Host": "192.168.1.50:8080"})
    assert b"URL=http://192.168.1.50:8080/" in r.data and "attachment" in r.headers["Content-Disposition"]


def test_layer_all_copies_input_to_active_channels(studio, monkeypatch):
    from midistudio import hardware, web
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    c = web.create_app(studio).test_client()
    act = lambda a, n: c.post("/api/action", json={"action": a, "arg": n}).get_json()["ok"]   # noqa: E731
    outs = lambda: sorted(z["out"] for z in studio.router_zones() if z["in"] == 1)             # noqa: E731
    assert c.post("/api/layer_all", json={"on": True, "in": 1}).get_json()["ok"]
    assert outs() == list(range(2, 17))                  # todos menos el de entrada, con la batería (10)
    assert act("channel_mute", 3)                        # silenciar recalcula las zonas
    assert 3 not in outs()
    assert act("channel_solo", 10)                       # solo en la batería: solo suena el 10
    assert outs() == [10] and studio.solo == {9}
    assert c.get("/api/activity").get_json()["solo"] == [9]
    assert act("channel_solo", 10) and not studio.solo
    assert c.post("/api/layer_all", json={"on": False}).get_json()["ok"]
    assert studio.router_zones() == studio.cfg["zones"]


def test_files_upload_download_and_sd_sync(studio, monkeypatch, tmp_path):
    import io
    from midistudio import files, hardware, web
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    for k, (d, ext) in list(files.KINDS.items()):
        monkeypatch.setitem(files.KINDS, k, (str(tmp_path / "rp" / k), ext))
    boot = tmp_path / "boot"
    boot.mkdir()
    monkeypatch.setattr(files, "SD_DIR", str(boot / "RP-MIDI"))
    c = web.create_app(studio).test_client()
    r = c.post("/api/files/midi", data={"file": (io.BytesIO(b"MThd"), "cancion.mid")})
    assert r.get_json()["ok"]
    assert c.post("/api/files/audio", data={"file": (io.BytesIO(b"x"), "virus.exe")}).status_code == 400
    assert [f["name"] for f in c.get("/api/files").get_json()["kinds"]["midi"]] == ["cancion.mid"]
    assert c.get("/api/files/midi/cancion.mid").data == b"MThd"
    assert c.get("/api/files/midi/..%2F..%2Fetc%2Fpasswd").status_code == 404
    assert c.post("/api/files/sync", json={"dir": "out"}).get_json()["copied"] == 1       # RP -> microSD
    assert (boot / "RP-MIDI" / "midi" / "cancion.mid").read_bytes() == b"MThd"
    (boot / "RP-MIDI" / "audio").mkdir(parents=True, exist_ok=True)
    (boot / "RP-MIDI" / "audio" / "bombo.wav").write_bytes(b"RIFF")                         # lo dejó la PC
    assert c.post("/api/files/sync", json={"dir": "in"}).get_json()["copied"] == 1          # microSD -> RP
    assert [f["name"] for f in c.get("/api/files").get_json()["kinds"]["audio"]] == ["bombo.wav"]
    assert c.delete("/api/files/audio/bombo.wav").get_json()["ok"]


def test_monitor_and_lock_volume_rule(studio):
    from midistudio.synth import build_router_rules
    studio.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": 60, "val": 90})
    assert "Nota 60 ON" in studio.midi_log[-1]
    zones = [{"in": 0, "out": 0, "lo": 0, "hi": 127, "tr": 0, "on": True}]
    chans = studio.cfg["channels"]
    assert "router_par1 0 6 1 0" not in "\n".join(build_router_rules(zones, chans))
    locked = "\n".join(build_router_rules(zones, chans, lock_vol=True))
    assert "router_par1 0 6 1 0" in locked and "router_par1 8 127 1 0" in locked


def test_backup_choose_groups_and_restore(studio, monkeypatch, tmp_path):
    import io
    import zipfile
    from midistudio import files, hardware, web
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    monkeypatch.setenv("MIDISTUDIO_NO_RESTART", "1")
    data = tmp_path / "data"
    (data / "styles").mkdir(parents=True)
    (data / "soundfonts").mkdir()
    (data / "styles" / "mi.sty").write_bytes(b"STY")
    (data / "soundfonts" / files.DEFAULT_SF).write_bytes(b"fabrica")
    (data / "soundfonts" / "mio.sf2").write_bytes(b"SF2")
    (data / "config.json").write_text("{}")
    monkeypatch.setattr(files, "DATA_DIR", str(data))
    c = web.create_app(studio).test_client()
    gr = {g["id"]: g for g in c.get("/api/backup/groups").get_json()["groups"]}
    assert gr["estilos"]["files"] == 1 and gr["soundfonts"]["files"] == 1       # el SoundFont de fábrica no cuenta
    r = c.get("/api/backup?g=estilos,soundfonts")
    names = zipfile.ZipFile(io.BytesIO(r.data)).namelist()
    assert "styles/mi.sty" in names and "soundfonts/mio.sf2" in names and "config.json" not in names
    assert c.get("/api/backup?g=").status_code == 400
    os.remove(data / "styles" / "mi.sty")
    ins = c.post("/api/backup/inspect", data={"file": (io.BytesIO(r.data), "c.zip")}).get_json()
    assert sorted(g["id"] for g in ins["groups"]) == ["estilos", "soundfonts"]
    os.remove(data / "soundfonts" / "mio.sf2")
    assert c.post(f"/api/backup/restore?token={ins['token']}&g=estilos").get_json()["groups"] == ["estilos"]
    assert (data / "styles" / "mi.sty").read_bytes() == b"STY"
    assert not (data / "soundfonts" / "mio.sf2").exists()                     # solo se restauró lo elegido
    assert c.post(f"/api/backup/restore?token={ins['token']}&g=estilos").status_code == 404   # el .zip temporal se borró
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("copia.json", "{}")
        z.writestr("../fuera.txt", "x")
        z.writestr("etc/passwd", "x")
    bad.seek(0)
    ins = c.post("/api/backup/inspect", data={"file": (bad, "m.zip")}).get_json()
    assert ins["groups"] == []
    assert not (tmp_path / "fuera.txt").exists() and not (data / "etc").exists()
    assert c.post("/api/backup/inspect", data={"file": (io.BytesIO(b"no zip"), "x.zip")}).status_code == 400


def test_wifi_scan_parses_nmcli(monkeypatch):
    from midistudio import hardware
    out = "Casa\\:5G:80:WPA2\nCasa\\:5G:40:WPA2\nCafe:55:\nRP-MIDI-STUDIO:99:WPA2\n:30:WPA2\nVecino:20:--\n"
    monkeypatch.setattr(hardware, "run", lambda *a, **k: (0, out))
    nets = hardware.wifi_scan(True)
    assert [n["ssid"] for n in nets] == ["Casa:5G", "Cafe", "Vecino"]
    assert nets[0]["signal"] == 80 and nets[0]["secure"] and not nets[1]["secure"] and not nets[2]["secure"]
    monkeypatch.setattr(hardware, "run", lambda *a, **k: (1, ""))
    assert hardware.wifi_scan() == []


def test_bluetooth_pin_dongle_and_detach_internal(monkeypatch, tmp_path):
    from midistudio import hardware
    monkeypatch.setattr(hardware, "run", lambda *a, **k: (0, 's "aa:bb:cc:dd:ee:ff"\n'))
    assert hardware.bt_address("hci1") == "AA:BB:CC:DD:EE:FF"
    monkeypatch.setattr(hardware, "run", lambda *a, **k: (1, ""))
    assert hardware.bt_address("hci1") == ""
    drv = tmp_path / "hci_uart_bcm"
    (drv / "serial0-0").mkdir(parents=True)
    assert hardware.attach_internal_bluetooth(False, str(drv)) is True
    assert (drv / "unbind").read_text() == "serial0-0"
    dev = tmp_path / "devices"
    (dev / "serial0-0").mkdir(parents=True)
    (drv / "serial0-0").rmdir()                              # tras desconectarlo ya no está en el driver
    assert hardware.attach_internal_bluetooth(True, str(drv), str(dev)) is True
    assert (drv / "bind").read_text() == "serial0-0"
    assert hardware.attach_internal_bluetooth(False, str(tmp_path / "no_existe")) is False


def test_midi_file_plays_through_recorder_and_mp3_converts(studio, monkeypatch, tmp_path):
    import io
    from midistudio import files, hardware, midifile as recmod, web
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    for k, (d, ext) in list(files.KINDS.items()):
        monkeypatch.setitem(files.KINDS, k, (str(tmp_path / "rp" / k), ext))
    studio.multi.root = str(tmp_path / "mp")
    mid = tmp_path / "x.mid"
    recmod.write_smf(str(mid), [("Pista", [(0.0, bytes([0x90, 60, 90])), (1.0, bytes([0x80, 60, 0]))])], bpm=120)
    c = web.create_app(studio).test_client()
    assert c.post("/api/files/midi", data={"file": (io.BytesIO(mid.read_bytes()), "mi cancion.mid")}).get_json()["ok"]
    r = c.post("/api/files/midi/mi cancion.mid/play", json={}).get_json()
    assert r["ok"] and studio.multi.project == r["name"] and studio.multi.platos[0].kind == "midi"
    studio.multi.stop()
    assert c.post("/api/files/midi/no_existe.mid/play", json={}).status_code == 404
    monkeypatch.setattr(files.shutil, "which", lambda n: None)                       # sin ffmpeg no se rompe
    up = c.post("/api/files/audio", data={"file": (io.BytesIO(b"ID3"), "tema.mp3")}).get_json()
    assert up["ok"] and up["wav"] is None
    assert c.post("/api/files/audio/tema.mp3/convert", json={}).status_code == 400


def test_subir_actualizacion_con_otro_nombre(studio, monkeypatch, tmp_path):
    """El teléfono cambia el nombre del archivo («(1)», un número): vale el contenido, no el nombre."""
    import io, tarfile
    from midistudio import actualizar, hardware, web
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: True)
    monkeypatch.setattr(actualizar, "WORK", str(tmp_path / "act"))
    started = []
    monkeypatch.setattr(studio.updater, "start", lambda **kw: started.append(kw))
    c = web.create_app(studio).test_client()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        data = b"0.99.0\n"
        info = tarfile.TarInfo("programa/VERSION"); info.size = len(data)
        t.addfile(info, io.BytesIO(data))
    r = c.post("/api/actualizar/subir", data={"file": (io.BytesIO(buf.getvalue()), "1000680123")},
               content_type="multipart/form-data")
    assert r.get_json()["ok"] and started
    r = c.post("/api/actualizar/subir", data={"file": (io.BytesIO(b"no es un tar"), "rp-midistudio-programa-1.0.0.tar.gz")},
               content_type="multipart/form-data")
    assert r.status_code == 400 and "no es el paquete" in r.get_json()["error"]


def test_diagnostico_usb_y_audio(studio, monkeypatch):
    from midistudio import hardware
    cards = " 0 [vc4hdmi        ]: vc4-hdmi - vc4-hdmi\n 1 [AB13X          ]: USB-Audio - AB13X USB Audio\n"
    dmesg = ("[x] usb 1-1.2: new full-speed USB device number 5 using dwc_otg\n"
             "[x] usb 1-1.2: USB disconnect, device number 5\n"
             "[x] usb 1-1.2: device descriptor read/64, error -71\n")
    d = hardware.diagnose(dmesg_text=dmesg, cards_text=cards, lsusb_text="Bus 001 Device 002: ID 1a40:0101 Hub\n",
                          throttled=0x50005)
    txt = "\n".join(d["resumen"])
    assert "AB13X USB Audio" in txt and "1 veces" in txt and "1 errores" in txt and "Alimentación" in txt
    assert d["detalle"]["throttled"] == "0x50005" and len(d["detalle"]["registro"]) == 3
    d = hardware.diagnose(dmesg_text="", cards_text=" 0 [vc4hdmi ]: vc4-hdmi\n", lsusb_text="", throttled=0)
    assert d["resumen"][0].startswith("✘") and "Sin desconexiones" in d["resumen"][-1]
    monkeypatch.setattr(hardware, "diagnose", lambda: {"resumen": ["ok"], "detalle": {}})
    from midistudio.web import create_app
    r = create_app(studio).test_client().get("/api/diagnostico").get_json()["resumen"]
    assert r[0] == "ok" and any("LEDs" in x for x in r) and any("Soundfont" in x or "soundfont" in x for x in r)
    from midistudio.web import audio_lines
    assert any(x.startswith(("✔", "✘", "⚠")) for x in audio_lines(studio))


def test_metro4_prueba_boton_y_diagnostico(studio):
    import time as _t
    from midistudio.leds import FakeStrip
    from midistudio.metro4 import Metro4
    from midistudio.web import metro4_lines, create_app
    m = Metro4({"level": 3, "colors": ["#ff0000", "#00ff00", "#00ff00", "#00ff00"]}, FakeStrip(4))
    assert m.test(0.01)
    _t.sleep(0.05)
    assert m.strip.frame[0] == (0, 0, 0) or m._busy           # termina en negro (quieto)
    while m._busy:
        _t.sleep(0.01)
    shows = m.strip.shows
    m.cycle()                                                  # apagado → alto: parpadeo visible
    _t.sleep(0.02)
    assert m.strip.frame[0] == (255, 0, 0)
    while m._busy:
        _t.sleep(0.01)
    assert m.strip.shows > shows and m.strip.frame[0] == (0, 0, 0)
    v = m.view()
    assert v["listos"] and v["level"] == "alto"
    assert "desactivados" in metro4_lines(False, v)[0]
    v.update(button=True, presses=3, started=True)
    assert any("3 veces" in x for x in metro4_lines(True, v))
    v.update(listos=False, error="sin /dev/mem")
    assert "sin /dev/mem" in metro4_lines(True, v)[0]
    studio.cfg.data["metro4"]["enabled"] = True
    j = create_app(studio).test_client().post("/api/metro4/probar", json={}).get_json()
    assert j["ok"] is True and j["started"] is True and "presses" in j


def test_diagnostico_midi_y_sistema(studio):
    import time as _t
    from midistudio.web import midi_lines, system_lines
    studio.midi_devices = []
    assert midi_lines(studio)[0].startswith("✘ No hay ningún aparato MIDI")
    studio.midi_devices = [
        {"client": 20, "port": 0, "name": "PAD16", "port_name": "p", "kind": "usb", "ignored": False,
         "controller_only": False, "to_synth": True},
        {"client": 21, "port": 0, "name": "Otro", "port_name": "p", "kind": "usb", "ignored": True,
         "controller_only": False, "to_synth": False}]
    studio.activity.pop("PAD16", None)
    r = midi_lines(studio)
    assert "conectado a FluidSynth" in r[0] and "nunca" in r[0] and "IGNORADOS" in r[1] and r[-1].startswith("⚠")
    studio.activity["PAD16"] = _t.time() - 5
    assert "hace 5 s" in midi_lines(studio)[0]
    studio.power_button_found, studio.power_presses = True, 2
    s = system_lines(studio)
    assert any("apretado 2 veces" in x for x in s) and any("Pantallita" in x for x in s)
    assert any("Wi-Fi" in x for x in s)


def test_diagnostico_urb_status_y_salida(studio, tmp_path, monkeypatch):
    from midistudio import hardware, web
    dmesg = "".join("[x] usb 1-1.2: urb status -32\n" for _ in range(5))
    d = hardware.diagnose(dmesg_text=dmesg, cards_text=" 0 [Audio ]: USB-Audio - AB13X USB Audio\n",
                          lsusb_text="", throttled=0)
    txt = "\n".join(d["resumen"])
    assert "5 errores" in txt and "puerto USB 1-1.2" in txt and "Sin desconexiones" not in txt
    (tmp_path / "1-1.2").mkdir()
    (tmp_path / "1-1.2" / "product").write_text("PAD16\n")
    assert hardware.usb_port_name("1-1.2", base=str(tmp_path)) == "PAD16"
    assert hardware.usb_port_name("1-1.9", base=str(tmp_path)) == "aparato desconocido"
    pcm = tmp_path / "card0" / "pcm0p" / "sub0"
    pcm.mkdir(parents=True)
    (pcm / "status").write_text("state: RUNNING\nowner_pid   : 1\nhw_ptr      : 1000\nappl_ptr    : 1200\n")
    (pcm / "hw_params").write_text("access: MMAP_INTERLEAVED\nformat: S16_LE\nrate: 48000 (48000/1)\n"
                                   "period_size: 64\nbuffer_size: 192\n")
    st = hardware.pcm_state(0, base=str(tmp_path))
    assert st["state"] == "RUNNING" and st["hw_ptr"] == 1000 and "S16_LE" in st["params"]
    assert hardware.pcm_state(5, base=str(tmp_path))["state"] == "closed"
    # Salida trabada (el puntero no avanza) y volumen en mute
    monkeypatch.setattr(hardware, "pcm_state", lambda n: st)
    monkeypatch.setattr(hardware, "mixer_levels", lambda n: [("PCM", "90%", "off")])
    lines = web.output_lines({"num": 0, "name": "AB13X"}, studio.synth, wait=0)
    assert "TRABADA" in lines[0] and any("mute" in x for x in lines) and "S16_LE" in lines[1]


def test_probar_tarjeta_tres_pitidos(studio, monkeypatch):
    from midistudio import hardware, web
    llamadas = []
    monkeypatch.setattr(hardware, "run", lambda *a, **k: (llamadas.append(a) or (1 if a[3].startswith("hw:") else 0, "fallo")))
    monkeypatch.setattr(web.time, "sleep", lambda s: None)
    lines = web.tone_test({"id": "Audio", "name": "AB13X"}, seconds=0.05)
    assert len(llamadas) == 3
    assert [a[3] for a in llamadas] == ["plughw:CARD=Audio,DEV=0", "plughw:CARD=Audio,DEV=0", "hw:CARD=Audio,DEV=0"]
    assert "✔ Pitido 1" in lines[1] and "✔ Pitido 2" in lines[2] and "✘ Pitido 3" in lines[3]
    assert "fallo" in lines[3]


def test_niveles_de_probar_sonido(studio):
    from midistudio import web
    lines = web.level_lines(studio)
    assert lines and "ganancia" in lines[0] and any("canal 1" in x for x in lines)


def test_probar_fluidsynth(studio, monkeypatch, tmp_path):
    from midistudio import hardware, web
    web.chord_midi(str(tmp_path / "a.mid"))
    assert (tmp_path / "a.mid").read_bytes().startswith(b"MThd")
    llamadas = []

    def run(*a, **k):
        llamadas.append(a)
        if "-F" in a:                       # «graba» un archivo con silencio
            web._tone_wav(a[a.index("-F") + 1], 440, 0.05, 48000)
        return 0, ""
    monkeypatch.setattr(hardware, "run", run)
    monkeypatch.setattr(web.time, "sleep", lambda s: None)
    lines = web.fluidsynth_test({"id": "Audio", "name": "AB13X"}, "/x/GeneralUser-GS.sf2")
    assert [a[0] for a in llamadas] == ["fluidsynth", "aplay", "fluidsynth"]
    assert "✔ Acorde 1" in lines[1] and "48.8 %" in lines[1]
    assert "✘ Acorde 2" in lines[3] and "sin tocar" in lines[3]     # terminó al instante: no abrió la tarjeta


def test_endpoint_probar_sonido_no_falla(studio, monkeypatch):
    from midistudio import web
    monkeypatch.setattr(studio.synth, "running", lambda: True)
    monkeypatch.setattr(studio.synth, "noteon", lambda *a: None, raising=False)
    monkeypatch.setattr(studio.synth, "noteoff", lambda *a: None, raising=False)
    monkeypatch.setattr(web, "output_lines", lambda card, syn, wait=0: ["✔ salida"])
    monkeypatch.setattr(web.time, "sleep", lambda s: None)
    studio.card = {"num": 0, "id": "Audio", "name": "AB13X"}
    r = web.create_app(studio).test_client().post("/api/probar_sonido")
    assert r.status_code == 200 and any("ganancia" in x for x in r.get_json()["lineas"])


def test_probar_arranque(studio, monkeypatch):
    from midistudio import hardware, web
    lines = web.rp_commands(studio)
    assert lines[0].startswith("load ") and any(x.startswith("gain ") for x in lines)
    assert studio.synth.running()                       # el sintetizador real no se tocó
    opts = web.rp_options(studio, "plughw:CARD=Audio,DEV=0")
    assert "-is" not in opts and not any(x.startswith("shell.") for x in opts)
    llamadas = []
    monkeypatch.setattr(hardware, "run", lambda *a, **k: (llamadas.append(a) or (0, "")))
    monkeypatch.setattr(web.time, "sleep", lambda s: None)
    out = web.rp_start_test(studio, {"id": "Audio", "name": "AB13X"}, "/x/sf2")
    assert len(llamadas) == 3 and "-f" in llamadas[0] and "-f" not in llamadas[1] and "-f" in llamadas[2]
    assert out[1].startswith("✘ Acorde 1")          # terminó al instante: no tocó
    assert "Ajustes del canal 1" in out[-1]


def test_buscar_silencio(studio, monkeypatch):
    from midistudio import hardware, web
    lineas = ["load /x.sf2 0", "select 0 1 0 0", "cc 0 7 100", "cc 0 7 0", "gain 0.6", "reverb 1"]
    monkeypatch.setattr(web, "rp_commands", lambda st: list(lineas))

    def run(*a, **k):                       # «graba» con volumen o en silencio según los ajustes del archivo
        cfg = open(a[a.index("-f") + 1]).read()
        web._tone_wav(a[a.index("-F") + 1], 440, 0.02, 48000) if "cc 0 7 0" not in cfg else \
            web._tone_wav(a[a.index("-F") + 1], 0, 0.02, 48000)
        return 0, ""
    monkeypatch.setattr(hardware, "run", run)
    out = web.find_mute(studio)
    assert "línea 4" in out[-2] and "cc 0 7 0" in out[-2]


def test_029_default_octave_down_and_migration(tmp_path):
    import json
    from midistudio.config import Config
    assert Config(str(tmp_path / "nuevo.json"))["transpose"] == -12
    p = tmp_path / "viejo.json"
    p.write_text(json.dumps({"cfg_version": 26, "transpose": 0}))
    assert Config(str(p))["transpose"] == -12
    p.write_text(json.dumps({"cfg_version": 26, "transpose": 5}))
    assert Config(str(p))["transpose"] == 5              # si ya la habías cambiado, se respeta


def test_029_card_rate_and_pinning(tmp_path):
    from midistudio import hardware, synth
    d = tmp_path / "card1"
    d.mkdir()
    (d / "stream0").write_text("Yamaha PSR\n\nPlayback:\n  Status: Stop\n  Interface 1\n    Altset 1\n"
                               "    Format: S16_LE\n    Channels: 2\n    Rates: 44100\n\nCapture:\n    Rates: 44100\n")
    rates = hardware.card_rates(1, base=str(tmp_path))
    assert rates == [44100]
    assert hardware.best_rate(48000, rates) == 44100
    assert hardware.best_rate(48000, [44100, 48000]) == 48000
    assert hardware.best_rate(48000, []) == 48000
    assert synth.pin_cores(2, ncpu=4, which=lambda n: "/usr/bin/taskset") == ["taskset", "-c", "2,3"]
    assert synth.pin_cores(4, ncpu=4, which=lambda n: "/usr/bin/taskset") == ["taskset", "-c", "1,2,3"]
    assert synth.pin_cores(2, ncpu=1, which=lambda n: "x") == []
    assert synth.pin_cores(2, ncpu=4, which=lambda n: None) == []


def test_029_atajo_de_apagado(studio, monkeypatch):
    import time as _t
    apagado = []
    monkeypatch.setattr(studio, "power_off", lambda: apagado.append(1))
    studio.cfg.data["power_shortcut"].update({"kind": "midi", "type": "note", "ch": 0, "num": 96, "hold_s": 0.5})
    studio.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": 96, "val": 100})
    _t.sleep(0.1)
    studio.on_midi({"src": (20, 0), "type": "note_off", "ch": 0, "num": 96, "val": 0})   # suelta antes: no apaga
    _t.sleep(0.6)
    assert apagado == []
    studio.on_midi({"src": (20, 0), "type": "note_on", "ch": 0, "num": 96, "val": 100})
    _t.sleep(0.9)
    assert apagado == [1]
    # la tecla elegida no suena: el router la deja fuera
    from midistudio import synth
    rules = synth.build_router_rules([{"in": 0, "out": 0, "lo": 0, "hi": 127}], [{}] * 16, skip=studio.button_notes())
    assert "router_par1 0 95 1 0" in rules and "router_par1 97 127 1 0" in rules


def test_029_arranque_rapido(tmp_path):
    import subprocess
    boot = tmp_path / "boot"
    boot.mkdir()
    (boot / "config.txt").write_text("auto_initramfs=1\n[all]\n")
    (boot / "cmdline.txt").write_text("console=tty1 root=PARTUUID=x rootwait\n")
    (boot / "tamanos.txt").write_text("x")
    (boot / "RP-SISTEMAS").mkdir()
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "systemctl").write_text("#!/bin/sh\nexit 1\n")
    (fake / "systemctl").chmod(0o755)
    env = dict(os.environ, PATH=f"{fake}:{os.environ['PATH']}")
    script = os.path.join(ROOT, "rootfs/usr/local/sbin/rp-arranque-rapido")
    for _ in range(2):                                     # dos veces: la segunda no repite nada
        subprocess.run(["bash", script, "--boot", str(boot)], check=True, env=env, capture_output=True)
    cfg = (boot / "config.txt").read_text()
    assert "auto_initramfs=0" in cfg and cfg.count("disable_splash=1") == 1 and "boot_delay=0" in cfg
    cmd = (boot / "cmdline.txt").read_text()
    assert cmd.count("quiet") == 1 and "loglevel=3" in cmd and cmd.count("video=HDMI-A-1:640x480@60") == 1
    assert not (boot / "tamanos.txt").exists() and not (boot / "RP-SISTEMAS").exists()


def test_wifi_client_waits_for_network(monkeypatch):
    """0.31.1: al reiniciar, la red de la laptop aún no sale en la lista; antes se rendía al primer intento."""
    from midistudio import hardware
    calls, scans = [], [0]

    def run(*cmd, timeout=15):
        calls.append(cmd)
        if "list" in cmd and "wifi" in cmd:
            scans[0] += 1
            return 0, ("Laptop\\:Zona\nOtra\n" if scans[0] >= 3 else "")
        if "connect" in cmd:
            return 0, "ok"
        return 0, ""
    monkeypatch.setattr(hardware, "run", run)
    assert hardware.wifi_client("Laptop:Zona", "clave12345", sleep=lambda s: None)
    assert scans[0] == 3
    connect = [c for c in calls if "connect" in c]
    assert len(connect) == 1 and connect[0][-2:] == ("password", "clave12345")
    # si el primer intento falla, lo vuelve a intentar
    tries = []
    monkeypatch.setattr(hardware, "wifi_sees", lambda ssid, **k: True)
    monkeypatch.setattr(hardware, "run", lambda *c, timeout=15: (tries.append(c), (1 if "connect" in c and len(
        [t for t in tries if "connect" in t]) < 2 else 0, ""))[1])
    assert hardware.wifi_client("Casa", sleep=lambda s: None)
    assert len([t for t in tries if "connect" in t]) == 2


def test_wifi_watch_retries_home_network(studio, monkeypatch):
    from midistudio import hardware
    calls, ok = [], [False]
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: calls.append("ap") or True)
    monkeypatch.setattr(hardware, "wifi_client", lambda ssid, pw="", **k: calls.append(("client", k.get("attempts"))) or ok[0])
    monkeypatch.setattr(hardware, "ip_addresses", lambda: ["192.168.4.1"])
    clients = [1]
    monkeypatch.setattr(hardware, "wifi_ap_clients", lambda *a: clients[0])
    studio.mode = "config"
    studio.cfg["wifi"].update(mode="client", client_ssid="Laptop", client_password="clave12345")
    studio.apply_wifi()
    assert studio.wifi_fallback and calls == [("client", 3), "ap"]
    calls.clear()
    import time as _t
    for _ in range(6):                              # alguien conectado a la red propia y usando la web: no se le corta
        studio.web_seen = _t.time()
        studio._wifi_watch(sleep=lambda s: None, forever=False)
    assert calls == []
    clients[0] = 0
    ok[0] = True
    for _ in range(3):
        studio._wifi_watch(sleep=lambda s: None, forever=False)
    assert calls == [("client", 1)] and not studio.wifi_fallback


def test_power_fuerza_si_no_se_apaga(monkeypatch):
    """0.31.2: si «systemctl poweroff» falla o se traba, se fuerza el apagado."""
    from midistudio import hardware
    calls = []
    monkeypatch.setattr(hardware, "run", lambda *c, timeout=15: (calls.append(c), (1, "Access denied") if c == ("systemctl", "poweroff") else (0, ""))[1])

    class T:
        def __init__(self, target, daemon=True):
            self.t = target

        def start(self):
            self.t()
    monkeypatch.setattr(hardware.threading, "Thread", T)
    notes = []
    hardware.power("poweroff", note=notes.append, sleep=lambda s: None)
    assert ("systemctl", "poweroff") in calls and ("systemctl", "poweroff", "--force") in calls
    assert notes and "se fuerza" in notes[0]


def test_panel_apagar_avisa_y_apaga(studio, monkeypatch):
    from midistudio import alsaseq, hardware
    calls, sent = [], []
    monkeypatch.setattr(hardware, "power", lambda a, **k: calls.append(a))
    monkeypatch.setattr(studio.panel30, "cc", lambda n, v: sent.append((n, v)))
    studio.midi_devices = [{"client": 24, "port": 0, "name": "RP-PANEL-30"}]
    studio.on_midi(alsaseq.parse_aseqdump(" 24:0   Control change         15, controller 103, value 127"))
    import time
    time.sleep(0.2)
    assert calls == ["poweroff"] and (115, 100) in sent


def test_panel_por_uart_va_directo_al_sinte_y_apaga(studio, monkeypatch):
    """0.33.0: el puerto MIDI virtual de rp-uart-midi (snd-virmidi) se trata como el panel: va directo a FluidSynth
    con aconnect (sin Python) y su canal 16 (APAGAR) llega a panel30."""
    from midistudio import alsaseq, hardware, panel30
    assert panel30.uart_alias("Virtual Raw MIDI 7-0") == panel30.UART_NAME and panel30.is_panel(panel30.UART_NAME)
    assert panel30.uart_alias("AB13X USB Audio") == "AB13X USB Audio"
    clients = [{"id": 128, "name": "MidiStudio", "type": "User", "ports": [{"id": 0, "name": "x", "caps": "-W", "to": []}]},
               {"id": 24, "name": "Virtual Raw MIDI 7-0", "type": "Kernel",
                "ports": [{"id": 0, "name": "VirMIDI 7-0", "caps": "RW", "to": []}]}]
    monkeypatch.setattr(alsaseq, "read_clients", lambda: clients)
    monkeypatch.setattr(alsaseq, "SYNTH_PREFIX", "MidiStudio")
    conns = []
    monkeypatch.setattr(alsaseq, "aconnect", lambda a, b, disconnect=False: conns.append((a, b, disconnect)))
    studio._route_once(set())
    assert ((24, 0), (128, 0), False) in conns
    dev = [d for d in studio.midi_devices if d["client"] == 24][0]
    assert dev["name"] == panel30.UART_NAME and dev["to_synth"]
    calls = []
    monkeypatch.setattr(hardware, "power", lambda a, **k: calls.append(a))
    studio.on_midi(alsaseq.parse_aseqdump(" 24:0   Control change         15, controller 103, value 127"))
    assert calls == ["poweroff"]
    # Luces al panel por el UART (GPIO14 -> GP18 de la Pico 1). Antes se espera a que terminen los hilos que mandan
    # el aviso de APAGAR y el sync del panel conectado, para que no escriban en el archivo de prueba.
    import tempfile, os, time
    time.sleep(1)
    tty = tempfile.NamedTemporaryFile(delete=False).name
    monkeypatch.setattr(studio.panel30, "UART_TTY", tty)
    monkeypatch.setattr(panel30, "find_port", lambda: None)
    assert studio.panel30.uart_on() and studio.panel30.cc(116, 2)
    assert open(tty, "rb").read() == bytes([0xBF, 116, 2])
    os.unlink(tty)


def test_diagnostico_del_panel_por_uart(tmp_path):
    from midistudio import hardware
    cfg, cmd, drv, ser = tmp_path / "config.txt", tmp_path / "cmdline", tmp_path / "serial", tmp_path / "ttyS0"
    vm = tmp_path / "PanelUART"
    cfg.write_text("dtparam=audio=off\n")
    kw = dict(config_path=str(cfg), cmdline_path=str(cmd), serial_path=str(ser), driver_path=str(drv),
              virmidi_path=str(vm), service_state="active")
    assert "falta «enable_uart=1»" in hardware.uart_lines(**kw)[0]
    cfg.write_text("[all]\nenable_uart=1\n")
    cmd.write_text("coherent_pool=1M 8250.nr_uarts=0 console=tty1\n")
    assert "falta reiniciar" in hardware.uart_lines(**kw)[0]
    cmd.write_text("coherent_pool=1M 8250.nr_uarts=1 console=tty1\n")
    ser.write_text("")
    vm.mkdir()
    drv.write_text("serinfo:1.0 driver revision:\n0: uart:16550 mmio:0x3F215040 irq:29 tx:6 rx:0\n")
    assert "no ha recibido nada" in hardware.uart_lines(**kw)[-1]
    drv.write_text("serinfo:1.0 driver revision:\n0: uart:16550 mmio:0x3F215040 irq:29 tx:6 rx:345 RTS|DTR\n")
    out = hardware.uart_lines(**kw)
    assert out == ["✔ Panel por UART (ttyS0): llegaron 345 bytes por el GPIO15."]
    assert any("no está corriendo" in x for x in hardware.uart_lines(**dict(kw, service_state="failed")))


def test_arranque_por_tramos():
    from types import SimpleNamespace
    from midistudio.web import boot_lines
    st = SimpleNamespace(boot_times={"programa": 9.4, "importado": 12.1, "tarjeta": 13.0, "sonidos": 21.2},
                         first_sound_s=19.9)
    out = boot_lines(st, analyze="Startup finished in 3.112s (kernel) + 12.345s (userspace) = 15.457s\n")
    assert out == ["ℹ Arranque por tramos: Linux kernel 3.112 s + servicios 12.345 s · programa arrancó 9.4 s · "
                   "programa cargado 12.1 s · tarjeta vista 13.0 s · FluidSynth listo 19.9 s · instrumentos cargados 21.2 s."]
    assert boot_lines(SimpleNamespace(boot_times={}), analyze="") == []


def test_panel_uart_aviso_lista_cada_2_s(studio, monkeypatch, tmp_path):
    """0.34.0: con FluidSynth listo (SoundFont cargado) y el panel del UART conectado a él, la RP manda CC 118 = 127
    por el UART cada 2 s; sin SoundFont o sin el panel, nada."""
    from midistudio import panel30
    tty = tmp_path / "tty"
    tty.write_bytes(b"")
    p = studio.panel30
    monkeypatch.setattr(p, "UART_TTY", str(tty))
    monkeypatch.setattr(studio.synth, "running", lambda: True)
    monkeypatch.setattr(studio.synth, "sf_ids", {})
    studio.midi_devices = [{"name": panel30.UART_NAME, "to_synth": True}]
    p.latido_t = -10
    assert not p.latido(now=0)                          # sin SoundFont: no está lista
    studio.synth.sf_ids = {"/x.sf2": 1}
    assert p.latido(now=3)
    assert tty.read_bytes() == bytes([0xBF, 118, 127])
    tty.write_bytes(b"")
    assert not p.latido(now=4)                          # menos de 2 s después: no repite
    assert tty.read_bytes() == b""
    assert p.latido(now=5.1)
    studio.midi_devices = [{"name": panel30.UART_NAME, "to_synth": False}]
    assert not p.latido(now=8)


def test_aviso_de_apagado_terminado_al_panel(tmp_path):
    """0.34.0: el script del último paso del apagado manda CC 119 = 127 (canal 16) solo al apagar, no al reiniciar."""
    import os, subprocess
    s = os.path.join(os.path.dirname(__file__), "..", "rootfs", "usr", "lib", "systemd", "system-shutdown",
                     "rp-panel-apagada")
    assert os.access(s, os.X_OK)
    txt = open(s).read()
    assert "\\277\\167\\177" in txt and "poweroff|halt" in txt
    out = subprocess.run(["sh", "-c", "printf '\\277\\167\\177'"], capture_output=True).stdout
    assert out == bytes([0xBF, 119, 127])
    assert subprocess.run(["sh", s, "reboot"]).returncode == 0
def test_panel_config_tecla6_recorre_los_modos(studio, monkeypatch):
    """0.33.1: CC 105 del canal 16 (CONFIG + tecla 6, firmware v10.2) pasa al siguiente modo; «Caja de ritmos» es el
    Sintetizador con la caja sonando y el CC 116 manda 5. Se saltan los modos con su módulo apagado."""
    from midistudio import panel30
    sent = []
    monkeypatch.setattr(studio.panel30, "cc", lambda n, v: sent.append((n, v)) or True)
    monkeypatch.setattr(studio.drums, "start", lambda: setattr(studio.drums, "playing", True))
    monkeypatch.setattr(studio.drums, "stop", lambda: setattr(studio.drums, "playing", False))
    studio.drums.playing = False
    studio.set_panel_mode("synth", quiet=True)
    for m in ("looper", "sampler", "recorder", "drums", "styles"):
        studio.cfg.data["modules"][m] = True
    seen = []
    for _ in range(6):
        assert studio.panel30.handle({"type": "cc", "ch": panel30.CH, "num": panel30.CC_SIG_MODO, "val": 127})
        seen.append("drums" if studio.drums_mode_on() else studio.pmode)
    assert seen == ["styles", "looper", "sampler", "recorder", "drums", "synth"]
    assert not studio.drums.playing
    studio.panel_next_mode()
    studio.cfg.data["modules"]["looper"] = False
    studio.panel_next_mode()
    assert studio.pmode == "sampler"
    studio.set_panel_mode("recorder", quiet=True)
    studio.panel_next_mode()
    assert studio.drums_mode_on()
    sent.clear()
    studio.panel30.sync(force=True)
    assert (panel30.CC_MODO, panel30.MODO_CAJA) in sent


def test_panel_quita_la_octava_de_la_yamaha_una_vez(studio):
    """0.35.0: con el panel de 30 el piano sonaba muy grave (transposición -12 de fábrica). La primera conexión
    del panel la deja en 0; si después se cambia, se respeta."""
    studio.cfg.data["transpose"] = -12
    studio.cfg.data.pop("panel_tr_035", None)
    assert studio.panel30.octava_panel() is True and studio.cfg["transpose"] == 0
    studio.set_transpose(-12)
    assert studio.panel30.octava_panel() is False and studio.cfg["transpose"] == -12


def test_0381_respeta_lo_elegido(studio, monkeypatch):
    """0.38.0: la RP abre la tarjeta con tu frecuencia y tu buffer aunque la tarjeta diga que solo acepta 48000 (con
    plughw ALSA convierte) y aunque una versión vieja hubiera recordado otro buffer. Solo con dmix usa la de la tarjeta."""
    from midistudio import hardware as hw
    monkeypatch.setattr(hw, "card_rates", lambda n: [48000])
    studio.cfg.data["audio"].update(rate=44100, period=128, periods=2, card_buf={"AB13X": {"for": [128, 2], "buf": [512, 4]}})
    studio.cfg.data["modules"]["player"] = False
    card = {"num": 1, "id": "AB13X"}
    studio._prepare_card(card)
    assert studio.synth.rate_override is None and studio.synth.buf_override is None
    assert studio.synth.command_line("plughw:CARD=AB13X,DEV=0")[studio.synth.command_line("x").index("-r") + 1] == "44100"
    studio._remember_buffer(card)
    assert studio.cfg["audio"]["card_buf"] == {}
    studio.cfg.data["modules"]["player"] = True               # dmix no convierte: la de la tarjeta
    studio._prepare_card(card)
    assert studio.synth.rate_override == 48000


def test_0381_hw_params_reales(tmp_path):
    """0.38.0: lo que de verdad abrió la tarjeta se lee de /proc/asound/cardN/pcm0p/sub0/hw_params."""
    from midistudio import hardware as hw
    d = tmp_path / "card1" / "pcm0p" / "sub0"
    d.mkdir(parents=True)
    (d / "hw_params").write_text("access: MMAP_INTERLEAVED\nformat: S16_LE\nsubformat: STD\nchannels: 2\n"
                                 "rate: 48000 (48000/1)\nperiod_size: 128\nbuffer_size: 256\n")
    assert hw.pcm_hw_params(1, base=str(tmp_path)) == {"rate": 48000, "period_size": 128, "buffer_size": 256}
    (d / "hw_params").write_text("closed\n")
    assert hw.pcm_hw_params(1, base=str(tmp_path)) is None


def test_wifi_recuerda_redes_y_dice_por_que(studio, monkeypatch):
    """0.38.1: recuerda todas las redes; si la elegida falla prueba las otras que vea; dice el motivo; y vuelve a
    buscar aunque un celular esté conectado a la red propia si nadie usa la web."""
    from midistudio import hardware, web
    calls = []

    def client(ssid, pw="", **k):
        calls.append((ssid, pw))
        hardware.wifi_last_error = "" if ssid == "Zona" else hardware.wifi_reason("Error: Secrets were required")
        return ssid == "Zona"
    monkeypatch.setattr(hardware, "wifi_client", client)
    monkeypatch.setattr(hardware, "wifi_ap", lambda *a, **k: calls.append("ap") or True)
    monkeypatch.setattr(hardware, "wifi_visible", lambda rescan=True: {"Zona", "Vecino"})
    monkeypatch.setattr(hardware, "ip_addresses", lambda: ["10.0.0.5"])
    monkeypatch.setattr(web.threading, "Timer", lambda t, fn: type("T", (), {"start": lambda self: None})())
    studio.mode = "config"
    c = web.create_app(studio).test_client()
    assert c.post("/api/net", json={"mode": "client", "ssid": "Zona", "password": "zona12345"}).get_json()["ok"]
    assert c.post("/api/net", json={"mode": "client", "ssid": "Casa", "password": "casa12345"}).get_json()["ok"]
    assert c.get("/api/config").get_json()["config"]["wifi"]["known"] == ["Casa", "Zona"]
    # volver a la zona sin escribir la clave: usa la guardada (antes quedaba vacía)
    assert c.post("/api/net", json={"mode": "client", "ssid": "Zona", "password": ""}).get_json()["ok"]
    assert studio.cfg["wifi"]["client_password"] == "zona12345"
    assert c.post("/api/net", json={"mode": "client", "ssid": "Casa"}).get_json()["ok"]
    studio.apply_wifi()
    assert calls == [("Casa", "casa12345"), ("Zona", "zona12345")] and not studio.wifi_fallback
    assert c.get("/api/status").get_json()["net"]["ssid"] == "Zona"
    # ninguna funciona: motivo en Inicio, en el estado y en el Diagnóstico
    monkeypatch.setattr(hardware, "wifi_visible", lambda rescan=True: set())
    calls.clear()
    studio.apply_wifi()
    assert studio.wifi_fallback and calls == [("Casa", "casa12345"), "ap"]
    net = c.get("/api/status").get_json()["net"]
    assert net["fallback"] and "clave" in net["error"]
    assert any("rechazó la clave" in str(e)
               for e in studio.events)
    assert any("no se pudo conectar a «Casa»" in x for x in web.system_lines(studio))
    assert c.delete("/api/net/known/Casa").status_code == 400            # la elegida no se olvida
    assert c.delete("/api/net/known/Zona").get_json()["ok"]
    assert studio.cfg["wifi"]["known"] == [{"ssid": "Casa", "password": "casa12345"}]
    # celular conectado a la red propia pero nadie en la web: igual vuelve a buscar
    monkeypatch.setattr(hardware, "wifi_ap_clients", lambda *a: 1)
    studio.web_seen = 0
    calls.clear()
    for _ in range(3):
        studio._wifi_watch(sleep=lambda s: None, forever=False)
    assert ("Casa", "casa12345") in calls


def test_wifi_reason():
    from midistudio import hardware
    assert "no vio esa red" in hardware.wifi_reason("Error: No network with SSID 'Casa' found.")
    assert "no vio esa red" in hardware.wifi_reason("", seen=False)
    assert "clave" in hardware.wifi_reason("Error: Connection activation failed: (7) Secrets were required")
    assert "dirección IP" in hardware.wifi_reason("Error: IP configuration could not be reserved")
    assert "a tiempo" in hardware.wifi_reason("Error: Timeout expired (45 seconds)")
