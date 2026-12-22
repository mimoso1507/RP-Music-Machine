#!/bin/bash
# RP MIDI Studio -> Batocera: Batocera lo corre al arrancar (/boot/boot-custom.sh start).
# Arranca rp-ordenes.py: el panel de 30 teclas manda «apagar» y «volver a RP MIDI Studio» como botones del mando 1.
[ "$1" = "start" ] || exit 0
if [ -f /boot/rp-ordenes.py ] && command -v python3 >/dev/null 2>&1; then
  nohup python3 /boot/rp-ordenes.py > /tmp/rp-ordenes.log 2>&1 &
fi
exit 0
