"""0.36.0: Multipistas con las 30 teclas del panel (primero la orden, después el plato)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "midistudio"))

from midistudio import mp_teclas, multipistas as mpmod, panel30  # noqa: E402
from midistudio.transport import Transport  # noqa: E402
from test_midistudio import studio  # noqa: E402,F401
from test_multipistas import FakeSynth  # noqa: E402


def _prep(studio, monkeypatch, tmp_path):
    sent = []
    monkeypatch.setattr(studio.panel30, "present", lambda: True)
    monkeypatch.setattr(studio.panel30, "cc", lambda n, v: sent.append((n, v)) or True)
    studio.multi.root = str(tmp_path / "mp")
    studio.multi.open("Prueba")
    studio.cfg.data["modules"]["recorder"] = True
    studio.set_panel_mode("recorder", quiet=True)
    return sent


def tecla(studio, n, abajo=True):
    ev = {"type": "note_on" if abajo else "note_off", "ch": panel30.CH, "num": n - 1, "val": 100 if abajo else 0}
    assert studio.panel30.handle(ev)


def nota(studio, ch, n, on=True):
    studio.modes_midi({"type": "note_on" if on else "note_off", "ch": ch - 1, "num": n, "val": 100 if on else 0})


def pitidos(sent):
    time.sleep(0.05)                      # el pitido sale en un hilo
    return [v for n, v in sent if n == mp_teclas.CC_PITIDO]


def test_grabar_batería_del_canal_10_con_las_teclas(studio, monkeypatch, tmp_path):
    sent = _prep(studio, monkeypatch, tmp_path)
    mp = studio.multi
    assert studio.panel30.handle({"type": "cc", "ch": panel30.CH, "num": panel30.CC_CANAL, "val": 9})
    assert studio.panel30.canal == 10
    studio.mp_teclas.enviar_rol(force=True)
    assert sent[-1] == (mp_teclas.CC_ROL, 1)                 # las 18 de abajo son platos
    tecla(studio, 25)                                        # Grabar
    assert studio.mp_teclas.pend == "grabar" and studio.panel30.rec_state() == 4   # naranja: espera el plato
    tecla(studio, 1)                                         # plato 1
    assert mp.state == "armed" and mp.rec_i == 0
    assert (mp_teclas.CC_ROL, 2) in sent                     # ahora son el instrumento
    assert mp.platos[0].bank == 128 and mp.platos[0].src_ch == 10   # toma la batería del canal 10
    # el panel toca por el canal 10 directo a FluidSynth (router al plato); Python solo lo graba
    nota(studio, 10, 36)
    assert mp.state == "rec"
    nota(studio, 10, 36, on=False)
    sent.clear()
    tecla(studio, 30)                                        # grabando: Vaciar no hace nada ni pita
    assert studio.mp_teclas.pend is None
    tecla(studio, 25)                                        # Grabar otra vez: termina y guarda
    assert mp.state == "idle" and mp.platos[0].kind == "midi" and mp.platos[0].drums
    assert pitidos(sent) == [2]
    assert sent.count((mp_teclas.CC_ROL, 1)) >= 1            # vuelven a ser platos


def test_ordenes_con_plato_copiar_loop_sonido_y_vaciar(studio, monkeypatch, tmp_path):
    sent = _prep(studio, monkeypatch, tmp_path)
    mp = studio.multi
    p = mp.platos[0]
    p.kind, p.length, p.events = "midi", 2.0, [(0.0, bytes([0x90, 60, 100])), (1.0, bytes([0x80, 60, 0]))]
    tecla(studio, 28)                                        # Mute → plato 1
    tecla(studio, 1)
    assert mp.platos[0].mute
    tecla(studio, 28)                                        # Mute dos veces = cancelar
    tecla(studio, 28)
    assert studio.mp_teclas.pend is None
    tecla(studio, 22)                                        # Copiar → 1 → 2
    tecla(studio, 1)
    tecla(studio, 2)
    assert mp.platos[1].kind == "midi" and mp.platos[1].events == p.events
    sent.clear()
    tecla(studio, 22)                                        # copiar sobre un plato lleno: no pisa, 4 pitidos
    tecla(studio, 1)
    tecla(studio, 2)
    assert pitidos(sent)[-1] == 4
    tecla(studio, 21)                                        # Loop → plato 2
    tecla(studio, 2)
    assert mp.platos[1].loop and mp.sel == 1 and studio.panel30.rec_state() == 5
    tecla(studio, 23)                                        # Sonido → plato 3 → tecla 6 (bajo)
    tecla(studio, 3)
    tecla(studio, 6)
    assert (mp.platos[2].bank, mp.platos[2].prog) == (0, 33) and mp.platos[2].sound_set
    tecla(studio, 7)                                         # sin orden: solo se elige
    assert mp.sel == 6
    monkeypatch.setattr(mp_teclas, "VACIAR_SEG", 0.05)
    tecla(studio, 30)                                        # Vaciar: soltar antes de tiempo no cuenta
    tecla(studio, 30, abajo=False)
    time.sleep(0.1)
    assert studio.mp_teclas.pend is None
    tecla(studio, 30)
    time.sleep(0.15)
    assert studio.mp_teclas.pend == "vaciar"
    sent.clear()
    tecla(studio, 2)
    assert mp.platos[1].empty and pitidos(sent) == [mp_teclas.LARGO]
    # el botón METRÓNOMO del panel en Multipistas = Clic
    c = mp.click
    assert studio.panel30.handle({"type": "cc", "ch": panel30.CH, "num": panel30.CC_CLIC, "val": 127})
    assert mp.click != c


def test_canal_16_del_panel_no_suena_en_multipistas(studio, monkeypatch, tmp_path):
    _prep(studio, monkeypatch, tmp_path)
    assert (panel30.CH, 0) in studio.button_notes() and (panel30.CH, 29) in studio.button_notes()
    studio.set_panel_mode("synth", quiet=True)
    assert (panel30.CH, 0) not in studio.button_notes()


def test_teclas_remapeables():
    assert mp_teclas.teclas_validas([]) == mp_teclas.DEFAULT
    lst = mp_teclas.teclas_validas(["grabar", "nope"])
    assert lst[0] == "grabar" and lst[1] == "p2" and len(lst) == 30
    assert mp_teclas.DEFAULT[24] == "grabar" and mp_teclas.DEFAULT[21] == "copiar"


def test_loop_se_repite_hasta_el_final_de_la_cancion(tmp_path):
    mp = mpmod.Multipistas(str(tmp_path / "mp"), FakeSynth(), Transport(bpm=120))
    mp.open("L")
    assert len(mp.platos) == 18
    a, b = mp.platos[0], mp.platos[1]
    a.kind, a.length, a.events = "midi", 10.0, [(0.0, bytes([0x90, 40, 90])), (9.0, bytes([0x80, 40, 0]))]
    b.kind, b.length, b.loop = "midi", 2.0, True
    b.events = [(0.0, bytes([0x90, 36, 90])), (0.5, bytes([0x80, 36, 0]))]
    assert mp.length() == 10.0                       # el Loop no alarga la canción
    evs = mp._looped(b, mp.length())
    ons = [t for t, d in evs if d[0] == 0x90]
    assert ons == [0.0, 2.0, 4.0, 6.0, 8.0]
    assert mp.copy_plato(1, 2) and mp.platos[2].loop and not mp.copy_plato(0, 2)


def test_voz_empieza_al_tocar_otra_vez_su_cajita(studio, monkeypatch, tmp_path):
    """0.36.1: Grabar → cajita de voz la deja lista; tocar la misma cajita otra vez empieza a grabar."""
    _prep(studio, monkeypatch, tmp_path)
    mp = studio.multi
    mp.platos[4].want = "voz"
    monkeypatch.setattr(studio, "_ensure_capture", lambda: None)
    monkeypatch.setattr(mp, "arm", lambda i: setattr(mp, "state", "armed") or setattr(mp, "rec_i", i) or True)
    called = []
    monkeypatch.setattr(mp, "record_now", lambda: called.append(True))
    tecla(studio, 25)
    tecla(studio, 5)
    assert mp.state == "armed" and studio.mp_teclas.rol() == 1     # las de abajo siguen siendo cajitas
    tecla(studio, 5)
    assert called


def test_tap_tempo_del_panel(studio, monkeypatch, tmp_path):
    """0.37.0: CONFIG + METRÓNOMO (CC 108) cuatro veces pone el tempo general, también el de la canción."""
    import midistudio.modes as modes_mod
    sent = _prep(studio, monkeypatch, tmp_path)
    studio.multi.set_bpm(90)
    studio.style.set_tempo(100)
    clock = [100.0]
    monkeypatch.setattr(modes_mod.time, "monotonic", lambda: clock[0])
    ev = {"type": "cc", "ch": panel30.CH, "num": panel30.CC_TAP, "val": 127}
    for _ in range(3):
        assert studio.panel30.handle(ev)
        clock[0] += 0.5
    assert studio.style.tempo == 100 and studio.multi.bpm == 90          # con 3 golpes todavía no
    assert studio.panel30.handle(ev)                                     # cuarto golpe: cada 0,5 s = 120 BPM
    assert studio.style.tempo == 120 and studio.multi.bpm == 120 and studio.transport.bpm == 120
    assert pitidos(sent)[-1] == 2


def test_tocar_todo_empieza_a_grabar_con_la_cajita_lista(studio, monkeypatch, tmp_path):
    """0.39.0: con la cajita lista, Tocar todo (tecla 20) empieza a grabar y a sonar lo grabado sin tocar una nota,
    con un compás de cuenta si en la web no elegiste otra."""
    _prep(studio, monkeypatch, tmp_path)
    mp = studio.multi
    vistos = []
    monkeypatch.setattr(mp, "record_now", lambda: vistos.append(mp.count_in))
    tecla(studio, 25)
    tecla(studio, 2)
    assert mp.state == "armed"
    tecla(studio, 20)
    assert vistos == [1] and mp.count_in == 0               # cuenta de 1 compás, tu ajuste queda igual
    mp.count_in = 2
    tecla(studio, 20)
    assert vistos[-1] == 2
