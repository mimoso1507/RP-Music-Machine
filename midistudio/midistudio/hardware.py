"""Botón GPIO, LED de estado, tarjetas de sonido, Wi-Fi y datos del sistema."""
import glob
import logging
import os
import re
import subprocess
import threading
import time

log = logging.getLogger("hardware")

AP_CONNECTION = "RP-MIDI-STUDIO"


def run(*cmd, timeout=15):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


# --- LED ---------------------------------------------------------------------
class Led:
    """LED verde de la Pi: parpadeo lento = CONFIG, fijo = LIVE, rápido = sin tarjeta de audio.
    0.39.0: si está el LED «afuera» (overlay rp-led-brillo, solo cuando se bajó el brillo en la web) se usa ese, con
    el brillo elegido; si no, el ACT de siempre (encendido/apagado, sin niveles)."""

    def __init__(self, brillo=100):
        paths = [p for p in ("/sys/class/leds/afuera", "/sys/class/leds/ACT", "/sys/class/leds/led0")
                 if os.path.isdir(p)]
        self.path = paths[0] if paths else None
        self.brillo = brillo
        self._estado = None

    def redetectar(self):
        """El LED «afuera» aparece cuando el kernel carga pwm-gpio (puede ser después de arrancar el programa).
        Devuelve True si ya se usa el LED «afuera»."""
        if not self.afuera and os.path.isdir("/sys/class/leds/afuera"):
            self.path = "/sys/class/leds/afuera"
            if self._estado:
                self.show(*self._estado)
            else:
                self.solid()
        return self.afuera

    @property
    def afuera(self):
        return bool(self.path) and self.path.endswith("/afuera")

    def _w(self, name, val):
        if not self.path:
            return
        try:
            with open(os.path.join(self.path, name), "w") as f:
                f.write(str(val))
        except OSError:
            pass

    def _nivel(self):
        """Brillo para /sys: con el LED por PWM, 1-255 (curva para que la barra se sienta pareja); si no, 1."""
        mx = 1
        try:
            with open(os.path.join(self.path, "max_brightness")) as f:
                mx = int(f.read().strip() or 1)
        except (OSError, ValueError, TypeError):
            pass
        return nivel_pwm(self.brillo, mx)

    def blink(self, on_ms, off_ms):
        self._w("trigger", "timer")
        self._w("delay_on", on_ms)
        self._w("delay_off", off_ms)
        self._w("brightness", self._nivel())      # con el timer activo cambia el brillo del parpadeo

    def solid(self):
        self._w("trigger", "none")
        self._w("brightness", self._nivel())

    def show(self, mode, audio_ok):
        self._estado = (mode, audio_ok)
        if not audio_ok:
            self.blink(100, 100)
        elif mode == "config":
            self.blink(800, 800)
        else:
            self.solid()

    def set_brillo(self, pct):
        """Cambia el brillo al instante (solo se nota con el LED «afuera»)."""
        self.brillo = max(5, min(100, int(pct)))
        if self._estado:
            self.show(*self._estado)
        else:
            self.solid()
        return self.afuera


def nivel_pwm(pct, mx=255):
    """Porcentaje de la barra (5-100) -> brillo de /sys. El ojo ve el brillo en curva: 50 % en la barra ≈ 22 % del
    tiempo encendido."""
    if mx <= 1:
        return 1
    pct = max(5, min(100, int(pct)))
    return max(1, min(mx, round(mx * (pct / 100.0) ** 2.2)))


# --- Brillo del LED de afuera (0.39.0): config.txt ---------------------------------
LED_MARCA = "# 0.39.0: LED verde de la RP afuera"
LED_OVERLAY = "rp-led-brillo"
LED_NORMAL = ["dtparam=act_led_gpio=24", "dtparam=act_led_activelow=off", "gpio=29=op,dh"]
LED_PWM = [f"dtoverlay={LED_OVERLAY}", "gpio=24=op,dh", "dtoverlay="]
_LED_QUITAR = re.compile(r"^(dtparam=act_led_gpio=|dtparam=act_led_activelow=|gpio=29=|gpio=24=|dtoverlay=rp-led-brillo)")


def led_config_texto(texto, pwm):
    """Devuelve config.txt con el bloque del LED de afuera en modo normal (pwm=False, como de fábrica) o con brillo
    (pwm=True). None si no encuentra el bloque de la 0.39.0 (no se toca nada)."""
    lineas = texto.splitlines()
    try:
        i = next(n for n, l in enumerate(lineas) if l.startswith(LED_MARCA))
    except StopIteration:
        return None
    # el «dtoverlay=» vacío que sigue a la marca (y sus comentarios)
    j = i + 1
    while j < len(lineas) and lineas[j].startswith("#"):
        j += 1
    if j >= len(lineas) or lineas[j].strip() != "dtoverlay=":
        return None
    resto = [l for l in lineas[j + 1:] if not _LED_QUITAR.match(l.strip())]
    # el «dtoverlay=» vacío que deja el modo con brillo al final del bloque
    while resto[:1] and resto[0].strip() == "dtoverlay=":
        resto = resto[1:]
    bloque = LED_PWM if pwm else LED_NORMAL
    nuevo = lineas[:j + 1] + bloque + resto
    # no dejar dos «dtoverlay=» vacíos seguidos
    out = []
    for l in nuevo:
        if l.strip() == "dtoverlay=" and out and out[-1].strip() == "dtoverlay=":
            continue
        out.append(l)
    return "\n".join(out) + ("\n" if texto.endswith("\n") else "")


def led_config_pwm(config_path=None):
    """¿config.txt pide el LED de afuera con brillo (overlay rp-led-brillo)?"""
    config_path = config_path or os.environ.get("MIDISTUDIO_BOOT_CONFIG", "/boot/firmware/config.txt")
    return any(l.strip() == f"dtoverlay={LED_OVERLAY}" for l in _read(config_path).splitlines())


def led_config_poner(pwm, config_path=None, overlays_dir=None):
    """Cambia config.txt al modo del LED de afuera. Devuelve (cambió, error). Antes copia el overlay a la carpeta
    de overlays del arranque y deja copia del config.txt anterior (config.txt.rp-antes)."""
    config_path = config_path or os.environ.get("MIDISTUDIO_BOOT_CONFIG", "/boot/firmware/config.txt")
    overlays_dir = overlays_dir or os.path.join(os.path.dirname(config_path), "overlays")
    texto = _read(config_path)
    if not texto:
        return False, "no encontré config.txt"
    nuevo = led_config_texto(texto, pwm)
    if nuevo is None:
        return False, "config.txt no tiene el bloque del LED de la 0.39.0 (apaga y enciende la RP una vez)"
    if nuevo == texto:
        return False, None
    try:
        if pwm:
            src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overlays", LED_OVERLAY + ".dtbo")
            dst = os.path.join(overlays_dir, LED_OVERLAY + ".dtbo")
            with open(src, "rb") as f:
                datos = f.read()
            if _read_bytes(dst) != datos:
                with open(dst + ".tmp", "wb") as f:
                    f.write(datos)
                os.replace(dst + ".tmp", dst)
        with open(config_path + ".rp-antes", "w", encoding="utf-8") as f:
            f.write(texto)
        with open(config_path + ".tmp", "w", encoding="utf-8") as f:
            f.write(nuevo)
        os.replace(config_path + ".tmp", config_path)
        try:
            os.sync()
        except AttributeError:
            pass
    except OSError as e:
        return False, str(e)
    return True, None


def _read_bytes(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


# --- Botón GPIO --------------------------------------------------------------
class GpioButton:
    def __init__(self, pin, long_ms, on_short, on_long):
        self.btn = None
        try:
            from gpiozero import Button
            self.btn = Button(pin, pull_up=True, bounce_time=0.03, hold_time=long_ms / 1000.0)
        except Exception as e:     # sin gpiozero o fuera de una Pi
            log.warning("Botón GPIO no disponible: %s", e)
            return
        self._held = False

        def held():
            self._held = True
            on_long()

        def released():
            if not self._held:
                on_short()
            self._held = False
        self.btn.when_held = held
        self.btn.when_released = released

    def pressed(self):
        return bool(self.btn and self.btn.is_pressed)

    def close(self):
        if self.btn:
            self.btn.close()


class PanelButtons:
    """Los 13 botones directos del panel: cada uno entre su pin y GND."""

    def __init__(self, pins, callback):
        self.buttons = {}
        try:
            from gpiozero import Button
        except Exception as e:
            log.warning("Botones del panel no disponibles: %s", e)
            return
        for name, pin in pins.items():
            try:
                b = Button(int(pin), pull_up=True, bounce_time=0.02)
                b.when_pressed = lambda n=name: callback(n, True)
                b.when_released = lambda n=name: callback(n, False)
                self.buttons[name] = b
            except Exception as e:
                log.warning("Botón %s (GPIO%s) no disponible: %s", name, pin, e)

    def pressed(self, name):
        b = self.buttons.get(name)
        return bool(b and b.is_pressed)

    def close(self):
        for b in self.buttons.values():
            b.close()
        self.buttons = {}


# --- Audio -------------------------------------------------------------------
ORGANETA_RE = re.compile(r"yamaha|psr|digital\s*keyboard|digitalkeyboard|portable\s*keyboard", re.I)


def card_kind(c):
    """organeta (teclado Yamaha con audio USB), usb (otra tarjeta USB) o dac (DAC I2S u otra integrada)."""
    if not c.get("usb"):
        return "dac"
    text = f"{c.get('id', '')} {c.get('name', '')}"
    return "organeta" if ORGANETA_RE.search(text) else "usb"


def order_cards(cards, order=("organeta", "usb", "dac")):
    rank = {k: i for i, k in enumerate(order)}
    return sorted(cards, key=lambda c: (rank.get(card_kind(c), 9), c["num"]))


def sound_cards():
    """Tarjetas con salida de audio."""
    cards = []
    try:
        with open("/proc/asound/cards") as f:
            text = f.read()
    except OSError:
        return cards
    for m in re.finditer(r"^\s*(\d+)\s+\[(\S+)\s*\]:\s*(\S+)\s+-\s+(.*)$", text, re.M):
        num, cid, driver, name = int(m.group(1)), m.group(2), m.group(3), m.group(4).strip()
        if not glob.glob(f"/proc/asound/card{num}/pcm*p"):
            continue            # sin salida (por ejemplo un teclado que solo es MIDI)
        cards.append({"num": num, "id": cid, "driver": driver, "name": name,
                      "usb": driver.startswith("USB-Audio")})
    cards.sort(key=lambda c: (c["usb"], c["num"]))      # primero el DAC I2S, luego las USB
    return cards


def capture_cards():
    """Tarjetas con entrada de audio (la USB para grabar, el DAC I2S no tiene)."""
    out = []
    try:
        with open("/proc/asound/cards") as f:
            text = f.read()
    except OSError:
        return out
    for m in re.finditer(r"^\s*(\d+)\s+\[(\S+)\s*\]:\s*(\S+)\s+-\s+(.*)$", text, re.M):
        num, cid, driver = int(m.group(1)), m.group(2), m.group(3)
        if glob.glob(f"/proc/asound/card{num}/pcm*c"):
            out.append({"num": num, "id": cid, "usb": driver.startswith("USB-Audio"), "name": m.group(4).strip()})
    out.sort(key=lambda c: (not c["usb"], c["num"]))
    return out


def card_rates(card_num, base="/proc/asound"):
    """Frecuencias que acepta la salida de una tarjeta USB (de /proc/asound/cardN/stream0). Vacío si no se sabe."""
    rates = []
    text = _read(f"{base}/card{card_num}/stream0")
    part = text.split("Capture:")[0]                      # solo la parte de reproducción
    for m in re.finditer(r"Rates:\s*([0-9, ]+)", part):
        for r in m.group(1).split(","):
            r = r.strip()
            if r.isdigit() and int(r) not in rates:
                rates.append(int(r))
    m = re.search(r"Rates:\s*(\d+)\s*-\s*(\d+)", part)       # algunas tarjetas dan un rango
    if m and not rates:
        rates = [int(m.group(1)), int(m.group(2))]
    return rates


def pcm_hw_params(card_num, base="/proc/asound"):
    """0.38.0: lo que la tarjeta abrió DE VERDAD (no lo que se le pidió a FluidSynth): frecuencia, periodo y buffer en
    muestras. None si la salida está cerrada o no se sabe."""
    text = _read(f"{base}/card{card_num}/pcm0p/sub0/hw_params")
    out = {}
    for key in ("rate", "period_size", "buffer_size"):
        m = re.search(rf"^{key}:\s*(\d+)", text, re.M)
        if not m:
            return None
        out[key] = int(m.group(1))
    return out


def best_rate(wanted, rates):
    """La frecuencia elegida si la tarjeta la acepta; si no, la que sí acepta (48000 o 44100 primero).
    La Yamaha PSR solo acepta 44100: abrirla a 48000 la dejaba «sin audio» (0.28.0)."""
    if not rates or wanted in rates:
        return wanted
    if len(rates) == 2 and rates[0] < rates[1] and rates[0] <= wanted <= rates[1]:
        return wanted
    for r in (48000, 44100):
        if r in rates:
            return r
    return rates[0]


def pick_card(setting, order=("organeta", "usb", "dac"), cards=None):
    """Salida de audio. Automático: la organeta si está conectada, si no otra tarjeta USB y al final el DAC I2S."""
    cards = sound_cards() if cards is None else cards
    if setting and setting != "auto":
        for c in cards:
            if c["id"] == setting:
                return c
    cards = order_cards(cards, order)
    return cards[0] if cards else None


def pick_capture(order=("organeta", "usb", "dac"), cards=None):
    """Entrada de audio automática con el mismo orden que la salida."""
    cards = capture_cards() if cards is None else cards
    cards = order_cards(cards, order)
    return cards[0] if cards else None


def set_card_volume(card_num, percent):
    code, out = run("amixer", "-c", str(card_num), "scontents")
    controls = []
    for block in out.split("Simple mixer control ")[1:]:
        m = re.match(r"'([^']+)',(\d+)", block)
        if m and re.search(r"Capabilities:.*pvolume", block):
            controls.append((m.group(1), m.group(2)))
    for name, idx in controls[:2]:
        run("amixer", "-c", str(card_num), "-M", "-q", "sset", f"{name},{idx}", f"{int(percent)}%", "unmute")


# --- Wi-Fi -------------------------------------------------------------------
def wifi_ap(on, ssid=None, password=None):
    if on:
        run("rfkill", "unblock", "wifi")
        run("nmcli", "radio", "wifi", "on")
        if ssid and password:
            code, out = run("nmcli", "-s", "-g", "802-11-wireless.ssid,802-11-wireless-security.psk",
                            "connection", "show", AP_CONNECTION)
            actual = out.split("\n")
            cambio = code != 0 or actual[:2] != [ssid, password]
            if cambio:
                run("nmcli", "connection", "modify", AP_CONNECTION,
                    "802-11-wireless.ssid", ssid, "wifi-sec.psk", password)
        else:
            cambio = False
        code, out = run("nmcli", "-t", "-f", "NAME", "connection", "show", "--active")
        if code == 0 and AP_CONNECTION in out.split("\n") and not cambio:
            return True          # el script del arranque ya lo levantó: reiniciarlo desconectaría a quien se esté conectando
        for _ in range(15):          # al encender, NetworkManager puede tardar en estar listo
            code, out = run("nmcli", "connection", "up", AP_CONNECTION, timeout=30)
            if code == 0:
                return True
            log.warning("No se pudo levantar el punto de acceso: %s", out.strip())
            time.sleep(2)
        return False
    run("nmcli", "connection", "down", AP_CONNECTION)
    run("nmcli", "radio", "wifi", "off")
    return True


def bt_adapters(base="/sys/class/bluetooth"):
    """Adaptadores Bluetooth de la RP: el interno y los dongles USB (por ejemplo el TP-Link UB500)."""
    out = []
    try:
        names = sorted(n for n in os.listdir(base) if re.fullmatch(r"hci\d+", n))
    except OSError:
        return out
    for n in names:
        real = os.path.realpath(os.path.join(base, n))
        usb = "/usb" in real
        name, d = "", real
        for _ in range(6):                        # el nombre del producto está en la carpeta del dispositivo USB
            d = os.path.dirname(d)
            f = os.path.join(d, "product")
            if os.path.isfile(f):
                try:
                    name = open(f).read().strip()
                except OSError:
                    pass
                break
        out.append({"id": n, "usb": usb, "name": name or ("Dongle Bluetooth USB" if usb else "Bluetooth interno")})
    return out


def bt_address(hci):
    """Dirección del adaptador hciN según BlueZ (para fijarlo con «select» en bluetoothctl)."""
    code, out = run("busctl", "get-property", "org.bluez", f"/org/bluez/{hci}", "org.bluez.Adapter1", "Address")
    m = re.search(r'"([0-9A-Fa-f:]{17})"', out) if code == 0 else None
    return m.group(1).upper() if m else ""


def attach_internal_bluetooth(attach, base="/sys/bus/serial/drivers/hci_uart_bcm", devices="/sys/bus/serial/devices"):
    """Quita (attach=False) o devuelve (True) el Bluetooth interno al sistema. Con el dongle puesto el interno se
    desconecta del todo para que BlueZ no lo elija como adaptador por defecto. Devuelve True si cambió algo."""
    pat = r"serial\d+-\d+"
    try:
        bound = {n for n in os.listdir(base) if re.fullmatch(pat, n)}
        if attach:
            names = [n for n in os.listdir(devices) if re.fullmatch(pat, n) and n not in bound]
        else:
            names = sorted(bound)
    except OSError:
        return False
    ok = False
    for n in names:
        try:
            with open(os.path.join(base, "bind" if attach else "unbind"), "w") as f:
                f.write(n)
            ok = True
        except OSError:
            pass
    return ok


def bt_diagnostic():
    """Texto para ver qué ve la RP del Bluetooth (pestaña Bluetooth → Diagnóstico)."""
    lines = ["Adaptadores: " + (", ".join(f"{a['id']} ({'USB' if a['usb'] else 'interno'}: {a['name']})"
                                          for a in bt_adapters()) or "ninguno")]
    for title, cmd in (("rfkill", ["rfkill", "list", "bluetooth"]), ("bluetoothctl list", ["bluetoothctl", "list"]),
                       ("bluetoothctl show", ["bluetoothctl", "show"]), ("servicio", ["systemctl", "is-active", "bluetooth"]),
                       ("dmesg", ["sh", "-c", "dmesg | grep -iE 'bluetooth|hci|rtl|firmware' | tail -12"])):
        code, out = run(*cmd, timeout=8)
        keep = [ln for ln in out.splitlines() if title != "bluetoothctl show" or re.search(r"Controller|Powered|Discover|Pairable|Name", ln)]
        lines.append(f"--- {title} ---\n" + "\n".join(keep[:14]).strip())
    return "\n".join(lines)


def prefer_usb_bluetooth():
    """Si hay un dongle Bluetooth USB se usa ese y se apaga el interno: el interno comparte la antena con el Wi-Fi,
    así que con el dongle el Wi-Fi y el Bluetooth funcionan a la vez sin pasar a modo LIVE. Sin dongle se usa el interno.
    Devuelve {"using": "usb"|"internal"|"none", "name": ..., "adapters": [...]}."""
    ads = bt_adapters()
    usb = [a for a in ads if a["usb"]]
    code, out = run("rfkill", "-rn", "-o", "ID,DEVICE,TYPE", "list", "bluetooth")
    ids = {}
    if code == 0:
        for ln in out.splitlines():
            parts = ln.split()
            if len(parts) >= 2:
                ids[parts[1]] = parts[0]
    for a in ads:
        if not a["usb"] and a["id"] in ids:
            run("rfkill", "block" if usb else "unblock", ids[a["id"]])
    for a in usb:
        if a["id"] in ids:
            run("rfkill", "unblock", ids[a["id"]])
    if attach_internal_bluetooth(not usb):               # con dongle el interno se desconecta; sin dongle vuelve
        time.sleep(1.0)
        ads = bt_adapters()
        usb = [a for a in ads if a["usb"]]
    use = usb[0] if usb else (ads[0] if ads else None)
    return {"using": "usb" if usb else ("internal" if ads else "none"), "name": use["name"] if use else "",
            "adapters": ads}


def wifi_sees(ssid, wait=30, sleep=time.sleep):
    """Espera hasta «wait» segundos a que la RP vea la red «ssid». Recién apagado el punto de acceso (o encendida la
    radio) la lista de redes está vacía y «nmcli device wifi connect» falla con «No network with SSID…»: por eso al
    reiniciar la RP se rendía al primer intento y volvía a su propia red."""
    end = time.time() + wait
    while True:
        code, out = run("nmcli", "-t", "-f", "SSID", "device", "wifi", "list", "--rescan", "yes", timeout=30)
        if code == 0 and ssid in [ln.replace("\\:", ":").replace("\\\\", "\\") for ln in out.splitlines()]:
            return True
        if time.time() >= end:
            return False
        sleep(3)


# 0.38.1: por qué falló el último intento de conectar a una red (se muestra en Inicio y en el Diagnóstico)
wifi_last_error = ""


def wifi_reason(out, seen=True):
    """Traduce la respuesta de «nmcli device wifi connect» a una explicación corta."""
    t = (out or "").lower()
    if not seen or "no network with ssid" in t:
        return "no vio esa red al buscarla (apagada, muy lejos o con el nombre escrito distinto)"
    if "secrets were required" in t or "psk" in t or "802-1x" in t or "no secrets" in t or "(7)" in t:
        return "la red rechazó la clave (revisa mayúsculas y números con «Ver clave»)"
    if "ip configuration" in t or "ip-config" in t or "dhcp" in t:
        return "se conectó pero la red no le dio dirección IP (el módem no respondió a tiempo)"
    if "timeout" in t or "timed out" in t:
        return "la red no respondió a tiempo (señal débil o el módem tardó)"
    last = [ln.strip() for ln in (out or "").splitlines() if ln.strip()]
    return "error: " + (last[-1][:160] if last else "desconocido")


def wifi_client(ssid, password="", timeout=45, attempts=3, sleep=time.sleep):
    """Conecta la RP a una red Wi-Fi existente (apaga antes su propio punto de acceso). Espera a ver la red y lo
    intenta varias veces: una zona Wi-Fi de laptop o celular puede tardar en aparecer después de encender."""
    global wifi_last_error
    run("rfkill", "unblock", "wifi")
    run("nmcli", "radio", "wifi", "on")
    run("nmcli", "connection", "down", AP_CONNECTION)
    out = ""
    seen = False
    for i in range(attempts):
        seen = wifi_sees(ssid, sleep=sleep)
        if not seen:
            log.warning("La red %s no aparece todavía (intento %d)", ssid, i + 1)
        run("nmcli", "connection", "delete", ssid)      # perfil viejo (clave que cambió)
        cmd = ["nmcli", "-w", str(timeout), "device", "wifi", "connect", ssid]
        if password:
            cmd += ["password", password]
        code, out = run(*cmd, timeout=timeout + 15)
        if code == 0:
            wifi_last_error = ""
            return True
        log.warning("No se pudo conectar a la red %s (intento %d): %s", ssid, i + 1, out.strip())
        sleep(3)
    wifi_last_error = wifi_reason(out, seen)
    return False


def wifi_visible(rescan=True):
    """Nombres de las redes que la RP ve ahora (vacío si no puede buscar, por ejemplo con su red propia encendida)."""
    code, out = run("nmcli", "-t", "-f", "SSID", "device", "wifi", "list", "--rescan", "yes" if rescan else "no",
                    timeout=30)
    if code != 0:
        return set()
    return {ln.replace("\\:", ":").replace("\\\\", "\\") for ln in out.splitlines() if ln.strip()}


def wifi_ap_clients(iface="wlan0"):
    """Cuántos aparatos están conectados ahora a la red propia de la RP."""
    code, out = run("iw", "dev", iface, "station", "dump")
    return out.count("Station ") if code == 0 else 0


AP_SSID_DEFAULT = "RP-MIDI-STUDIO"


def wifi_scan(rescan=False):
    """Redes Wi-Fi que la RP ve ahora: [{ssid, signal, secure}] de la más fuerte a la más débil."""
    cmd = ["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "yes" if rescan else "no"]
    code, out = run(*cmd, timeout=30)
    if code != 0:
        return []
    best = {}
    for line in out.splitlines():
        parts = re.split(r"(?<!\\):", line)             # nmcli escapa los «:» del nombre como «\:»
        if len(parts) < 3:
            continue
        ssid = parts[0].replace("\\:", ":").replace("\\\\", "\\")
        if not ssid or ssid == AP_SSID_DEFAULT:
            continue
        try:
            sig = int(parts[1])
        except ValueError:
            sig = 0
        secure = bool(parts[2].strip()) and parts[2].strip() != "--"
        if ssid not in best or sig > best[ssid]["signal"]:
            best[ssid] = {"ssid": ssid, "signal": sig, "secure": secure}
    return sorted(best.values(), key=lambda n: -n["signal"])


_ips_cache = (0.0, [])


def ip_addresses():
    """Direcciones IPv4 de la RP (para decirte dónde abrir la web). Se guardan 10 s: la web las pide seguido."""
    global _ips_cache
    if time.time() - _ips_cache[0] < 10:
        return list(_ips_cache[1])
    code, out = run("hostname", "-I")
    ips = [a for a in out.split() if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", a)] if code == 0 else []
    _ips_cache = (time.time(), ips)
    return list(ips)


def set_country(code):
    if re.fullmatch(r"[A-Z]{2}", code or ""):
        run("iw", "reg", "set", code)


# --- Enlace UART con las Pico ------------------------------------------------
DAC_LINE = "dtoverlay=hifiberry-dac"
DAC_NOTE = "# DAC I2S opcional (PCM5102A): BCK=GPIO18, LRCK=GPIO19, DIN=GPIO21 (pines 4, 6 y 7 del conector HDMI)"
BT_LINE = "dtoverlay=disable-bt"
BT_NOTE = "# Bluetooth interno siempre apagado: el Bluetooth va por el dongle USB"


def set_boot_hw(dac=False, path=None):
    """config.txt según el hardware: el DAC I2S solo si lo marcaste (si no hay DAC, el controlador «hifiberry»
    aparecía como tarjeta y el sonido se iba ahí). Desde la 0.31.0 se QUITA «disable-bt»: sin dongle el BLE-MIDI usa
    el Bluetooth interno; con el dongle puesto, prefer_usb_bluetooth() lo desconecta.
    Devuelve True si cambió el archivo, y entonces hay que reiniciar la RP."""
    path = path or os.environ.get("MIDISTUDIO_BOOT_CONFIG", "/boot/firmware/config.txt")
    try:
        with open(path) as f:
            lines = f.read().split("\n")
    except OSError as e:
        log.warning("No se pudo leer %s: %s", path, e)
        return False
    new, had_dac = [], False
    for ln in lines:
        k = ln.strip()
        if k in (BT_LINE, BT_NOTE) or k.startswith("# Bluetooth interno siempre apagado"):
            continue
        if k == DAC_LINE:
            had_dac = True
            if not dac:
                continue
        if k.startswith("# DAC I2S") and not dac:
            continue
        new.append(ln)
    while new and not new[-1].strip():
        new.pop()
    if dac and not had_dac:
        new += [DAC_NOTE, DAC_LINE]
    text = "\n".join(new) + "\n"
    if text.strip() == "\n".join(lines).strip():
        return False
    try:
        with open(path, "w") as f:
            f.write(text)
    except OSError as e:
        log.warning("No se pudo escribir %s: %s", path, e)
        return False
    return True


# --- Conexión USB con la app ----------------------------------------------------
USB_GADGET_LINE = "dtoverlay=dwc2,dr_mode=peripheral"
USB_GADGET_IP = "10.55.0.1"
USB_GADGET_NOTE = "# Conexión USB con la app: la RP es un dispositivo de red USB (10.55.0.1)"


def set_usb_gadget(on, path=None):
    """Conexión USB con la app: el puerto USB de datos de la RP pasa a ser «dispositivo» y la PC o el teléfono la ven
    como una red por cable (la RP en 10.55.0.1). Mientras está encendida, ese puerto ya no sirve para teclados, hubs
    ni tarjetas de sonido USB. Devuelve True si cambió config.txt, y entonces hay que reiniciar."""
    path = path or os.environ.get("MIDISTUDIO_BOOT_CONFIG", "/boot/firmware/config.txt")
    try:
        with open(path) as f:
            lines = f.read().split("\n")
    except OSError as e:
        log.warning("No se pudo leer %s: %s", path, e)
        return False
    block = ["[all]", USB_GADGET_NOTE, USB_GADGET_LINE]
    new = []
    for ln in lines:
        k = ln.strip()
        if k in (USB_GADGET_NOTE, USB_GADGET_LINE):
            if new and new[-1].strip() == "[all]" and k == USB_GADGET_NOTE:
                new.pop()
            continue
        new.append(ln)
    if on:
        while new and not new[-1].strip():
            new.pop()
        new += block + [""]
    text = "\n".join(new)
    if text == "\n".join(lines):
        return False
    try:
        with open(path, "w") as f:
            f.write(text)
    except OSError as e:
        log.warning("No se pudo escribir %s: %s", path, e)
        return False
    return True


def usb_gadget_active():
    """True si la RP ya arrancó como dispositivo de red USB (existe la interfaz usb0)."""
    return os.path.exists("/sys/class/net/usb0")


# --- Sistema -----------------------------------------------------------------
def system_info():
    info = {}
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            info["temp"] = round(int(f.read()) / 1000, 1)
    except (OSError, ValueError):
        info["temp"] = None
    try:
        with open("/proc/loadavg") as f:
            info["load"] = float(f.read().split()[0])
    except (OSError, ValueError):
        info["load"] = None
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":")
                mem[k] = int(v.split()[0])
        info["mem_free_mb"] = mem.get("MemAvailable", 0) // 1024
    except (OSError, ValueError):
        info["mem_free_mb"] = None
    try:
        st = os.statvfs(os.environ.get("MIDISTUDIO_DATA", "/var/lib/midistudio"))
        info["disk_free_mb"] = st.f_bavail * st.f_frsize // (1024 * 1024)
    except OSError:
        info["disk_free_mb"] = None
    try:
        info["ip"] = ", ".join(ip_addresses())
    except Exception:
        info["ip"] = ""
    code, out = run("vcgencmd", "get_throttled", timeout=3)
    m = re.search(r"0x([0-9a-f]+)", out)
    info["throttled"] = int(m.group(1), 16) if code == 0 and m else 0
    return info



# --- LED verde afuera del cajón (0.38.0 / 0.39.0): estado para el Diagnóstico -------------
def act_led_lines(config_path=None, dt_gpios="/proc/device-tree/leds/led-act/gpios"):
    """Qué pin usa el LED verde (ACT) en este arranque y qué pide config.txt. En la 0.38.0 el «dtparam=act_led_gpio»
    quedaba debajo de un «dtoverlay=…» y se le aplicaba a ese overlay (no a la placa): el LED no se movía."""
    config_path = config_path or os.environ.get("MIDISTUDIO_BOOT_CONFIG", "/boot/firmware/config.txt")
    cfg = _read(config_path)
    want = None
    base = True                                       # ¿los dtparam de esa línea van a la placa?
    for ln in cfg.splitlines():
        k = ln.strip()
        if k.startswith("dtoverlay="):
            base = (k == "dtoverlay=")
        m = re.match(r"dtparam=act_led_gpio=(\d+)", k)
        if m:
            want = (int(m.group(1)), base)
    pin = None
    try:
        with open(dt_gpios, "rb") as f:
            raw = f.read()
        if len(raw) >= 8:
            pin = int.from_bytes(raw[4:8], "big")
    except OSError:
        pass
    out = []
    if want is None:
        out.append("LED de afuera: config.txt no tiene «dtparam=act_led_gpio» (se pone solo al actualizar a la 0.38.0 o más nueva).")
    elif not want[1]:
        out.append(f"✘ LED de afuera: «dtparam=act_led_gpio={want[0]}» está debajo de otro dtoverlay y no aplica.")
    else:
        out.append(f"LED de afuera: config.txt pide el GPIO{want[0]}.")
    if led_config_pwm(config_path):
        out = [f"LED de afuera: config.txt pide el GPIO24 con brillo (overlay {LED_OVERLAY})."]
        out.append("✔ LED «afuera» con brillo en uso en este arranque." if os.path.isdir("/sys/class/leds/afuera")
                   else "⚠ El LED «afuera» con brillo no está en este arranque (apaga y enciende la RP una vez).")
        return out
    if pin is not None:
        ok = want is not None and pin == want[0]
        out.append(("✔" if ok else "⚠") + f" LED verde en uso en este arranque: GPIO{pin}"
                   + ("" if ok else " (apaga y enciende la RP para que tome el de config.txt)") + ".")
    return out


# --- Panel por UART (0.33.0): estado para el Diagnóstico ---------------------------
def uart_lines(config_path=None, cmdline_path="/proc/cmdline", serial_path="/dev/serial0",
               driver_path="/proc/tty/driver/serial", virmidi_path="/proc/asound/PanelUART", service_state=None):
    """¿Está listo el enlace Pico 1 GP22 -> GPIO15? config.txt, este arranque, el servicio, el puerto MIDI virtual
    y cuántos bytes llegaron por el UART."""
    config_path = config_path or os.environ.get("MIDISTUDIO_BOOT_CONFIG", "/boot/firmware/config.txt")
    cfg, cmd, drv = _read(config_path), _read(cmdline_path), _read(driver_path)
    if not re.search(r"^enable_uart=1\s*$", cfg, re.M):
        return ["✘ Panel por UART: falta «enable_uart=1» en config.txt (se pone solo con la 0.33.0 o más; si ya "
                "actualizaste, apaga y enciende la RP)."]
    if "8250.nr_uarts=1" not in cmd:
        return ["⚠ Panel por UART: ya está activado, pero falta reiniciar: apaga y enciende la RP una vez."]
    out = []
    target = os.path.realpath(serial_path) if os.path.exists(serial_path) else ""
    if not target:
        out.append("✘ Panel por UART: no existe /dev/serial0.")
    state = service_state if service_state is not None else run("systemctl", "is-active", "rp-uart-midi", timeout=3)[1].strip()
    if state != "active":
        out.append(f"✘ Panel por UART: el servicio rp-uart-midi no está corriendo ({state or 'desconocido'}).")
    if not os.path.exists(virmidi_path):
        out.append("✘ Panel por UART: no apareció el puerto MIDI virtual (snd-virmidi).")
    rx = None
    name = os.path.basename(target)
    m = re.search(r"^\s*(\d+):\s*uart:(?!unknown)\S+.*?\brx:(\d+)", drv, re.M)
    if m and (not name.startswith("ttyS") or name == f"ttyS{m.group(1)}"):
        rx = int(m.group(2))
    if rx is None:
        out.append(f"⚠ Panel por UART ({name or '?'}): no pude leer cuántos bytes llegaron.")
    elif rx == 0:
        out.append(f"⚠ Panel por UART ({name}): la RP no ha recibido nada por el GPIO15 (pin 10). Revisa GP22 de la "
                   "Pico 1 → GPIO15, GND común y que la Pico 1 tenga el firmware v10.1 o más nuevo; luego toca unas teclas.")
    else:
        out.append(f"✔ Panel por UART ({name}): llegaron {rx} bytes por el GPIO15.")
    return out


# --- Diagnóstico USB y audio (botón en la web: sin SSH) -----------------------------
THROTTLE_BITS = {0: "voltaje bajo AHORA", 1: "frecuencia limitada AHORA", 2: "frenada AHORA", 3: "temperatura alta AHORA",
                 16: "hubo voltaje bajo desde que encendió", 17: "hubo frecuencia limitada", 18: "se frenó",
                 19: "hubo temperatura alta"}


def usb_error_ports(lines):
    """Cuenta los errores por puerto USB (1-1.2 = puerto 2 del hub)."""
    out = {}
    for ln in lines:
        m = re.search(r"usb (\d+-[\d.]+)", ln)
        if m:
            out[m.group(1)] = out.get(m.group(1), 0) + 1
    return out


def usb_port_name(port, base="/sys/bus/usb/devices"):
    """Nombre del aparato conectado en ese puerto USB (o «aparato desconocido»)."""
    for f in ("product", "manufacturer"):
        try:
            with open(os.path.join(base, port, f)) as fh:
                name = fh.read().strip()
            if name:
                return name
        except OSError:
            pass
    return "aparato desconocido"


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def pcm_state(card_num, base="/proc/asound"):
    """Estado de la salida de una tarjeta: {"state", "hw_ptr", "params"} (state = closed si nadie la usa)."""
    st = _read(f"{base}/card{card_num}/pcm0p/sub0/status")
    hp = _read(f"{base}/card{card_num}/pcm0p/sub0/hw_params")
    out = {"state": "closed", "hw_ptr": None, "params": hp.strip() if hp.strip() != "closed" else ""}
    m = re.search(r"state:\s*(\S+)", st)
    if m:
        out["state"] = m.group(1)
    m = re.search(r"hw_ptr\s*:\s*(\d+)", st)
    if m:
        out["hw_ptr"] = int(m.group(1))
    return out


def mixer_levels(card_num):
    """Volumen y mute de los controles de salida de una tarjeta: [(nombre, '75%', 'on'), ...]."""
    code, out = run("amixer", "-c", str(card_num), "scontents", timeout=3)
    res = []
    for block in out.split("Simple mixer control ")[1:]:
        m = re.match(r"'([^']+)',(\d+)", block)
        if not m or not re.search(r"Capabilities:.*p(volume|switch)", block):
            continue
        pct = re.search(r"Playback.*?\[(\d+%)\]", block)
        sw = re.search(r"Playback.*?\[(on|off)\]", block)
        res.append((m.group(1), pct.group(1) if pct else "", sw.group(1) if sw else ""))
    return res


def diagnose(dmesg_text=None, cards_text=None, lsusb_text=None, throttled=None):
    """Revisa USB, tarjetas de sonido y alimentación. Devuelve {"resumen": [...], "detalle": {...}}."""
    if cards_text is None:
        try:
            with open("/proc/asound/cards") as f:
                cards_text = f.read()
        except OSError:
            cards_text = ""
    if lsusb_text is None:
        lsusb_text = run("lsusb", timeout=5)[1]
    if dmesg_text is None:
        dmesg_text = run("dmesg", "--ctime", timeout=5)[1]
    if throttled is None:
        code, out = run("vcgencmd", "get_throttled", timeout=3)
        m = re.search(r"0x([0-9a-f]+)", out)
        throttled = int(m.group(1), 16) if code == 0 and m else 0
    usb_lines = [ln for ln in dmesg_text.splitlines()
                 if re.search(r"usb|voltage|snd|audio", ln, re.I) and not re.search(r"usbcore: registered", ln)]
    disconnects = [ln for ln in usb_lines if re.search(r"USB disconnect", ln)]
    errors = [ln for ln in usb_lines if re.search(r"error -(71|110|32|62)|status -(71|110|32|62|75|84)\b|"
                                                   r"device descriptor read|unable to enumerate|"
                                                   r"not accepting address|over-current|reset .* USB device", ln, re.I)]
    under = [ln for ln in usb_lines if re.search(r"under-?voltage", ln, re.I)]
    sound = [ln.strip() for ln in cards_text.splitlines() if re.match(r"\s*\d+ \[", ln)]
    usb_sound = [ln for ln in sound if "USB-Audio" in ln]
    res = []
    if usb_sound:
        res.append("✔ Tarjeta de sonido USB conectada ahora: " + "; ".join(re.sub(r"^\d+ \[\S+\s*\]:\s*", "", x)
                                                                       for x in usb_sound))
    else:
        res.append("✘ Ahora mismo NO hay ninguna tarjeta de sonido USB conectada (el sistema no la ve).")
    bits = [t for b, t in THROTTLE_BITS.items() if throttled & (1 << b)]
    if throttled & 0x10001:
        res.append("✘ Alimentación: " + ", ".join(bits) + ". Usa una fuente de 5 V y 2,5 A o más, con cable corto.")
    elif bits:
        res.append("⚠ " + ", ".join(bits) + ".")
    else:
        res.append("✔ Alimentación bien: no ha habido voltaje bajo desde que encendió.")
    if disconnects:
        res.append(f"⚠ Se desconectaron aparatos USB {len(disconnects)} veces desde que encendió. Si no los "
                   "desconectaste tú, el aparato se cae solo: cable de datos (D+/D−) o soldadura del puerto.")
    if errors:
        res.append(f"✘ Hubo {len(errors)} errores de comunicación USB: casi siempre son los cables de datos "
                   "(D+/D−) largos, flojos o cruzados en ese puerto del hub.")
        for port, n in usb_error_ports(errors).items():
            res.append(f"   ↳ {n} de ellos en «{usb_port_name(port)}» (puerto USB {port}).")
    if under and not throttled & 0x10001:
        res.append("✘ El sistema avisó de voltaje bajo.")
    if not disconnects and not errors:
        res.append("✔ Sin desconexiones ni errores USB.")
    return {"resumen": res,
            "detalle": {"tarjetas": sound, "usb": [ln for ln in lsusb_text.splitlines() if ln.strip()],
                        "registro": usb_lines[-40:], "throttled": hex(throttled)}}


def power(action, note=None, force_after=30, sleep=time.sleep):
    """Apaga o reinicia la RP. Si systemctl falla o algo traba el apagado normal, a los «force_after» segundos se
    fuerza (systemctl --force: cierra los programas y desmonta la microSD sin esperar a nadie)."""
    def later():
        sleep(1)
        run("sync", timeout=20)
        code, out = run("systemctl", action, timeout=20)
        if code != 0:
            log.warning("systemctl %s falló: %s", action, out.strip())
            if note:
                note(f"No se pudo {'apagar' if action == 'poweroff' else 'reiniciar'} normal ({out.strip()[:80]}): se fuerza")
            force_after_s = 2
        else:
            force_after_s = force_after
        sleep(force_after_s)
        log.warning("La RP sigue encendida %d s después de «%s»: se fuerza", force_after_s, action)
        run("sync", timeout=20)
        code, out = run("systemctl", action, "--force", timeout=20)
        if code != 0:
            sleep(5)
            run(action, "-f")
    threading.Thread(target=later, daemon=True).start()


# --- Audio Bluetooth (bluez-alsa) --------------------------------------------
def bt_audio_sink():
    """Dispositivo ALSA de unos audífonos o bocina Bluetooth conectados (A2DP), o None."""
    for cmd in (["bluealsactl", "list-pcms"], ["bluealsa-cli", "list-pcms"]):
        rc, out = run(*cmd, timeout=3)
        if rc != 0:
            continue
        m = re.search(r"dev_([0-9A-F_]{17})/a2dpsrc/sink", out or "")
        if m:
            return f"bluealsa:DEV={m.group(1).replace('_', ':')},PROFILE=a2dp"
        return None
    return None
