#!/bin/bash
# Paquete del programa para «Ajustes → Actualizar RP MIDI Studio» (sin volver a quemar la microSD).
# Uso: build/programa.sh [carpeta-de-salida]   → rp-midistudio-programa-X.Y.Z.tar.gz y su .sha256
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/out}"
VERSION="$(cat "$ROOT/VERSION")"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/programa" "$OUT"
cp -a "$ROOT/midistudio/midistudio" "$ROOT/midistudio/static" "$TMP/programa/"
cp -a "$ROOT/docs/pico-hid" "$TMP/programa/" 2>/dev/null || true
find "$TMP/programa" -name __pycache__ -prune -exec rm -rf {} +
echo "$VERSION" > "$TMP/programa/VERSION"
cp -a "$ROOT/rootfs" "$TMP/rootfs"
# La red Wi-Fi propia la maneja la RP: no se pisa al actualizar
rm -rf "$TMP/rootfs/etc/NetworkManager/system-connections"
# Paquetes de Debian que necesita el programa: la primera lista de apt-get de setup-in-chroot.sh
awk '/apt-get install -y --no-install-recommends \\$/{f=1;next} f{print; if ($0 !~ /\\$/) exit}' \
    "$ROOT/build/setup-in-chroot.sh" | tr -d '\\' | tr -s ' \n' '\n' | sed '/^$/d' > "$TMP/paquetes.txt"
[ -s "$TMP/paquetes.txt" ] || { echo "ERROR: no encontré la lista de paquetes"; exit 1; }
NAME="rp-midistudio-programa-$VERSION.tar.gz"
tar -C "$TMP" --owner=0 --group=0 -czf "$OUT/$NAME" programa rootfs paquetes.txt
(cd "$OUT" && sha256sum "$NAME" > "$NAME.sha256")
ls -la "$OUT/$NAME"
