"""Actualizar RP MIDI Studio sin quemar la microSD."""
import io
import json
import os
import subprocess
import sys
import tarfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "midistudio"))
from midistudio import actualizar as act  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _resp(data):
    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    return R(json.dumps(data).encode())


def test_latest_elige_la_mas_nueva_con_paquete():
    rels = [
        {"tag_name": "exe-v9.9.9", "assets": [{"name": "rp-midistudio-programa-9.9.9.tar.gz", "browser_download_url": "x"}]},
        {"tag_name": "v0.24.0", "assets": []},
        {"tag_name": "v0.23.1", "assets": [
            {"name": "rp-midistudio-programa-0.23.1.tar.gz", "browser_download_url": "u231"},
            {"name": "rp-midistudio-programa-0.23.1.tar.gz.sha256", "browser_download_url": "s231"}]},
        {"tag_name": "v0.23.0", "assets": [{"name": "rp-midistudio-programa-0.23.0.tar.gz", "browser_download_url": "u230"}]},
        {"tag_name": "v0.30.0", "prerelease": True, "assets": [{"name": "rp-midistudio-programa-0.30.0.tar.gz", "browser_download_url": "p"}]},
    ]
    info = act.latest(opener=lambda req, timeout: _resp(rels))
    assert info["version"] == "0.23.1" and info["url"] == "u231" and info["sha_url"] == "s231"


def _pkg(path, extra=None):
    with tarfile.open(path, "w:gz") as t:
        for name, data in {"programa/VERSION": b"0.99.0\n", "programa/midistudio/__init__.py": b"",
                           "programa/static/index.html": b"<html>", "rootfs/etc/systemd/system/nuevo.service": b"[Unit]\n",
                           "rootfs/etc/NetworkManager/system-connections/x.nmconnection": b"no"}.items():
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
        for name in extra or []:
            ti = tarfile.TarInfo(name)
            ti.size = 1
            t.addfile(ti, io.BytesIO(b"x"))


def test_unpack_y_rutas_peligrosas(tmp_path):
    p = tmp_path / "a.tar.gz"
    _pkg(p)
    assert act.unpack(str(p), str(tmp_path / "d")) == "0.99.0"
    for bad in (["../fuera"], ["etc/passwd"], ["programa/../../x"]):
        q = tmp_path / "b.tar.gz"
        _pkg(q, bad)
        with pytest.raises(RuntimeError):
            act.unpack(str(q), str(tmp_path / "e"))


def test_cambio_de_programa_y_volver(tmp_path):
    p = tmp_path / "a.tar.gz"
    _pkg(p)
    tree = tmp_path / "t"
    act.unpack(str(p), str(tree))
    opt, prev, root = tmp_path / "opt", tmp_path / "prev", tmp_path / "root"
    opt.mkdir()
    (opt / "VERSION").write_text("0.23.0\n")
    (root / "etc/systemd/system").mkdir(parents=True)
    act.swap_program(str(tree / "programa"), str(opt), str(prev))
    assert act.installed_version(str(opt)) == "0.99.0" and act.installed_version(str(prev)) == "0.23.0"
    new = act.copy_rootfs(str(tree / "rootfs"), str(root), backup=str(prev / ".rootfs-anterior"))
    assert new == ["nuevo.service"]
    assert not (root / "etc/NetworkManager").exists()          # la red Wi-Fi no se pisa
    assert act.restore_previous(str(opt), str(prev), str(root)) == "0.23.0"
    assert act.installed_version(str(prev)) == "0.99.0"


def test_paquete_real(tmp_path):
    subprocess.run(["bash", os.path.join(ROOT, "build/programa.sh"), str(tmp_path)], check=True, capture_output=True)
    with open(os.path.join(ROOT, "VERSION")) as f:
        v = f.read().strip()
    pkg = tmp_path / f"rp-midistudio-programa-{v}.tar.gz"
    assert act.unpack(str(pkg), str(tmp_path / "x")) == v
    assert (tmp_path / f"rp-midistudio-programa-{v}.tar.gz.sha256").read_text().split()[0] == act.sha256(str(pkg))
    assert "fluidsynth" in (tmp_path / "x/paquetes.txt").read_text().split()
