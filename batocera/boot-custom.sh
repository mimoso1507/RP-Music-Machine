#!/bin/bash
# RP MIDI Studio -> Batocera: Batocera lo corre al arrancar (/boot/boot-custom.sh).
# 1) Sin HDMI conectado, hace que labwc (el entorno gráfico) dibuje en la
#    pantallita SPI: el GPU vc4 sigue dibujando y la pantallita se agrega como
#    salida (WLR_DRM_DEVICES=vc4:spi). Con HDMI conectado no cambia nada.
# 2) A los 2 minutos guarda un registro en la unidad BATOCERA (rp-registro.txt).
[ "$1" = "start" ] || exit 0

LL=/usr/bin/labwc-launch
RPLOG=/tmp/rp-boot.log
echo "boot-custom $(date)" > "$RPLOG"
if [ -f "$LL" ] && ! grep -q "RP-PANTALLITA" "$LL"; then
  cp "$LL" /tmp/rp-labwc-launch.orig
  # Inserta el bloque justo antes de la línea que arranca labwc (la última que
  # nombra /usr/bin/labwc o "exec labwc"), sea cual sea la versión de Batocera.
  N="$(grep -nE '(/usr/bin/labwc|exec labwc|^[^#]*[[:space:]]labwc[[:space:]]+-)' "$LL" | grep -v 'labwc-launch' | tail -1 | cut -d: -f1)"
  echo "linea labwc: ${N:-ninguna}" >> "$RPLOG"
  if [ -n "$N" ]; then
    {
      head -n $((N-1)) "$LL"
      cat <<'BLOQUE'
# RP-PANTALLITA: sin HDMI, agrega la pantallita SPI como salida
RP_SPI=""
RP_VC4=""
for c in /sys/class/drm/card*; do
  case "${c##*/}" in *-*) continue ;; esac
  d="$(basename "$(readlink -f "$c/device/driver")" 2>/dev/null)"
  case "$d" in vc4|vc4-drm) RP_VC4="/dev/dri/${c##*/}" ;; esac
done
for s in /sys/class/drm/card*-SPI-*/status; do
  [ -f "$s" ] && grep -q "^connected" "$s" && RP_SPI="/dev/dri/$(basename "$(dirname "$s")" | cut -d- -f1)"
done
if [ -n "$RP_SPI" ] && ! grep -qs "^connected" /sys/class/drm/card*-HDMI-*/status; then
  if [ -n "$RP_VC4" ]; then export WLR_DRM_DEVICES="$RP_VC4:$RP_SPI"; else export WLR_DRM_DEVICES="$RP_SPI"; fi
  unset WLR_RENDERER
  echo "RP: pantallita SPI -> WLR_DRM_DEVICES=$WLR_DRM_DEVICES" >> /userdata/system/logs/display.log
fi
BLOQUE
      tail -n +"$N" "$LL"
    } > /tmp/rp-labwc-launch
    chmod 755 /tmp/rp-labwc-launch
    mount --bind /tmp/rp-labwc-launch "$LL" >> "$RPLOG" 2>&1 && echo "montado" >> "$RPLOG"
  fi
fi

(
  sleep 120
  {
    echo "== $(date)"; uname -a; cat /proc/cmdline
    echo "== labwc-launch parchado"; grep -c "RP-PANTALLITA" "$LL"; cat "$RPLOG"; mount | grep labwc
    echo "== labwc-launch original"; cat /tmp/rp-labwc-launch.orig 2>/dev/null || cat "$LL"
    echo "== drm"; ls -l /dev/dri /dev/fb* 2>&1
    for c in /sys/class/drm/*/status; do echo "$c $(cat "$c")"; done
    for c in /sys/class/drm/card*; do echo "$c -> $(readlink -f "$c/device/driver" 2>/dev/null)"; done
    echo "== wlr-randr"; WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/var/run wlr-randr 2>&1
    echo "== procesos"; ps | grep -E "labwc|emulationstation" | grep -v grep
    echo "== dmesg spi/drm"; dmesg | grep -iE "spi|ili|drm|mipi|backlight" | tail -n 40
    echo "== drm state"; mount -t debugfs none /sys/kernel/debug 2>/dev/null; cat /sys/kernel/debug/dri/0/state 2>&1 | head -n 60
    echo "== dmesg"; dmesg | tail -n 80
    for f in /var/log/labwc.log /userdata/system/logs/display.log /userdata/system/logs/es_log.txt /userdata/system/logs/batocera.log; do
      [ -f "$f" ] && { echo "== $f"; tail -n 120 "$f"; }
    done
  } > /tmp/rp-registro.txt 2>&1
  mount -o remount,rw /boot && cp /tmp/rp-registro.txt /boot/rp-registro.txt && sync
  mount -o remount,ro /boot
) &
exit 0
