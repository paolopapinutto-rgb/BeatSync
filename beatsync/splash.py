"""Logo di avvio: rettangolo nero con «BeatSync by AudioLab», mostrato subito
all'apertura mentre si caricano le librerie (numpy, scipy, il motore AI…).

Usa solo tkinter: si apre prima di importare il resto del programma. È una finestra
Tk a sé, chiusa prima che parta la finestra principale. Se qualcosa non va
(niente schermo, Tk assente) non si mostra e il programma parte lo stesso.
"""
import sys
import time

from . import __version__

BG = "#000000"


def _dpi_aware():
    """Windows: come la finestra principale, niente sfocatura sugli schermi ingranditi
    (va fatto prima di creare qualsiasi finestra)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass


def show():
    """Apre il logo. Restituisce un oggetto da passare a close(), o None."""
    try:
        import tkinter as tk
        _dpi_aware()
        r = tk.Tk()
        r.withdraw()
        r.overrideredirect(True)
        r.configure(bg=BG)
        k = max(1.0, r.winfo_fpixels("1i") / 96.0)
        w, h = int(480 * k), int(220 * k)
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        r.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        try:
            r.attributes("-topmost", True)
        except Exception:  # noqa: BLE001
            pass
        fam = "Segoe UI" if sys.platform.startswith("win") else (
            "Helvetica" if sys.platform == "darwin" else "DejaVu Sans")
        c = tk.Canvas(r, width=w, height=h, bg=BG, highlightthickness=0, bd=0)
        c.pack()
        c.create_text(w / 2, h * 0.38, text="BeatSync", fill="#ffffff",
                      font=(fam, 40, "bold"))
        # quattro battiti, come il LED: il «1» rosso, gli altri verdi
        bw, gap = 26 * k, 10 * k
        x0 = w / 2 - (4 * bw + 3 * gap) / 2
        y = h * 0.62
        for i in range(4):
            x = x0 + i * (bw + gap)
            c.create_rectangle(x, y, x + bw, y + 5 * k, outline="",
                               fill="#ff5c5c" if i == 0 else "#3ddc97")
        c.create_text(w / 2, h * 0.79, text="by AudioLab", fill="#bbbbbb", font=(fam, 13))
        c.create_text(w - 12 * k, h - 10 * k, anchor="se", text="v" + __version__,
                      fill="#666666", font=(fam, 9))
        r.deiconify()
        r.update()
        return r, time.monotonic()
    except Exception:  # noqa: BLE001
        return None


def close(sp, min_s=1.5):
    """Chiude il logo, lasciandolo a schermo almeno min_s secondi in tutto."""
    if not sp:
        return
    r, t0 = sp
    try:
        end = t0 + min_s
        while time.monotonic() < end:
            r.update()
            time.sleep(0.02)
        r.destroy()
    except Exception:  # noqa: BLE001
        pass
