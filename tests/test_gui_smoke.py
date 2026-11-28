"""Apre la finestra di BeatSync e la richiude (serve un display, es. xvfb-run)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
tk = pytest.importorskip("tkinter")


@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"),
                    reason="nessun display")
def test_window_opens():
    from beatsync import gui
    root = tk.Tk()
    try:
        app = gui.App(root)
        for _ in range(20):
            root.update()
        app._apply_settings()
        root.update()
    finally:
        root.destroy()
