"""Pantallita (0.21.0): temas de color, caja de ritmos, reproductor de música y vista de escenario."""
import os

from .drums import STEPS, VOICES

# Mismos 6 temas que la web (Ajustes → Aspecto): fondo, panel, texto, tenue, acento, verde
THEMES = {
    "azul": ((10, 12, 18), (28, 32, 44), (235, 238, 245), (130, 138, 155), (70, 140, 255), (60, 210, 110)),
    "noche": ((5, 6, 7), (13, 18, 16), (232, 255, 241), (143, 184, 160), (47, 160, 110), (90, 230, 140)),
    "atardecer": ((42, 15, 61), (26, 10, 40), (255, 242, 234), (214, 176, 196), (217, 138, 168), (255, 190, 90)),
    "bosque": ((14, 42, 31), (8, 22, 15), (239, 255, 245), (166, 205, 180), (127, 194, 154), (180, 230, 110)),
    "escenario": ((42, 7, 7), (21, 4, 4), (255, 241, 241), (214, 166, 166), (214, 90, 90), (255, 200, 80)),
    "claro": ((238, 241, 251), (255, 255, 255), (21, 26, 51), (90, 98, 133), (122, 134, 194), (30, 150, 80)),
}


def apply_theme(U, name):
    bg, panel, text, dim, blue, green = THEMES.get(name, THEMES["azul"])
    U.BG, U.PANEL, U.TEXT, U.DIM, U.BLUE, U.GREEN = bg, panel, text, dim, blue, green


# --- caja de ritmos -------------------------------------------------------------
GRID_X, GRID_Y, CELL_W, CELL_H = 50, 34, 16, 17


def drum_cell_rect(v, s):
    row = len(VOICES) - 1 - v                  # el bombo abajo
    x = GRID_X + s * CELL_W
    y = GRID_Y + row * CELL_H
    return (x + 1, y + 1, x + CELL_W - 1, y + CELL_H - 1)


DRUM_BUTTONS = [("drums:toggle", "▶/■"), ("drums:a", "A"), ("drums:b", "B"), ("drums:fill", "Relleno"),
                ("drums:tempo-", "−"), ("drums:tempo+", "+"), ("back", "Volver")]


def drum_button_rects():
    out, x = [], 2
    widths = [56, 34, 34, 62, 30, 30, 66]
    for (cid, lab), w in zip(DRUM_BUTTONS, widths):
        out.append(((x, 178, x + w - 2, 206), cid, lab))
        x += w
    return out


def draw_drums(ui, d, info):
    U = ui.U
    dv = ui.s.drums.view()
    ui._header(d, f"Caja de ritmos · {dv['pattern']}" + (f" → {dv['queued']}" if dv["queued"] else ""), info,
               right=f"{int(info['bpm'])} BPM")
    pat = dv["patterns"][dv["pattern"]]
    for v, (name, _) in enumerate(VOICES):
        row = len(VOICES) - 1 - v
        d.text((4, GRID_Y + row * CELL_H + 2), name[:7], font=U.font(9), fill=U.DIM)
        for s in range(STEPS):
            r = drum_cell_rect(v, s)
            val = pat[v][s]
            base = (44, 48, 64) if (s // 4) % 2 == 0 else (34, 38, 52)
            fill = U.GREEN if val == 2 else (40, 150, 90) if val == 1 else base
            if dv["playing"] and s == dv["step"]:
                fill = U.BLUE if not val else (240, 220, 80)
            d.rectangle(r, fill=fill)
    for rect, cid, lab in drum_button_rects():
        on = (cid == "drums:toggle" and dv["playing"]) or cid == "drums:" + dv["pattern"].lower()
        d.rounded_rectangle(rect, 4, fill=(50, 140, 80) if on else U.PANEL)
        d.text(((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2), lab, font=U.font(11, True), fill=U.TEXT,
               anchor="mm")
    d.text((4, 210), "Toca un paso: normal → acento → nada", font=U.font(10), fill=U.DIM)


def tap_drums(ui, x, y):
    s = ui.s
    d = s.drums
    for v in range(len(VOICES)):
        for st in range(STEPS):
            r = drum_cell_rect(v, st)
            if r[0] <= x < r[2] + 1 and r[1] <= y < r[3] + 1:
                d.toggle_cell(d.current, v, st)
                s.cfg.data["drums"].update(d.dump())
                s.cfg.save()
                return True
    for rect, cid, _ in drum_button_rects():
        if rect[0] <= x < rect[2] and rect[1] <= y < rect[3]:
            if cid == "back":
                ui.back()
            elif cid in ("drums:tempo-", "drums:tempo+"):
                s.transport.bpm = s.transport.bpm + (1 if cid.endswith("+") else -1)
                s.cfg.data["styles"]["tempo"] = round(s.transport.bpm)
            else:
                s.do("drums_" + cid.split(":")[1])
            return True
    return False


# --- reproductor ------------------------------------------------------------------
MUSIC_BUTTONS = [("music:prev", "◀◀"), ("music:toggle", "▶/❚❚"), ("music:next", "▶▶"), ("music:mode", "Modo"),
                 ("music:out", "Salida"), ("back", "Volver")]


def music_button_rects():
    return [((2 + k * 53, 178, 53 + k * 53, 206), cid, lab) for k, (cid, lab) in enumerate(MUSIC_BUTTONS)]


def music_items(ui):
    """Lista de la pantalla: carpetas y listas (nivel de arriba) o canciones de la carpeta abierta."""
    from . import player as pm
    p = ui.s.music
    if ui.music_folder is None:
        items = [("folder", f["folder"] or "(raíz)", f["folder"]) for f in pm.list_folders(p.root)]
        items += [("list", "♫ " + os.path.splitext(n)[0], n) for n in pm.list_playlists(p.root)]
        return items
    return [("song", os.path.splitext(n)[0], i) for i, n in enumerate(p.songs(ui.music_folder))]


def draw_music(ui, d, info):
    U = ui.U
    p = ui.s.music.view()
    out = ui.s.cfg["player"].get("output", "bt")
    ui._header(d, "Música" + (" · " + ui.music_folder if ui.music_folder else ""), info,
               right=("BT" if out == "bt" else "USB") + " · " + p["modes"][p["mode"]].split(" ")[0])
    items = music_items(ui)
    if not items:
        d.text((160, 100), "Sube música desde la web", font=U.font(13), fill=U.AMBER, anchor="mm")
    off = ui.music_offset
    for k in range(5):
        n = off + k
        if n >= len(items):
            break
        kind, label, _ = items[n]
        r = (2, 32 + k * 24, 318, 54 + k * 24)
        playing = kind == "song" and p["folder"] == ui.music_folder and p["index"] == n and p["playing"]
        d.rounded_rectangle(r, 4, fill=(40, 90, 60) if playing else U.PANEL)
        d.text((10, r[1] + 4), ("▸ " if kind == "folder" else "") + label[:36], font=U.font(13),
               fill=U.TEXT)
    if p["song"]:
        d.text((4, 158), ("❚❚ " if p["paused"] else "▶ " if p["playing"] else "■ ") + p["song"][:40],
               font=U.font(11), fill=U.GREEN if p["playing"] else U.DIM)
    for rect, cid, lab in music_button_rects():
        d.rounded_rectangle(rect, 4, fill=U.PANEL)
        d.text(((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2), lab, font=U.font(11, True), fill=U.TEXT,
               anchor="mm")
    d.text((4, 210), "Arriba/abajo: desliza · ‹ en el título: volver a carpetas", font=U.font(9), fill=U.DIM)


def tap_music(ui, x, y):
    from .player import MODES
    s = ui.s
    p = s.music
    if y < 28 and ui.music_folder is not None:
        ui.music_folder, ui.music_offset = None, 0
        return True
    if 32 <= y < 152:
        items = music_items(ui)
        n = ui.music_offset + (y - 32) // 24
        if n < len(items):
            kind, _, val = items[n]
            if kind == "folder":
                ui.music_folder, ui.music_offset = val, 0
            elif kind == "list":
                p.open_playlist(val)
                p.play()
            else:
                p.open_folder(ui.music_folder, val)
                s.cfg.data["player"]["folder"] = ui.music_folder
                p.play()
        return True
    if 152 <= y < 176:                           # franja: bajar la lista
        ui.music_offset = max(0, min(ui.music_offset + (5 if x > 160 else -5), max(0, len(music_items(ui)) - 5)))
        return True
    for rect, cid, _ in music_button_rects():
        if rect[0] <= x < rect[2] and rect[1] <= y < rect[3]:
            if cid == "back":
                ui.back()
            elif cid == "music:mode":
                keys = list(MODES)
                p.mode = keys[(keys.index(p.mode) + 1) % len(keys)]
                s.cfg.data["player"]["mode"] = p.mode
                ui.toast("Modo: " + MODES[p.mode])
            elif cid == "music:out":
                pc = s.cfg.data["player"]
                pc["output"] = "card" if pc.get("output", "bt") == "bt" else "bt"
                ui.toast("Salida: " + ("Bluetooth" if pc["output"] == "bt" else "tarjeta USB"))
            else:
                s.do("player_" + cid.split(":")[1])
            s.cfg.save()
            return True
    return False


# --- vista de escenario (cuando alguien usa la web) ----------------------------------------
def draw_stage(ui, d, info):
    U = ui.U
    s = ui.s
    ui._header(d, "Escenario", info, right="web conectada")
    st = info["style"]
    beat = int(s.transport.now_beat()) % 4 if s.transport.running else -1
    chord = st.get("chord") or s.chord_last or "—"
    d.text((160, 76), chord, font=U.font(48, True), fill=U.TEXT, anchor="mm")
    d.text((160, 116), f"{int(info['bpm'])} BPM", font=U.font(16), fill=U.DIM, anchor="mm")
    for k in range(4):
        cx = 100 + k * 40
        d.ellipse((cx - 10, 132, cx + 10, 152), fill=(U.GREEN if k else (235, 70, 70)) if k == beat else U.PANEL)
    line = []
    if st["playing"]:
        line.append("Estilo: " + st["name"][:14])
    if s.drums.playing:
        line.append(f"Ritmo {s.drums.current}")
    if s.music.playing:
        line.append("♫ " + s.music.current()[:16])
    d.text((160, 172), "   ".join(line) or "Listo", font=U.font(13), fill=U.GREEN if line else U.DIM, anchor="mm")
    d.text((160, 200), "Toca la pantalla para usarla aquí", font=U.font(10), fill=U.DIM, anchor="mm")
