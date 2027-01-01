"""Pantallas del Multipistas en la pantallita (320x240).

Inicio: arriba el proyecto, el BPM y el tiempo; en medio los 18 platos (6 × 3; 9 en 3 × 3 hasta la 0.35); abajo ▶/❚❚, ■, SOLO, MUTE y Más.
- Tocar un plato: queda esperando (rojo intermitente) y graba con la primera nota. Tocarlo otra vez: graba ya.
  Tocar el que graba: para y guarda.
- Dejar presionado un plato 2 segundos: sus opciones (tipo, instrumento, nombre, volumen, efecto, deshacer…).
- «Más»: proyecto, BPM, cuenta previa, clic, escuchar la voz, exportar.
"""
import os
import time

from . import hardware
from .multipistas import FX, FX_NAMES, N_PLATOS, NAMES

HOLD_S = 2.0
TOP, GRID_TOP, GRID_BOTTOM = 32, 50, 170
CTRL = (174, 202)
CONTROLS = (("mpc:play", "▶"), ("mpc:stop", "■"), ("mpc:solo", "SOLO"), ("mpc:mute", "MUTE"), ("mpc:mas", "Más ▸"))


COLS = 6                          # 0.36.0: 18 platos en 6 columnas × 3 filas


def plato_rect(i):
    c, r = i % COLS, i // COLS
    w, h = 320 // COLS, (GRID_BOTTOM - GRID_TOP) // 3
    return (c * w + 2, GRID_TOP + r * h + 1, c * w + w - 2, GRID_TOP + r * h + h - 2)


def cells():
    out = [(plato_rect(i), f"mp:{i}") for i in range(N_PLATOS)]
    out += [((k * 64 + 2, CTRL[0], k * 64 + 62, CTRL[1]), cid) for k, (cid, _) in enumerate(CONTROLS)]
    return out


def _mmss(s):
    s = int(max(0, s))
    return f"{s // 60}:{s % 60:02d}"


def _grid(cols, rows, top=34, bottom=202):
    w, h = 320 // cols, (bottom - top) // rows
    return [(c * w + 2, top + r * h + 2, c * w + w - 2, top + r * h + h - 2) for r in range(rows) for c in range(cols)]


def inst_name(s, p):
    if p.drums:
        return "Batería"
    try:
        lst = s.instruments(p.sf or s.cfg["channels"][0]["sf"])
    except Exception:
        lst = []
    for x in lst:
        if x["bank"] == p.bank and x["prog"] == p.prog:
            return x["name"]
    return f"{p.bank}:{p.prog}"


# --- inicio ---------------------------------------------------------------------------------------------
def draw_home(ui, d, info):
    U = ui.U
    v = info["multi"]
    mp = ui.s.multi
    blink = int(time.time() * 2) % 2 == 0
    # línea de arriba: proyecto, tiempo y BPM (o el aviso)
    if v["warning"]:
        d.text((6, TOP + 1), U.fit(v["warning"], 46), font=U.font(11, True), fill=U.AMBER)
    elif v["export"] and v["export"].startswith("Exportando"):
        d.text((6, TOP + 1), U.fit(v["export"], 46), font=U.font(11, True), fill=U.AMBER)
    else:
        d.text((6, TOP + 1), U.fit(v["project"] or "—", 20), font=U.font(12, True), fill=U.TEXT)
        d.text((200, TOP + 1), f"{_mmss(v['pos'])}/{_mmss(v['length'])}", font=U.font(12), fill=U.DIM, anchor="ra")
        d.text((314, TOP + 1), f"{v['bpm']:.0f} BPM", font=U.font(12, True), fill=U.GREEN, anchor="ra")
    if v["state"] in ("armed", "rec") and mp.want_kind(v["rec_i"]) == "voz":
        d.rectangle((6, TOP + 15, 6 + int(308 * min(1.0, v["level"])), TOP + 16), fill=U.GREEN)
    for i in range(N_PLATOS):
        p = v["platos"][i]
        r = plato_rect(i)
        rec = v["rec_i"] == i
        fill, outline = U.PANEL, None
        if rec and v["state"] == "rec":
            fill = (150, 25, 25)
        elif rec and v["state"] == "armed":
            fill = (150, 25, 25) if blink else U.PANEL
            outline = U.RED
        elif rec and v["state"] == "count":
            fill = (130, 90, 20)
        elif p["empty"]:
            fill = (24, 28, 38)
        if i == v["sel"] and outline is None:
            outline = U.BLUE
        d.rounded_rectangle(r, 5, fill=fill, outline=outline, width=2)
        dim = not p["audible"] and not p["empty"]
        d.text((r[0] + 4, r[1] + 3), f"{i + 1}" + (" " + U.fit(p["name"], 4) if p.get("name") else ""), font=U.font(11, True),
               fill=U.DIM if dim else U.TEXT)
        kind = (p["kind"] or p["want"]).upper()
        if rec and v["state"] == "rec":
            sub = "●" + _mmss(v["pos"])
        elif rec and v["state"] == "armed":
            sub = "nota" if kind == "MIDI" else "toca"
        elif rec and v["state"] == "count":
            sub = "cuenta"
        elif p["empty"]:
            sub = "vacío" if kind == "MIDI" else "voz"
        else:
            sub = ("↻" if p.get("loop") else "") + _mmss(p["length"])
        d.text((r[0] + 4, r[1] + 20), sub, font=U.font(10), fill=U.DIM if p["empty"] or dim else U.GREEN)
        if p["mute"]:
            d.text((r[2] - 3, r[1] + 3), "M", font=U.font(10, True), fill=U.RED, anchor="ra")
        if p["solo"]:
            d.text((r[2] - (13 if p["mute"] else 3), r[1] + 3), "S", font=U.font(10, True), fill=U.AMBER, anchor="ra")
    sel = v["platos"][v["sel"]]
    for k, (cid, lab) in enumerate(CONTROLS):
        r = (k * 64 + 2, CTRL[0], k * 64 + 62, CTRL[1])
        on = False
        if cid == "mpc:play":
            lab = "❚❚" if v["playing"] else "▶"
            on = v["playing"]
        elif cid == "mpc:solo":
            on = sel["solo"]
        elif cid == "mpc:mute":
            on = sel["mute"]
        d.rounded_rectangle(r, 5, fill=(40, 90, 60) if on else U.PANEL, outline=U.BLUE, width=1)
        d.text(((r[0] + r[2]) // 2, (r[1] + r[3]) // 2), lab, font=U.font(13, True), fill=U.TEXT, anchor="mm")


def tap_control(ui, arg):
    s = ui.s
    mp = s.multi
    if arg == "play":
        mp.play_pause()
    elif arg == "stop":
        mp.stop()
    elif arg in ("solo", "mute"):
        mp.toggle(mp.sel, arg)
    elif arg == "mas":
        ui.confirm_clear = False
        ui.open("mpmas")


# --- opciones del plato (dejar presionado 2 s) ---------------------------------------------------------------
def plato_widgets(s, ui):
    mp = s.multi
    i = mp.sel
    p = mp.platos[i]
    kind = mp.want_kind(i)
    if mp.rec_i == i and mp.state == "rec":
        main = "■ Parar y guardar"
    elif mp.rec_i == i and mp.state in ("armed", "count"):
        main = "● Grabar ya"
    else:
        main = "● Grabar"
    items = [
        ("mpp:rec", main, mp.rec_i == i),
        ("mpp:kind", "Tipo: " + kind.upper() + ("" if p.empty else " (fijo)"), False),
    ]
    if kind == "voz":
        items += [("mpp:fx", "Efecto: " + FX_NAMES.get(p.fx, p.fx), p.fx != "ninguno"),
                  ("mpp:input", "Micrófono ▸", False)]
    else:
        items += [("mpp:inst", "Instr: " + inst_name(s, p)[:12], False),
                  ("mpp:drums", "Batería: " + ("SÍ" if p.drums else "NO"), p.drums)]
    items += [
        ("mpp:name", "Nombre: " + (p.name or "—"), False),
        ("mpp:undo", "Deshacer toma", False),
        ("mpp:vol-", "Vol −", False),
        ("mpp:vol+", f"Vol + {int(p.vol * 100 / 127)}%", False),
        ("mpp:mute", "MUTE", p.mute),
        ("mpp:solo", "SOLO", p.solo),
        ("mpp:clear", "¿Seguro? Vaciar" if getattr(ui, "confirm_clear", False) else "Vaciar plato", False),
        ("mpp:next", f"Plato {(i + 1) % N_PLATOS + 1} ▸", False),
    ]
    return [dict(r=r, kind="button", id=cid, label=lab, on=on, nav=True) for r, (cid, lab, on) in zip(_grid(2, 6), items)]


def mic_name(s):
    dev = s.cfg["audio_in"].get("device") or ""
    cards = hardware.capture_cards()
    if not dev:
        return cards[0]["name"] if cards else "sin micrófono"
    for c in cards:
        if f"CARD={c['id']}," in dev:
            return c["name"]
    return dev


# --- Más: proyecto y opciones generales -------------------------------------------------------------------------
def more_widgets(s, ui):
    mp = s.multi
    items = [
        ("mpm:prev", "◂ Proyecto", False),
        ("mpm:next", "Proyecto ▸", False),
        ("mpm:new", "Proyecto nuevo", False),
        ("mpm:export", "Exportar todo", mp.export_state.startswith("Exportando")),
        ("mpm:bpm-", "BPM −", False),
        ("mpm:bpm+", f"BPM + ({mp.bpm:.0f})", False),
        ("mpm:count", f"Cuenta previa: {mp.count_in}", bool(mp.count_in)),
        ("mpm:click", "Clic: " + ("SÍ" if mp.click else "NO"), mp.click),
        ("mpm:monitor", "Escuchar voz: " + ("SÍ" if mp.monitor else "NO"), mp.monitor),
        ("mpm:input", "Mic: " + mic_name(s)[:12], False),
        ("mpm:undo", "Deshacer toma", False),
        ("mpm:stop", "■ Stop", False),
    ]
    return [dict(r=r, kind="button", id=cid, label=lab, on=on, nav=True) for r, (cid, lab, on) in zip(_grid(2, 6), items)]


# --- elegir instrumento -----------------------------------------------------------------------------------------
INST_ROWS = 6


def inst_items(s):
    mp = s.multi
    p = mp.platos[mp.sel]
    try:
        lst = s.instruments(p.sf or s.cfg["channels"][0]["sf"])
    except Exception:
        lst = []
    return [x for x in lst if (x["bank"] == 128) == p.drums] or lst


def inst_widgets(s, ui):
    items = inst_items(s)
    off = getattr(ui, "mp_inst_off", 0)
    ws = []
    for k in range(INST_ROWS):
        n = off + k
        if n >= len(items):
            break
        x = items[n]
        ws.append(dict(r=(2, 34 + k * 27, 246, 34 + k * 27 + 25), kind="button", id=f"mpi:{n}", nav=True,
                       label=f"{x['prog'] + 1:03d} {x['name']}"[:28], on=False))
    ws += [dict(r=(250, 34, 318, 88), kind="button", id="mpi:up", label="▲", nav=True, on=False),
           dict(r=(250, 92, 318, 146), kind="button", id="mpi:down", label="▼", nav=True, on=False),
           dict(r=(250, 150, 318, 196), kind="button", id="mpi:sf", label="SF ▸", nav=True, on=False)]
    return ws


def sf_names(s):
    d = s.sf_dir
    return sorted(f for f in os.listdir(d) if f.lower().endswith((".sf2", ".sf3"))) if os.path.isdir(d) else []


# --- tocar ---------------------------------------------------------------------------------------------------
def activate(ui, wid):
    s = ui.s
    mp = s.multi
    kind, _, act = wid.partition(":")
    i = mp.sel
    p = mp.platos[i]
    if act != "clear":
        ui.confirm_clear = False
    if kind == "mpp":
        if act == "rec":
            s.do(f"mp_{i + 1}")
        elif act == "kind":
            if not p.empty:
                ui.toast("El tipo se cambia con el plato vacío")
            else:
                mp.set_plato(i, kind="voz" if mp.want_kind(i) == "midi" else "midi")
                s.apply_router()
        elif act == "inst":
            ui.mp_inst_off = 0
            items = inst_items(s)
            for n, x in enumerate(items):
                if x["bank"] == p.bank and x["prog"] == p.prog:
                    ui.mp_inst_off = max(0, n - 2)
            ui.open("mpinst")
            return
        elif act == "drums":
            mp.set_plato(i, bank=0 if p.drums else 128, prog=0)
            s.apply_router()
        elif act == "fx":
            keys = list(FX)
            mp.set_plato(i, fx=keys[(keys.index(p.fx) + 1) % len(keys)] if p.fx in keys else "natural")
            ui.toast("Aplicando efecto…" if p.kind == "voz" else "Se aplica al grabar")
        elif act == "input":
            from . import ui_looper
            ui.toast("Micrófono: " + ui_looper.cycle_input(s))
        elif act == "name":
            cur = p.name if p.name in NAMES else ""
            nxt = NAMES[(NAMES.index(cur) + 1) % len(NAMES)] if cur else NAMES[0]
            if cur == NAMES[-1]:
                nxt = ""
            mp.set_plato(i, name=nxt)
        elif act == "undo":
            ui.toast("Toma anterior recuperada" if mp.undo(i) else "No hay nada que deshacer")
        elif act in ("vol-", "vol+"):
            mp.set_plato(i, vol=max(0, min(127, p.vol + (8 if act == "vol+" else -8))))
        elif act in ("mute", "solo"):
            mp.toggle(i, act)
        elif act == "clear":
            if getattr(ui, "confirm_clear", False):
                mp.clear_plato(i)
                ui.confirm_clear = False
                ui.toast(f"Plato {i + 1} vaciado (Deshacer lo recupera)")
            else:
                ui.confirm_clear = True
        elif act == "next":
            if not mp.active:
                mp.sel = (i + 1) % N_PLATOS
                mp.on_state()
    elif kind == "mpm":
        acts = {"prev": "mp_project_prev", "next": "mp_project_next", "new": "mp_new", "export": "mp_export",
                "bpm-": "mp_bpm_down", "bpm+": "mp_bpm_up", "count": "mp_count_in", "click": "mp_click",
                "monitor": "mp_monitor", "undo": "mp_undo", "stop": "mp_stop"}
        if act == "input":
            from . import ui_looper
            ui.toast("Micrófono: " + ui_looper.cycle_input(s))
        elif act in acts:
            s.do(acts[act])
    elif kind == "mpi":
        items = inst_items(s)
        off = getattr(ui, "mp_inst_off", 0)
        if act == "up":
            ui.mp_inst_off = max(0, off - INST_ROWS)
        elif act == "down":
            ui.mp_inst_off = min(max(0, len(items) - INST_ROWS), off + INST_ROWS)
        elif act == "sf":
            names = sf_names(s)
            if names:
                cur = p.sf or s.cfg["channels"][0]["sf"]
                nxt = names[(names.index(cur) + 1) % len(names)] if cur in names else names[0]
                mp.set_plato(i, sf=nxt)
                ui.mp_inst_off = 0
                ui.toast("SoundFont: " + nxt[:28])
        elif act.isdigit() and int(act) < len(items):
            x = items[int(act)]
            mp.set_plato(i, sf=p.sf or s.cfg["channels"][0]["sf"], bank=x["bank"], prog=x["prog"])
            s.apply_router()
            ui.toast(x["name"])
            ui.back_to("mpplato")
            return
    ui.dirty = True


# --- dibujar las subpantallas ---------------------------------------------------------------------------------
def _footer(ui, d, text):
    U = ui.U
    d.text((6, 206), U.fit(text, 50), font=U.font(11), fill=U.DIM)


def draw_plato(ui, d, info):
    from .ui_looper import draw_buttons
    mp = ui.s.multi
    p = mp.platos[mp.sel]
    ui._header(d, f"Plato {mp.sel + 1} · {p.label()}")
    draw_buttons(ui, d, plato_widgets(ui.s, ui))
    if p.empty:
        _footer(ui, d, "Vacío. Elige tipo e instrumento y toca ● Grabar.")
    else:
        _footer(ui, d, f"{(p.kind or '').upper()} · {_mmss(p.length)} · guardado en la microSD")


def draw_more(ui, d, info):
    from .ui_looper import draw_buttons
    mp = ui.s.multi
    ui._header(d, "Proyecto: " + (mp.project or "—")[:18])
    draw_buttons(ui, d, more_widgets(ui.s, ui))
    _footer(ui, d, mp.export_state or f"{len(mp.projects())} proyecto(s) · exportados en la web: Multipistas")


def draw_inst(ui, d, info):
    from .ui_looper import draw_buttons
    s = ui.s
    mp = s.multi
    p = mp.platos[mp.sel]
    ui._header(d, f"Instrumento · plato {mp.sel + 1}")
    ws = inst_widgets(s, ui)
    if not any(w["id"][4:].isdigit() for w in ws):
        d.text((124, 110), "Cargando instrumentos…" if s.audio_ok else "Sin sonido todavía", font=ui.U.font(12),
               fill=ui.U.DIM, anchor="mm")
    draw_buttons(ui, d, ws)
    _footer(ui, d, "SF: " + (p.sf or s.cfg["channels"][0]["sf"]))
