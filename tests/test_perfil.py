"""Perfil «organeta»: la RP sin Pico, LEDs ni pantalla, siempre con Wi-Fi, y SoundFonts de hasta 400 MB."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "midistudio"))
from midistudio.config import Config  # noqa: E402


def test_default_profile_is_the_full_image(tmp_path, monkeypatch):
    monkeypatch.delenv("MIDISTUDIO_PERFIL", raising=False)
    monkeypatch.setattr("midistudio.config.PROFILE_PATH", str(tmp_path / "no-existe"))
    c = Config(str(tmp_path / "c.json"))
    assert c.profile == "" and c.data["limits"]["sf_mb"] == 600 and c.data["panel"]["enabled"]


def test_organeta_profile_turns_off_the_hardware(tmp_path, monkeypatch):
    monkeypatch.setenv("MIDISTUDIO_PERFIL", "organeta")
    p = tmp_path / "c.json"
    p.write_text('{"boot_mode": "live", "limits": {"sf_mb": 900}, "reverb": {"on": false}}')
    c = Config(str(p))
    d = c.data
    assert c.profile == "organeta"
    assert d["boot_mode"] == "config" and d["limits"]["sf_mb"] == 400          # el perfil manda sobre lo guardado
    assert d["panel"]["enabled"] is False and d["metro4"]["enabled"] is False
    assert d["gpio"]["enabled"] is False and d["combo"]["enabled"] is False and d["display"]["enabled"] is False
    assert d["audio"]["rate"] == 44100 and d["audio"]["period"] == 64         # solo cambia la frecuencia
    assert d["reverb"]["on"] is False                                        # lo demás sí se respeta


def test_organeta_never_leaves_config_mode(tmp_path, monkeypatch):
    from midistudio import studio as studio_mod
    monkeypatch.setenv("MIDISTUDIO_PERFIL", "organeta")
    calls = []
    monkeypatch.setattr(studio_mod.hardware, "wifi_ap", lambda *a, **k: calls.append(a[0]))
    s = studio_mod.Studio.__new__(studio_mod.Studio)
    s.cfg = Config(str(tmp_path / "c.json"))
    s.lock = __import__("threading").RLock()
    s.led = type("L", (), {"show": lambda *a, **k: None})()
    s.buzzer = type("B", (), {"play": lambda *a, **k: None})()
    s.audio_ok = True
    s.note = lambda *a, **k: None
    s.set_mode("live")
    __import__("time").sleep(0.2)
    assert s.mode == "config" and calls == [True]


def test_migracion_026_quita_lo_viejo(tmp_path, monkeypatch):
    monkeypatch.delenv("MIDISTUDIO_PERFIL", raising=False)
    monkeypatch.setattr("midistudio.config.PROFILE_OVERRIDE", str(tmp_path / "no"))
    monkeypatch.setattr("midistudio.config.PROFILE_PATH", str(tmp_path / "no2"))
    p = tmp_path / "c.json"
    p.write_text('{"panel": {"hardware": {"buttons": true, "leds": true, "mode_buttons": true, "picolink": true}},'
                 '"gpio": {"enabled": true}, "display": {"enabled": false}, "metro4": {"enabled": false},'
                 '"inputs": {"keys": {"KEY_LEFTSHIFT": "shift", "KEY_1": "f1", "KEY_SPACE": "sustain"}, "midi": []}}')
    d = Config(str(p)).data
    assert d["panel"]["hardware"] == {"buttons": False, "leds": False, "mode_buttons": False}
    assert d["gpio"]["enabled"] is False and d["display"]["enabled"] is True and d["metro4"]["enabled"] is True
    assert d["inputs"]["keys"] == {"KEY_SPACE": "sustain"} and d["cfg_version"] == 26 and d["audio"]["dac"] is False
