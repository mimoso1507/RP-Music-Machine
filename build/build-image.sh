#!/bin/bash
# Genera la imagen de RP MIDI Studio a partir de Raspberry Pi OS Lite (64 bits).
# Se ejecuta en Linux x86 como root (GitHub Actions) usando qemu para correr ARM64.
#
#   sudo build/build-image.sh            -> out/rp-midi-studio-<versión>.img.xz
#
# Requiere: qemu-user-static binfmt-support xz-utils parted e2fsprogs curl
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(cat "$ROOT/VERSION")"
BASE_URL="${BASE_URL:-https://downloads.raspberrypi.com/raspios_lite_arm64_latest}"
EXTRA_MB="${EXTRA_MB:-1800}"
WORK="${WORK:-$ROOT/work}"
OUT="$ROOT/out"
MNT="$WORK/mnt"
PERFIL="${PERFIL:-}"            # vacío = imagen completa; "organeta" = solo para una organeta Yamaha por USB
NAME="rp-midi-studio-$VERSION"
[ -n "$PERFIL" ] && NAME="rp-$PERFIL-$VERSION"
LOOP=""

log() { echo -e "\n==> $*"; }

cleanup() {
    set +e
    for m in boot/firmware dev/pts dev proc sys run; do
        mountpoint -q "$MNT/$m" && umount -l "$MNT/$m"
    done
    mountpoint -q "$MNT" && umount -l "$MNT"
    [ -n "$LOOP" ] && losetup -d "$LOOP"
}
trap cleanup EXIT

[ "$(id -u)" = 0 ] || { echo "Ejecuta como root (sudo)"; exit 1; }
mkdir -p "$WORK" "$OUT" "$MNT"

# --- 1. Imagen base ----------------------------------------------------------
if [ ! -f "$WORK/base.img" ]; then
    log "Descargando Raspberry Pi OS Lite 64 bits"
    curl -fL --retry 5 -o "$WORK/base.img.xz" "$BASE_URL"
    xz -d -T0 -c "$WORK/base.img.xz" > "$WORK/base.img"
    rm -f "$WORK/base.img.xz"
fi
cp --sparse=always "$WORK/base.img" "$WORK/$NAME.img"
IMG="$WORK/$NAME.img"

# --- 2. Agrandar la partición del sistema -------------------------------------
log "Agrandando la imagen ${EXTRA_MB} MB"
truncate -s +"${EXTRA_MB}M" "$IMG"
parted -s "$IMG" resizepart 2 100%
LOOP="$(losetup -fP --show "$IMG")"
sleep 1
e2fsck -fy "${LOOP}p2" || true
resize2fs "${LOOP}p2"

mount "${LOOP}p2" "$MNT"
mount "${LOOP}p1" "$MNT/boot/firmware"
for m in proc sys dev dev/pts; do mount --bind "/$m" "$MNT/$m"; done
# /run vacío: así systemctl dentro del chroot no toca los servicios del equipo que compila
mount -t tmpfs tmpfs "$MNT/run"

# qemu dentro del chroot (por si binfmt no tiene la marca F)
if [ -x /usr/bin/qemu-aarch64-static ]; then cp /usr/bin/qemu-aarch64-static "$MNT/usr/bin/"; fi
# DNS del equipo que compila
if [ -e "$MNT/etc/resolv.conf" ] || [ -L "$MNT/etc/resolv.conf" ]; then mv "$MNT/etc/resolv.conf" "$MNT/etc/resolv.conf.midistudio"; fi
cat /etc/resolv.conf > "$MNT/etc/resolv.conf"
# Que apt no arranque servicios dentro del chroot
printf '#!/bin/sh\nexit 101\n' > "$MNT/usr/sbin/policy-rc.d"
chmod +x "$MNT/usr/sbin/policy-rc.d"

# --- 3. Copiar archivos -------------------------------------------------------
log "Copiando MIDI Studio"
# Sin conservar el dueño: los archivos de la máquina que compila no son de root y NetworkManager,
# systemd y otros rechazan perfiles y rutas con dueño distinto de root
cp -a --no-preserve=ownership "$ROOT/rootfs/." "$MNT/"
(cd "$ROOT/rootfs" && find . -mindepth 1 -print0 | xargs -0 -I{} chown -h root:root "$MNT/{}")
chown root:root "$MNT"
chmod 600 "$MNT/etc/NetworkManager/system-connections/RP-MIDI-STUDIO.nmconnection"
rm -rf "$MNT/opt/midistudio"
mkdir -p "$MNT/opt/midistudio" "$MNT/var/lib/midistudio/soundfonts"
cp -a --no-preserve=ownership "$ROOT/midistudio/midistudio" "$ROOT/midistudio/static" "$MNT/opt/midistudio/"
find "$MNT/opt/midistudio" -name __pycache__ -prune -exec rm -rf {} +
cp "$ROOT"/assets/soundfonts/* "$MNT/var/lib/midistudio/soundfonts/"
echo "$VERSION" > "$MNT/opt/midistudio/VERSION"
[ -n "$PERFIL" ] && echo "$PERFIL" > "$MNT/opt/midistudio/PERFIL"
cp "$ROOT/build/setup-in-chroot.sh" "$MNT/tmp/"
cp -a --no-preserve=ownership "$ROOT/docs/pico-hid" "$MNT/opt/midistudio/" 2>/dev/null || true
chown -R root:root "$MNT/opt/midistudio" "$MNT/var/lib/midistudio"
# Comprobación: nada de lo copiado puede quedar con dueño distinto de root
for f in / /etc /etc/NetworkManager/system-connections/RP-MIDI-STUDIO.nmconnection /opt/midistudio /usr/local/bin/midistudio-wifi; do
    [ "$(stat -c %u "$MNT$f")" = 0 ] || { echo "ERROR: $f no es de root"; exit 1; }
done

# --- 4. Instalar y configurar dentro de la imagen -----------------------------
log "Configurando el sistema (ARM64 emulado, tarda un rato)"
chroot "$MNT" /bin/bash /tmp/setup-in-chroot.sh

# --- 4b. Multiarranque: RP MIDI Studio ocupa 32 GB; el resto queda libre para los demás sistemas --------
# El «firstboot» de Raspberry Pi OS agranda la raíz hasta el final de la tarjeta: se le pone un tope.
FB="$MNT/usr/lib/raspberrypi-sys-mods/firstboot"
if [ -f "$FB" ] && grep -q 'TARGET_END=$((ROOT_DEV_SIZE - 1))' "$FB"; then
    sed -i 's|TARGET_END=$((ROOT_DEV_SIZE - 1))|TARGET_END=$((ROOT_DEV_SIZE - 1)); RP_MAX=$((34359738368 / 512 + 1048576)); [ "$TARGET_END" -gt "$RP_MAX" ] \&\& TARGET_END=$RP_MAX|' "$FB"
    grep -n 'RP_MAX' "$FB"
fi
# Raspberry Pi OS Trixie agranda la raíz desde el initramfs con «resize» en cmdline.txt: se quita y
# rp-resize.service la agranda solo hasta 32 GB.
sed -i 's/ resize\b//' "$MNT/boot/firmware/cmdline.txt"
chroot "$MNT" systemctl enable rp-resize.service

# --- 5. Arranque: config.txt y cmdline.txt ------------------------------------
log "Ajustando config.txt y cmdline.txt"
BOOT="$MNT/boot/firmware"
sed -i 's/^dtoverlay=vc4-kms-v3d$/dtoverlay=vc4-kms-v3d,noaudio/' "$BOOT/config.txt"
sed -i 's/^dtparam=audio=on/dtparam=audio=off/' "$BOOT/config.txt"
sed -i 's/^camera_auto_detect=1/camera_auto_detect=0/' "$BOOT/config.txt"
cat >> "$BOOT/config.txt" <<'EOF'

[all]
# --- RP MIDI Studio ---
# Sin audio HDMI: la única salida es la tarjeta de sonido USB
dtparam=audio=off
# DAC I2S (PCM5102A): BCK=GPIO18, LRCK=GPIO19, DIN=GPIO21. Aparece como tarjeta "sndrpihifiberry"
# aunque no esté conectado; con una tarjeta USB enchufada, la USB tiene prioridad (se cambia en Ajustes)
dtoverlay=hifiberry-dac
# Pantalla TFT y táctil por SPI
dtparam=spi=on
# Botón de apagado seguro en GPIO3 (pin 5): apaga bien la Pi y, al apretarlo de nuevo, la enciende
dtoverlay=gpio-shutdown,gpio_pin=3,active_low=1,gpio_pull=up
# GPIO14 y GPIO15: enlace UART con las Pico. El Bluetooth interno queda apagado (el Bluetooth va por el dongle USB)
# y el UART principal queda libre. Se revierte en la web (Panel > hardware) si algún día se quiere el Bluetooth interno.
dtoverlay=disable-bt
enable_uart=1
EOF
# Tamaños de los sistemas: se pueden cambiar en la PC después de quemar, antes del primer arranque.
cat > "$BOOT/tamanos.txt" <<'EOF'
# RP MIDI Studio: que sistemas se instalan solos y de que tamano (GB).
# Edita este archivo DESPUES de quemar la microSD y ANTES de ponerla en la Raspberry.
# Quita el # de la linea que quieras cambiar y escribe el numero de GB, o "no" para no instalar ese sistema
# (por ejemplo escritorio=no). Lo que no se instala se guarda y se puede instalar despues en Ajustes > Sistemas.
# Con la pantallita conectada, al primer arranque tambien salen casillas para elegir (1 minuto).
# Si no cambias nada: microSD de menos de 200 GB = 16 / 16 / 8 / 60; de 200 GB o mas = 32 / 32 / 16 / 120.
# Despues del primer arranque ya no sirve cambiar los tamanos (las particiones ya estan hechas).
#midistudio=16
#escritorio=16
#kodi=8
#batocera=60
EOF
sed -i 's/$/\r/' "$BOOT/tamanos.txt"

# Desde la 0.21.0 una sola imagen sirve para la organeta y para la caja completa: el perfil se cambia en
# Ajustes (el DAC, la pantalla y el botón quedan activados; si no están conectados no molestan).
CMD="$(head -n1 "$BOOT/cmdline.txt")"
for p in threadirqs usbcore.autosuspend=-1 cfg80211.ieee80211_regdom=MX; do
    case " $CMD " in *" ${p%%=*}"*) ;; *) CMD="$CMD $p" ;; esac
done
CMD="$(echo "$CMD" | sed -E 's/console=(serial0|ttyAMA0|ttyS0),[0-9]+ ?//g')"
echo "$CMD" > "$BOOT/cmdline.txt"
cat "$BOOT/cmdline.txt"
cp "$ROOT/docs/LEEME-primero.txt" "$BOOT/LEEME-midistudio.txt"
# Carpeta para dejar imágenes de otros sistemas (Escritorio, Batocera, Kodi) desde la PC
mkdir -p "$BOOT/RP-MIDI/sistemas"
# El firmware de las Pico queda en la partición visible desde Windows
mkdir -p "$BOOT/pico-firmware" && cp "$ROOT"/docs/pico/* "$BOOT/pico-firmware/"

# --- 6. Limpiar y cerrar ------------------------------------------------------
rm -f "$MNT/usr/sbin/policy-rc.d" "$MNT/tmp/setup-in-chroot.sh" "$MNT/usr/bin/qemu-aarch64-static"
rm -f "$MNT/etc/resolv.conf"
if [ -e "$MNT/etc/resolv.conf.midistudio" ] || [ -L "$MNT/etc/resolv.conf.midistudio" ]; then
    mv "$MNT/etc/resolv.conf.midistudio" "$MNT/etc/resolv.conf"
fi
fstrim -v "$MNT" || true
sync
cleanup
LOOP=""
trap - EXIT

log "Comprimiendo"
xz -T0 -6 -f -k "$IMG"
mv "$IMG.xz" "$OUT/"
(cd "$OUT" && sha256sum "$NAME.img.xz" > "$NAME.img.xz.sha256")
rm -f "$IMG"
ls -lh "$OUT"
