#!/bin/bash
# Imagen «todo junto»: la imagen de RP MIDI Studio de esta versión + las imágenes oficiales de
# Escritorio, Kodi y Batocera guardadas dentro. Al primer arranque RP MIDI Studio las instala solas
# en el espacio libre de la microSD (sistemas.auto_install). Sale en pedazos .7z de 1,9 GB.
#   sudo build/todo-image.sh   (necesita gh con GH_TOKEN, curl, xz, parted, e2fsprogs, p7zip-full)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(cat "$ROOT/VERSION")"
WORK="${WORK:-$ROOT/work-todo}"
OUT="$ROOT/out-todo"
NAME="rp-todo-$VERSION"
LOOP=""
MNT="$WORK/mnt"
cleanup() {
    set +e
    mountpoint -q "$MNT" && umount -l "$MNT"
    [ -n "$LOOP" ] && losetup -d "$LOOP"
}
trap cleanup EXIT
mkdir -p "$WORK/sis" "$OUT" "$MNT"

echo "==> Imagen base de RP MIDI Studio v$VERSION"
gh release download "v$VERSION" -p "rp-midi-studio-$VERSION.img.xz" -D "$WORK" --clobber
xz -d -T0 -c "$WORK/rp-midi-studio-$VERSION.img.xz" > "$WORK/$NAME.img"
rm -f "$WORK/rp-midi-studio-$VERSION.img.xz"

echo "==> Buscando las imágenes de los otros sistemas"
# SISTEMAS="batocera" = solo RP MIDI Studio + Batocera. BATOCERA_RP=1 = la Batocera arreglada para la pantallita.
python3 "$ROOT/build/buscar_imagenes.py" ${SISTEMAS:-} > "$WORK/urls.txt"
cat "$WORK/urls.txt"
[ "$(wc -l < "$WORK/urls.txt")" -ge 1 ] || { echo "No encontré ninguna imagen"; exit 1; }
while read -r SIS URL; do
    F="$WORK/sis/$SIS-$(basename "${URL%%\?*}")"
    echo "==> Bajando $SIS: $URL"
    curl -fL --retry 5 -o "$F" "$URL"
    ls -la "$F"
    if [ "$SIS" = batocera ] && [ -n "${BATOCERA_RP:-}" ]; then
        echo "==> Arreglando Batocera para la pantallita (overlay, config y boot-custom.sh)"
        "$ROOT/build/batocera-rp.sh" "$F" "$WORK/sis/batocera-rp-$(basename "${F%.gz}").xz"
        rm -f "$F"
    fi
done < "$WORK/urls.txt"

TOTAL=$(du -sm "$WORK/sis" | cut -f1)
echo "==> Agrandando la imagen ${TOTAL} MB + 600 MB"
truncate -s +"$((TOTAL + 600))M" "$WORK/$NAME.img"
parted -s "$WORK/$NAME.img" resizepart 2 100%
LOOP="$(losetup -fP --show "$WORK/$NAME.img")"
sleep 1
e2fsck -fy "${LOOP}p2" || true
resize2fs "${LOOP}p2"
mount "${LOOP}p2" "$MNT"
mkdir -p "$MNT/var/lib/midistudio/sistemas/auto"
for f in "$WORK"/sis/*; do
    # el nombre lleva el sistema delante (escritorio-…, kodi-…, batocera-…) para reconocerlo
    case "$(basename "$f")" in
        escritorio-*) dest="raspios-escritorio-$(basename "$f" | cut -d- -f2-)";;
        kodi-*) dest="libreelec-$(basename "$f" | cut -d- -f2-)";;
        *) dest="$(basename "$f")";;
    esac
    cp "$f" "$MNT/var/lib/midistudio/sistemas/auto/$dest"
    rm -f "$f"
done
chown -R root:root "$MNT/var/lib/midistudio/sistemas"
ls -la "$MNT/var/lib/midistudio/sistemas/auto"
df -h "$MNT"
umount "$MNT"
losetup -d "$LOOP"; LOOP=""

echo "==> Comprimiendo en pedazos de 1,9 GB"
cd "$WORK"
7z a -t7z -mx=1 -mmt=on -v1900m "$OUT/$NAME.img.7z" "$NAME.img"
rm -f "$NAME.img"
ls -la "$OUT"
