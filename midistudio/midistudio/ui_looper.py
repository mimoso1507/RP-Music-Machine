"""Pantallas del Looper en la pantallita: pista (dejar presionada una casilla) y ajustes del looper.

En el inicio del Looper: tocar una casilla = grabar / reproducir / sobregrabar (como siempre); dejarla presionada
medio segundo abre la pantalla de esa pista. Abajo hay botones Parar todo, Seguir, Pista y Ajustes.
"""
from . import hardware

HOLD_S = 0.6

# Botones del inicio del Looper (debajo de la onda)
HOME_BUTTONS = (("lbtn:stop", "■ Parar"), ("lbtn:resume", "▶ Seguir"), ("lbtn:track", "Pista ▸"),
                ("lbtn:set", "Ajustes ▸"))
HOME_BTN_Y = (152, 178)


def home_cells():
    return [((k * 80 + 2, HOME_BTN_Y[0], k * 80 + 78, HOME_BTN_Y[1]), cid) for k, (cid, _) in enumerate(HOME_BUTTONS)]


def _grid(cols, rows, top=34, bottom=200):
    w, h = 320 // cols, (bottom - top) // rows
    return [(c * w + 2, top + r * h + 2, c * w + w - 2, top + r * h + h - 2) for r in range(rows) for c in range(cols)]


def track_widgets(s):
    """Pantalla de una pista: 4 × 4 botones."""
    lp, i = s.looper, s.loop_sel
    t = lp.tracks[i]
    st = t.state
    main = {"empty": "● Grabar", "armed": "Cancelar", "rec": "■ Terminar", "play": "● Sobregrabar",
            "over": "■ Terminar", "paused": "▶ Reproducir"}[st]
    items = [
        ("lt:press", main, st in ("rec", "over", "armed")),
        ("lt:pause", "Pausa" if st in ("play", "over") else "▶ Seguir", st == "paused"),
        ("lt:mute", "Mute", t.muted),
        ("lt:solo", "Solo", lp.solo == i),
        ("lt:undo", "Deshacer", False),
        ("lt:redo", "Rehacer", False),
        ("lt:double", "Doble", False),
        ("lt:clear", "Borrar", False),
        ("lt:vol-", "Vol −", False),
        ("lt:vol+", f"Vol + {int(round(t.vol * 100))}%", False),
        ("lt:tr-", "Transp −", False),
        ("lt:tr+", "Transp +", False),
        ("lt:prev", "◂ Pista", False),
        ("lt:next", "Pista ▸", False),
        ("lt:quant", "Cuantizar", False),
        ("lt:kind", "Tipo " + (t.kind or lp.default_kind).upper(), False),
    ]
    return [dict(r=r, kind="button", id=cid, label=lab, on=on, nav=True) for r, (cid, lab, on) in zip(_grid(4, 4), items)]


def input_name(s):
    dev = s.cfg["audio_in"].get("device") or ""
    if not dev:
        return "Automática"
    for c in hardware.capture_cards():
        if f"CARD={c['id']}," in dev:
            return c["name"]
    return dev


def settings_widgets(s):
    lp = s.looper
    bars = "libre" if not lp.bars else f"{lp.bars} comp."
    items = [
        ("ls:kind", "Pistas nuevas: " + lp.default_kind.upper(), False),
        ("ls:input", "Entrada: " + input_name(s)[:14], False),
        ("ls:bars", "Largo: " + bars, bool(lp.bars)),
        ("ls:count", f"Cuenta previa: {lp.count_in}", bool(lp.count_in)),
        ("ls:quant", "Arranca al " + ("compás" if lp.start_quant == "bar" else "pulso"), False),
        ("ls:bounce", "Mezclar audio", False),
        ("ls:metro", "Metrónomo: " + ("SÍ" if s.cfg["metronome"]["on"] else "NO"), s.cfg["metronome"]["on"]),
        ("ls:tap", f"Tempo {s.transport.bpm:.0f} · toca = tap", False),
        ("ls:stop", "■ Parar todo", False),
        ("ls:clear_all", "¿Seguro? Borrar todo" if getattr(s.ui, "confirm_clear", False) else "Borrar todo", False),
    ]
    return [dict(r=r, kind="button", id=cid, label=lab, on=on, nav=True) for r, (cid, lab, on) in zip(_grid(2, 5), items)]


def cycle_input(s):
    """Automática → cada tarjeta con entrada → Automática."""
    opts = [""] + [f"plughw:CARD={c['id']},DEV=0" for c in hardware.capture_cards()]
    cur = s.cfg["audio_in"].get("device") or ""
    nxt = opts[(opts.index(cur) + 1) % len(opts)] if cur in opts else ""
    s.cfg.data["audio_in"]["device"] = nxt
    if s.capture:
        s.capture.stop()
        s.capture = None
        for obj in (s.recorder, s.looper, s.sampler):
            obj.capture = None
    s.cfg.save()
    return input_name(s)


def resume_all(s):
    lp = s.looper
    n = 0
    for t in lp.tracks:
        if t.state == "paused":
            lp._resume(t)
            n += 1
    lp.on_state()
    return n


def activate(ui, wid):
    """Botones de las pantallas de pista y de ajustes del looper."""
    s = ui.s
    lp = s.looper
    kind, _, act = wid.partition(":")
    if kind == "lt":
        i = s.loop_sel
        if act == "press":
            s.do(f"loop_{i + 1}")
        elif act == "pause":
            if lp.tracks[i].state == "paused":
                lp._resume(lp.tracks[i])
                lp.on_state()
            else:
                lp.pause(i)
        elif act == "mute":
            lp.mute(i)
        elif act == "solo":
            lp.solo_track(i)
        elif act == "undo":
            lp.undo(i)
        elif act == "redo":
            lp.redo(i)
        elif act == "double":
            lp.double(i)
        elif act == "clear":
            lp.clear(i)
        elif act in ("vol-", "vol+"):
            lp.set_volume(i, lp.tracks[i].vol + (0.1 if act == "vol+" else -0.1))
        elif act in ("tr-", "tr+"):
            lp.transpose(i, 1 if act == "tr+" else -1)
        elif act in ("prev", "next"):
            s.loop_sel = (i + (1 if act == "next" else -1)) % 8
        elif act == "quant":
            lp.quantize(i, s.cfg["recorder"]["grid"])
            ui.toast("Cuantizada (solo pistas MIDI)")
        elif act == "kind":
            t = lp.tracks[i]
            if t.state != "empty":
                ui.toast("Solo se cambia con la pista vacía")
            else:
                lp.set_kind(i, "midi" if (t.kind or lp.default_kind) == "audio" else "audio")
    elif kind == "ls":
        if act != "clear_all":
            ui.confirm_clear = False
        if act == "kind":
            s.do("loop_kind")
        elif act == "input":
            ui.toast("Entrada: " + cycle_input(s))
        elif act == "bars":
            s.do("loop_bars")
        elif act == "count":
            s.do("loop_count_in")
        elif act == "quant":
            s.do("loop_quant")
        elif act == "bounce":
            s.do("loop_bounce")
        elif act == "stop":
            s.do("loop_stop_all")
        elif act == "metro":
            s.do("metro_toggle")
        elif act == "tap":
            s.do("tap_tempo")
        elif act == "clear_all":
            if getattr(ui, "confirm_clear", False):
                s.do("loop_clear_all")
                ui.confirm_clear = False
                ui.toast("Looper borrado")
            else:
                ui.confirm_clear = True
    s.cfg.save()
    ui.dirty = True


def draw_buttons(ui, d, widgets):
    U = ui.U
    for n, w in enumerate(widgets):
        sel = n == ui.cursor and ui.nav
        fill = (40, 90, 60) if w.get("on") else ((50, 70, 120) if sel else U.PANEL)
        d.rounded_rectangle(w["r"], 5, fill=fill, outline=U.BLUE if sel else None, width=2)
        d.text(((w["r"][0] + w["r"][2]) // 2, (w["r"][1] + w["r"][3]) // 2), U.fit(w["label"], 22),
               font=U.font(12, True), fill=U.TEXT, anchor="mm")


def draw_track(ui, d, info):
    from .ui_modes import STATE_TEXT
    s = ui.s
    t = s.looper.tracks[s.loop_sel]
    ui._header(d, f"Pista {s.loop_sel + 1} · {(t.kind or s.looper.default_kind).upper()} · {STATE_TEXT[t.state]}")
    draw_buttons(ui, d, track_widgets(s))


def draw_settings(ui, d, info):
    ui._header(d, "Ajustes del looper")
    draw_buttons(ui, d, settings_widgets(ui.s))
