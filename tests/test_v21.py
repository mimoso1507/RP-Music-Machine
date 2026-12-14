"""0.21.0: multiarranque, selector, HDMI, panel de 30 teclas y orden del audio."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "midistudio"))

from midistudio import hardware, panel30, selector, sistemas  # noqa: E402
from midistudio.hdmi import frame_bytes  # noqa: E402


def test_free_layout_sin_extendida():
    pt = {"sectorsize": 512, "lastlba": 500_000_000, "partitions": [
        {"node": "/dev/mmcblk0p1", "start": 8192, "size": 1_048_576, "type": "c"},
        {"node": "/dev/mmcblk0p2", "start": 1_056_768, "size": 67_108_864, "type": "83"}]}
    start, end, ext, nxt, ssz = sistemas.free_layout(pt)
    assert start == 1_056_768 + 67_108_864 and end == 500_000_000 and not ext and nxt == 5


def test_free_layout_con_logicas():
    pt = {"sectorsize": 512, "lastlba": 500_000_000, "partitions": [
        {"node": "/dev/mmcblk0p1", "start": 8192, "size": 1000, "type": "c"},
        {"node": "/dev/mmcblk0p2", "start": 10000, "size": 1000, "type": "83"},
        {"node": "/dev/mmcblk0p3", "start": 20000, "size": 400_000_000, "type": "5"},
        {"node": "/dev/mmcblk0p5", "start": 22048, "size": 1000, "type": "c"},
        {"node": "/dev/mmcblk0p6", "start": 26144, "size": 5000, "type": "83"}]}
    start, end, ext, nxt, _ = sistemas.free_layout(pt)
    assert ext and nxt == 7 and start == 31144 and end == 20000 + 400_000_000 - 1


def test_registro_y_menu(tmp_path):
    reg_path = str(tmp_path / "sistemas.json")
    reg = sistemas.load_reg(reg_path)
    assert reg["ultimo"] == "midistudio"
    reg["sistemas"]["kodi"] = {"boot": 7}
    sistemas.save_reg(reg, reg_path)
    sistemas.set_last("kodi", reg_path)
    reg = sistemas.load_reg(reg_path)
    assert reg["ultimo"] == "kodi"
    items = selector.menu_items(reg)
    assert items[0][0] == "midistudio" and ("kodi", "Kodi") in items and items[-1][0] == "__apagar"
    img = selector.draw_menu(items, "kodi")
    assert img.size == (320, 240)
    x0, y0, x1, y1 = selector.layout(len(items))[1]
    assert selector.hit(items, (x0 + x1) // 2, (y0 + y1) // 2) == "kodi"


def test_pantalla_de_otro_sistema(tmp_path):
    (tmp_path / "cmdline.txt").write_text("console=tty1 root=PARTUUID=abc-02 rootwait\n")
    (tmp_path / "config.txt").write_text("[all]\n")
    sistemas.base_config(str(tmp_path))
    assert "include rp-pantalla.txt" in (tmp_path / "config.txt").read_text()
    sistemas.write_display(str(tmp_path), True)
    assert "mipi-dbi-spi" in (tmp_path / "rp-pantalla.txt").read_text()
    assert "video=HDMI-A-1:d" in (tmp_path / "cmdline.txt").read_text()
    sistemas.write_display(str(tmp_path), False)
    assert "video=HDMI-A-1:d" not in (tmp_path / "cmdline.txt").read_text()


def test_guess_system():
    assert sistemas.guess_system("batocera-bcm2837-41.img.gz") == "batocera"
    assert sistemas.guess_system("LibreELEC-RPi2.arm-12.0.img.gz") == "kodi"
    assert sistemas.guess_system("2025-raspios-bookworm-arm64.img.xz") == "escritorio"


def test_imager_find():
    import io
    import json
    data = {"os_list": [{"name": "Raspberry Pi OS (64-bit)", "url": "https://x/desk.img.xz", "devices": ["pi4-64bit", "pi3-64bit"]},
                        {"name": "Raspberry Pi OS Lite (64-bit)", "url": "https://x/lite.img.xz", "devices": ["pi3-64bit"]},
                        {"name": "Media player OS", "subitems": [
                            {"name": "LibreELEC (Pi 5)", "url": "https://x/le5.img.gz", "devices": ["pi5-64bit"]},
                            {"name": "LibreELEC (Pi 2/3)", "url": "https://x/le2.img.gz", "devices": ["pi3-32bit"]}]}]}

    def opener(url, timeout=30):
        return io.BytesIO(json.dumps(data).encode())
    assert sistemas.imager_find("escritorio", opener=opener)[1] == "https://x/desk.img.xz"
    assert sistemas.imager_find("kodi", opener=opener)[1] == "https://x/le2.img.gz"
    assert sistemas.imager_find("batocera", opener=opener) is None


def test_hdmi_frame():
    from PIL import Image
    img = Image.new("RGB", (320, 240), (255, 0, 0))
    raw = frame_bytes(img, 640, 480, 32, 2560)
    assert len(raw) == 640 * 480 * 4 and raw[:4] == bytes([0, 0, 255, 255])
    assert len(frame_bytes(img, 640, 480, 16, 1280)) == 640 * 480 * 2


def test_panel30_nibbles():
    data = bytes(range(256))
    assert panel30.decode_nibbles(panel30.encode_nibbles(data)) == data
    assert all(b < 16 for b in panel30.encode_nibbles(data))


def test_orden_del_audio():
    cards = [{"num": 0, "name": "sndrpihifiberry", "id": "dac", "usb": False},
             {"num": 1, "name": "USB Audio", "id": "Device", "usb": True},
             {"num": 2, "name": "Digital Keyboard", "id": "Yamaha", "usb": True}]
    assert [c["num"] for c in hardware.order_cards(cards, ["organeta", "usb", "dac"])] == [2, 1, 0]
    assert [c["num"] for c in hardware.order_cards(cards, ["usb", "dac", "organeta"])] == [1, 0, 2]


def test_instalacion_automatica(tmp_path, monkeypatch):
    for f in ("batocera-batocera-bcm2837-41.img.gz", "raspios-escritorio-2025.img.xz", "libreelec-LibreELEC-RPi2.img.gz", "otro.txt"):
        (tmp_path / f).write_text("x")
    pend = sistemas.auto_pending(str(tmp_path))
    assert [n for n, _ in pend] == ["escritorio", "kodi", "batocera"]

    class FakeInst:
        state = {}

        def run_sync(self, name, path):
            return True
    reg_path = str(tmp_path / "reg.json")
    monkeypatch.setattr(sistemas, "AUTO_DIR", str(tmp_path))
    monkeypatch.setattr(sistemas, "load_reg", lambda path=reg_path: {"sistemas": {"midistudio": {"boot": 1}}, "ultimo": "midistudio"})
    monkeypatch.setattr(sistemas.auto_pending, "__defaults__", (str(tmp_path),))
    msgs = []
    sistemas.auto_install(FakeInst(), msgs.append)
    assert sistemas.auto_pending(str(tmp_path)) == [] and "Sistemas instalados" in msgs[-1]


def test_tamanos_segun_tarjeta():
    from midistudio import sistemas as s
    g128, g256 = 128 * 1000 ** 3, 256 * 1000 ** 3
    assert s.datos_gb("escritorio", g128, {}) == 16
    assert s.datos_gb("kodi", g128, {}) == 8
    assert s.datos_gb("batocera", g128, {}) is None
    assert s.datos_gb("escritorio", g256, {}) == 32
    assert s.datos_gb("kodi", g256, {}) == 16
    assert s.datos_gb("kodi", g128, {"kodi": 12}) == 12


def test_leer_tamanos(tmp_path):
    from midistudio import sistemas as s
    p = tmp_path / "tamanos.txt"
    p.write_bytes(b"# hola\r\n#kodi=8\r\nescritorio = 24GB\r\nkodi=2\r\nbatocera=50\r\nmidistudio=20 # x\r\n")
    assert s.leer_tamanos(str(p)) == {"escritorio": 24, "midistudio": 20}
    assert s.leer_tamanos(str(tmp_path / "no")) == {}


def test_kodi_media(tmp_path):
    from midistudio import sistemas as s
    s.kodi_media(str(tmp_path))
    s.kodi_media(str(tmp_path))
    auto = (tmp_path / ".config" / "autostart.sh").read_text()
    assert auto.count("storage/batocera") >= 1 and auto.count("blkid") == 1
    assert "multimedia" in (tmp_path / ".kodi" / "userdata" / "sources.xml").read_text()
