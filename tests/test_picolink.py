import os
import pty
import time
import types

from midistudio import hardware, picolink
from midistudio.leds import Leds
from midistudio.picolink import PicoLink, Parser, crc8, encode


class Rec:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a, **k: self.calls.append((name, a))


class FakeCfg(dict):
    def __init__(self):
        super().__init__(panel={"keys_rot": False})

    def save(self, *a, **k):
        pass


def fake_studio():
    s = types.SimpleNamespace()
    s.cfg = FakeCfg()
    s.midi = []
    s.inject_midi = lambda dev, ev, play=True: s.midi.append((dev, ev, play))
    s.panel = Rec()
    s.buzzer = Rec()
    s.leds = types.SimpleNamespace(link_state=None, flashes=[], matrix_down=set(), flash=lambda slot, color, secs=0.18: s.leds.flashes.append((slot, color)))
    return s


def test_crc_matches_pico_firmware():
    # mismo vector calculado con la crc8 del .ino compilada en C++
    assert crc8(bytes([0, 2, 78, 4, 3, 0x90, 60, 127])) == 21
    assert encode(0, 2, ord("N"), [3, 0x90, 60, 127]).hex() == "a500024e0403903c7f15"


def test_parser_resyncs_and_drops_damaged_frames():
    good = encode(0, 1, ord("N"), [3, 0x90, 60, 127])
    bad = bytearray(good)
    bad[-1] ^= 0xFF
    frames = Parser().feed(b"\x00\x7f" + bytes(bad) + good[:3])
    assert frames == []
    p = Parser()
    p.feed(good[:3])
    assert p.feed(good[3:]) == [(0, 1, ord("N"), bytes([3, 0x90, 60, 127]))]


def test_notes_always_play_and_pressed_keys_light_the_matrix():
    s = fake_studio()
    link = PicoLink(s)
    link.feed(encode(0, 1, ord("N"), [14, 0x90, 74, 100]))          # Pico 1, tecla 14: suena
    link.feed(encode(0, 1, ord("N"), [3, 0x90, 63, 100]))           # cualquier tecla suena (las funciones llegan por F)
    link.feed(encode(0, 2, ord("N"), [28, 0x90, 78, 100]))          # Pico 2, tecla 28
    link.feed(encode(0, 2, ord("N"), [255, 0xB0, 64, 127]))         # sustain: siempre pasa
    assert [(d, e["num"]) for d, e, _ in s.midi] == [("RP-PICO-A", 74), ("RP-PICO-A", 63), ("RP-PICO-B", 78), ("RP-PICO-B", 64)]
    assert s.midi[0][1] == {"type": "note_on", "ch": 0, "num": 74, "val": 100}
    link.feed(encode(0, 1, ord("D"), [3, 1]))
    link.feed(encode(0, 2, ord("D"), [29, 1]))
    link.feed(encode(0, 2, ord("D"), [99, 1]))                       # fuera del panel: se ignora
    assert s.leds.matrix_down == {3, 29}
    link.feed(encode(0, 1, ord("D"), [3, 0]))
    assert s.leds.matrix_down == {29}


def test_function_keys_alt_ctrl_and_shutdown_request_reach_the_panel():
    s = fake_studio()
    link = PicoLink(s)
    link.feed(encode(0, 1, ord("F"), [4, 1, 1]))                     # ALT + tecla 4 (f5)
    link.feed(encode(0, 2, ord("F"), [24, 1, 1]))                    # ALT + tecla 24 (CONFIG / LIVE), desde la Pico 2
    link.feed(encode(0, 1, ord("F"), [4, 0, 0]))
    link.feed(encode(0, 1, ord("A"), [30]))                          # ALT + CTRL + UNIFICAR 5 s
    assert s.panel.calls == [("fn_key", (4, True, 1)), ("fn_key", (24, True, 1)), ("fn_key", (4, False, 0)), ("shutdown_request", ())]
    assert s.buzzer.calls == []


def test_mods_and_rotation_from_the_pico_state():
    s = fake_studio()
    link = PicoLink(s)
    link.feed(encode(0, 1, ord("T"), [1, 3, 0, 0, 1, 8, 64, 0, 2, 0, 1]))     # ALT + CTRL, giro activo
    assert s.panel.calls == [("pico_mods", (3,))]
    assert s.cfg["panel"]["keys_rot"] is True
    link.set_rot(False)                                                         # la web lo apaga: el estado viejo no lo revierte
    s.cfg["panel"]["keys_rot"] = False
    link.feed(encode(0, 1, ord("T"), [1, 0, 0, 0, 1, 8, 64, 0, 2, 0, 1]))
    assert s.cfg["panel"]["keys_rot"] is False


def test_note_off_and_zero_velocity():
    s = fake_studio()
    link = PicoLink(s)
    link.feed(encode(0, 2, ord("N"), [20, 0x80 | 2, 70, 0]))
    link.feed(encode(0, 2, ord("N"), [15, 0x92, 70, 0]))
    assert [e["type"] for _, e, _ in s.midi] == ["note_off", "note_off"] and s.midi[0][1]["ch"] == 2


def test_alerts_and_state():
    s = fake_studio()
    link = PicoLink(s)
    link.feed(encode(0, 1, ord("A"), [2]))
    link.feed(encode(0, 1, ord("A"), [11]))
    assert s.buzzer.calls == [("play", ("error",))] and s.leds.flashes == [(0, (255, 0, 0))]
    link.feed(encode(0, 1, ord("T"), [1, 3, 7, 4, 10, 8 + 2, 64 - 3, 1, 2, 0]))
    st = link.state[1]
    assert st["mods"] == 3 and st["grabando"] and st["espera_canal"] and st["canal"] == 10 and st["octava"] == 2
    assert st["transp"] == -3 and st["union"] == 2 and s.leds.link_state == 2
    assert link.alive


def test_real_serial_roundtrip_with_pty():
    master, slave = pty.openpty()
    s = fake_studio()
    link = PicoLink(s, os.ttyname(slave), 230400)
    link.start()
    try:
        os.write(master, encode(0, 2, ord("N"), [4, 0x90, 80, 90]))
        for _ in range(50):
            if s.midi:
                break
            time.sleep(0.05)
        assert s.midi and s.midi[0][0] == "RP-PICO-B"
        got = b""
        for _ in range(60):                                          # la RP manda su latido a la Pico 1
            os.set_blocking(master, False)
            try:
                got += os.read(master, 100)
            except BlockingIOError:
                pass
            if got:
                break
            time.sleep(0.05)
        fr = Parser().feed(got)[0]
        assert fr[:3] == (1, 0, ord("H")) and fr[3] == bytes([1, 0])
    finally:
        link.stop()
        os.close(master)
        os.close(slave)


def test_boot_config_toggle(tmp_path):
    cfg = tmp_path / "config.txt"
    cfg.write_text("[all]\ndtparam=audio=off\nenable_uart=0\n")
    assert hardware.set_pico_uart(True, str(cfg)) is True
    t = cfg.read_text()
    assert "dtoverlay=disable-bt" in t and "enable_uart=1" in t and "enable_uart=0" not in t
    assert hardware.set_pico_uart(True, str(cfg)) is False                   # ya estaba: no hay que reiniciar
    assert hardware.set_pico_uart(False, str(cfg)) is True
    t = cfg.read_text()
    assert "disable-bt" not in t and "enable_uart=0" in t


def test_link_leds_show_union_mode():
    cfg = {"count": 62, "brightness": 0.3, "modes": [], "metro": [], "ring": [], "link": [60, 61]}
    leds = Leds(cfg)
    leds.link_state = 0
    f = leds.compose(0)
    assert f[60] != (0, 0, 0) and f[61] == (0, 0, 0)
    leds.link_state = 2
    f = leds.compose(0)
    assert f[60] != (0, 0, 0) and f[61] != (0, 0, 0)
    leds.link_state = 1
    f = leds.compose(0)
    assert f[60] == (0, 0, 0) and f[61] != (0, 0, 0)


def test_usb_app_toggle(tmp_path):
    cfg = tmp_path / "config.txt"
    base = "[cm5]\ndtoverlay=dwc2,dr_mode=host\n\n[all]\ndtparam=audio=off\n"
    cfg.write_text(base)
    assert hardware.set_usb_gadget(True, str(cfg)) is True
    t = cfg.read_text()
    assert t.rstrip().endswith("[all]\n" + hardware.USB_GADGET_NOTE + "\ndtoverlay=dwc2,dr_mode=peripheral")
    assert "dtoverlay=dwc2,dr_mode=host" in t                                # lo de otros modelos no se toca
    assert hardware.set_usb_gadget(True, str(cfg)) is False                  # ya estaba: no hay que reiniciar
    assert hardware.set_usb_gadget(False, str(cfg)) is True
    t = cfg.read_text()
    assert "peripheral" not in t and hardware.USB_GADGET_NOTE not in t and t.rstrip() == base.rstrip()
    assert hardware.set_usb_gadget(False, str(cfg)) is False
