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
    for needle in ("APRENDER", "ALT + tecla", "Apéndice A", "400 MB"):
        assert needle in page


def test_every_tab_is_documented():
    index = open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()
    page = open(os.path.join(STATIC, "manual.html"), encoding="utf-8").read()
    tabs = re.findall(r'<button data-tab="(\w+)"', index)
    assert "manual" in tabs
    for t in tabs:
        if t != "manual":
            assert f'id="t-{t}"' in page, t
