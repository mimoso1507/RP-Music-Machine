"""Rutas de la web para estilos, looper, sampler, multipistas y extras del sintetizador."""
import os
import re
import tempfile

from flask import jsonify, request, send_file, send_from_directory

from . import arp as arpmod, multipistas as mpmod, sampler as sampmod
from .config import STYLE_DIR
from .modes import STYLE_EXT
from .midifile import GRIDS, safe_base
from .styleplayer import CH_NAMES


def register(app, studio, ok, body, num):
    cfg = studio.cfg

    def bad(msg, code=400):
        return jsonify(ok=False, error=msg), code

    # --- estado general ---------------------------------------------------------
    @app.get("/api/modes")
    def modes_state():
        return jsonify(style=studio.style.view(), looper=studio.looper.view(), sampler=studio.sampler.view(),
                       multi=studio.multi.view(), arp=studio.arp.view(), metro=cfg["metronome"],
                       reloj=studio.midi_clock.view(),
                       bpm=round(studio.transport.bpm, 1), panel_mode=studio.pmode, favorites=cfg["favorites"],
                       settings={k: cfg[k] for k in ("recorder", "looper", "sampler", "audio_in", "arp", "metronome")},
                       style_cfg=cfg["styles"], pad_sel=studio.pad_sel, loop_sel=studio.loop_sel,
                       grids=list(GRIDS), patterns=arpmod.PATTERN_LABELS, rates=list(arpmod.RATES))

    @app.post("/api/modes/settings")
    def modes_settings():
        b = body()
        spec = {
            "recorder": {"grid": tuple(GRIDS)},              # cuantización de notas del Looper
            "looper": {"parar_al_salir": bool, "bars": (0, 16, int), "count_in": (0, 2, int), "kind": ("audio", "midi"),
                       "quant": ("beat", "bar"), "latency_ms": (0, 200, int), "mem_mb": (10, 250, int)},
            "sampler": {"quant": ("instant", "beat", "bar"), "threshold": (0.005, 0.9, float),
                        "auto_trim": bool, "auto_norm": bool},
            "audio_in": {"device": str, "channels": (1, 2, int), "latency_ms": (0, 200, int)},
            "arp": {"pattern": tuple(arpmod.PATTERNS), "rate": tuple(arpmod.RATES), "octaves": (1, 4, int),
                    "gate": (0.1, 1.0, float), "hold": bool, "ch": (0, 15, int)},
            "metronome": {"volume": (1, 127, int), "accent": bool, "seguir_reloj": bool},
            "styles": {"chord_mode": ("fingered", "single"), "split": (0, 127, int), "volume": (0.0, 1.5, float),
                       "quantize": ("instant", "beat", "bar")},
        }
        for sec, fields in spec.items():
            for k, rule in fields.items():
                v = (b.get(sec) or {}).get(k)
                if v is None:
                    continue
                if rule is bool:
                    cfg.data[sec][k] = bool(v)
                elif rule is str:
                    cfg.data[sec][k] = str(v)[:80]
                elif isinstance(rule, tuple) and len(rule) == 3 and callable(rule[2]):
                    cfg.data[sec][k] = num(v, rule[0], rule[1], rule[2])
                elif isinstance(rule, tuple):
                    if v in rule:
                        cfg.data[sec][k] = v
        studio.apply_mode_config()
        studio.style.quantize = cfg["styles"]["quantize"]
        studio.player.set_master(cfg["styles"]["volume"])
        if "audio_in" in b and studio.capture:
            studio.capture.stop()
            studio.capture = None
            for obj in (studio.multi, studio.looper, studio.sampler):
                obj.capture = None
        studio.apply_router()
        cfg.save()
        return ok()

    # --- estilos --------------------------------------------------------------------
    @app.get("/api/styles")
    def styles_list():
        files = studio.style_files()
        favs = cfg["styles"]["favorites"]
        return jsonify(files=[{"name": f, "fav": f in favs} for f in files], current=cfg["styles"].get("file"),
                       view=studio.style.view())

    @app.post("/api/styles")
    def styles_upload():
        f = request.files.get("file")
        if not f or not f.filename.lower().endswith(STYLE_EXT):
            return bad("Sube un archivo .sty")
        os.makedirs(STYLE_DIR, exist_ok=True)
        name = re.sub(r"[^A-Za-z0-9._ -]+", "_", os.path.basename(f.filename)).strip(". ") or "estilo.sty"
        path = os.path.join(STYLE_DIR, name)
        f.save(path)
        try:
            from . import stylefile
            stylefile.load(path)
        except Exception as e:
            os.remove(path)
            return bad(f"No es un estilo válido: {e}")
        return ok(name=name)

    @app.post("/api/styles/load")
    def styles_load():
        name = str(body().get("name", ""))
        if not studio.load_style(name):
            return bad("No se pudo cargar el estilo")
        return ok(view=studio.style.view())

    @app.post("/api/styles/fav")
    def styles_fav():
        name = str(body().get("name", ""))
        favs = cfg.data["styles"]["favorites"]
        if name in favs:
            favs.remove(name)
        elif studio.style_path(name):
            favs.append(name)
        cfg.save()
        return ok()

    @app.delete("/api/styles")
    def styles_delete():
        path = studio.style_path(str(request.args.get("name", "")))
        if not path:
            return bad("No existe", 404)
        os.remove(path)
        return ok()

    @app.get("/api/style/mixer")
    def style_mixer():
        pl = studio.player
        used = set()
        if pl.file:
            used = {r.dest for s in pl.file.sections.values() for r in s.rules.values()}
        return jsonify(channels=[{"ch": c, "name": CH_NAMES[c], "volume": pl.volume[c], "muted": c in pl.muted,
                                  "used": c in used} for c in range(8, 16)], master=pl.master)

    @app.post("/api/style/mixer")
    def style_mixer_set():
        b = body()
        ch = int(num(b.get("ch", 10), 8, 15, int))
        if "muted" in b:
            studio.player.set_mute(ch, bool(b["muted"]))
        if "volume" in b:
            studio.player.set_volume(ch, num(b["volume"], 0.0, 1.27, float))
        cfg.data["styles"]["mutes"] = sorted(studio.player.muted)
        return ok()

    # --- looper --------------------------------------------------------------------------
    @app.get("/api/looper")
    def looper_state():
        return jsonify(studio.looper.view())

    @app.get("/api/looper/wave/<int:i>")
    def looper_wave(i):
        return jsonify(wave=studio.looper.waveform(min(max(i, 0), 7), int(num(request.args.get("w", 300), 20, 1000, int))))

    @app.post("/api/looper/<int:i>")
    def looper_track(i):
        i = min(max(i, 0), 7)
        b = body()
        lp = studio.looper
        if "volume" in b:
            lp.set_volume(i, num(b["volume"], 0.0, 1.0, float))
        if "muted" in b:
            lp.mute(i, bool(b["muted"]))
        if b.get("kind") in ("audio", "midi"):
            lp.set_kind(i, b["kind"])
        if "out" in b:
            lp.tracks[i].out = int(num(b["out"], 0, 15, int))
        if b.get("op") in ("press", "undo", "redo", "clear", "double", "solo", "pause", "transpose_up",
                           "transpose_down", "quantize"):
            studio.pmode == "looper" or studio.set_panel_mode("looper")
            studio.loop_sel = i
            studio.do("loop_" + (str(i + 1) if b["op"] == "press" else b["op"]), i + 1)
        return ok()

    @app.post("/api/looper/bounce")
    def looper_bounce():
        return ok(done=studio.looper.bounce())

    @app.post("/api/looper/slot/<op>/<int:n>")
    def looper_slot(op, n):
        n = min(max(n, 1), 16)
        if op == "save":
            studio.looper.save(n)
        elif op == "load":
            return ok(done=studio.looper.load(n))
        return ok()

    @app.get("/api/looper/export/<int:i>")
    def looper_export(i):
        p = studio.looper.export(min(max(i, 0), 7), f"loop{i + 1}")
        if not p:
            return bad("La pista está vacía", 404)
        return send_file(p, as_attachment=True)

    # --- sampler ------------------------------------------------------------------------------
    @app.get("/api/sampler")
    def sampler_state():
        return jsonify(studio.sampler.view())

    @app.get("/api/sampler/wave/<int:i>")
    def sampler_wave(i):
        return jsonify(wave=studio.sampler.waveform(min(max(i, 0), 10), int(num(request.args.get("w", 300), 20, 1000, int))))

    @app.post("/api/sampler/pad/<int:i>")
    def sampler_pad(i):
        i = min(max(i, 0), sampmod.N_PADS - 1)
        b = body()
        sp = studio.sampler
        keys = {k: b[k] for k in ("mode", "group", "tune", "root", "attack", "release", "filter", "name", "gain_db") if k in b}
        if keys:
            sp.set_param(i, **keys)
        if b.get("edit"):
            args = {k: v for k, v in b.items() if k not in ("edit",)}
            if not sp.edit(i, str(b["edit"]), **args):
                return bad("No se pudo aplicar")
        if b.get("trigger"):
            studio.pad_sel = i
            sp.trigger(i)
        if b.get("release"):
            sp.trigger(i, release=True)
        if b.get("chromatic"):
            sp.set_chromatic(i)
            studio.apply_router()
        if b.get("undo"):
            sp.undo(i)
        return ok()

    @app.post("/api/sampler/pad/<int:i>/wav")
    def sampler_pad_wav(i):
        i = min(max(i, 0), sampmod.N_PADS - 1)
        f = request.files.get("file")
        if not f:
            return bad("Falta el archivo")
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            f.save(tmp.name)
        try:
            studio.sampler.import_wav(i, tmp.name, name=os.path.splitext(os.path.basename(f.filename or ""))[0] or None)
        except Exception as e:
            return bad(f"WAV no válido: {e}")
        finally:
            os.remove(tmp.name)
        return ok()

    @app.post("/api/sampler/pad/<int:i>/from")
    def sampler_pad_from(i):
        i = min(max(i, 0), sampmod.N_PADS - 1)
        b = body()
        if b.get("source") == "looper":
            return ok(done=studio.sampler.from_looper(i, studio.looper, int(num(b.get("track", 0), 0, 7, int))))
        if b.get("source") == "multipistas":            # la voz de un plato del Multipistas
            mp = studio.multi
            p = mp.platos[_plato(b.get("plato", 0))]
            path = mp._voice_wav(p) if p.kind == "voz" else ""
            if not path or not os.path.isfile(path):
                return bad("Ese plato no tiene voz grabada", 404)
            studio.sampler.import_wav(i, path)
            return ok()
        if b.get("source") == "file":
            from . import files as filesmod
            path = filesmod.path_of("audio", os.path.basename(str(b.get("name", ""))))
            if not path or not path.lower().endswith(".wav"):
                return bad("Solo se cargan archivos .wav de la carpeta audio", 404)
            studio.sampler.import_wav(i, path)
            return ok()
        return bad("Origen desconocido")

    @app.post("/api/sampler/capture")
    def sampler_capture():
        b = body()
        sp = studio.sampler
        if b.get("op") == "stop":
            studio.do("pad_rec", 0) if sp.cap_state != "idle" else None
        else:
            studio.pmode == "sampler" or studio.set_panel_mode("sampler")
            studio.pad_sel = int(num(b.get("pad", studio.pad_sel), 0, 10, int))
            studio.do("pad_rec_level" if b.get("level") else "pad_rec", studio.pad_sel + 1)
        return ok(state=sp.cap_state, warning=sp.warning)

    @app.post("/api/sampler/kit/<op>")
    def sampler_kit(op):
        b = body()
        sp = studio.sampler
        name = safe_base(b.get("name", sp.kit))
        if op == "save":
            sp.save_kit(name)
        elif op == "load":
            if not sp.load_kit(name):
                return bad("No existe el kit", 404)
        elif op == "delete":
            sp.delete_kit(name)
        elif op == "new":
            sp.pads = [sampmod.Pad(i) for i in range(sampmod.N_PADS)]
            sp.kit = name or "Kit nuevo"
            sp.rebuild_async()
        cfg.data["sampler"]["kit"] = sp.kit
        cfg.save()
        return ok(kit=sp.kit)

    @app.get("/api/sampler/export")
    def sampler_export():
        p = studio.sampler.export_sf2()
        return send_file(p, as_attachment=True)

    # --- multipistas ------------------------------------------------------------------------------
    def _plato(i):
        return min(max(int(i), 0), mpmod.N_PLATOS - 1)

    @app.get("/api/multipistas")
    def mp_state():
        return jsonify(studio.multi.view())

    # 0.36.0: qué hace cada una de las 30 teclas del panel en Multipistas
    @app.get("/api/multipistas/teclas")
    def mp_teclas_get():
        from . import mp_teclas
        return jsonify({"teclas": mp_teclas.teclas_validas(studio.cfg["multipistas"].get("teclas")),
                        "fabrica": mp_teclas.DEFAULT, "acciones": mp_teclas.ACCIONES,
                        "sonidos": [n for n, _, _ in mp_teclas.SONIDOS]})

    @app.post("/api/multipistas/teclas")
    def mp_teclas_set():
        from . import mp_teclas
        b = body()
        lst = mp_teclas.DEFAULT if b.get("fabrica") else mp_teclas.teclas_validas(b.get("teclas"))
        studio.cfg.data["multipistas"]["teclas"] = [] if lst == mp_teclas.DEFAULT else list(lst)
        studio.cfg.save()
        return ok(teclas=mp_teclas.teclas_validas(studio.cfg["multipistas"].get("teclas")))

    @app.post("/api/multipistas/plato/<int:i>/<op>")
    def mp_plato(i, op):
        """op: tocar (como en la pantallita), elegir, mute, solo, deshacer, vaciar, ajustes."""
        mp = studio.multi
        i = _plato(i)
        b = body()
        if studio.pmode != "recorder":
            studio.set_panel_mode("recorder")
        if op == "tocar":
            studio.do(f"mp_{i + 1}")
        elif op == "elegir":
            if not mp.active:
                mp.sel = i
                mp.on_state()
        elif op in ("mute", "solo"):
            mp.toggle(i, op)
        elif op == "deshacer":
            if not mp.undo(i):
                return bad("No hay toma anterior")
        elif op == "vaciar":
            mp.clear_plato(i)
        elif op == "copiar":                                 # 0.36.0: a un plato vacío (nunca pisa)
            if not mp.copy_plato(i, _plato(b.get("a", 0))):
                return bad("Solo se copia un plato grabado a uno vacío")
        elif op == "ajustes":
            kw = {}
            if "name" in b:
                kw["name"] = str(b["name"])[:20]
            if "sf" in b:
                kw["sf"] = os.path.basename(str(b["sf"]))
            for k, lo, hi in (("bank", 0, 128), ("prog", 0, 127), ("vol", 0, 127), ("pan", 0, 127)):
                if k in b:
                    kw[k] = int(num(b[k], lo, hi, int))
            if b.get("fx") in mpmod.FX:
                kw["fx"] = b["fx"]
            if "loop" in b:                                  # 0.36.0
                kw["loop"] = bool(b["loop"])
            if b.get("kind") in ("midi", "voz"):
                if not mp.platos[i].empty and b["kind"] != mp.platos[i].kind:
                    return bad("El tipo solo se cambia con el plato vacío")
                kw["kind"] = b["kind"]
            mp.set_plato(i, **kw)
        else:
            return bad("Operación desconocida", 404)
        return ok(state=mp.view())

    @app.post("/api/multipistas/<op>")
    def mp_op(op):
        mp = studio.multi
        b = body()
        try:
            if op == "play":
                mp.play_pause()
            elif op == "stop":
                mp.stop()
            elif op == "grabar":
                studio.do("rec_toggle")
            elif op == "bpm":
                mp.set_bpm(num(b.get("bpm", mp.bpm), 30, 300, float))
            elif op == "opciones":
                if "count_in" in b:
                    mp.count_in = int(num(b["count_in"], 0, 2, int))
                if "click" in b:
                    mp.click = bool(b["click"])
                if "monitor" in b:
                    mp.monitor = bool(b["monitor"])
                mp.save_meta()
                mp.on_state()
            elif op == "abrir":
                mp.open(str(b.get("name", "")) or None)
            elif op == "nuevo":
                mp.new_project(str(b.get("name", "")))
            elif op == "renombrar":
                mp.rename_project(str(b.get("name", "")))
            elif op == "borrar":
                name = str(b.get("name", ""))
                if not name or b.get("confirmar") != name:
                    return bad("Falta confirmar el nombre del proyecto")
                mp.delete_project(name)
            elif op == "exportar":
                if not mp.export(b.get("que", "todo")):
                    return bad("Ya está exportando")
            else:
                return bad("Operación desconocida", 404)
        except (ValueError, OSError) as e:
            return bad(str(e))
        return ok(state=mp.view())

    @app.get("/api/multipistas/archivo/<path:name>")
    def mp_file(name):
        """Descarga un archivo exportado del proyecto abierto (MIDI, WAV, MP3 o ZIP)."""
        d = os.path.join(studio.multi.project_dir(), "exportado")
        return send_from_directory(d, os.path.basename(name), as_attachment=True)

    # --- sintetizador: favoritos ---------------------------------------------------------------------
    @app.get("/api/favorites")
    def favorites():
        return jsonify(cfg["favorites"])

    @app.delete("/api/favorites/<int:i>")
    def favorites_delete(i):
        if 0 <= i < len(cfg["favorites"]):
            cfg["favorites"].pop(i)
            cfg.save()
        return ok()
