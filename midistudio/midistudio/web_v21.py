"""Rutas de la web de la 0.21.0: perfiles, módulos, caja de ritmos, reproductor, metrónomo de 4 LEDs,
mapa de acordes de Estilos, tema de la pantallita y respaldo del panel de 30 teclas."""
import base64
import os
import re
import tarfile
import threading

from flask import Response, jsonify, request

from . import actualizar, config as cfgmod, hdmi as hdmimod, player as playermod, sistemas
from .config import HW_PROFILES, MODULES
from .drums import STEPS, VOICES
from .metro4 import LEVEL_NAMES
from .v21 import CHORD_TYPES, NOTE_NAMES

THEMES = {"azul": "Azul (por defecto)", "noche": "Noche", "atardecer": "Atardecer", "bosque": "Bosque",
          "escenario": "Escenario", "claro": "Claro"}
HEX = re.compile(r"#[0-9a-fA-F]{6}")


def _safe_part(name):
    name = re.sub(r"[^\w .()-]+", "_", os.path.basename(name or ""), flags=re.U).strip(" .")
    return name[:100]


def register(app, studio, ok, body, num):
    cfg = studio.cfg

    def bad(msg, code=400):
        return jsonify(ok=False, error=msg), code

    @app.get("/api/v21")
    def v21_state():
        return jsonify(**studio.v21_status(), hw_profile=cfg.profile, hw_profiles=HW_PROFILES,
                       module_names=MODULES, module_profiles=studio.module_profiles(),
                       audio_order=cfg["audio"].get("order"), metro4_cfg=cfg["metro4"], levels=LEVEL_NAMES,
                       rp_buzzer=cfg["rp_buzzer"], screen=cfg["screen"], themes=THEMES, hdmi_modes=hdmimod.MODES,
                       hdmi_connected=studio.hdmi.connected,
                       chord_types=list(CHORD_TYPES), note_names=NOTE_NAMES,
                       styles={k: cfg["styles"].get(k) for k in ("chord_only", "panel_chords", "key_chords", "chord_mode")},
                       player_cfg=cfg["player"], drum_voices=[n for n, _ in VOICES], steps=STEPS)

    # --- perfil de hardware y módulos ----------------------------------------------
    @app.post("/api/hw_profile")
    def hw_profile():
        name = body().get("name", "")
        if name not in HW_PROFILES:
            return bad("Perfil desconocido")
        cfgmod.write_profile(name)
        cfg.save_now()
        threading.Timer(1.0, lambda: os._exit(0)).start()      # el servicio vuelve a arrancar con el perfil nuevo
        return ok(restart=True)

    @app.post("/api/modules")
    def modules():
        b = body()
        mods = b.get("modules")
        name = b.get("name")
        if name and not mods:
            for p in studio.module_profiles():
                if p["name"] == name:
                    mods = p["modules"]
                    break
        if not isinstance(mods, dict):
            return bad("Faltan los módulos")
        studio.set_modules(mods, name)
        return ok(modules=cfg["modules"])

    @app.post("/api/module_profiles")
    def save_module_profile():
        b = body()
        name = str(b.get("name", "")).strip()[:40]
        if not name:
            return bad("Ponle un nombre al perfil")
        mods = {k: bool((b.get("modules") or cfg["modules"]).get(k)) for k in MODULES}
        lst = [p for p in cfg["module_profiles"] if p["name"] != name][:19]
        lst.append({"name": name, "modules": mods})
        cfg.data["module_profiles"] = lst
        cfg.save()
        return ok(profiles=studio.module_profiles())

    @app.post("/api/module_profiles/delete")
    def delete_module_profile():
        name = body().get("name")
        cfg.data["module_profiles"] = [p for p in cfg["module_profiles"] if p["name"] != name]
        cfg.save()
        return ok(profiles=studio.module_profiles())

    @app.post("/api/audio_order")
    def audio_order():
        order = body().get("order")
        if not isinstance(order, list) or sorted(order) != ["dac", "organeta", "usb"]:
            return bad("Orden no válido")
        cfg.data["audio"]["order"] = order
        studio.restart_wanted = True
        cfg.save()
        return ok()

    # --- metrónomo de 4 LEDs, zumbador y pantallita ------------------------------------
    @app.post("/api/metro4")
    def metro4():
        b, m = body(), cfg.data["metro4"]
        if "colors" in b and isinstance(b["colors"], list) and len(b["colors"]) == 4 and all(
                isinstance(c, str) and HEX.fullmatch(c) for c in b["colors"]):
            m["colors"] = [c.lower() for c in b["colors"]]
        if "level" in b:
            m["level"] = int(num(b["level"], 0, len(LEVEL_NAMES) - 1, int))
        restart = False
        if "enabled" in b and bool(b["enabled"]) != bool(m.get("enabled")):
            m["enabled"] = bool(b["enabled"])
            restart = True
        studio.metro4.show(studio.metro4.beat)
        cfg.save()
        return ok(restart=restart)

    @app.post("/api/metro4/probar")
    def metro4_probar():
        if not studio.metro4.started and cfg["metro4"].get("enabled"):
            studio.metro4.start(studio.metro4_cycle)
        studio.metro4.test()
        return ok(**studio.metro4.view())

    @app.post("/api/rp_buzzer")
    def rp_buzzer():
        cfg.data["rp_buzzer"]["enabled"] = bool(body().get("enabled"))
        cfg.save()
        return ok(restart=True)

    @app.post("/api/screen")
    def screen():
        b, sc = body(), cfg.data["screen"]
        if b.get("theme") in THEMES:
            sc["theme"] = b["theme"]
        if b.get("hdmi") in hdmimod.MODES:
            sc["hdmi"] = b["hdmi"]
        if "split_view" in b:
            sc["split_view"] = bool(b["split_view"])
        studio.ui.dirty = True
        cfg.save()
        return ok()

    # --- Estilos: acordes ----------------------------------------------------------------
    def chord_ok(c):
        return (isinstance(c, list) and len(c) == 2 and isinstance(c[0], int) and 0 <= c[0] <= 11
                and c[1] in CHORD_TYPES)

    @app.post("/api/styles/chords")
    def style_chords():
        b, st = body(), cfg.data["styles"]
        if "chord_only" in b:
            st["chord_only"] = bool(b["chord_only"])
        if "panel_chords" in b:
            pc = b["panel_chords"]
            if not isinstance(pc, list) or len(pc) != 30 or not all(c is None or chord_ok(c) for c in pc):
                return bad("Mapa del panel no válido")
            st["panel_chords"] = pc
        if "key_chords" in b:
            kc = b["key_chords"]
            if not isinstance(kc, dict) or not all(isinstance(k, str) and chord_ok(v) for k, v in kc.items()):
                return bad("Teclas no válidas")
            st["key_chords"] = dict(list(kc.items())[:100])
        studio.apply_router()
        threading.Thread(target=studio.panel30.sync, daemon=True).start()
        cfg.save()
        return ok()

    # --- caja de ritmos ----------------------------------------------------------------
    @app.post("/api/drums")
    def drums():
        b, d = body(), studio.drums
        act = b.get("action")
        if act == "cell":
            pat = b.get("pattern", d.current)
            if pat not in ("A", "B"):
                return bad("Patrón no válido")
            v = d.toggle_cell(pat, int(num(b.get("voice", 0), 0, len(VOICES) - 1, int)),
                              int(num(b.get("step", 0), 0, STEPS - 1, int)))
            cfg.data["drums"].update(d.dump())
            cfg.save()
            return ok(value=v)
        if act == "clear" and b.get("pattern") in ("A", "B"):
            d.clear(b["pattern"])
        elif act in ("toggle", "a", "b", "fill"):
            studio.do({"toggle": "drums_toggle", "a": "drums_a", "b": "drums_b", "fill": "drums_fill"}[act])
        if "volume" in b:
            d.volume = int(num(b["volume"], 0, 127, int))
        if "tempo" in b:
            studio.transport.bpm = num(b["tempo"], 30, 300)
        cfg.data["drums"].update(d.dump())
        cfg.save()
        return ok(drums=d.view())

    # --- reproductor de música ----------------------------------------------------------
    @app.get("/api/music")
    def music():
        return jsonify(folders=playermod.list_folders(studio.music.root), player=studio.music.view(),
                       playlists=playermod.list_playlists(studio.music.root))

    @app.post("/api/music")
    def music_ctl():
        b, p, pc = body(), studio.music, cfg.data["player"]
        if b.get("mode") in playermod.MODES:
            p.mode = pc["mode"] = b["mode"]
        if "volume" in b:
            p.volume = pc["volume"] = int(num(b["volume"], 0, 150, int))
        if b.get("output") in ("bt", "card"):
            pc["output"] = b["output"]
        if "folder" in b:
            folder = os.path.normpath(str(b["folder"])).lstrip("/")
            if folder.startswith(".."):
                return bad("Carpeta no válida")
            p.open_folder("" if folder == "." else folder, int(b.get("index", 0) or 0))
            pc["folder"] = p.folder
            if b.get("play", True):
                p.play()
        if b.get("playlist"):
            p.open_playlist(b["playlist"])
            p.play()
        act = b.get("action")
        if act:
            studio.do({"toggle": "player_toggle", "next": "player_next", "prev": "player_prev",
                       "stop": "player_stop"}.get(act, "none"))
        cfg.save()
        return ok(player=p.view())

    @app.post("/api/music/upload")
    def music_upload():
        folder = _safe_part(request.form.get("folder", "")) or "Música"
        files = request.files.getlist("files")
        if all(f.filename.lower().endswith((".m3u", ".m3u8")) for f in files) and files:
            folder = playermod.PLAYLIST_DIR
        dest = os.path.join(studio.music.root, folder)
        os.makedirs(dest, exist_ok=True)
        saved = []
        for f in files:
            name = _safe_part(f.filename)
            if not name.lower().endswith(playermod.EXTS + (".m3u", ".m3u8")):
                continue
            f.save(os.path.join(dest, name))
            saved.append(name)
        return ok(saved=saved, folder=folder)

    @app.post("/api/music/delete")
    def music_delete():
        b = body()
        path = os.path.normpath(os.path.join(studio.music.root, _safe_part(b.get("folder", "")),
                                             _safe_part(b.get("song", ""))))
        if not path.startswith(os.path.normpath(studio.music.root) + os.sep) or not os.path.isfile(path):
            return bad("No existe")
        os.remove(path)
        return ok()

    # --- multiarranque: sistemas en la misma microSD -----------------------------------------
    installer = studio.installer

    @app.get("/api/sistemas")
    def sistemas_state():
        try:
            st = sistemas.status()
        except Exception as e:
            st = {"error": str(e)}
        return jsonify(**st, instalacion=installer.view())

    @app.post("/api/sistemas/instalar")
    def sistemas_install():
        b = body()
        src = b.get("archivo") or None
        if src and not any(os.path.realpath(src).startswith(os.path.realpath(d)) for d in sistemas.IMG_DIRS):
            return bad("Archivo no válido")
        try:
            installer.start(b.get("sistema", ""), src)
        except RuntimeError as e:
            return bad(str(e))
        return ok()

    @app.post("/api/sistemas/subir")
    def sistemas_upload():
        f = request.files.get("file")
        if not f or not re.search(r"\.(img|img\.gz|img\.xz|zip)$", f.filename or "", re.I):
            return bad("Sube un archivo .img, .img.gz, .img.xz o .zip")
        dest = sistemas.IMG_DIRS[1]
        os.makedirs(dest, exist_ok=True)
        path = os.path.join(dest, _safe_part(f.filename))
        f.save(path)
        return ok(path=path, sistema=sistemas.guess_system(f.filename))

    @app.post("/api/sistemas/arrancar")
    def sistemas_boot():
        name = body().get("sistema")
        try:
            sistemas.boot_into(name)
        except RuntimeError as e:
            return bad(str(e))
        return ok()

    @app.post("/api/sistemas/borrar")
    def sistemas_delete():
        if installer.state.get("running"):
            return bad("Espera a que termine la instalación")
        try:
            sistemas.borrar(body().get("sistema", ""))
        except RuntimeError as e:
            return bad(str(e))
        return ok()

    @app.post("/api/sistemas/menu")
    def sistemas_menu():
        sistemas.request_menu()
        return ok()

    # --- actualizar RP MIDI Studio sin quemar la microSD ------------------------------------
    updater = studio.updater

    @app.get("/api/actualizar")
    def update_state():
        return jsonify(**updater.view())

    @app.post("/api/actualizar/buscar")
    def update_check():
        try:
            info = updater.check()
        except Exception as e:
            return bad("No pude consultar GitHub: la RP necesita internet (conéctala a tu red Wi-Fi). " + str(e)[:120])
        if not info:
            return bad("No hay versiones publicadas con actualización")
        return ok(**updater.view())

    @app.post("/api/actualizar/instalar")
    def update_install():
        info = updater.last_check or {}
        try:
            updater.start(info.get("url"), info.get("sha_url"))
        except RuntimeError as e:
            return bad(str(e))
        return ok()

    @app.post("/api/actualizar/subir")
    def update_upload():
        f = request.files.get("file")
        if not f:
            return bad("Sube el archivo rp-midistudio-programa-X.Y.Z.tar.gz del Release")
        # El nombre no se revisa: el teléfono lo cambia («… (1).tar.gz», o un número desde la app de Android).
        # Lo que vale es el contenido: unpack() comprueba que sea el paquete del programa.
        os.makedirs(actualizar.WORK, exist_ok=True)
        path = os.path.join(actualizar.WORK, "subido.tar.gz")
        f.save(path)
        try:
            with tarfile.open(path, "r:gz") as t:
                t.getmember("programa/VERSION")
        except Exception:
            os.remove(path)
            return bad("Ese archivo no es el paquete del programa: sube rp-midistudio-programa-X.Y.Z.tar.gz "
                       "(no la imagen .img.xz) y sin descomprimir")
        try:
            updater.start(local=path)
        except RuntimeError as e:
            return bad(str(e))
        return ok()

    @app.post("/api/actualizar/anterior")
    def update_rollback():
        try:
            v = updater.rollback()
        except RuntimeError as e:
            return bad(str(e))
        return ok(version=v)

    # --- respaldo del panel de 30 teclas -----------------------------------------------------
    @app.get("/api/panel30/backup")
    def panel30_backup():
        data = studio.panel30.backup()
        if data is None:
            return bad("El panel de 30 teclas no respondió (¿está conectado por USB?)", 404)
        return Response(base64.b64encode(data), mimetype="text/plain",
                        headers={"Content-Disposition": 'attachment; filename="panel30-respaldo.txt"'})

    @app.post("/api/panel30/restore")
    def panel30_restore():
        f = request.files.get("file")
        try:
            data = base64.b64decode((f.read() if f else request.get_data()).strip(), validate=True)
        except (ValueError, TypeError):
            return bad("Archivo de respaldo no válido")
        if not data or len(data) > 8192:
            return bad("Archivo de respaldo no válido")
        if not studio.panel30.restore(data):
            return bad("El panel de 30 teclas no está conectado", 404)
        return ok()
