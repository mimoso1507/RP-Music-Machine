#!/bin/bash
# Se ejecuta DENTRO de la imagen (chroot ARM64). Instala paquetes y deja todo listo.
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8

apt-get update
apt-get install -y --no-install-recommends \
    fluidsynth alsa-utils \
    python3 python3-flask python3-evdev python3-gpiozero python3-lgpio \
    bluez rfkill iw network-manager dnsmasq-base avahi-daemon \
    coreutils usbutils parted xz-utils unzip dosfstools fdisk \
    python3-pil python3-numpy python3-spidev python3-dbus python3-gi fonts-dejavu-core python3-pip
# Dongle Bluetooth USB (TP-Link UB500, chip RTL8761B): necesita el firmware de Realtek para funcionar
apt-get install -y --no-install-recommends ffmpeg || echo "AVISO: no se pudo instalar ffmpeg; los .mp3 no se podrán convertir a .wav"
# Audio Bluetooth (audífonos o bocinas para el reproductor) y servidor de música para VLC (DLNA)
apt-get install -y --no-install-recommends bluez-alsa-utils || echo "AVISO: no se pudo instalar bluez-alsa; el audio Bluetooth no funcionará"
apt-get install -y --no-install-recommends minidlna && {
    mkdir -p /var/lib/midistudio/musica
    sed -i -e 's|^media_dir=.*|media_dir=A,/var/lib/midistudio/musica|' -e 's|^#\?friendly_name=.*|friendly_name=RP MIDI Studio|' /etc/minidlna.conf
    grep -q '^media_dir=A,/var/lib/midistudio/musica' /etc/minidlna.conf || echo 'media_dir=A,/var/lib/midistudio/musica' >> /etc/minidlna.conf
    grep -q '^friendly_name=' /etc/minidlna.conf || echo 'friendly_name=RP MIDI Studio' >> /etc/minidlna.conf
    systemctl enable minidlna || true
} || echo "AVISO: no se pudo instalar minidlna; VLC no verá la música de la RP"
apt-get install -y --no-install-recommends firmware-realtek || echo "AVISO: no se pudo instalar firmware-realtek; el dongle Bluetooth USB puede no funcionar"
# LEDs WS2812B (GPIO13, PWM): la librería se compila al instalarla; si falla, el resto sigue funcionando
apt-get install -y --no-install-recommends build-essential python3-dev python3-setuptools
if pip3 install --break-system-packages rpi_ws281x; then
    python3 -c "import rpi_ws281x; print('rpi_ws281x OK')"
else
    echo "AVISO: no se pudo instalar rpi_ws281x; los LEDs WS2812B no funcionarán"
fi
apt-get purge -y build-essential python3-dev python3-setuptools || true
# Prioridad de tiempo real para las interrupciones USB (si el paquete existe en esta versión)
if apt-cache show rtirq-init >/dev/null 2>&1; then
    apt-get install -y --no-install-recommends rtirq-init
    cat > /etc/default/rtirq <<'EOF'
RTIRQ_NAME_LIST="dwc_otg dwc2 xhci_hcd usb snd"
RTIRQ_PRIO_HIGH=90
RTIRQ_PRIO_DECR=5
RTIRQ_PRIO_LOW=51
RTIRQ_RESET_ALL=0
RTIRQ_NON_THREADED="rtc snd"
RTIRQ_HIGH_LIST="timer"
EOF
fi

# --- BLE-MIDI: bluetoothd debe estar compilado con soporte MIDI --------------
find_bluetoothd() {
    for f in /usr/libexec/bluetooth/bluetoothd /usr/lib/bluetooth/bluetoothd; do
        if [ -x "$f" ]; then echo "$f"; return; fi
    done
}
BTD="$(find_bluetoothd)"
# El nombre de la librería ALSA aparece dentro del binario si se compiló con MIDI
if grep -qa "libasound.so" "$BTD"; then
    echo "bluetoothd ya trae soporte BLE-MIDI"
else
    echo "bluetoothd sin BLE-MIDI: se recompila BlueZ con --enable-midi"
    for f in /etc/apt/sources.list.d/*.sources; do
        sed -i 's/^Types: deb$/Types: deb deb-src/' "$f"
    done
    if [ -f /etc/apt/sources.list ]; then
        sed -n 's/^deb /deb-src /p' /etc/apt/sources.list > /etc/apt/sources.list.d/midistudio-src.list
    fi
    for f in /etc/apt/sources.list.d/*.list; do
        [ "$f" = /etc/apt/sources.list.d/midistudio-src.list ] && continue
        sed -n 's/^deb /deb-src /p' "$f" >> /etc/apt/sources.list.d/midistudio-src.list
    done
    apt-get update
    mkdir -p /tmp/bluez && cd /tmp/bluez
    apt-get install -y --no-install-recommends dpkg-dev build-essential fakeroot
    apt-get build-dep -y bluez
    apt-get install -y --no-install-recommends libasound2-dev
    apt-get source bluez
    cd bluez-*/
    if grep -q -- '--enable-midi' debian/rules; then
        sed -i 's/--disable-midi/--enable-midi/' debian/rules
    else
        sed -i '0,/dh_auto_configure --/s//dh_auto_configure -- --enable-midi/' debian/rules
    fi
    grep -n -- 'enable-midi' debian/rules
    DEB_BUILD_OPTIONS="nocheck nodoc parallel=$(nproc)" dpkg-buildpackage -b -uc -us
    cd ..
    # dpkg -i porque la versión es la misma que la instalada y apt no la reemplazaría
    debs=(./bluez_*.deb)
    for d in ./libbluetooth3_*.deb; do [ -f "$d" ] && debs+=("$d"); done
    dpkg -i "${debs[@]}"
    apt-mark hold bluez
    BTD="$(find_bluetoothd)"
    grep -qa "libasound.so" "$BTD" || { echo "ERROR: BlueZ sigue sin MIDI"; exit 1; }
    cd / && rm -rf /tmp/bluez
    apt-mark auto dpkg-dev build-essential fakeroot libasound2-dev >/dev/null || true
    rm -f /etc/apt/sources.list.d/midistudio-src.list
    for f in /etc/apt/sources.list.d/*.sources; do
        sed -i 's/^Types: deb deb-src$/Types: deb/' "$f"
    done
fi

# Bluetooth LE con intervalos cortos = menos latencia en BLE-MIDI (7,5 a 11,25 ms)
CONF=/etc/bluetooth/main.conf
if ! grep -q "RP MIDI Studio" "$CONF"; then
    cat >> "$CONF" <<'EOF'

# --- RP MIDI Studio ---
[LE]
MinConnectionInterval=6
MaxConnectionInterval=9
ConnectionLatency=0

[Policy]
AutoEnable=true
EOF
fi

# --- Usuario pi / midistudio (SSH solo en modo CONFIG, por el Wi-Fi de la Pi) --
FIRST="$(getent passwd 1000 | cut -d: -f1 || true)"
if [ -z "$FIRST" ]; then
    useradd -m -u 1000 -s /bin/bash pi
elif [ "$FIRST" != pi ]; then
    usermod -l pi -d /home/pi -m "$FIRST"
    groupmod -n pi "$FIRST" || true
fi
for g in sudo audio video input bluetooth gpio netdev plugdev dialout; do
    getent group "$g" >/dev/null && usermod -aG "$g" pi
done
echo 'pi:midistudio' | chpasswd
rm -f /etc/ssh/sshd_config.d/rename_user.conf
systemctl mask userconfig.service 2>/dev/null || true
# cloud-init podría cambiar el usuario en el primer arranque: no se usa
if [ -d /etc/cloud ]; then touch /etc/cloud/cloud-init.disabled; fi

# --- Nombre de equipo --------------------------------------------------------
echo midistudio > /etc/hostname
sed -i 's/127\.0\.1\.1.*/127.0.1.1\tmidistudio/' /etc/hosts
grep -q midistudio /etc/hosts || echo -e "127.0.1.1\tmidistudio" >> /etc/hosts

# El paquete fluidsynth trae un servicio de usuario que tomaría la tarjeta de sonido al entrar por SSH
systemctl --global disable fluidsynth.service 2>/dev/null || true
rm -f /etc/systemd/user/default.target.wants/fluidsynth.service

# --- Servicios ---------------------------------------------------------------
systemctl enable midistudio.service rp-uart-midi.service rp-leds-apagar.service midistudio-wifi.service midistudio-usb.service midistudio-diag.service cpu-performance.service bluetooth.service NetworkManager.service
systemctl enable rtirq.service 2>/dev/null || true
# 0.29.0: arranque rápido (sin SSH ni DLNA al encender, sin esperar a la red, sin cuadro de colores ni initramfs)
/usr/local/sbin/rp-arranque-rapido --dlna off --boot /boot/firmware || true
# Lo que no hace falta en un instrumento (menos carga y menos sorpresas en vivo)
for s in apt-daily.timer apt-daily-upgrade.timer man-db.timer e2scrub_reap.service \
         ModemManager.service triggerhappy.service triggerhappy.socket cups.service \
         rpi-eeprom-update.service keyboard-setup.service; do
    systemctl disable "$s" 2>/dev/null || true
done
# No quedar conectado a otra red Wi-Fi: la Pi solo crea su propio punto de acceso
rm -f /etc/NetworkManager/system-connections/preconfigured.nmconnection

# --- Mensaje de bienvenida en SSH --------------------------------------------
cat > /etc/motd <<'EOF'

  RP MIDI Studio
  Interfaz web: http://192.168.4.1   (Wi-Fi RP-MIDI-STUDIO / midistudio)
  Registro:     journalctl -u midistudio -f
  Reiniciar:    sudo systemctl restart midistudio

EOF

mkdir -p /var/lib/midistudio/tmp
apt-get autoremove -y
apt-get clean
rm -rf /var/lib/apt/lists/*
