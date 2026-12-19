"""Logo di avvio, mostrato subito all'apertura mentre si caricano le librerie
(numpy, scipy, il motore AI…).

Dalla 0.9.9 è il logo del nome nuovo, Quadra-BeatGrid (bozza B): «QUADRA» con la Q
quadrata, «BEATGRID» arancio, una forma d'onda con le linee della griglia e la barra
bianca che la percorre finché il caricamento, fatto in sottofondo (load_while), non è
finito; sotto «BY AUDIOLAB» e l'avviso che dalla 1.0 il programma cambia nome.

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

BG = "#0c0d10"
ARANCIO = "#ff8a3d"
ROSSO = "#ff5c5c"
GRIGIO = "#a7adb8"
PERIOD = 4.0           # s perché la barra bianca percorra tutta la forma d'onda
AVVISO = "BeatSync cambia nome: dalla versione 1.0 si chiamerà Quadra-BeatGrid"

# disegno di riferimento 720 × 440 (poi rimpicciolito): forma d'onda di 96 colonne,
# una linea rossa della griglia ogni 12
W0, H0, SCALA = 720, 440, 0.8
ONDA = (90, 34, 47.8, 51.9, 53.4, 58.7, 60.6, 46.4, 30.6, 28.9, 43.9, 50.7, 90, 54.2, 52.8,
        54.7, 38.9, 22.8, 39.3, 45.3, 54.7, 64.5, 64.9, 59.4, 90, 28, 30.6, 45.5, 54.5, 54.6,
        61.4, 50.5, 54.5, 38.8, 23.1, 35.8, 90, 59.5, 69.5, 67, 53.8, 41.9, 29.4, 30.2, 40.3,
        51.4, 66.8, 52.9, 90, 50.2, 34.6, 23.3, 37.4, 47.6, 67.2, 56, 58.7, 48.9, 43.9, 28.1,
        90, 46.8, 51.8, 62, 69.8, 50.5, 42.7, 34, 23.7, 38.7, 46.4, 55.4, 90, 59.5, 46.3, 44.3,
        29.8, 32.9, 47, 62.3, 51.7, 57.6, 65.5, 51.7, 90, 24.1, 39, 54.6, 54.8, 55.9, 59.1,
        47.6, 40.9, 29.7, 30.5, 39.2)
ONDA_X, ONDA_Y, ONDA_W, ONDA_H = 100, 222, 520, 90
PASSO, COLONNA = 5.4, 3.2


def _fase(t0):
    """Dove è la barra bianca: 0 → 1 da sinistra a destra, poi ricomincia."""
    return ((time.monotonic() - t0) / PERIOD) % 1.0


def _mix(c1, c2, a):
    """Colore c1 sopra c2 con opacità a (per Tk, che non ha la trasparenza)."""
    p = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    q = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(a * x + (1 - a) * y) for x, y in zip(p, q))


def _dpi_aware():
    """Windows: come la finestra principale, niente sfocatura sugli schermi ingranditi
    (va fatto prima di creare qualsiasi finestra)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass


def _famiglia():
    return "Segoe UI" if sys.platform.startswith("win") else (
        "Helvetica" if sys.platform == "darwin" else "DejaVu Sans")


def show():
    """Apre il logo. Restituisce un oggetto da passare a close(), o None."""
    try:
        from . import config
        if config.load_value("finestra", "nuova") == "nuova":
            return _show_qt()    # finestra nuova (Qt): niente Tk in questo avvio
    except Exception:  # noqa: BLE001
        pass
    try:
        import tkinter as tk
        import tkinter.font as tkfont
        _dpi_aware()
        r = tk.Tk()
        r.withdraw()
        r.overrideredirect(True)
        r.configure(bg=BG)
        k = max(1.0, r.winfo_fpixels("1i") / 96.0) * SCALA
        w, h = int(W0 * k), int(H0 * k)
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        r.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        try:
            r.attributes("-topmost", True)
        except Exception:  # noqa: BLE001
            pass
        fam = _famiglia()
        c = tk.Canvas(r, width=w, height=h, bg=BG, highlightthickness=0, bd=0)
        c.pack()

        def px(v):
            return -max(1, int(round(v * k)))          # dimensione in pixel per Tk
        # QUADRA: la Q quadrata e «UADRA»
        f_tit = tkfont.Font(root=r, family=fam, size=px(80), weight="bold")
        lato, bordo = 58 * k, 11 * k
        tw = f_tit.measure("UADRA")
        x = (w - (lato + 10 * k + tw)) / 2
        yc = 92 * k
        q0, q1 = yc - lato / 2, yc + lato / 2
        for x1, y1, x2, y2 in ((x, q0, x + lato, q0 + bordo), (x, q1 - bordo, x + lato, q1),
                               (x, q0, x + bordo, q1), (x + lato - bordo, q0, x + lato, q1)):
            c.create_rectangle(x1, y1, x2, y2, outline="", fill="#ffffff")
        c.create_rectangle(x + lato - 14 * k, q1 - 14 * k, x + lato + 4 * k, q1 + 4 * k,
                           outline="", fill=ARANCIO)
        c.create_text(x + lato + 10 * k, yc, anchor="w", text="UADRA", fill="#ffffff",
                      font=f_tit)
        # BEATGRID spaziato
        f_sot = tkfont.Font(root=r, family=fam, size=px(36))
        _spaziato(c, w / 2, 158 * k, "BEATGRID", f_sot, 13 * k, ARANCIO)
        # forma d'onda con le linee della griglia
        barre = []
        for i, hh in enumerate(ONDA):
            bx = (ONDA_X + i * PASSO) * k
            y0 = (ONDA_Y + (ONDA_H - hh) / 2) * k
            barre.append((c.create_rectangle(bx, y0, bx + COLONNA * k, y0 + hh * k,
                                             outline="", fill=ARANCIO), bx, i % 12 == 0))
        testa = c.create_rectangle(0, (ONDA_Y - 8) * k, 2 * k, (ONDA_Y + ONDA_H + 8) * k,
                                   outline="", fill="#ffffff")
        c._beatsync_anim = (barre, testa, k)
        f_by = tkfont.Font(root=r, family=fam, size=px(15))
        _spaziato(c, w / 2, 345 * k, "BY AUDIOLAB", f_by, 4 * k, GRIGIO)
        c.create_text(w / 2, 392 * k, text=AVVISO, fill="#8a909b",
                      font=tkfont.Font(root=r, family=fam, size=px(14)))
        c.create_text(w - 12 * k, h - 10 * k, anchor="se", text="v" + __version__,
                      fill="#555a63", font=tkfont.Font(root=r, family=fam, size=px(12)))
        r._beatsync_canvas = c
        t0 = time.monotonic()
        _disegna_tk(c, 0.0)
        r.deiconify()
        r.update()
        return r, t0
    except Exception:  # noqa: BLE001
        return None


def _spaziato(c, xc, yc, testo, font, spazio, colore):
    """Testo centrato con le lettere distanziate (Tk non lo sa fare da solo)."""
    larghe = [font.measure(ch) for ch in testo]
    x = xc - (sum(larghe) + spazio * (len(testo) - 1)) / 2
    for ch, lw in zip(testo, larghe):
        c.create_text(x, yc, anchor="w", text=ch, fill=colore, font=font)
        x += lw + spazio


def _disegna_tk(c, fase):
    barre, testa, k = c._beatsync_anim
    xt = (ONDA_X + fase * ONDA_W) * k
    for item, bx, griglia in barre:
        a = 0.95 if griglia else 0.45
        if bx > xt:
            a *= 0.38                              # la parte non ancora «suonata»
        c.itemconfigure(item, fill=_mix(ROSSO if griglia else ARANCIO, BG, a))
    c.coords(testa, xt, (ONDA_Y - 8) * k, xt + 2 * k, (ONDA_Y + ONDA_H + 8) * k)


def _show_qt():
    """Il logo disegnato con Qt (per la finestra nuova). → (logo, t0) o None."""
    try:
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
        from PySide6.QtWidgets import QApplication, QWidget
    except Exception:  # noqa: BLE001
        return None

    class LogoQt(QWidget):
        def __init__(self, t0):
            super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint
                             | Qt.WindowStaysOnTopHint)
            self.t0 = t0
            self.setFixedSize(int(W0 * SCALA), int(H0 * SCALA))
            self.setAttribute(Qt.WA_DeleteOnClose)

        def paintEvent(self, _e):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.fillRect(self.rect(), QColor(BG))
            p.scale(SCALA, SCALA)
            f = QFont(p.font())
            f.setFamily(_famiglia())
            # QUADRA: la Q quadrata e «UADRA»
            f.setPixelSize(80)
            f.setBold(True)
            f.setLetterSpacing(QFont.AbsoluteSpacing, -1)
            p.setFont(f)
            tw = QFontMetricsF(f).horizontalAdvance("UADRA")
            lato, bordo = 58.0, 11.0
            x = (W0 - (lato + 10 + tw)) / 2
            yc = 92.0
            q = QRectF(x, yc - lato / 2, lato, lato)
            bianco = QColor("#ffffff")
            p.fillRect(QRectF(q.left(), q.top(), lato, bordo), bianco)
            p.fillRect(QRectF(q.left(), q.bottom() - bordo, lato, bordo), bianco)
            p.fillRect(QRectF(q.left(), q.top(), bordo, lato), bianco)
            p.fillRect(QRectF(q.right() - bordo, q.top(), bordo, lato), bianco)
            p.fillRect(QRectF(q.right() - 14, q.bottom() - 14, 18, 18), QColor(ARANCIO))
            p.setPen(bianco)
            p.drawText(QRectF(q.right() + 10, yc - 60, tw + 20, 120),
                       Qt.AlignLeft | Qt.AlignVCenter, "UADRA")
            # BEATGRID spaziato
            f.setPixelSize(36)
            f.setBold(False)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 13)
            p.setFont(f)
            p.setPen(QColor(ARANCIO))
            p.drawText(QRectF(13, 130, W0, 56), Qt.AlignCenter, "BEATGRID")
            # forma d'onda con le linee della griglia e la barra che la percorre
            xt = ONDA_X + _fase(self.t0) * ONDA_W
            for i, hh in enumerate(ONDA):
                col = QColor(ROSSO if i % 12 == 0 else ARANCIO)
                col.setAlphaF(0.95 if i % 12 == 0 else 0.45)
                p.fillRect(QRectF(ONDA_X + i * PASSO, ONDA_Y + (ONDA_H - hh) / 2,
                                  COLONNA, hh), col)
            velo = QColor(BG)
            velo.setAlphaF(0.62)
            p.fillRect(QRectF(xt, ONDA_Y, ONDA_X + ONDA_W - xt, ONDA_H), velo)
            p.fillRect(QRectF(xt, ONDA_Y - 8, 2, ONDA_H + 16), bianco)
            # BY AUDIOLAB, l'avviso del nome nuovo e la versione
            f.setPixelSize(15)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 4)
            p.setFont(f)
            p.setPen(QColor(GRIGIO))
            p.drawText(QRectF(4, 330, W0, 30), Qt.AlignCenter, "BY AUDIOLAB")
            f.setPixelSize(14)
            f.setLetterSpacing(QFont.AbsoluteSpacing, 0)
            p.setFont(f)
            p.setPen(QColor("#8a909b"))
            p.drawText(QRectF(0, 378, W0, 30), Qt.AlignCenter, AVVISO)
            f.setPixelSize(12)
            p.setFont(f)
            p.setPen(QColor("#555a63"))
            p.drawText(QRectF(0, 0, W0 - 14, H0 - 10), Qt.AlignRight | Qt.AlignBottom,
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
    """Un passo dell'animazione: la barra bianca percorre la forma d'onda."""
    r, t0 = sp
    if hasattr(r, "passo"):                     # logo Qt
        r.passo()
        return
    _disegna_tk(r._beatsync_canvas, _fase(t0))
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
