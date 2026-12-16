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
        assert "Esc" in app.v_status.get()
        # un clic semplice su una linea della griglia (senza trascinarla) toglie la selezione
        xl = int(round(float(app._t2x(np.array([b[3]]), w)[0])))
        assert app._beat_near(xl) is not None
        sel0 = app.sel
        app._wave_click(type("E", (), {"x": xl, "y": 10, "state": 0}))
        app._wave_release(type("E", (), {"x": xl, "y": 10, "state": 0}))
        assert app.sel is None
        # un trascinamento di pochi pixel resta un clic: nessuna selezione accidentale
        app._wave_click(type("E", (), {"x": xa, "y": 10}))
        app._wave_drag(type("E", (), {"x": xa + 4, "y": 10}))
        app._wave_release(type("E", (), {"x": xa + 4, "y": 10}))
        assert app.sel is None
        app._set_selection(*sel0)                          # di nuovo, per il taglio
        assert app.btn_undo.instate(["disabled"])          # niente da annullare
        app.cut_selection()
        _pump(root, lambda: t.cuts and app._active == 0)
        assert t.duration < d0 - 1.0 and t.plan is not None and app.sel is None
        assert "1 taglio" in app.v_cuts.get()
        # zona rossa tratteggiata (battuta oltre il limite): passandoci sopra si spiega
        t.plan.flagged_bars = [2]
        ww = app.wave.winfo_width()
        if app.v_synced.get():
            mid_t = (t.bar_time_synced(2) + t.bar_time_synced(3)) / 2
        else:
            mid_t = float(t.analysis.downbeats[2] + t.analysis.downbeats[3]) / 2
        xm = int(round(float(app._t2x(np.array([mid_t]), ww)[0])))
        assert app._flagged_bar_at(xm) == 2
        app._hover_limit(xm)
        assert "oltre il limite" in app.v_status.get() and "Battuta 3" in app.v_status.get()
        app._hover_limit(5)                                 # fuori dalla zona: il messaggio sparisce
        assert app.v_status.get() == ""
        t.plan.flagged_bars = []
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
        # il silenzio aggiunto non conta: il taglio parte dall'inizio della musica (0,35 s;
        # con la griglia dell'AI l'«1» è il primo colpo e il silenzio prima viene tolto)
        assert t.cuts[0][0] < 0.4 and t.cuts[0][1] > 0.1
        app._toggle_view()
        _pump(root, lambda: app._active == 0)
        # hot cue: tasto 1–8 o «◆ Cue», disegnati sulla forma d'onda, tasto destro per toglierli
        app.zoom_bars(at_start=True)
        root.update()
        app.cursor = float(t.analysis.beats[2]) + 0.03
        c0 = app.add_cue(0)
        c1 = app.add_cue()                         # primo posto libero
        assert c0["num"] == 0 and c1["num"] == 1 and abs(c0["t"] - t.analysis.beats[2]) < 0.025
        app.redraw()
        root.update()
        assert len(app.wave.find_withtag("cue")) >= 3
        xw = float(app._t2x(c0["t"], app.wave.winfo_width()))
        assert app._cue_at_x(xw)["num"] in (0, 1)
        # trascinando la bandierina il cue si sposta e si aggancia alla linea della griglia
        b = t.analysis.beats
        ww = app.wave.winfo_width()
        fy = app.px(22) + 3

        def ev(x, state=0):
            return type("E", (), {"x": int(round(x)), "y": fy, "state": state})
        xc = float(app._t2x(t.cue(0)["t"], ww))
        assert app._cue_hit(xc + 3, fy)[1] is True
        app._wave_click(ev(xc + 3))
        assert app._drag and app._drag.get("cue") == 0
        xt = float(app._t2x(b[5] + 0.02, ww))
        app._wave_drag(ev(xt))
        app._wave_release(ev(xt))
        assert abs(t.cue(0)["t"] - b[5]) < 0.025
        assert np.min(np.abs(t.grid_synced()[0] - t.cue_time(t.cue(0), True))) < 1e-4
        # con Alt resta dove lo si lascia
        alt = 0x20000 if sys.platform.startswith("win") else (
            0x0010 if sys.platform == "darwin" else 0x0008)
        xc = float(app._t2x(t.cue(0)["t"], ww))
        xt = float(app._t2x(b[6] + 0.07, ww))
        app._wave_click(ev(xc + 3))
        app._wave_drag(ev(xt))
        app._wave_release(ev(xt, alt))
        assert abs(t.cue(0)["t"] - app._x2t(int(round(xt)))) < 1e-6
        # clic sulla bandierina senza trascinare: il punto di ascolto va sul cue
        app.cursor = 0.0
        xc = float(app._t2x(t.cue(0)["t"], ww))
        app._wave_click(ev(xc + 3))
        app._wave_release(ev(xc + 3))
        assert abs(app.cursor - t.cue(0)["t"]) < 1e-6
        app.cue_color(0, 5)
        assert t.cue(0)["color"] == 5
        app.remove_cue(1)
        assert [c["num"] for c in t.cues] == [0]
        app._toggle_view()                         # anche nella vista Sincronizzato
        _pump(root, lambda: app._active == 0)
        app.redraw()
        root.update()
        assert app.wave.find_withtag("cue") or not (app.view[0] <= t.cue_time(t.cues[0], True) <= app.view[1])
        app._toggle_view()
        _pump(root, lambda: app._active == 0)
        t.remove_cue(0)
        # confronto A/B: cambiando vista durante l'ascolto si continua dallo stesso punto
        class FakePlayer:
            available, playing = True, False

            def __init__(self):
                self.started = []
                self.seeks = []

            def play(self, y, sr, start, prepared=False, click=None, click_gain=0.0):
                self.playing = True
                self.started.append(start)
                self.click, self.gain = click, click_gain

            def set_click_gain(self, g):
                self.gain = g
                return True

            def seek(self, pos):
                self.seeks.append(pos)
                return self.playing

            def stop(self):
                self.playing = False

            def position(self):
                return 4.0 if self.playing else None
        real_player, fp = app.player, FakePlayer()
        app.player = fp
        try:
            assert not app.v_synced.get()
            app.cursor = 4.0
            app.start_play()
            _pump(root, lambda: len(fp.started) == 1 and app._active == 0)
            app._toggle_view()
            _pump(root, lambda: len(fp.started) == 2 and app._active == 0, timeout=30)
            assert fp.playing and app.play_synced
            assert abs(fp.started[1] - app._map_time(t, 4.0, True)) < 0.01
            app._toggle_view()
            _pump(root, lambda: len(fp.started) == 3 and app._active == 0)
            assert not app.play_synced and abs(fp.started[2] - app._map_time(t, 4.0, False)) < 0.01
            # clic sulla forma d'onda durante l'ascolto: salto immediato, senza ripartire
            n0 = len(fp.started)
            ww = app.wave.winfo_width()
            app._wave_click(type("E", (), {"x": ww // 2 + 3, "y": app.wave.winfo_height() - 30,
                                           "state": 0}))
            app._wave_release(type("E", (), {"x": ww // 2 + 3, "y": app.wave.winfo_height() - 30,
                                             "state": 0}))
            assert fp.seeks and abs(fp.seeks[-1] - app.cursor) < 1e-9
            assert len(fp.started) == n0 and app._active == 0
            # di nuovo play dopo stop: l'audio è già pronto, parte subito (niente lavoro)
            app.stop_play()
            app.start_play()
            assert len(fp.started) == n0 + 1 and app._active == 0
            # metronomo: acceso, spento e volume cambiano al volo, senza ripartire
            assert fp.click is not None and len(fp.click) > 0 and fp.gain == 0.0
            app.v_metro.set(True)
            app._metro_changed()
            assert len(fp.started) == n0 + 1 and fp.gain == app.v_metro_vol.get() / 100
            app.v_metro_vol.set(150.0)
            app._metro_vol_changed()
            assert abs(fp.gain - 1.5) < 1e-9 and len(fp.started) == n0 + 1
            app.v_metro.set(False)
            app._metro_changed()
            assert fp.gain == 0.0 and len(fp.started) == n0 + 1
            # LED: acceso sul battito che si sente, rosso sul «1»
            times, down = app._led_grid
            k = int(np.argmax(down))
            fp.position = lambda: float(times[k]) + 0.02
            app._update_led()
            assert app._led_state == "down"
            fp.position = lambda: float(times[k]) + 0.3
            app._update_led()
            assert app._led_state is None
            app.stop_play()
        finally:
            app.player = real_player
        # la barra spaziatrice funziona anche dopo un clic su un pulsante
        app.btn_play.focus_set()
        root.update()
        assert app._typing() is False
        out = tmp_path / "prova_sync.wav"
        app._export([(t, str(out))])
        _pump(root, lambda: out.exists() and app._active == 0)
        assert (tmp_path / "BeatSync_rekordbox.xml").exists()
        # Engine DJ (beta): spenta di base; accendendola c'è l'avviso, con Annulla resta spenta
        assert app.v_enginedj.get() is False and t.settings.engine_dj is False
        answers, asked = [False, True], []

        def ask(title, msg, **k):
            asked.append(title)
            return answers.pop(0)
        monkeypatch.setattr(gui.messagebox, "askokcancel", ask)
        app.v_enginedj.set(True)
        app._engine_toggled()
        assert app.v_enginedj.get() is False and len(asked) == 1 and "BETA" in asked[0]
        app.v_enginedj.set(True)
        app._engine_toggled()
        assert app.v_enginedj.get() is True and len(asked) == 2
        _pump(root, lambda: t.settings.engine_dj is True)
        # «Aggiorna»: scrive per i brani esportati (qui Engine finto)
        from beatsync import engine_dj
        monkeypatch.setattr(engine_dj, "engine_running", lambda: False)
        monkeypatch.setattr(type(t), "engine_update", lambda self, path_out=None: "griglia scritta in Engine DJ (prova)")
        app.engine_update_all()
        _pump(root, lambda: app._active == 0)
        assert "Engine DJ" in app.log.get("1.0", "end")
        app.v_enginedj.set(False)
    finally:
        root.destroy()


@needs_display
def test_elastic_mode_disables_audio_controls(tmp_path, monkeypatch):
    """«Solo griglia elastica»: si spengono i comandi che cambiano l'audio (slider grigi) e
    si riaccendono togliendola; l'export è una copia identica dell'originale."""
    import synth
    from beatsync import gui
    from beatsync.wavtags import write_wav
    monkeypatch.setattr(gui.messagebox, "showinfo", lambda *a, **k: None)
    audio, sr, _ = synth.live(bars=10)
    src = tmp_path / "prova.wav"
    write_wav(str(src), audio, sr, bits=16)
    root = _tk()
    try:
        app = gui.App(root)
        app.add_paths([str(src)])
        _pump(root, lambda: app.tracks and app.tracks[0].plan is not None and app._active == 0)
        t = app.tracks[0]
        app._toggle_view()                                  # vista sincronizzata
        _pump(root, lambda: app._active == 0)
        assert app.v_synced.get() is True
        off = app._elastic_off
        scales = [w for w in off if isinstance(w, gui.ttk.Scale)]
        assert len(scales) >= 8                             # effetti ed equalizzatore
        assert all(not w.instate(["disabled"]) for w in off)
        assert app.cb_marks.instate(["disabled"])            # marcatori: solo con l'elastica
        app.v_elastic.set(True)
        _pump(root, lambda: t.settings.elastic is True and app._active == 0)
        assert all(w.instate(["disabled"]) for w in off)
        assert not app.cb_marks.instate(["disabled"])
        app.v_marks.set("ogni battito")
        _pump(root, lambda: t.settings.elastic_beats is True and app._active == 0)
        assert app.v_synced.get() is False                  # solo l'originale
        app._toggle_view()
        assert app.v_synced.get() is False
        # restano attivi: Engine DJ, «Battiti per battuta», cue, ascolto
        assert not app.cb_elastic.instate(["disabled"])
        assert not app.btn_play.instate(["disabled"])
        # slider spento grigio, riacceso torna al suo colore
        st = gui.ttk.Style(root)
        assert st.lookup("Horizontal.TScale", "background", ["disabled"]) == "#5a6272"
        assert st.lookup("Horizontal.TScale", "background") == "#ff8a3d"
        # tema scuro: comandi spenti scuri (niente pallini bianchi, menu non «accesi»)
        assert st.lookup("TRadiobutton", "indicatorbackground", ["disabled"]) == gui.C["btn_disabled"]
        assert st.lookup("TCheckbutton", "indicatorbackground", ["disabled"]) == gui.C["btn_disabled"]
        assert st.lookup("TCombobox", "foreground", ["disabled", "readonly"]) == gui.C["dim"]
        assert st.lookup("TCombobox", "foreground", ["readonly"]) == gui.C["fg"]
        out = tmp_path / "prova_griglia.wav"
        app._export([(t, str(out))])
        _pump(root, lambda: out.exists() and app._active == 0)
        assert out.read_bytes() == src.read_bytes()
        app.v_elastic.set(False)
        _pump(root, lambda: t.settings.elastic is False and app._active == 0)
        assert all(not w.instate(["disabled"]) for w in off)
    finally:
        root.destroy()
