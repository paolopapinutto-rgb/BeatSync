"""Logo di avvio: rettangolo nero con «BeatSync by AudioLab», mostrato subito
all'apertura mentre si caricano le librerie (numpy, scipy, il motore AI…).
Il trattino rosso scorre avanti e indietro sui quattro battiti finché il caricamento,
fatto in sottofondo (load_while), non è finito.

Usa solo tkinter: si apre prima di importare il resto del programma. È una finestra
Tk a sé, chiusa prima che parta la finestra principale. Con la finestra nuova (Qt) il
logo è disegnato con Qt (stesso aspetto), così in quell'avvio Tk non si apre mai.
Se qualcosa non va (niente schermo, Tk o Qt assenti) non si mostra e il programma
parte lo stesso.
"""
import math
import sys
import threading
import time

from . import __version__

BG = "#000000"
PERIOD = 1.44          # s per un andata e ritorno del trattino rosso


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
        from . import config
        if config.load_value("finestra", "classica") == "nuova":
            return _show_qt()    # finestra nuova (Qt): niente Tk in questo avvio
    except Exception:  # noqa: BLE001
        pass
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
            c.create_rectangle(x, y, x + bw, y + 5 * k, outline="", fill="#3ddc97")
        # il trattino rosso, sopra i verdi: lo muove _animate
        red = c.create_rectangle(x0, y, x0 + bw, y + 5 * k, outline="", fill="#ff5c5c")
        c._beatsync_anim = (red, x0, y, bw, 5 * k, 3 * (bw + gap))
        c.create_text(w / 2, h * 0.79, text="by AudioLab", fill="#bbbbbb", font=(fam, 13))
        c.create_text(w - 12 * k, h - 10 * k, anchor="se", text="v" + __version__,
                      fill="#666666", font=(fam, 9))
        r._beatsync_canvas = c
        r.deiconify()
        r.update()
        return r, time.monotonic()
    except Exception:  # noqa: BLE001
        return None


def _show_qt():
    """Il logo disegnato con Qt (per la finestra nuova). → (logo, t0) o None."""
    try:
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QPainter
        from PySide6.QtWidgets import QApplication, QWidget
    except Exception:  # noqa: BLE001
        return None

    class LogoQt(QWidget):
        def __init__(self, t0):
            super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint
                             | Qt.WindowStaysOnTopHint)
            self.t0 = t0
            self.setFixedSize(480, 220)
            self.setAttribute(Qt.WA_DeleteOnClose)

        def paintEvent(self, _e):
            w, h = self.width(), self.height()
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(self.rect(), QColor(BG))
            f = QFont(p.font())
            f.setPixelSize(52)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(0, h * 0.12, w, h * 0.4), Qt.AlignCenter, "BeatSync")
            bw, gap = 26, 10
            x0 = w / 2 - (4 * bw + 3 * gap) / 2
            y = h * 0.62
            for i in range(4):
                p.fillRect(QRectF(x0 + i * (bw + gap), y, bw, 5), QColor("#3ddc97"))
            ph = (1 - math.cos(2 * math.pi * ((time.monotonic() - self.t0) / PERIOD))) / 2
            p.fillRect(QRectF(x0 + ph * 3 * (bw + gap), y, bw, 5), QColor("#ff5c5c"))
            f.setPixelSize(17)
            f.setBold(False)
            p.setFont(f)
            p.setPen(QColor("#bbbbbb"))
            p.drawText(QRectF(0, h * 0.70, w, h * 0.18), Qt.AlignCenter, "by AudioLab")
            f.setPixelSize(12)
            p.setFont(f)
            p.setPen(QColor("#666666"))
            p.drawText(QRectF(0, 0, w - 12, h - 8), Qt.AlignRight | Qt.AlignBottom,
                       "v" + __version__)
            p.end()

        def passo(self):
            self.update()
            QApplication.processEvents()

    try:
        import sys as _sys
        app = QApplication.instance() or QApplication(_sys.argv[:1])
        app.setApplicationName("BeatSync")
        t0 = time.monotonic()
        logo = LogoQt(t0)
        scr = app.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            logo.move(g.x() + (g.width() - logo.width()) // 2,
                      g.y() + (g.height() - logo.height()) // 3)
        logo.show()
        logo.passo()
        return logo, t0
    except Exception:  # noqa: BLE001
        return None


def _animate(sp):
    """Un passo dell'animazione: il trattino rosso va e viene, morbido agli estremi."""
    r, t0 = sp
    if hasattr(r, "passo"):                     # logo Qt
        r.passo()
        return
    c = r._beatsync_canvas
    red, x0, y, bw, bh, span = c._beatsync_anim
    ph = (1 - math.cos(2 * math.pi * ((time.monotonic() - t0) / PERIOD))) / 2
    x = x0 + ph * span
    c.coords(red, x, y, x + bw, y + bh)
    r.update()


def load_while(sp, fn):
    """Esegue fn() in sottofondo animando il logo, e ne restituisce il risultato
    (un errore di fn viene rilanciato qui). Senza logo esegue fn() e basta."""
    if not sp:
        return fn()
    box = {}

    def work():
        try:
            box["ok"] = fn()
        except BaseException as e:  # noqa: BLE001
            box["err"] = e
    th = threading.Thread(target=work, name="BeatSync-caricamento", daemon=True)
    th.start()
    alive = True
    while th.is_alive():
        if alive:
            try:
                _animate(sp)
            except Exception:  # noqa: BLE001
                alive = False           # il logo non risponde: si aspetta e basta
        th.join(0.02)
    if "err" in box:
        raise box["err"]
    return box.get("ok")


def close(sp, min_s=1.5):
    """Chiude il logo, lasciandolo a schermo almeno min_s secondi in tutto."""
    if not sp:
        return
    r, t0 = sp
    try:
        end = t0 + min_s
        while time.monotonic() < end:
            _animate(sp)
            time.sleep(0.02)
        if hasattr(r, "passo"):
            r.close()
            return
        r.destroy()
    except Exception:  # noqa: BLE001
        try:
            r.close() if hasattr(r, "passo") else r.destroy()
        except Exception:  # noqa: BLE001
            pass
