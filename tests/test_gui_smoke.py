"""Apre la finestra di BeatSync, analizza ed esporta un brano (serve un display, es. xvfb-run)."""
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
tk = pytest.importorskip("tkinter")

needs_display = pytest.mark.skipif(
    sys.platform.startswith("linux") and not os.environ.get("DISPLAY"), reason="nessun display")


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

    root = tk.Tk()
    try:
        app = gui.App(root)
        _pump(root, lambda: True)
        app.add_paths([str(src)])
        _pump(root, lambda: app.tracks and app.tracks[0].plan is not None and app._active == 0)
        t = app.tracks[0]
        assert t.plan.bpm_target == 124
        app._toggle_view()                         # vista sincronizzata (anteprima)
        _pump(root, lambda: app._active == 0)
        out = tmp_path / "prova_sync.wav"
        app._export([(t, str(out))])
        _pump(root, lambda: out.exists() and app._active == 0)
        assert (tmp_path / "BeatSync_rekordbox.xml").exists()
    finally:
        root.destroy()
