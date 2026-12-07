"""Collaudo della finestra prima della release: tema scuro e Windows 98, griglia elastica
spenta e accesa, tutte le schede, vista A/B, zoom, export dalla finestra in ogni formato
e «Esporta tutti». Nessun errore di Tk e nessuna riga «✗» nel registro.

Con BEATSYNC_SHOTS=cartella salva uno screenshot per ogni scheda in ogni combinazione.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from test_gui_layout import (_make_folder, _new_app, _open_folder, _pump, _shot,  # noqa: E402,F401
                             env, needs_display)

FORMATI = ["wav", "aiff", "flac", "mp3"]


def _set_format(app, gui, fmt):
    app.v_format.set(gui._label_of(gui.FORMAT_OPTS, fmt))


def _wait_settings(app, root, cond):
    _pump(root, lambda: app._settings_after is None and app._active == 0 and cond(), timeout=180)


def _export_one(app, root, t, out):
    app._export([(t, str(out))])
    _pump(root, lambda: app._active == 0 and os.path.exists(out), timeout=300)
    _pump(root, at_least=0.3)


@needs_display
def test_collaudo_finestra(tmp_path, monkeypatch, env):
    gui, _n = env
    folder = _make_folder(tmp_path / "musica", n=2)
    out_dir = tmp_path / "uscita"
    out_dir.mkdir()
    root, app = _new_app(gui)
    errors, bad_log = [], []
    root.report_callback_exception = lambda *a: errors.append(a)
    real_log = app._log

    def log(line, *a, **k):
        if "✗" in str(line):
            bad_log.append(line)
        return real_log(line, *a, **k)
    monkeypatch.setattr(app, "_log", log)
    try:
        _open_folder(app, root, folder, monkeypatch, gui)
        t = app.tracks[0]
        dur = len(t.audio) / t.sr
        t.set_cue(0, 0.3 * dur)
        t.set_cue(5, 0.6 * dur)
        for theme in ("scuro", "chiaro"):
            if app.theme != theme:
                app.toggle_theme()
                _pump(root, at_least=0.3)
            assert app.theme == theme
            for elastic in (False, True):
                label = f"{theme}_{'elastica' if elastic else 'normale'}"
                app.v_elastic.set(elastic)
                _wait_settings(app, root, lambda: t.settings.elastic is elastic
                               and t.plan is not None)
                off = [w for w in app._elastic_off]
                assert all(w.instate(["disabled"]) is elastic for w in off), label
                # vista A/B e zoom
                app._toggle_view()
                _pump(root, at_least=0.2)
                assert app.v_synced.get() is (not elastic)
                app._toggle_view()
                app.zoom_bars(8)
                _pump(root, at_least=0.1)
                app.zoom_all()
                for i, name in enumerate(["griglia", "correzioni", "effetti", "export", "analisi"]):
                    app.nb.select(i)
                    _pump(root, at_least=0.15)
                    _shot(root, f"collaudo_{label}_{name}.png")
                # export dalla finestra
                if elastic:
                    for marks in ("ogni battuta", "ogni battito"):
                        app.v_marks.set(marks)
                        _wait_settings(app, root, lambda: t.settings.elastic_beats is
                                       (marks == "ogni battito"))
                        out = out_dir / f"{label}_{marks[5:]}_griglia.wav"
                        _export_one(app, root, t, out)
                        assert out.read_bytes() == open(t.path, "rb").read()
                    app.v_marks.set("ogni battuta")
                else:
                    for fmt in FORMATI:
                        _set_format(app, gui, fmt)
                        _wait_settings(app, root, lambda: t.settings.out_format == fmt
                                       and t.plan is not None)
                        ext = {"aiff": ".aiff"}.get(fmt, "." + fmt)
                        out = out_dir / f"{label}_{fmt}{ext}"
                        _export_one(app, root, t, out)
                        assert out.stat().st_size > 10000, out
                    _set_format(app, gui, "wav")
                    _wait_settings(app, root, lambda: t.settings.out_format == "wav")
                assert (out_dir / "BeatSync_rekordbox.xml").exists()
                assert (out_dir / "BeatSync_traktor.nml").exists()
        # «Esporta tutti» con la griglia elastica sul primo brano e normale sul secondo
        monkeypatch.setattr(gui.messagebox, "askyesnocancel", lambda *a, **k: False)
        tutti = tmp_path / "tutti"
        tutti.mkdir()
        monkeypatch.setattr(gui.filedialog, "askdirectory", lambda **k: str(tutti))
        app.export_all()
        _pump(root, lambda: app._active == 0 and len(list(tutti.glob("Brano*"))) >= 2,
              timeout=300)
        names = sorted(p.name for p in tutti.glob("Brano*"))
        assert any("_griglia.wav" in n for n in names) and any("_sync." in n for n in names), names
        app.v_elastic.set(False)
        _wait_settings(app, root, lambda: t.settings.elastic is False)
        assert errors == [], errors
        assert bad_log == [], bad_log
    finally:
        root.destroy()
