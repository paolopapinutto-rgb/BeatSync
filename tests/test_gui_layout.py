"""Finestra ridimensionabile e memoria delle analisi dalla finestra (serve un display, es. xvfb-run).

- a ogni misura (minima, 800x600, 1024x700, 1360x840) tutti i pulsanti della barra e
  tutti i controlli delle schede devono essere dentro la finestra (le schede possono
  scorrere: si controlla che ogni controllo si possa raggiungere);
- apri cartella → analisi → effetti con EQ → play/pausa → esporta;
- riaprendo la stessa cartella non si rianalizza e tornano le impostazioni.

Con BEATSYNC_SHOTS=cartella salva anche gli screenshot di ogni misura.
"""
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
tk = pytest.importorskip("tkinter")
from tkinter import ttk  # noqa: E402

needs_display = pytest.mark.skipif(
    sys.platform.startswith("linux") and not os.environ.get("DISPLAY"), reason="nessun display")

CONTROLS = (ttk.Button, ttk.Checkbutton, ttk.Radiobutton, ttk.Scale, ttk.Combobox,
            ttk.Spinbox)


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


def _pump(root, until=lambda: True, timeout=120, at_least=0.0):
    t0 = time.time()
    while not until() or time.time() - t0 < at_least:
        root.update()
        time.sleep(0.02)
        if time.time() - t0 > timeout:
            raise TimeoutError
    root.update()


def _box(w):
    x, y = w.winfo_rootx(), w.winfo_rooty()
    return x, y, x + w.winfo_width(), y + w.winfo_height()


def _inside(w, box, tol=1):
    x0, y0, x1, y1 = _box(w)
    return (w.winfo_ismapped() and w.winfo_viewable() and w.winfo_width() > 2
            and w.winfo_height() > 2 and x0 >= box[0] - tol and y0 >= box[1] - tol
            and x1 <= box[2] + tol and y1 <= box[3] + tol)


def _why(w):
    return (f"{_box(w)} mapped={w.winfo_ismapped()} viewable={w.winfo_viewable()} "
            f"{w.winfo_width()}x{w.winfo_height()}")


def _controls(w):
    out = []
    for c in w.winfo_children():
        if isinstance(c, CONTROLS):
            out.append(c)
        out += _controls(c)
    return out


def _name(w):
    try:
        return f"{w.winfo_class()} «{w.cget('text')}»"
    except tk.TclError:
        return w.winfo_class()


class FakePlayer:
    available = True

    def __init__(self):
        self.playing = False
        self.started = []
        self._pos = None

    def set_click_gain(self, g):
        return True

    def play(self, y, sr, start=0.0, prepared=False, click=None, click_gain=0.0):
        self.playing, self._pos = True, start + 1.25
        self.started.append((len(y), sr, start))

    def seek(self, pos):
        if self.playing:
            self._pos = pos
        return self.playing

    def stop(self):
        self.playing = False

    def position(self):
        return self._pos if self.playing else None


def _grab(box):
    """Immagine di una zona dello schermo (None se non si può catturare)."""
    try:
        from PIL import ImageGrab
        return ImageGrab.grab(bbox=box)
    except Exception:  # noqa: BLE001
        return None


def _grab_in_window(root, box):
    """Zona `box` (coordinate dello schermo) ritagliata da uno screenshot della finestra
    intera: sul Mac la cattura di una zona piccola non è affidabile."""
    wb = _box(root)
    img = _grab(wb)
    if img is None:
        return None
    k = img.width / max(1, root.winfo_width())          # schermi Retina: pixel doppi
    return img.crop(tuple(int(round((v - o) * k)) for v, o in
                          zip(box, (wb[0], wb[1], wb[0], wb[1]))))


def _looks_empty(img):
    """True se la zona è di un solo colore (niente disegnato)."""
    from PIL import ImageStat
    g = img.convert("L")
    return max(ImageStat.Stat(g).stddev) < 4.0


def _shot(root, name):
    d = os.environ.get("BEATSYNC_SHOTS")
    if not d:
        return
    try:
        from PIL import ImageGrab
        os.makedirs(d, exist_ok=True)
        root.update()
        ImageGrab.grab(bbox=_box(root)).save(os.path.join(d, name))
    except Exception as e:  # noqa: BLE001  lo screenshot è solo un aiuto
        print("screenshot non riuscito:", e)


def _make_folder(path, n=2):
    import synth
    from beatsync.wavtags import write_wav
    path.mkdir()
    for i in range(n):
        audio, sr, _ = synth.live(bars=10, seed=i + 1)
        write_wav(str(path / f"Brano di prova numero {i + 1}.wav"), audio, sr, bits=16)
    return path


@pytest.fixture()
def env(tmp_path, monkeypatch):
    from beatsync import gui, session
    monkeypatch.setenv("BEATSYNC_NO_UPDATE", "1")
    from beatsync import memoria
    monkeypatch.setattr(memoria, "fallback_dir", lambda: str(tmp_path / "cache"))
    monkeypatch.delenv("BEATSYNC_NO_MEMORY", raising=False)
    for f in ("showinfo", "showwarning", "showerror"):
        monkeypatch.setattr(gui.messagebox, f, lambda *a, **k: None)
    monkeypatch.setattr(gui.messagebox, "askyesno", lambda *a, **k: True)
    n = {"analyze": 0}
    real = session.analyze

    def counting(*a, **k):
        n["analyze"] += 1
        return real(*a, **k)
    monkeypatch.setattr(session, "analyze", counting)
    return gui, n


def _new_app(gui):
    root = _tk()
    app = gui.App(root)
    app.player = FakePlayer()
    _pump(root)
    return root, app


def _open_folder(app, root, folder, monkeypatch, gui):
    monkeypatch.setattr(gui.filedialog, "askdirectory", lambda **k: str(folder))
    app.open_folder()
    _pump(root, lambda: app.tracks and all(t.plan is not None for t in app.tracks)
          and app._active == 0)


def _check_layout(root, app, label):
    problems = []
    win = _box(root)
    for w, _before, sep in app.toolbar.items:
        if sep or getattr(w, "_flow_hidden", False):
            continue
        targets = [w] + [c for c in _controls(w)]
        for c in targets:
            if isinstance(c, CONTROLS + (ttk.Frame,)) and not _inside(c, win):
                problems.append(f"{label}: barra, {_name(c)} fuori dalla finestra {_why(c)} "
                                f"(finestra {win})")
    for wdg, what in ((app.wave, "forma d'onda"), (app.sc, "stretch per battuta"),
                      (app.log, "registro"), (app.lst, "lista brani"), (app.ov, "panoramica")):
        if not _inside(wdg, win):
            problems.append(f"{label}: {what} fuori dalla finestra {_box(wdg)}")
    if app.wave.winfo_height() < 40:
        problems.append(f"{label}: forma d'onda troppo bassa ({app.wave.winfo_height()} px)")
    for i, tab in enumerate(app.tabs):
        app.nb.select(i)
        _pump(root, at_least=0.3)
        view = _box(tab.view)
        if tab.needs_scroll:
            problems.append(f"{label}: la scheda {i} non sta intera nella finestra "
                            f"({tab.inner.winfo_reqheight()} px di contenuto, "
                            f"{tab.view.winfo_height()} px a disposizione)")
        img = _grab_in_window(root, view)
        if img is not None and _looks_empty(img):
            problems.append(f"{label}: la scheda {i} sembra vuota (niente disegnato) "
                            f"zona {view}, finestra {_box(root)}")
            d = os.environ.get("BEATSYNC_SHOTS")
            if d:
                img.save(os.path.join(d, f"vuota_{label}_{i}.png"))
        for c in _controls(tab.inner):
            if not (_inside(c, view, tol=2) and _inside(c, win)):
                problems.append(f"{label}: scheda {i}, {_name(c)} non raggiungibile "
                                f"{_why(c)} (vista {view}, finestra {win})")
    app.nb.select(0)
    _pump(root)
    return problems


@needs_display
def test_window_resizable_everything_visible(tmp_path, monkeypatch, env):
    gui, _n = env
    folder = _make_folder(tmp_path / "musica", n=1)
    root, app = _new_app(gui)
    try:
        assert root.resizable() == (True, True)
        _open_folder(app, root, folder, monkeypatch, gui)
        app._show_update("v9.9", "https://example.invalid")      # anche il pulsante aggiornamento
        _pump(root, lambda: "min_h_corretta" in app.size_info or app._refine_tries >= 50,
              timeout=10, at_least=0.5)
        mw, mh = root.minsize()
        print("misura minima", mw, mh, app.size_info)
        # misure "logiche": con lo schermo ingrandito (125%, 150%) tutto scala insieme
        assert mw <= app.px(800) and mh <= app.px(600), "la misura minima deve permettere 800x600"
        problems = []
        try:
            root.state("normal")            # su schermi piccoli Windows la apre massimizzata
        except tk.TclError:
            pass
        # solo le misure che stanno nello schermo (i server dei test hanno schermi
        # piccoli, 1024x768: le misure grandi le prova Linux con lo schermo virtuale)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        sizes = [(mw, mh)] + [(app.px(a), app.px(b)) for a, b in
                              [(800, 600), (1024, 700), (1360, 840)]]
        sizes = [(w, h) for w, h in sizes if w <= sw and h <= sh - 90]
        assert sizes, f"schermo troppo piccolo per il test: {sw}x{sh}"
        print("schermo", sw, sh, "misure provate", sizes)
        for w, h in sizes:
            root.geometry(f"{w}x{h}+0+0")
            _pump(root, at_least=0.4)
            assert abs(root.winfo_width() - w) <= 2 and abs(root.winfo_height() - h) <= 2
            names = ("griglia", "correzioni", "effetti", "export", "analisi")
            for i, nm in enumerate(names):
                if i in (0, 2) or (w, h) == (mw, mh):     # tutte le schede alla misura minima
                    app.nb.select(i)
                    _pump(root, at_least=0.2)
                    _shot(root, f"finestra_{w}x{h}_{nm}.png")
            app.nb.select(0)
            _pump(root, at_least=0.2)
            problems += _check_layout(root, app, f"{w}x{h}")
        assert not problems, "\n".join(problems)
        # più piccola della misura minima non si può
        root.geometry("400x300+0+0")
        _pump(root, at_least=0.3)
        assert root.winfo_width() >= mw - 2 and root.winfo_height() >= mh - 2
    finally:
        root.destroy()


@needs_display
def test_folder_effects_play_export_and_memory(tmp_path, monkeypatch, env):
    gui, n = env
    folder = _make_folder(tmp_path / "musica", n=2)
    root, app = _new_app(gui)
    try:
        _open_folder(app, root, folder, monkeypatch, gui)
        assert len(app.tracks) == 2 and n["analyze"] == 2
        t = app.tracks[0]
        app.select(t)
        _pump(root)
        # effetti: generale + EQ, stereo spento
        app.v_fx.set(True)
        app.v_width_on.set(False)
        app.v_eq_on.set(True)
        app.v_eq[2].set(4.2)                # passi di 0,5 dB → 4,0
        app.v_eq[4].set(-2.6)               # → −2,5
        app.v_comp_on.set(True)
        app.v_comp.set(40.0)
        app.v_norm.set(True)
        _pump(root, lambda: t.settings.fx_eq_on and app._settings_after is None, at_least=0.6)
        assert t.settings.fx_enabled and not t.settings.fx_width_on and t.settings.fx_warmth_on
        assert t.settings.fx_eq == (0.0, 0.0, 4.0, 0.0, -2.5)
        assert t.settings.fx_comp_on and t.settings.fx_comp == 0.4 and t.settings.normalize
        assert app.v_eq_lbl[2].get() == "+4,0 dB" and app.v_eq_lbl[4].get() == "-2,5 dB"
        assert n["analyze"] == 2, "cambiare gli effetti non deve rianalizzare"
        mem = json.loads((folder / ".beatsync_memoria.json").read_text("utf-8"))
        assert mem["brani"][t.name]["impostazioni"]["fx_eq"] == [0.0, 0.0, 4.0, 0.0, -2.5]
        # play / pausa (motore audio finto): la pausa ricorda la posizione
        app.toggle_play()
        _pump(root, lambda: app.player.playing and app._active == 0)
        assert app.btn_play.cget("text").startswith("■")
        app.toggle_play()
        _pump(root)
        assert not app.player.playing and abs(app.cursor - 1.25) < 1e-6
        app.toggle_play()
        _pump(root, lambda: app.player.playing and app._active == 0)
        assert abs(app.player.started[-1][2] - 1.25) < 1e-6
        app.toggle_play()
        # Azzera EQ
        app.reset_eq()
        _pump(root, lambda: app._settings_after is None, at_least=0.6)
        assert t.settings.fx_eq == (0.0,) * 5
        app.v_eq[0].set(3.0)
        _pump(root, lambda: app._settings_after is None, at_least=0.6)
        # esporta con effetti attivi
        out = tmp_path / "out" / "brano_sync.wav"
        out.parent.mkdir()
        app._export([(t, str(out))])
        _pump(root, lambda: out.exists() and app._active == 0)
        rep = json.loads((tmp_path / "out" / "brano_sync_report.json").read_text("utf-8"))
        assert rep["effetti"]["equalizzazione_db"]["Bassi 80 Hz"] == 3.0
        assert rep["effetti"]["ampiezza_stereo_pct"] is None
        assert rep["effetti"]["compressore_pct"] == 40
        # volume finale: di base −14 LUFS (il picco resta sotto −0,3 dB)
        assert rep["effetti"]["volume_finale_a_meno_0_3_db"] is False
        assert rep["effetti"]["volume_finale_lufs"]["lufs_obiettivo"] == -14.0
        # sposta un battito: la correzione va in memoria
        t.move_beat(4, float(t.analysis.beats[4]) + 0.015)
        moved = float(t.analysis.beats[4])
    finally:
        root.destroy()

    # ------------------------------------------- riapertura: niente nuova analisi
    root, app = _new_app(gui)
    try:
        _open_folder(app, root, folder, monkeypatch, gui)
        assert n["analyze"] == 2, "riaprendo la cartella i brani non vanno rianalizzati"
        assert all(x.from_memory for x in app.tracks)
        t = next(x for x in app.tracks if x.name.endswith("1.wav"))
        app.select(t)
        _pump(root)
        assert t.settings.fx_eq == (3.0, 0.0, 0.0, 0.0, 0.0) and t.settings.fx_enabled
        assert abs(float(t.analysis.beats[4]) - moved) < 1e-9 and t.beats_edited
        assert app.v_fx.get() and app.v_eq_on.get() and not app.v_width_on.get()
        assert abs(app.v_eq[0].get() - 3.0) < 1e-9
        log = app.log.get("1.0", "end")
        assert "dalla memoria" in log
    finally:
        root.destroy()


@needs_display
def test_general_settings_remembered(tmp_path, monkeypatch, env):
    gui, _n = env
    root, app = _new_app(gui)
    try:
        assert app.v_format.get() == "WAV"
        app.v_format.set("FLAC")
        app.v_maxs.set("6")
        _pump(root, lambda: app.defaults.out_format == "flac" and app._settings_after is None,
              at_least=0.6)
    finally:
        app._quit()                 # chiudendo si salvano
    root, app = _new_app(gui)
    try:
        assert app.defaults.out_format == "flac" and app.defaults.max_stretch == 6.0
        assert app.v_format.get() == "FLAC" and app.v_maxs.get() == "6"
    finally:
        root.destroy()


@needs_display
def test_theme_toggle_light_win98(tmp_path, monkeypatch, env):
    gui, _n = env
    folder = _make_folder(tmp_path / "musica", n=1)
    root, app = _new_app(gui)
    try:
        assert app.theme == "scuro"                       # di partenza: scuro
        _open_folder(app, root, folder, monkeypatch, gui)
        app.toggle_theme()
        _pump(root, at_least=0.4)
        assert app.theme == "chiaro" and gui.C["canvas"] == "#ffffff"
        assert app.wave.cget("bg") == "#ffffff" and app.lst.cget("bg") == "#ffffff"
        assert str(ttk.Style(root).lookup("TButton", "background")) == "#c0c0c0"
        # comandi spenti: nel chiaro tornano i colori di serie di Tk (non quelli scuri)
        assert str(ttk.Style(root).lookup("TRadiobutton", "indicatorbackground",
                                          ["disabled"])) != gui.THEMES["scuro"]["btn_disabled"]
        mw, mh = root.minsize()
        try:
            root.state("normal")
        except tk.TclError:
            pass
        root.geometry(f"{mw}x{mh}+0+0")
        _pump(root, at_least=0.5)
        problems = _check_layout(root, app, f"chiaro {mw}x{mh}")
        assert not problems, "\n".join(problems)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = min(app.px(1024), sw), min(app.px(700), sh - 90)
        root.geometry(f"{w}x{h}+0+0")
        for i, nm in ((0, "griglia"), (2, "effetti")):
            app.nb.select(i)
            _pump(root, at_least=0.4)
            _shot(root, f"tema_chiaro_{nm}.png")
    finally:
        app._quit()
    # la scelta resta
    root, app = _new_app(gui)
    try:
        assert app.theme == "chiaro" and app.wave.cget("bg") == "#ffffff"
        app.toggle_theme()
        _pump(root)
        assert app.theme == "scuro" and app.wave.cget("bg") == gui.THEMES["scuro"]["canvas"]
        # slider visibili nel tema scuro: cursore arancio, barra più chiara del pannello
        from tkinter import ttk as _ttk
        st = _ttk.Style(root)
        assert st.lookup("Horizontal.TScale", "background") == "#ff8a3d"
        assert st.lookup("Horizontal.TScale", "troughcolor") == "#3a4150"
        assert st.lookup("Horizontal.TScale", "background", ["pressed"]) == "#ffb37a"
    finally:
        app._quit()


@needs_display
def test_english_interface(tmp_path, monkeypatch, env):
    """Interfaccia in inglese (scelta nella finestra Info): nessun testo italiano rimasto."""
    from beatsync import config, i18n
    gui, _n = env
    config.save_value("lingua", "en")
    folder = _make_folder(tmp_path / "music", n=1)
    i18n.misses.clear()
    root, app = _new_app(gui)
    try:
        assert i18n.LANG == "en"
        _open_folder(app, root, folder, monkeypatch, gui)
        t = app.tracks[0]
        texts = []

        def walk(w):
            try:
                texts.append(str(w.cget("text")))
            except tk.TclError:
                pass
            for c in w.winfo_children():
                walk(c)
        for i in range(5):
            app.nb.select(i)
            _pump(root, at_least=0.2)
        app._toggle_view()
        _pump(root, lambda: app._active == 0)
        app.cursor = float(t.analysis.beats[2])
        app.add_cue(0)
        app.remove_cue(0)
        app.cut_selection()                          # niente selezione: avviso nella barra
        app.v_norm.set(True)
        app.v_fx.set(True)
        _pump(root, at_least=0.3)
        app.fx_description(t.settings)
        about = app.show_about()
        _pump(root, at_least=0.2)
        walk(root)
        walk(about)
        tabs = [app.nb.tab(i, "text") for i in range(5)]
        about.destroy()
        joined = "\n".join(texts)
        print("schede:", tabs)
        assert tabs == ["Grid", "Corrections", "Effects", "Export", "Analysis"]
        for s in ("Open folder", "📂  Open tracks", "Made by AudioLab", "Language / Lingua",
                  "Final volume", "Key"):
            assert s in joined, s
        assert "Grid and Synchronization" in root.title()
        assert gui.ROUND_OPTS[-1][0] == "none" and gui.NORM_OPTS[0][0] == "−14 LUFS (recommended)"
        assert app.v_key.get().startswith("automatic")
        left = sorted(m for m in i18n.misses if not m.lower().endswith((".wav", ".wav…")))
        print("NON TRADOTTI:", left)
        assert not left, left
    finally:
        app._quit()
        i18n.set_language("it")
        config.save_value("lingua", "it")
    # di nuovo in italiano: gli elenchi tornano come prima
    root, app = _new_app(gui)
    try:
        assert gui.ROUND_OPTS[-1][0] == "nessuno" and app.nb.tab(1, "text") == "Correzioni"
    finally:
        app._quit()
