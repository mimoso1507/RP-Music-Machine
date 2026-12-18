#!/bin/bash
# Batocera arreglada para la pantallita del cartucho (lo mismo que los Releases batocera-rp-N, probado en la RP):
# overlay rp-ili9341 (reset activo-alto), luz en GPIO12, botón de apagado GPIO3, BT interno apagado y
# boot-custom.sh que hace que labwc use la pantallita cuando no hay HDMI.
#   build/batocera-rp.sh batocera-bcm2837-XX.img.gz salida.img.xz   (necesita dtc, mtools, xz)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IN="$1"; OUT="$2"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
dtc -@ -I dts -O dtb -o "$T/rp-ili9341.dtbo" "$ROOT/batocera/rp-ili9341-overlay.dts"
dtc -@ -I dts -O dtb -o "$T/rp-botones.dtbo" "$ROOT/batocera/rp-botones-overlay.dts"
gzip -dc "$IN" > "$T/b.img"
OFF=$(( $(sfdisk -J "$T/b.img" | python3 -c 'import json,sys; print(json.load(sys.stdin)["partitiontable"]["partitions"][0]["start"])') * 512 ))
export MTOOLS_SKIP_CHECK=1
P="$T/b.img@@$OFF"
mcopy -o -i "$P" "$T/rp-ili9341.dtbo" "$T/rp-botones.dtbo" ::/overlays/
mcopy -i "$P" ::/config.txt "$T/config.txt"
printf "\n" >> "$T/config.txt"
cat "$ROOT/batocera/config-rp.txt" >> "$T/config.txt"
mcopy -o -i "$P" "$T/config.txt" ::/config.txt
mcopy -o -i "$P" "$ROOT/batocera/boot-custom.sh" "$ROOT/batocera/rp-ili9341-overlay.dts" "$ROOT/batocera/rp-botones-overlay.dts" ::/
mdir -i "$P" ::/overlays/ | grep -i "rp-" || true
xz -T0 -6 -c "$T/b.img" > "$OUT"
ls -la "$OUT"
