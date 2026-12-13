#!/usr/bin/env python3
"""Ejecuta la interfaz web en una PC, con un FluidSynth y una tarjeta de audio simulados.

    python3 tools/dev_server.py   ->  http://localhost:8080
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = tempfile.mkdtemp(prefix="midistudio-")
os.environ["MIDISTUDIO_DATA"] = data
os.makedirs(os.path.join(data, "soundfonts"))
shutil.copy(os.path.join(ROOT, "assets/soundfonts/GeneralUser-GS.sf2"), os.path.join(data, "soundfonts"))
bindir = os.path.join(data, "bin")
os.makedirs(bindir)
os.symlink(os.path.join(ROOT, "tests/fake_fluidsynth.py"), os.path.join(bindir, "fluidsynth"))
os.environ["PATH"] = bindir + os.pathsep + os.environ["PATH"]
os.environ["MIDISTUDIO_PORT"] = os.environ.get("MIDISTUDIO_PORT", "8080")
sys.path.insert(0, os.path.join(ROOT, "midistudio"))

from midistudio import hardware  # noqa: E402

hardware.pick_card = lambda setting, *a, **k: {"num": 1, "id": "Prueba", "driver": "USB-Audio", "name": "Tarjeta USB simulada", "usb": True}
hardware.sound_cards = lambda: [hardware.pick_card(None)]
hardware.wifi_ap = lambda *a, **k: True

from midistudio.__main__ import main  # noqa: E402

main()
