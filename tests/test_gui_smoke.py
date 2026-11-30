"""Apre la finestra di BeatSync, analizza ed esporta un brano (serve un display, es. xvfb-run)."""
import os
import sys
import time

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
tk = pytest.importorskip("tkinter")

needs_display = pytest.mark.skipif(
    sys.platform.startswith("linux") and not os.environ.get("DISPLAY"), reason="nessun display")


def _tk():
    """Crea la finestra; sui server Windows dei test Tk a volte non riesce a leggere
    i suoi file al primo colpo (antivirus): si riprova."""
    for i in range(4):
        try:
            return tk.Tk()
        except tk.TclError:
            if i == 3:
                raise
            time.sleep(2)


def _pump(root, until, timeout=90):
    t0 = time.time()
    while not until():
        root.update()
        time.sleep(0.02)
        if time.time() - t0 > timeout:
            raise TimeoutError
    root.update()


@needs_display
def test_window_analyze_export(tmp_path, monkeypatch):
    import synth
    from beatsync import gui
    from beatsync.wavtags import write_wav
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda *a, **k: None)
    monkeypatch.setattr(gui.messagebox, "showwarning", lambda *a, **k: None)
    audio, sr, _ = synth.live(bars=10)
    src = tmp_path / "prova.wav"
    write_wav(str(src), audio, sr, bits=16)

    root = _tk()
    try:
        app = gui.App(root)
        _pump(root, lambda: True)
        from beatsync import __version__
        assert root.title() == f"BeatSync {__version__} – Griglia e Sincronizzazione"
        # finestra «ⓘ Info»: testo, link a GitHub, firma; il link apre il browser
        opened = []
        import webbrowser
        monkeypatch.setattr(webbrowser, "open", lambda url, *a, **k: opened.append(url))
        w = app.show_about()
        _pump(root, lambda: True)
        texts = []

        def walk(x):
            for c in x.winfo_children():
                if isinstance(c, gui.tk.Label):
                    texts.append(c.cget("text"))
                walk(c)
        walk(w)
        joined = "\n".join(texts)
        assert f"BeatSync {__version__}" in joined and "Realizzato da AudioLab" in joined
        link = [c for c in w.winfo_children()[0].winfo_children()
                if isinstance(c, gui.tk.Label) and "github.com" in c.cget("text")][0]
        link.event_generate("<Button-1>")
        _pump(root, lambda: True)
        assert opened == ["https://github.com/paolopapinutto-rgb/BeatSync"]
        assert app.show_about() is w                      # una sola finestra alla volta
        w.destroy()
        app.add_paths([str(src)])
        _pump(root, lambda: app.tracks and app.tracks[0].plan is not None and app._active == 0)
        t = app.tracks[0]
        assert 118 <= t.plan.bpm_target <= 130
        app._toggle_view()                         # vista sincronizzata (anteprima)
        _pump(root, lambda: app._active == 0)
        # trascina un battito nella vista Originale
        app._toggle_view()
        _pump(root, lambda: app._active == 0)
        app.zoom_bars(at_start=True)
        root.update()
        w = app.wave.winfo_width()
        bx = float(app._t2x(t.analysis.beats[3:4], w)[0])
        ev = type("E", (), {"x": int(round(bx)), "y": 10})
        v = t.edit_version
        app._wave_click(ev)
        ev2 = type("E", (), {"x": int(round(bx)) + 8, "y": 10})
        app._wave_drag(ev2)
        app._wave_release(ev2)
        assert t.edit_version > v
        app.reset_beats()
        # seleziona trascinando tra due battiti e taglia (come in un editor audio)
        app.zoom_bars(at_start=True)
        root.update()
        b = t.analysis.beats
        xa = int(round(float(app._t2x(np.array([(b[1] + b[2]) / 2]), w)[0])))
        xb = int(round(float(app._t2x(np.array([(b[5] + b[6]) / 2]), w)[0])))
        d0 = t.duration
        app._wave_click(type("E", (), {"x": xa, "y": 10}))
        app._wave_drag(type("E", (), {"x": xb, "y": 10}))
        app._wave_release(type("E", (), {"x": xb, "y": 10}))
        assert app.sel and app.sel[1] - app.sel[0] > 1.0
        assert app.btn_undo.instate(["disabled"])          # niente da annullare
        app.cut_selection()
        _pump(root, lambda: t.cuts and app._active == 0)
        assert t.duration < d0 - 1.0 and t.plan is not None and app.sel is None
        assert "1 taglio" in app.v_cuts.get()
        assert app.btn_undo.instate(["!disabled"])         # «↶ Annulla» nella barra
        app.btn_undo.invoke()
        _pump(root, lambda: not t.cuts and app._active == 0)
        assert abs(t.duration - d0) < 1e-6
        assert app.btn_undo.instate(["disabled"])
        # e l'inizio, anche dalla vista Sincronizzato
        app._toggle_view()
        _pump(root, lambda: app._active == 0)
        app._set_selection(0.0, 1.0)
        app.cut_selection()
        _pump(root, lambda: t.cuts and app._active == 0)
        assert t.cuts[0][0] < 0.3 and t.cuts[0][1] > 0.1   # il silenzio aggiunto non conta
        app._toggle_view()
        _pump(root, lambda: app._active == 0)
        # la barra spaziatrice funziona anche dopo un clic su un pulsante
        app.btn_play.focus_set()
        root.update()
        assert app._typing() is False
        out = tmp_path / "prova_sync.wav"
        app._export([(t, str(out))])
        _pump(root, lambda: out.exists() and app._active == 0)
        assert (tmp_path / "BeatSync_rekordbox.xml").exists()
    finally:
        root.destroy()
