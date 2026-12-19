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


def test_load_while_without_splash():
    """Senza logo (niente schermo) il caricamento si fa e basta, errori compresi."""
    from beatsync import splash
    assert splash.load_while(None, lambda: 42) == 42
    with pytest.raises(ValueError):
        splash.load_while(None, lambda: (_ for _ in ()).throw(ValueError("x")))


@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"),
                    reason="nessun display")
def test_splash_shows_and_closes():
    pytest.importorskip("tkinter")
    import tkinter as tk
    from beatsync import config, splash
    config.save_value("finestra", "classica")       # il logo Tk è quello della classica
    sp = splash.show()
    assert sp is not None
    r, _t0 = sp
    assert r.winfo_viewable()
    # il caricamento gira in sottofondo e intanto la barra bianca percorre l'onda
    c = r._beatsync_canvas
    testa = c._beatsync_anim[1]
    x_start = c.coords(testa)[0]
    import time

    def slow():
        time.sleep(0.5)
        return "caricato"
    assert splash.load_while(sp, slow) == "caricato"
    assert c.coords(testa)[0] > x_start
    d = os.environ.get("BEATSYNC_SHOTS")
    if d and sys.platform.startswith("win"):
        os.makedirs(d, exist_ok=True)
        try:
            from PIL import ImageGrab
            x, y = r.winfo_rootx(), r.winfo_rooty()
            ImageGrab.grab((x, y, x + r.winfo_width(), y + r.winfo_height())).save(
                os.path.join(d, "tk_logo_avvio.png"))
        except Exception:  # noqa: BLE001
            pass
    with pytest.raises(RuntimeError):
        splash.load_while(sp, lambda: (_ for _ in ()).throw(RuntimeError("x")))
    splash.close(sp, min_s=0.2)
    root = tk.Tk()                      # dopo il logo la finestra principale parte normalmente
    root.update()
    root.destroy()
