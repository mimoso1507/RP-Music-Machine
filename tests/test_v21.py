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
    assert sistemas.auto_pending(str(tmp_path)) == [] and "Sistemas listos" in msgs[-1]


def test_tamanos_segun_tarjeta():
    from midistudio import sistemas as s
    g128, g256 = 128 * 1000 ** 3, 256 * 1000 ** 3
    assert s.datos_gb("escritorio", g128, {}) == 16
    assert s.datos_gb("kodi", g128, {}) == 8
    # 0.28.0: proporcional (RP 25 %, Batocera lo que sobra; sin Escritorio ni Kodi previstos)
    assert s.rp_gb(g128) == 29 and s.rp_gb(g256) == 59
    assert s.datos_gb("batocera", g128, {}) == 119 - 29 - 2
    assert s.datos_gb("batocera", g256, {}) == 238 - 59 - 2
    assert s.datos_gb("batocera", g128, {"midistudio": 16}) == 119 - 16 - 2
    assert s.datos_gb("batocera", g128, {"batocera": 50}) == 50
    assert s.datos_gb("escritorio", g256, {}) == 32
    assert s.datos_gb("kodi", g256, {}) == 16
    assert s.datos_gb("kodi", g128, {"kodi": 12}) == 12


def test_leer_tamanos(tmp_path):
    from midistudio import sistemas as s
    p = tmp_path / "tamanos.txt"
    p.write_bytes(b"# hola\r\n#kodi=8\r\nescritorio = 24GB\r\nkodi=2\r\nbatocera=50\r\nmidistudio=20 # x\r\n")
    assert s.leer_tamanos(str(p)) == {"escritorio": 24, "midistudio": 20, "batocera": 50}
    assert s.leer_tamanos(str(tmp_path / "no")) == {}


def test_kodi_media(tmp_path):
    from midistudio import sistemas as s
    s.kodi_media(str(tmp_path))
    s.kodi_media(str(tmp_path))
    auto = (tmp_path / ".config" / "autostart.sh").read_text()
    assert auto.count("storage/batocera") >= 1 and auto.count("blkid") == 1
    assert "multimedia" in (tmp_path / ".kodi" / "userdata" / "sources.xml").read_text()


def test_free_layout_mbr_sin_lastlba(monkeypatch):
    """0.25.1: sfdisk -J de una tabla MBR no trae «lastlba»: el espacio libre salía 0 con la tarjeta vacía."""
    monkeypatch.setattr(sistemas, "disk_size", lambda disk=None: 125_069_950_976)
    pt = {"sectorsize": 512, "device": "/dev/mmcblk0", "partitions": [
        {"node": "/dev/mmcblk0p1", "start": 8192, "size": 1_048_576, "type": "c"},
        {"node": "/dev/mmcblk0p2", "start": 1_056_768, "size": 33_554_432, "type": "83"}]}
    start, end, ext, nxt, ssz = sistemas.free_layout(pt)
    assert end == 125_069_950_976 // 512 - 1 and not ext
    assert sistemas.free_bytes(pt) > 90 * sistemas.GB


def test_auto_install_deja_de_reintentar(tmp_path, monkeypatch):
    auto = tmp_path / "auto"
    auto.mkdir()
    (auto / "raspios-escritorio-trixie-arm64.img.xz").write_bytes(b"x")
    monkeypatch.setattr(sistemas, "AUTO_DIR", str(auto))
    monkeypatch.setattr(sistemas, "KEEP_DIR", str(tmp_path / "guardadas"))
    monkeypatch.setattr(sistemas, "load_reg", lambda path=None: {"sistemas": {"midistudio": {"boot": 1}}})

    class Falla:
        state = {"error": "algo"}
        n = 0

        def run_sync(self, name, path):
            Falla.n += 1
            return False
    msgs = []
    for _ in range(5):
        sistemas.auto_install(Falla(), msgs.append)
    assert Falla.n == sistemas.AUTO_TRIES
    assert any("Ajustes → Sistemas" in m for m in msgs)
    assert os.listdir(tmp_path / "guardadas") == ["raspios-escritorio-trixie-arm64.img.xz"]   # queda para instalarlo a mano


def _auto_setup(tmp_path, monkeypatch, files):
    auto = tmp_path / "auto"
    auto.mkdir()
    for f in files:
        (auto / f).write_text("x")
    monkeypatch.setattr(sistemas, "AUTO_DIR", str(auto))
    monkeypatch.setattr(sistemas, "KEEP_DIR", str(tmp_path / "guardadas"))
    monkeypatch.setattr(sistemas, "load_reg", lambda path=None: {"sistemas": {"midistudio": {"boot": 1}}, "ultimo": "midistudio"})
    monkeypatch.setattr(sistemas, "TAMANOS", str(tmp_path / "tamanos.txt"))
    return auto


class _Ok:
    state = {}

    def __init__(self):
        self.done = []

    def run_sync(self, name, path):
        self.done.append(name)
        return True


FILES = ("batocera-bcm2837-41.img.gz", "raspios-escritorio-2025.img.xz", "LibreELEC-RPi2.img.gz")


def test_elegir_en_la_pantallita_y_guardar_lo_demas(tmp_path, monkeypatch):
    """0.26.0: casillas al primer arranque; lo que no marcas se guarda para instalarlo después."""
    _auto_setup(tmp_path, monkeypatch, FILES)
    vistos = []

    def ask(items, secs):
        vistos.append((items, secs))
        return ["kodi"]
    inst = _Ok()
    sistemas.auto_install(inst, lambda m: None, ask)
    assert inst.done == ["kodi"]
    assert [n for n, _ in vistos[0][0]] == ["escritorio", "kodi", "batocera"] and vistos[0][1] == 60
    assert sorted(os.listdir(tmp_path / "guardadas")) == ["batocera-bcm2837-41.img.gz", "raspios-escritorio-2025.img.xz"]
    assert not (tmp_path / "auto").exists()


def test_tamanos_txt_no_instalar(tmp_path, monkeypatch):
    _auto_setup(tmp_path, monkeypatch, FILES)
    (tmp_path / "tamanos.txt").write_bytes(b"escritorio=no\r\n#kodi=8\r\n")
    assert sistemas.leer_no_instalar() == {"escritorio"}
    inst = _Ok()
    sistemas.auto_install(inst, lambda m: None)              # sin pantallita: todos menos los «=no»
    assert inst.done == ["kodi", "batocera"]
    assert os.listdir(tmp_path / "guardadas") == ["raspios-escritorio-2025.img.xz"]


def test_casillas_marcadas_segun_tamanos(tmp_path, monkeypatch):
    _auto_setup(tmp_path, monkeypatch, FILES)
    (tmp_path / "tamanos.txt").write_text("batocera=no\n")
    got = {}

    def ask(items, secs):
        got.update(dict(items))
        return None                                          # se acabó el minuto: van los marcados
    inst = _Ok()
    sistemas.auto_install(inst, lambda m: None, ask)
    assert got == {"escritorio": True, "kodi": True, "batocera": False}
    assert inst.done == ["escritorio", "kodi"]


class _Disco:
    """Tabla MBR falsa para probar borrar/reutilizar sin tocar ningún disco."""

    def __init__(self):
        self.parts = {1: (8192, 1_048_576, "c"), 2: (1_056_768, 33_554_432, "83"), 3: (34_611_200, 200_000_000, "5"),
                      5: (34_613_248, 1_048_576, "c"), 6: (35_663_872, 33_554_432, "83"),
                      7: (69_220_352, 1_048_576, "c"), 8: (70_270_976, 16_777_216, "83")}
        self.cmds = []

    def table(self, disk=None):
        return {"sectorsize": 512, "device": "/dev/mmcblk0", "lastlba": 250_000_000,
                "partitions": [{"node": f"/dev/mmcblk0p{n}", "start": a, "size": b, "type": t}
                               for n, (a, b, t) in sorted(self.parts.items())]}

    def sh(self, *cmd, **kw):
        self.cmds.append(cmd)
        if "--delete" in cmd:
            del self.parts[int(cmd[-1])]
        return ""


def _reg_en_memoria(monkeypatch, reg):
    monkeypatch.setattr(sistemas, "load_reg", lambda path=None: reg)
    monkeypatch.setattr(sistemas, "save_reg", lambda r, path=None: None)


def test_borrar_el_ultimo_libera_espacio(monkeypatch):
    disco = _Disco()
    monkeypatch.setattr(sistemas, "table", disco.table)
    monkeypatch.setattr(sistemas, "sh", disco.sh)
    reg = {"sistemas": {"midistudio": {"boot": 1}, "escritorio": {"boot": 5, "datos": 6}, "kodi": {"boot": 7, "datos": 8}},
           "ultimo": "kodi"}
    _reg_en_memoria(monkeypatch, reg)
    sistemas.borrar("kodi", "/dev/mmcblk0")
    assert "kodi" not in reg["sistemas"] and reg["ultimo"] == "midistudio"
    assert 7 not in disco.parts and 8 not in disco.parts and reg["huecos"] == []
    assert any(c[:2] == ("wipefs", "-a") for c in disco.cmds)


def test_borrar_uno_del_medio_deja_hueco_y_se_reutiliza(monkeypatch):
    disco = _Disco()
    monkeypatch.setattr(sistemas, "table", disco.table)
    monkeypatch.setattr(sistemas, "sh", disco.sh)
    reg = {"sistemas": {"midistudio": {"boot": 1}, "escritorio": {"boot": 5, "datos": 6}, "kodi": {"boot": 7, "datos": 8}},
           "ultimo": "midistudio"}
    _reg_en_memoria(monkeypatch, reg)
    sistemas.borrar("escritorio", "/dev/mmcblk0")
    assert 5 in disco.parts and 6 in disco.parts          # no se renumera nada: Kodi sigue en 7 y 8
    assert reg["huecos"] == [{"boot": 5, "datos": 6}]
    pt = disco.table()
    assert sistemas.find_hueco(reg, pt, 256 * 1024 ** 2, 4 * sistemas.GB) == {"boot": 5, "datos": 6}
    assert sistemas.find_hueco(reg, pt, 256 * 1024 ** 2, 40 * sistemas.GB) is None


def test_no_se_borra_rp_midi_studio(monkeypatch):
    import pytest
    _reg_en_memoria(monkeypatch, {"sistemas": {"midistudio": {"boot": 1}}})
    with pytest.raises(RuntimeError):
        sistemas.borrar("midistudio")
    with pytest.raises(RuntimeError):
        sistemas.borrar("kodi")


def test_imagen_se_lee_sin_descomprimir_al_disco(tmp_path):
    """La imagen comprimida se copia partición por partición sin dejar un .img grande en el disco."""
    import gzip, lzma, shutil, subprocess, zipfile
    import pytest
    from midistudio import sistemas
    if not shutil.which("sfdisk"):
        pytest.skip("sin sfdisk")
    img = tmp_path / "prueba.img"
    with open(img, "wb") as f:
        f.truncate(8 * 1024 * 1024)
    subprocess.run(["sfdisk", "-q", str(img)], input="label: dos\n2048,4096,c\n8192,6144,83\n", text=True, check=True)
    data = bytearray(img.read_bytes())
    data[2048 * 512:2048 * 512 + 4] = b"BOOT"
    data[8192 * 512:8192 * 512 + 4] = b"ROOT"
    data[-4:] = b"FINx"
    img.write_bytes(bytes(data))
    gz = tmp_path / "prueba.img.gz"
    gz.write_bytes(gzip.compress(bytes(data)) + b"basura")       # LibreELEC trae basura al final
    xz = tmp_path / "prueba.img.xz"
    xz.write_bytes(lzma.compress(bytes(data)))
    zp = tmp_path / "prueba.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.write(img, "dentro.img")
    for src in (img, gz, xz, zp):
        work = tmp_path / ("w-" + src.name)
        r = sistemas.ImageReader(str(src), work=str(work))
        boot, root = sorted(r.parts, key=lambda p: p["start"])
        b, d = tmp_path / "b.bin", tmp_path / "d.bin"
        for x, part in ((b, boot), (d, root)):
            x.write_bytes(bytes(part["size"]))
        r.copy(boot["start"], boot["size"], str(b))
        r.copy(root["start"], root["size"], str(d))
        r.close()
        assert b.read_bytes() == bytes(data[2048 * 512:(2048 + 4096) * 512])
        assert d.read_bytes() == bytes(data[8192 * 512:(8192 + 6144) * 512])
        assert not list(work.iterdir())                         # no quedó nada en el disco


def test_batocera_arreglada_no_se_toca(tmp_path):
    # La Batocera «batocera-rp» trae su overlay de la pantallita: ni mipi-dbi-spi ni video=HDMI-A-1:d
    (tmp_path / "overlays").mkdir()
    (tmp_path / "overlays" / "rp-ili9341.dtbo").write_bytes(b"x")
    (tmp_path / "config.txt").write_text("[all]\ndtoverlay=rp-ili9341,speed=32000000,rotate=90\n")
    (tmp_path / "cmdline.txt").write_text("dev=/dev/mmcblk0p1 quiet\n")
    sistemas.base_config(str(tmp_path))
    assert "include rp-pantalla.txt" not in (tmp_path / "config.txt").read_text()
    sistemas.write_display(str(tmp_path), True)
    assert "mipi-dbi-spi" not in (tmp_path / "rp-pantalla.txt").read_text()
    assert "video=HDMI-A-1:d" not in (tmp_path / "cmdline.txt").read_text()
