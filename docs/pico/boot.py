# RP MIDI Studio - firmware de la Pico (CircuitPython 8 o 9). Copiar a CIRCUITPY junto con code.py.
# Cambia ROL a "A" (3 sliders) o "B" (1 slider + joystick) según la placa. Debe ser igual en code.py.
import supervisor
import usb_hid
import usb_midi

ROL = "A"

usb_hid.disable()           # solo MIDI: la Pi la ve como un dispositivo MIDI USB
usb_midi.enable()
nombre = "RP-PICO-" + ROL   # la Pi reconoce las Pico por este nombre (no suenan: solo controlan)
try:
    supervisor.set_usb_identification(manufacturer="RP MIDI Studio", product=nombre)
except Exception:
    pass
try:
    usb_midi.set_names(streaming_interface_name=nombre, audio_control_interface_name=nombre,
                       in_jack_name=nombre, out_jack_name=nombre)
except Exception:
    pass
