"""Dibujo de las pantallas de cada modo (320x240) y las celdas táctiles de la pantalla de inicio."""
from . import arp as arpmod
from .sampler import MODE_LABELS as PAD_MODES, N_PADS
from .styles import LABELS, QUANTIZE_LABELS

W = 320
CONTENT_TOP, CONTENT_BOTTOM = 32, 202

STATE_COLORS = {"empty": (60, 66, 84), "armed": (240, 200, 40), "rec": (235, 60, 60), "play": (60, 210, 110),
                "over": (240, 150, 40), "paused": (110, 120, 140)}
STATE_TEXT = {"empty": "—", "armed": "LISTO", "rec": "REC", "play": "PLAY", "over": "OVR", "paused": "PAUSA"}

WHITE_KEYS = [0, 2, 4, 5, 7, 9, 11]
BLACK_AT = {0: 1, 1: 3, 3: 6, 4: 8, 5: 10}        # índice de tecla blanca → nota negra a su derecha


def _u():
    from . import ui
    return ui


def cells(mode, ui):
    """Rectángulos táctiles de la pantalla de inicio: lista de (rect, id)."""
    out = []
    if mode == "sampler":
        for i in range(N_PADS):
            c, r = i % 4, i // 4
            out.append(((c * 80 + 2, CONTENT_TOP + 2 + r * 38, c * 80 + 78, CONTENT_TOP + 38 + r * 38), f"pad:{i}"))
    elif mode == "looper":
        for i in range(8):
            c, r = i % 4, i // 4
            out.append(((c * 80 + 2, CONTENT_TOP + 2 + r * 44, c * 80 + 78, CONTENT_TOP + 44 + r * 44), f"loop:{i}"))
        from . import ui_looper
        out += ui_looper.home_cells()
    elif mode == "styles":
        names = ["main_a", "main_b", "main_c", "main_d", "intro_a", "intro_b", "end_a", "end_b"]
        for k, n in enumerate(names):
            out.append(((k * 40 + 1, 150, k * 40 + 39, 180), "part:" + n))
        out.append(((0, 186, 160, 204), "screen:styles"))
        out.append(((160, 186, 320, 204), "screen:mixer"))
    elif mode == "synth":
        out.append(((0, 0, W, 28), "page"))
    return out


def _chip(d, x, y, text, on, U):
    w = 8 + 7 * len(text)
    d.rounded_rectangle((x, y, x + w, y + 16), 4, fill=(40, 90, 60) if on else U.PANEL)
    d.text((x + 4, y + 2), text, font=U.font(11, True), fill=U.TEXT if on else U.DIM)
    return x + w + 4


def draw_keyboard(d, held, x0=20, y0=120, octaves=5, first=36, U=None):
    ww, wh, bw, bh = 8, 56, 5, 34
    n_white = 7 * octaves
    for k in range(n_white):
        note = first + (k // 7) * 12 + WHITE_KEYS[k % 7]
        on = note in held
        d.rectangle((x0 + k * ww, y0, x0 + k * ww + ww - 1, y0 + wh), fill=(60, 200, 110) if on else (220, 222, 230))
    for k in range(n_white):
        if k % 7 in BLACK_AT:
            note = first + (k // 7) * 12 + BLACK_AT[k % 7]
            on = note in held
            d.rectangle((x0 + k * ww + ww - bw // 2, y0, x0 + k * ww + ww + bw // 2, y0 + bh),
                        fill=(30, 160, 80) if on else (20, 22, 30))


def draw_synth(ui, d, info):
    U = _u()
    if getattr(ui, "page", 0) == 1:
        d.text((10, 36), "Teclado", font=U.font(13, True), fill=U.TEXT)
        draw_keyboard(d, set(info.get("held", [])), x0=20, y0=54, U=U)
        d.text((10, 120), f"Voces: {info.get('voices', 0)}", font=U.font(13), fill=U.TEXT)
        d.text((120, 120), f"Dispositivos MIDI: {info['devices']}", font=U.font(13), fill=U.TEXT)
        sysi = info.get("system", {})
        d.text((10, 142), f"CPU {sysi.get('temp') or '—'}°C   carga {sysi.get('load') or '—'}", font=U.font(12), fill=U.DIM)
        d.text((10, 160), f"RAM libre {sysi.get('mem_free_mb') or '—'} MB   SD libre {sysi.get('disk_free_mb') or '—'} MB",
               font=U.font(12), fill=U.DIM)
        hint = "toca el título para volver"
        d.text((10, 178), (f"IP {sysi['ip']} · {hint}" if sysi.get("ip") else hint.capitalize())[:52],
               font=U.font(11), fill=U.DIM)
        return
    d.text((10, 34), U.fit(info["preset_name"], 24), font=U.font(18, True), fill=U.TEXT)
    d.text((10, 58), U.fit(info["instrument"], 34), font=U.font(14), fill=U.GREEN)
    d.text((10, 80), f"Transposición {info['transpose']:+d}", font=U.font(13), fill=U.DIM)
    d.text((200, 80), f"MIDI: {info['devices']}", font=U.font(13), fill=U.DIM)
    x = 10
    a = info["arp"]
    x = _chip(d, x, 100, "ARP " + arpmod.PATTERN_LABELS[a["pattern"]][:6] if a["on"] else "ARP", a["on"], U)
    x = _chip(d, x, 100, f"METRO {int(info['bpm'])}" if info["metro"] else "METRO", info["metro"], U)
    x = _chip(d, x, 100, "LAYER" if info["layer"] else "ZONA 1", info["layer"], U)
    _chip(d, x, 100, f"★{info['favs']}", info["favs"] > 0, U)
    for i, (k, t) in enumerate(U.FX):
        y = 124 + i * 19
        d.text((10, y), t, font=U.font(12), fill=U.DIM)
        ui._bar(d, 90, y + 3, 210, 10, info["fx"][k], U.BLUE)


def draw_styles(ui, d, info):
    U = _u()
    st = info["style"]
    d.text((10, 33), U.fit(st["name"], 30), font=U.font(13), fill=U.DIM)
    d.text((10, 48), f"{st['tempo']}", font=U.font(40, True), fill=U.TEXT)
    d.text((100, 66), "BPM", font=U.font(13), fill=U.DIM)
    d.text((10, 98), LABELS.get(st["section"], st["section"]), font=U.font(22, True),
           fill=U.GREEN if st["playing"] else U.DIM)
    if st["pending"]:
        d.text((130, 104), "→ " + LABELS.get(st["pending"], st["pending"]), font=U.font(14), fill=U.AMBER)
    d.text((190, 44), f"Tono {st['key']:+d}", font=U.font(15), fill=U.TEXT)
    if info.get("chord_only"):
        d.text((190, 62), st['chord'] or '—', font=U.font(30, True), fill=U.GREEN)
        d.text((190, 98), "solo acordes", font=U.font(11), fill=U.DIM)
    else:
        d.text((190, 66), f"Acorde {st['chord'] or '—'}", font=U.font(15), fill=U.TEXT)
        mode = "1 dedo" if info.get("chord_mode") == "single" else "completo"
        d.text((190, 88), f"({mode})", font=U.font(11), fill=U.DIM)
    if st["sync"]:
        d.text((10, 128), "SYNC START: toca un acorde", font=U.font(13), fill=U.AMBER)
    elif not st["loaded"]:
        d.text((10, 128), "Sin archivo .sty cargado (sin sonido)", font=U.font(12), fill=U.AMBER)
    d.text((10, 134 if not (st["sync"] or not st["loaded"]) else 146), "Cambios: " + QUANTIZE_LABELS[st["quantize"]],
           font=U.font(12), fill=U.DIM)
    for rect, cid in cells("styles", ui):
        if cid.startswith("part:"):
            part = cid[5:]
            avail = part in st["parts"] or not st["loaded"] and part in ("main_a", "main_b", "main_c", "intro_a", "intro_b", "end_a", "end_b")
            on = st["section"] == part
            near = st["pending"] == part
            fill = (50, 140, 80) if on else (120, 100, 30) if near else U.PANEL if avail else (20, 22, 30)
            d.rounded_rectangle(rect, 4, fill=fill)
            lab = part[0].upper() if part.startswith("main") else part.split("_")[0][:2].capitalize()
            lab = {"main_a": "A", "main_b": "B", "main_c": "C", "main_d": "D", "intro_a": "In A",
                   "intro_b": "In B", "end_a": "End A", "end_b": "End B"}[part]
            d.text(((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2), lab, font=U.font(11, True),
                   fill=U.TEXT if avail else (70, 74, 90), anchor="mm")
        elif cid == "screen:styles":
            d.rounded_rectangle(rect, 4, fill=U.PANEL)
            d.text(((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2), "Estilos ▸", font=U.font(11, True),
                   fill=U.TEXT, anchor="mm")
        elif cid == "screen:mixer":
            d.rounded_rectangle(rect, 4, fill=U.PANEL)
            d.text(((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2), "Mezcla ▸", font=U.font(11, True),
                   fill=U.TEXT, anchor="mm")


def draw_looper(ui, d, info):
    U = _u()
    lp = info["looper"]
    from . import ui_looper
    for rect, cid in ui_looper.home_cells():
        label = dict(ui_looper.HOME_BUTTONS)[cid]
        d.rounded_rectangle(rect, 5, fill=U.PANEL, outline=U.BLUE, width=1)
        d.text(((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2), label, font=U.font(11, True), fill=U.TEXT,
               anchor="mm")
    for rect, cid in cells("looper", ui):
        if not cid.startswith("loop:"):
            continue
        i = int(cid[5:])
        t = lp["tracks"][i]
        sel = i == info["loop_sel"]
        col = STATE_COLORS[t["state"]]
        d.rounded_rectangle(rect, 5, fill=U.PANEL, outline=U.BLUE if sel else col, width=2)
        d.text((rect[0] + 6, rect[1] + 3), f"{i + 1} " + (t["kind"] or "")[:5].upper(), font=U.font(11, True), fill=U.TEXT)
        d.text((rect[0] + 6, rect[1] + 17), STATE_TEXT[t["state"]] + (" ✕" if t["muted"] else ""),
               font=U.font(12, True), fill=col)
        v = t["vol"]
        d.rectangle((rect[0] + 6, rect[1] + 34, rect[0] + 6 + int(64 * min(1, v)), rect[1] + 37), fill=col)
    # onda de la pista elegida
    d.rectangle((2, 124, 318, 149), fill=(20, 24, 34))
    wave = ui.s.looper.waveform(info["loop_sel"], 316)
    if wave:
        for x, (lo, hi) in enumerate(wave):
            d.line((3 + x, 136 - int(hi * 11), 3 + x, 136 - int(lo * 11) + 1), fill=(90, 180, 255))
        pos = ui.s.looper.pos_of(ui.s.looper.tracks[info["loop_sel"]])
        d.line((3 + int(pos * 316), 124, 3 + int(pos * 316), 149), fill=U.AMBER)
    else:
        d.text((160, 136), "mantén presionada una pista = sus opciones", font=U.font(10),
               fill=U.DIM, anchor="mm")
    if lp["warning"]:
        d.text((6, 184), lp["warning"], font=U.font(12, True), fill=U.AMBER)
    else:
        d.text((6, 184), f"{lp['mem_mb']}/{lp['mem_max_mb']} MB · " +
               ("largo " + (f"{lp['loop_beats']:.0f} p" if lp["loop_beats"] else "libre")) +
               f" · cuenta {lp['count_in']} · entrada " + ("●" * min(6, int(lp["level"] * 6))),
               font=U.font(10), fill=U.DIM)


def draw_sampler(ui, d, info):
    U = _u()
    sp = info["sampler"]
    for rect, cid in cells("sampler", ui):
        i = int(cid[4:])
        p = sp["pads"][i]
        playing = i in sp["playing"]
        sel = i == info["pad_sel"]
        fill = (40, 130, 70) if playing else (34, 52, 90) if p["has"] else (28, 32, 44)
        d.rounded_rectangle(rect, 5, fill=fill, outline=U.BLUE if sel else None, width=2)
        d.text((rect[0] + 5, rect[1] + 3), str(i + 1), font=U.font(12, True), fill=U.TEXT)
        d.text((rect[0] + 20, rect[1] + 3), U.fit(p["name"], 8), font=U.font(11), fill=U.TEXT if p["has"] else U.DIM)
        d.text((rect[0] + 5, rect[1] + 20), PAD_MODES[p["mode"]] if p["has"] else "vacío", font=U.font(10), fill=U.DIM)
    d.rounded_rectangle((242, CONTENT_TOP + 2 + 2 * 38, 318, CONTENT_TOP + 38 + 2 * 38), 5, fill=(28, 32, 44))
    d.text((246, CONTENT_TOP + 6 + 76), U.fit(sp["kit"], 11), font=U.font(11, True), fill=U.GREEN)
    d.text((246, CONTENT_TOP + 22 + 76), "kit" + ("  …" if sp["busy"] else ""), font=U.font(10), fill=U.DIM)
    d.rectangle((2, 150, 318, 186), fill=(20, 24, 34))
    wave = ui.s.sampler.waveform(info["pad_sel"], 316)
    for x, (lo, hi) in enumerate(wave):
        d.line((3 + x, 168 - int(hi * 16), 3 + x, 168 - int(lo * 16) + 1), fill=(90, 180, 255))
    p = sp["pads"][info["pad_sel"]]
    d.text((4, 189), f"Pad {info['pad_sel'] + 1}: {p['secs']}s  nota {p['root']}  afin {p['tune']:+d}  grupo {p['group']}",
           font=U.font(10), fill=U.DIM)
    if sp["cap"] != "idle":
        d.text((250, 190), "ESPERANDO" if sp["cap"] == "armed" else "● GRABANDO", font=U.font(10, True),
               fill=U.AMBER if sp["cap"] == "armed" else U.RED)
        d.rectangle((250, 150, 250 + int(60 * min(1, sp["level"])), 154), fill=U.GREEN)
    elif sp["warning"]:
        d.text((200, 190), sp["warning"], font=U.font(10, True), fill=U.AMBER)


def draw_recorder(ui, d, info):
    U = _u()
    r = info["recorder"]
    if r["active"]:
        if r["state"] == "count":
            d.text((10, 36), "CUENTA PREVIA…", font=U.font(20, True), fill=U.AMBER)
        else:
            d.text((10, 36), "●  GRABANDO", font=U.font(20, True), fill=U.RED)
            s = int(r["elapsed"])
            d.text((200, 34), f"{s // 60:02d}:{s % 60:02d}", font=U.font(26, True), fill=U.TEXT)
    elif r["playing"]:
        d.text((10, 36), "▶  REPRODUCIENDO", font=U.font(20, True), fill=U.GREEN)
    else:
        d.text((10, 36), "Listo para grabar", font=U.font(18, True), fill=U.TEXT)
    d.text((10, 66), "Toma: " + U.fit(r["project"] or info["last_rec"] or "—", 30), font=U.font(12), fill=U.DIM)
    y = 84
    for i, t in enumerate(r["tracks"][:5]):
        d.text((10, y), f"{i + 1}. {U.fit(t['name'], 14)}", font=U.font(12), fill=U.DIM if t["muted"] else U.TEXT)
        d.text((150, y), f"{t['notes']} notas" + ("  ✕" if t["muted"] else ""), font=U.font(11), fill=U.DIM)
        y += 16
    chips = [("CUENTA %d" % r["count_in"], r["count_in"] > 0), ("CLIC", r["click"]),
             ("AUDIO", r["audio_in"]), ("INICIO " + r["quant"][:4].upper(), r["quant"] != "instant"),
             ("PUNCH", bool(r["punch"]))]
    x = 6
    for text, on in chips:
        x = _chip(d, x, 168, text, on, U)
    if r["audio_in"]:
        lv = r["level"]
        d.rectangle((6, 190, 6 + int(200 * min(1, lv)), 196), fill=U.RED if r["clip"] else U.GREEN)
        d.text((212, 188), "CLIP" if r["clip"] else "nivel", font=U.font(10, True), fill=U.RED if r["clip"] else U.DIM)
    if r["warning"]:
        d.text((230, 168), r["warning"], font=U.font(10, True), fill=U.AMBER)
    elif r["render"]:
        d.text((230, 188), "WAV: " + r["render"], font=U.font(10), fill=U.DIM)


DRAW = {"synth": draw_synth, "styles": draw_styles, "looper": draw_looper, "sampler": draw_sampler,
        "recorder": draw_recorder}
