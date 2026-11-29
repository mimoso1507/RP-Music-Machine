"""Reconocimiento sencillo de acordes (modo "fingered") para el modo Estilos."""

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# intervalos (semitonos sobre la tónica) -> sufijo
QUALITIES = [
    ((0, 4, 7), ""), ((0, 3, 7), "m"), ((0, 3, 6), "dim"), ((0, 4, 8), "aug"),
    ((0, 2, 7), "sus2"), ((0, 5, 7), "sus4"),
    ((0, 4, 7, 10), "7"), ((0, 4, 7, 11), "M7"), ((0, 3, 7, 10), "m7"),
    ((0, 3, 7, 11), "mM7"), ((0, 3, 6, 9), "dim7"), ((0, 3, 6, 10), "m7b5"),
    ((0, 4, 7, 9), "6"), ((0, 3, 7, 9), "m6"), ((0, 4, 7, 14), "add9"),
    ((0, 4, 7, 10, 14), "9"), ((0, 4, 7, 11, 14), "M9"), ((0, 3, 7, 10, 14), "m9"),
    ((0, 4, 7, 5 + 12), "add11"),
]


def detect_chord(notes):
    """Devuelve (tónica 0-11, sufijo, nombre) o None. Con 2 notas reconoce la quinta (C5)."""
    pcs = sorted({n % 12 for n in notes})
    if len(pcs) < 2:
        return None
    bass = min(notes) % 12
    best = None
    for root in pcs:
        ivs = tuple(sorted({(p - root) % 12 for p in pcs}))
        for shape, suffix in QUALITIES:
            shape12 = tuple(sorted({i % 12 for i in shape}))
            if ivs == shape12:
                # se prefiere la tónica que está en el bajo
                score = (root == bass, len(shape12))
                if best is None or score > best[0]:
                    best = (score, root, suffix)
    if best:
        _, root, suffix = best
        name = NAMES[root] + suffix
        if bass != root:
            name += "/" + NAMES[bass]
        return root, suffix, name
    if len(pcs) == 2 and (pcs[1] - pcs[0]) in (7, 5):
        root = pcs[0] if (pcs[1] - pcs[0]) == 7 else pcs[1]
        return root, "5", NAMES[root] + "5"
    return None


BLACK = {1, 3, 6, 8, 10}


def single_finger(notes):
    """Acordes con un dedo: una tecla = mayor; con una tecla negra más = menor;
    con una blanca más = séptima; con una blanca y una negra = menor séptima."""
    if not notes:
        return None
    ns = sorted(set(notes))
    root = ns[0] % 12
    others = [n for n in ns[1:] if n % 12 != root]
    black = any(n % 12 in BLACK for n in others)
    white = any(n % 12 not in BLACK for n in others)
    suffix = "" if not others else "m7" if (black and white) else "m" if black else "7"
    return root, suffix, NAMES[root] + suffix
