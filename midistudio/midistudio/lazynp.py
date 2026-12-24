"""0.33.1: numpy se carga la primera vez que se usa, no al encender.

En la Zero 2 W importar numpy tarda alrededor de un segundo, y solo lo usan el Looper, el Sampler, el Multipistas y los
WAV. Así el programa llega antes al sonido."""


class _NumpyPerezoso:
    _mod = None

    def __getattr__(self, name):
        mod = type(self)._mod
        if mod is None:
            import numpy as mod
            type(self)._mod = mod
        return getattr(mod, name)


np = _NumpyPerezoso()
