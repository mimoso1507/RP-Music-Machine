"""Punto de entrada: python3 -m midistudio"""
import logging
import os
import signal
import sys
import threading

from . import files
from .config import Config
from .studio import Studio


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s", stream=sys.stdout)
    os.environ.setdefault("TMPDIR", "/var/lib/midistudio/tmp")
    os.makedirs(os.environ["TMPDIR"], exist_ok=True)
    cfg = Config()
    studio = Studio(cfg)

    def stop(*_):
        cfg.save_now()
        try:
            studio.metro4.off()            # que no se queden prendidos con la RP apagada
        except Exception:
            pass
        studio.synth.stop()
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)

    try:
        studio.start()
    except Exception:
        logging.getLogger("midistudio").exception("Falló el arranque; la web sigue disponible")
    from .web import create_app       # después del sonido: cargar la web tarda unos segundos en la Zero 2 W
    app = create_app(studio)
    # Lo que se dejó en la carpeta RP-MIDI de la microSD (desde la PC) pasa solo a la RP al encender
    threading.Thread(target=lambda: files.sync("in"), daemon=True).start()
    port = int(os.environ.get("MIDISTUDIO_PORT") or cfg["web"]["port"])
    app.run(host="0.0.0.0", port=port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
