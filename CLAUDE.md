# RP MIDI Studio

Imagen de Raspberry Pi OS para Raspberry Pi Zero 2 W que funciona como módulo de sonido MIDI. Textos, comentarios e interfaz en español.

## Reglas
- **Cada cambio sube `VERSION`** y también `__version__` en `midistudio/midistudio/__init__.py`: arreglo = tercer número, función nueva = segundo número. Anotar el cambio en `docs/CAMBIOS.md` (la sección de la versión se usa como notas del Release).
- Las apps (`android/`, `windows/`) llevan la misma versión que la imagen: el `VERSION` de la raíz. `apk.yml` y `exe.yml` publican `apk-vX.Y.Z` y `exe-vX.Y.Z` al cambiar en main.
- La imagen sale de GitHub Actions (`.github/workflows/imagen.yml`) con "Run workflow" (`gh workflow run imagen.yml --ref main`): publica el Release `vX.Y.Z` de `VERSION`, o uno de prueba si esa versión ya existe. Desde las sesiones de Claude no se pueden empujar etiquetas.
- El audio y el MIDI nunca pasan por Python: ALSA seq conecta los teclados directo a FluidSynth, y el split/layer/transposición usa el router interno de FluidSynth. Python solo cambia parámetros por la consola TCP (puerto 9800).
- Pruebas: `python3 -m pytest -q tests`. Interfaz web en la PC con sintetizador simulado: `python3 tools/dev_server.py` (http://localhost:8080).
