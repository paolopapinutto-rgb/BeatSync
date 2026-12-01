"""Logo di avvio: leggero (niente librerie pesanti) e si chiude da solo."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)


def test_splash_import_is_light():
    """Il logo si apre prima di caricare il resto: importarlo non carica numpy & co."""
    code = ("import sys; import beatsync.splash; "
            "bad = [m for m in ('numpy', 'scipy', 'onnxruntime', 'beatsync.gui') if m in sys.modules]; "
            "print(bad); sys.exit(1 if bad else 0)")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_close_none_is_harmless():
    from beatsync import splash
    splash.close(None)


@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"),
                    reason="nessun display")
def test_splash_shows_and_closes():
    pytest.importorskip("tkinter")
    import tkinter as tk
    from beatsync import splash
    sp = splash.show()
    assert sp is not None
    r, _t0 = sp
    assert r.winfo_viewable()
    splash.close(sp, min_s=0.2)
    root = tk.Tk()                      # dopo il logo la finestra principale parte normalmente
    root.update()
    root.destroy()
