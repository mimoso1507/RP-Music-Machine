#!/usr/bin/env python3
"""Busca las imágenes oficiales de Escritorio, Kodi (LibreELEC) y Batocera para la Zero 2 W.
Imprime «sistema url» por línea (para build/todo-image.sh)."""
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "midistudio"))
from midistudio import sistemas  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (rp-midi-studio build)"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def batocera_fallback():
    for base in ("https://updates.batocera.org/bcm2837/stable/last/",
                 "https://mirrors.o2switch.fr/batocera/bcm2837/stable/last/"):
        try:
            html = get(base)
        except Exception as e:
            print(f"# {base}: {e}", file=sys.stderr)
            continue
        m = re.findall(r'href="([^"]*batocera-bcm2837[^"]*\.img\.gz)"', html)
        if m:
            u = m[-1]
            return u if u.startswith("http") else base + u.lstrip("./")
    return None


def libreelec_fallback():
    try:
        html = get("https://libreelec.tv/downloads/raspberry/")
        m = re.findall(r'(https://releases\.libreelec\.tv/LibreELEC-RPi2\.arm-[\d.]+\.img\.gz)', html)
        return m[0] if m else None
    except Exception as e:
        print(f"# libreelec: {e}", file=sys.stderr)
        return None


def main():
    names = sys.argv[1:] or ["escritorio", "kodi", "batocera"]
    for name in names:
        url = None
        if name == "batocera" and os.environ.get("BATOCERA_RP"):
            # La Batocera arreglada para la pantallita se arma desde la bcm2837 de los espejos (como batocera-rp)
            url = batocera_fallback()
        try:
            if url:
                raise StopIteration
            found = sistemas.imager_find(name)
            if found:
                print(f"# {name}: {found[0]}", file=sys.stderr)
                url = found[1]
        except StopIteration:
            pass
        except Exception as e:
            print(f"# Imager {name}: {e}", file=sys.stderr)
        if not url and name == "batocera":
            url = batocera_fallback()
        if not url and name == "kodi":
            url = libreelec_fallback()
        if not url:
            print(f"# NO ENCONTRÉ {name}", file=sys.stderr)
            continue
        print(name, url)


if __name__ == "__main__":
    main()
