"""0.21.0: multiarranque, selector, HDMI, panel de 30 teclas y orden del audio."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "midistudio"))

from midistudio import encendido, hardware, panel30  # noqa: E402
from midistudio.hdmi import frame_bytes  # noqa: E402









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
















def test_menu_de_encendido_sin_otros_sistemas():
    img = encendido.draw_menu()
    assert img.size == (320, 240)
    for i, (key, _) in enumerate(encendido.ITEMS):
        x0, y0, x1, y1 = encendido.layout(len(encendido.ITEMS))[i]
        assert encendido.hit(encendido.ITEMS, (x0 + x1) // 2, (y0 + y1) // 2) == key
    assert [k for k, _ in encendido.ITEMS] == ["__apagar", "__reiniciar", "__cancelar"]
