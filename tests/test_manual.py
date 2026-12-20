"""El manual de la web: la página existe, está en la barra y todos sus pantallazos están."""
import os
import re

STATIC = os.path.join(os.path.dirname(__file__), "..", "midistudio", "static")


def test_manual_page_and_screenshots_exist():
    page = open(os.path.join(STATIC, "manual.html"), encoding="utf-8").read()
    imgs = set(re.findall(r'/static/manual/([\w-]+\.png)', page))
    assert len(imgs) >= 40
    for f in imgs:
        assert os.path.isfile(os.path.join(STATIC, "manual", f)), f
    for needle in ("APRENDER", "Config", "Apéndice A", "400 MB", "Solo RP MIDI Studio", "Multipistas", "Apagado seguro", "Cartucho ESP32"):
        assert needle in page


def test_every_tab_is_documented():
    index = open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()
    page = open(os.path.join(STATIC, "manual.html"), encoding="utf-8").read()
    tabs = re.findall(r'<button data-tab="(\w+)"', index)
    assert "manual" in tabs
    for t in tabs:
        if t != "manual":
            assert f'id="t-{t}"' in page, t


def test_tab_sections_are_not_nested():
    """Una etiqueta <section> repetida o sin cerrar esconde todas las pestañas que le siguen."""
    index = open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()
    depth = 0
    for m in re.finditer(r"<(/?)section\b", index):
        depth += -1 if m.group(1) else 1
        assert 0 <= depth <= 1, "secciones anidadas o sin cerrar"
    assert depth == 0
