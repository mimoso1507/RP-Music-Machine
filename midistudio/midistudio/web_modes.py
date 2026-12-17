"""Rutas de la web para estilos, looper, sampler, grabador y extras del sintetizador."""
import os
import re
import tempfile

from flask import jsonify, request, send_file, send_from_directory

from . import arp as arpmod, sampler as sampmod
from .config import STYLE_DIR
from .modes import STYLE_EXT
from .recorder import GRIDS, safe_base
from .styleplayer import CH_NAMES


def register(app, studio, ok, body, num):
    cfg = studio.cfg

    def bad(msg, code=400):
        return jsonify(ok=False, error=msg), code

    # --- estado general ---------------------------------------------------------
    @app.get("/api/modes")
    def modes_state():
        return jsonify(style=studio.style.view(), looper=studio.looper.view(), sampler=studio.sampler.view(),
                       recorder=studio.recorder.view(), arp=studio.arp.view(), metro=cfg["metronome"],
                       bpm=round(studio.transport.bpm, 1), panel_mode=studio.pmode, favorites=cfg["favorites"],
                       settings={k: cfg[k] for k in ("recorder", "looper", "sampler", "audio_in", "arp", "metronome")},
                       style_cfg=cfg["styles"], pad_sel=studio.pad_sel, loop_sel=studio.loop_sel,
                       grids=list(GRIDS), patterns=arpmod.PATTERN_LABELS, rates=list(arpmod.RATES))

    @app.post("/api/modes/settings")
    def modes_settings():
        b = body()
        spec = {
            "recorder": {"count_in": (0, 2, int), "click": bool, "quant": ("instant", "beat", "bar"),
                         "preroll_s": (0.0, 4.0, float), "audio_in": bool, "auto_render": bool,
                         "grid": tuple(GRIDS), "style_track": bool},
            "looper": {"parar_al_salir": bool, "bars": (0, 16, int), "count_in": (0, 2, int), "kind": ("audio", "midi"),
                       "quant": ("beat", "bar"), "latency_ms": (0, 200, int), "mem_mb": (10, 250, int)},
            "sampler": {"quant": ("instant", "beat", "bar"), "threshold": (0.005, 0.9, float),
                        "auto_trim": bool, "auto_norm": bool},
            "audio_in": {"device": str, "channels": (1, 2, int), "latency_ms": (0, 200, int)},
            "arp": {"pattern": tuple(arpmod.PATTERNS), "rate": tuple(arpmod.RATES), "octaves": (1, 4, int),
                    "gate": (0.1, 1.0, float), "hold": bool, "ch": (0, 15, int)},
            "metronome": {"volume": (1, 127, int), "accent": bool},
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
            for obj in (studio.recorder, studio.looper, studio.sampler):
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
        if b.get("source") == "recording":
            path = os.path.join(studio.recorder.dir, safe_base(b.get("name", "")) + (".in.wav" if b.get("input") else ".wav"))
            if not os.path.isfile(path):
                return bad("No existe esa grabación en WAV", 404)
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

    # --- grabador ---------------------------------------------------------------------------------
    @app.get("/api/recorder")
    def recorder_state():
        return jsonify(dict(studio.recorder.view(), files=studio.recorder.files()))

    @app.post("/api/recorder/track/<int:i>")
    def recorder_track(i):
        r = studio.recorder
        if not 0 <= i < len(r.tracks):
            return bad("No existe esa pista", 404)
        b = body()
        voice = None
        if b.get("voice"):
            v = b["voice"]
            voice = (studio.sf_path(str(v.get("sf", ""))), int(num(v.get("bank", 0), 0, 128, int)),
                     int(num(v.get("prog", 0), 0, 127, int)))
        r.set_track(i, muted=b.get("muted"), out=int(num(b["out"], -1, 15, int)) if "out" in b else None,
                    voice=voice, name=b.get("name"))
        return ok()

    @app.delete("/api/recorder/track/<int:i>")
    def recorder_track_delete(i):
        studio.recorder.delete_track(i)
        return ok()

    @app.post("/api/recorder/<op>")
    def recorder_op(op):
        r = studio.recorder
        b = body()
        if op == "load":
            try:
                r.load(str(b.get("name", "")))
            except (OSError, ValueError, IndexError):
                return bad("No se pudo abrir esa toma", 404)
        elif op == "play":
            r.play()
        elif op == "stop":
            r.stop_play()
        elif op == "quantize":
            r.quantize(b.get("grid", "1/16") if b.get("grid") in GRIDS else "1/16", b.get("track"))
        elif op == "render":
            import threading
            name = safe_base(b.get("name") or r.project or "")
            if not name:
                return bad("No hay toma")
            threading.Thread(target=r.render, args=(name,), daemon=True).start()
        elif op == "rename":
            if not r.rename(str(b.get("old", "")), str(b.get("new", ""))):
                return bad("No se pudo renombrar")
        elif op == "marker":
            r.add_marker(b.get("name"))
        elif op == "jump":
            r.jump_marker(int(num(b.get("i", 0), 0, 999, int)))
        elif op == "save":
            r.save(b.get("name"))
        else:
            return bad("Operación desconocida", 404)
        return ok()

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
