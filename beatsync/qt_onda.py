"""Forma d'onda della finestra nuova (PySide6): panoramica, onda con griglia e cue,
grafico dello stretch per battuta.

I widget disegnano e leggono il mouse; lo stato (brano, vista, cursore, selezione) e le
azioni (spostare un battito, un cue, tagliare…) stanno nella finestra (qt_finestra.Finestra),
che qui si chiama `f`. Stessi comandi della finestra classica:
- clic: sposta il punto di ascolto · trascinare su un punto vuoto: seleziona un tratto
  (almeno 6 px) · Esc o un clic: toglie la selezione · Canc: taglia la selezione
- trascinare una linea della griglia (vista Originale): sposta quel battito; con Maiusc
  quel battito e tutti quelli dopo
- trascinare un cue: lo sposta (si aggancia alla griglia, con Alt no) · clic sulla sua
  bandierina: ascolto dal cue · tasto destro sul cue: menu
- tasto destro sull'onda (vista Originale): «1» qui, prima battuta qui
- rotella: scorre · Ctrl+rotella: zoom attorno al mouse

Durante l'ascolto (0.9.10) onda e panoramica non si ridisegnano da capo 25 volte al
secondo: il disegno resta pronto in un'immagine (_Disegnata) e si muove solo la linea
dell'ascolto. Ridisegnare tutto (tre colori, griglia) tiene occupato il programma e
l'audio, senza dati in tempo, gracchia.
"""
import time

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from . import qt_tema
from .djgrid import cue_hex
from .i18n import T

SEL_MIN_PX = 6         # trascinamento minimo per creare una selezione
TOP, BOT = 22, 20      # spazio sopra (numeri delle battute) e sotto (righello) l'onda


def fmt_time(t):
    t = max(0.0, float(t))
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:04.1f}"


def _poligono(xs, hi, lo, mid, amp):
    pts = [QPointF(x, mid - y * amp) for x, y in zip(xs, hi)]
    pts += [QPointF(x, mid - y * amp) for x, y in zip(xs[::-1], lo[::-1])]
    return QPolygonF(pts)


def _font_piccolo(p):
    f = QFont(p.font())
    f.setPointSizeF(max(7.0, f.pointSizeF() - 2))
    return f


class _Disegnata(QWidget):
    """Widget che tiene pronto il proprio disegno: update() ridisegna tutto, testina()
    solo la linea dell'ascolto sopra il disegno già pronto (finché nessuno chiama update()
    e non cambiano vista, brano o dimensioni; al massimo per VITA secondi)."""

    VITA = 1.0

    def __init__(self):
        super().__init__()
        self._cache = None
        self._cache_key = None
        self._cache_t = 0.0
        self._sporco = True
        self._fondo_ok = False

    def update(self, *a):
        """Qualcosa è cambiato: al prossimo disegno si rifà tutto."""
        self._sporco = True
        super().update(*a)

    def repaint(self, *a):
        self._sporco = True
        super().repaint(*a)

    def testina(self):
        """Solo la linea dell'ascolto si è mossa."""
        super().update()

    def _chiave(self):
        return (tuple(self.f.view), id(self.f.cur), bool(self.f.synced))

    def paintEvent(self, _e):
        dpr = self.devicePixelRatioF()
        key = self._chiave() + (self.width(), self.height(), dpr)
        ora = time.monotonic()
        if (self._sporco or self._cache is None or key != self._cache_key
                or ora - self._cache_t >= self.VITA):
            pm = QPixmap(max(1, int(round(self.width() * dpr))),
                         max(1, int(round(self.height() * dpr))))
            pm.setDevicePixelRatio(dpr)
            q = QPainter(pm)
            try:
                self._fondo_ok = bool(self._disegna(q))
            finally:
                q.end()
            self._cache, self._cache_key, self._cache_t = pm, key, ora
            self._sporco = False
        p = QPainter(self)
        try:
            p.drawPixmap(0, 0, self._cache)
            if self._fondo_ok:
                self._disegna_testina(p)
        finally:
            p.end()


class Onda(_Disegnata):
    """Forma d'onda grande con griglia, battute oltre il limite, cue, selezione, cursore."""

    def __init__(self, f):
        super().__init__()
        self.f = f
        self.drag = None
        self.setMouseTracking(True)
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.ClickFocus)

    # ------------------------------------------------------------ coordinate
    def x2t(self, x):
        v0, v1 = self.f.view
        return v0 + (v1 - v0) * x / max(1, self.width())

    def t2x(self, t):
        v0, v1 = self.f.view
        return (np.asarray(t, float) - v0) / max(1e-9, v1 - v0) * self.width()

    def beat_near(self, x, px=6):
        """Indice del battito (solo vista Originale) entro px pixel da x, o None."""
        t = self.f.cur
        if not (t and t.analyzed and t.plan is not None) or self.f.synced:
            return None
        xs = self.t2x(t.grid_beats())
        if not len(xs):
            return None
        i = int(np.argmin(np.abs(xs - x)))
        return i if abs(xs[i] - x) <= px else None

    def cue_at_x(self, x, tol=7):
        t = self.f.cur
        if not (t and t.analyzed and t.cues):
            return None
        best, bd = None, tol + 1
        for c in t.cues:
            d = abs(float(self.t2x(t.cue_time(c, self.f.synced))) - x)
            if d <= tol and d < bd:
                best, bd = c, d
        return best

    def cue_hit(self, x, y):
        """(cue, sulla_bandierina) sotto il mouse, o None."""
        t = self.f.cur
        if not (t and t.analyzed and t.cues):
            return None
        for c in t.cues:
            cx = float(self.t2x(t.cue_time(c, self.f.synced)))
            if cx <= x <= cx + 16 and TOP <= y <= TOP + 14:
                return c, True
        c = self.cue_at_x(x)
        return (c, False) if c is not None else None

    def flagged_bar_at(self, x):
        t = self.f.cur
        if not (t and t.plan is not None and t.plan.flagged_bars):
            return None
        tm = self.x2t(x)
        for i in t.plan.flagged_bars:
            a, b = self.f.bar_span(t, i)
            if a is not None and a <= tm < b:
                return i
        return None

    # ------------------------------------------------------------ disegno
    def _disegna(self, p):
        """Tutto tranne la linea dell'ascolto. True se c'è un brano disegnato."""
        c = qt_tema.colori()
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(c["grafico"]))
        t = self.f.cur
        p.setPen(QColor(c["testo2"]))
        if not (t and t.loaded):
            p.drawText(self.rect(), Qt.AlignCenter,
                       T("Apri un brano con «Apri brani» (Ctrl+O) o trascinalo qui"))
            return
        synced = self.f.synced
        pk = self.f.peaks(t, synced)
        if pk is None:
            if synced and getattr(t, "preview_error", None):
                msg = T("Anteprima non riuscita: ") + t.preview_error
            else:
                msg = T("Creo l'anteprima sincronizzata…" if synced else "Carico…")
            p.drawText(self.rect(), Qt.AlignCenter, msg)
            return
        p.setRenderHint(QPainter.Antialiasing, False)
        t0, t1 = self.f.view
        top, bot = TOP, h - BOT
        mid = (top + bot) / 2
        amp = (bot - top) / 2 * 0.96
        piccolo = _font_piccolo(p)

        # battute oltre il limite: sfondo rosso tratteggiato
        if t.plan is not None and t.plan.flagged_bars:
            rosso = QColor(c["rosso"])
            fondo = QColor(rosso)
            fondo.setAlpha(40)
            for i in t.plan.flagged_bars:
                a, b = self.f.bar_span(t, i)
                if a is None or b < t0 or a > t1:
                    continue
                r = QRectF(float(self.t2x(a)), top, float(self.t2x(b) - self.t2x(a)), bot - top)
                p.fillRect(r, fondo)
                p.fillRect(r, QBrush(rosso, Qt.BDiagPattern))

        # forma d'onda a tre colori, come nei programmi DJ: energia degli acuti (grigio,
        # dietro), dei medi (blu) e dei bassi (arancio, davanti). L'attacco del battito si
        # vede come un bordo netto; la nota del basso, che arriva dopo, non inganna più.
        xs = np.arange(w, dtype=float)
        p.setPen(Qt.NoPen)
        if hasattr(pk, "bands"):
            low, midb, high = pk.bands(t0, t1, w)
            acuti = QColor(c["testo2"])
            acuti.setAlpha(170)
            for v, col, k in ((high, acuti, 1.0), (midb, QColor(c["onda"]), 0.9),
                              (low, QColor(c["accento"]), 0.8)):
                if np.any(v):
                    p.setBrush(col)
                    p.drawPolygon(_poligono(xs, v * k, -v * k, mid, amp))
        else:
            mn, mx, lmn, lmx = pk.columns(t0, t1, w)
            basso = QColor(c["accento"])
            basso.setAlpha(210)
            for lo, hi, col in ((mn, mx, QColor(c["onda"])), (lmn, lmx, basso)):
                if np.any(hi - lo):
                    p.setBrush(col)
                    p.drawPolygon(_poligono(xs, hi, lo, mid, amp))
        p.setPen(QPen(QColor(c["bordo"]), 1))
        p.drawLine(0, int(mid), w, int(mid))

        # griglia sopra l'onda
        if t.analyzed and t.plan is not None:
            times, down, bars = t.grid_synced() if synced else t.grid_original()
            px_beat = w / max(1e-9, t1 - t0) * (t.plan.bar_len / t.settings.bpb)
            vis = (times >= t0 - 1) & (times <= t1 + 1)
            every = 1
            while px_beat * t.settings.bpb * every < 34:
                every *= 2
            p.setFont(piccolo)
            pen_battuta = QPen(QColor(c["giallo"]), 2)
            pen_battito = QPen(QColor(c["griglia"]), 1)
            for tm, dn, bn in zip(times[vis], down[vis], bars[vis]):
                x = float(self.t2x(tm))
                if dn:
                    p.setPen(pen_battuta)
                    p.drawLine(QPointF(x, top - 4), QPointF(x, bot))
                    if (bn - 1) % every == 0:
                        p.drawText(QPointF(x + 3, 13), str(int(bn)))
                elif px_beat >= 6:
                    p.setPen(pen_battito)
                    p.drawLine(QPointF(x, top), QPointF(x, bot))

        # cue: linea e bandierina con il numero
        if t.analyzed and t.cues:
            f2 = QFont(piccolo)
            f2.setBold(True)
            p.setFont(f2)
            for cue in t.cues:
                tm = t.cue_time(cue, synced)
                fine = t.loop_end(cue, synced)          # loop: fascia fino alla fine
                if (fine if fine is not None else tm) < t0 - 1 or tm > t1 + 1:
                    continue
                x = float(self.t2x(tm))
                col = QColor(cue_hex(cue["color"]))
                if fine is not None:
                    xf = float(self.t2x(fine))
                    fascia = QColor(col)
                    fascia.setAlpha(55)
                    p.fillRect(QRectF(x, top, max(2.0, xf - x), bot - top), fascia)
                    p.setPen(QPen(col, 1, Qt.DashLine))
                    p.drawLine(QPointF(xf, top), QPointF(xf, bot))
                p.setPen(QPen(col, 2))
                p.drawLine(QPointF(x, top), QPointF(x, bot))
                etichetta = str(cue["num"] + 1) + ("↻" if fine is not None else "")
                larga = 16 if fine is None else 26
                p.fillRect(QRectF(x, top, larga, 14), col)
                p.setPen(QColor("#ffffff"))
                p.drawText(QRectF(x, top, larga, 14), Qt.AlignCenter, etichetta)
                if cue.get("name"):
                    p.setPen(col)
                    p.drawText(QRectF(x + larga + 3, top, 160, 14),
                               Qt.AlignLeft | Qt.AlignVCenter, cue["name"])

        # righello del tempo
        p.setFont(piccolo)
        p.setPen(QColor(c["testo2"]))
        span = t1 - t0
        step = next((s for s in (0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120)
                     if s / span * w >= 90), 300)
        k = np.ceil(t0 / step)
        while k * step <= t1:
            tm = k * step
            x = float(self.t2x(tm))
            p.drawLine(QPointF(x, bot), QPointF(x, bot + 5))
            p.drawText(QPointF(x + 3, bot + 14), fmt_time(tm))
            k += 1

        # selezione
        sel = self.f.sel
        if sel and self.f.sel_synced == synced:
            x0, x1 = float(self.t2x(sel[0])), float(self.t2x(sel[1]))
            fondo = QColor(c["accento"])
            fondo.setAlpha(55)
            p.fillRect(QRectF(x0, top - 6, x1 - x0, bot - top + 6), fondo)
            p.setPen(QPen(QColor(c["accento"]), 1))
            p.drawLine(QPointF(x0, top - 6), QPointF(x0, bot))
            p.drawLine(QPointF(x1, top - 6), QPointF(x1, bot))

        # linea che si sta trascinando (battito o cue)
        if self.drag and self.drag.get("moved") and ("i" in self.drag or "cue" in self.drag):
            col = QColor(self.drag.get("col", c["accento"]))
            p.setPen(QPen(col, 2, Qt.DashLine))
            p.drawLine(QPointF(self.drag["x"], 0), QPointF(self.drag["x"], h))

        # cursore (punto di partenza dell'ascolto)
        xc = float(self.t2x(self.f.cursor))
        p.setPen(QPen(QColor(c["accento"]), 1, Qt.DashLine))
        p.drawLine(QPointF(xc, top - 6), QPointF(xc, bot))

        # etichetta della vista
        p.setPen(QColor(c["testo2"]))
        label = T("SINCRONIZZATO · griglia fissa" if synced else "ORIGINALE · battiti rilevati")
        p.drawText(QRectF(0, top, w - 8, bot - top - 4), Qt.AlignRight | Qt.AlignBottom, label)
        return True

    def _disegna_testina(self, p):
        """La linea dell'ascolto; mentre l'audio si prepara, l'avviso lampeggiante."""
        pa = self.f.posizione_ascolto()
        if pa is not None:
            xp = float(self.t2x(pa))
            p.setPen(QPen(QColor(qt_tema.colori()["accento"]), 2))
            p.drawLine(QPointF(xp, 0), QPointF(xp, self.height()))
        asc = getattr(self.f, "ascolto", None)
        if asc is not None and asc.in_preparazione:
            self._avviso(p, T("⏳  PREPARO L'ASCOLTO…"))

    def _avviso(self, p, testo):
        """Scritta grande arancio che lampeggia (si accende e si spegne piano)."""
        c = qt_tema.colori()
        a = 0.35 + 0.65 * (0.5 + 0.5 * np.cos(time.monotonic() * 2 * np.pi / 1.2))
        f = QFont(p.font())
        f.setPixelSize(26)
        f.setBold(True)
        p.setFont(f)
        r = p.fontMetrics().boundingRect(testo)
        w, h = r.width() + 48, r.height() + 22
        box = QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
        fondo = QColor(c["grafico"])
        fondo.setAlphaF(0.88)
        p.setPen(Qt.NoPen)
        p.setBrush(fondo)
        p.drawRoundedRect(box, 10, 10)
        col = QColor(c["accento"])
        col.setAlphaF(a)
        p.setPen(QPen(col, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box, 10, 10)
        p.drawText(box, Qt.AlignCenter, testo)

    # ------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        f = self.f
        t = f.cur
        x, y = e.position().x(), e.position().y()
        if not (t and t.loaded):
            return
        if e.button() == Qt.RightButton:
            f.menu_onda(self, x, e.globalPosition().toPoint())
            return
        if e.button() != Qt.LeftButton:
            return
        shift = bool(e.modifiers() & Qt.ShiftModifier)
        hit = None if shift else self.cue_hit(x, y)
        if hit is not None:
            c, sulla_bandierina = hit
            self.drag = {"cue": c["num"], "flag": sulla_bandierina, "x0": x, "x": x,
                         "col": cue_hex(c["color"])}
            return
        i = self.beat_near(x)
        if i is not None:
            self.drag = {"i": i, "x0": x, "x": x, "shift": shift}
            return
        tm = self.x2t(x)
        if shift:                        # Maiusc+clic: selezione dal cursore fin qui
            a = f.sel[0] if f.sel and tm > f.sel[0] else f.cursor
            if f.sel and tm < f.sel[0]:
                a = f.sel[1]
            f.set_selection(a, tm)
            return
        self.drag = {"sel": True, "x0": x, "x": x, "t0": tm}
        f.cursor = max(0.0, tm)
        f.seek_cursore()                 # durante l'ascolto: si salta subito lì
        f.ridisegna()

    def mouseMoveEvent(self, e):
        x, y = e.position().x(), e.position().y()
        d = self.drag
        if d:
            d["x"] = x
            d["moved"] = d.get("moved") or abs(x - d["x0"]) >= 2
            if d.get("sel"):
                if abs(x - d["x0"]) >= SEL_MIN_PX:
                    self.f.set_selection(d["t0"], self.x2t(x), stato=False)
            self.update()
            return
        if self.cue_hit(x, y) is not None:
            self.setCursor(Qt.PointingHandCursor)
        elif self.beat_near(x) is not None:
            self.setCursor(Qt.SizeHorCursor)
        else:
            self.unsetCursor()
        self.f.spiega_limite(self.flagged_bar_at(x))

    def mouseReleaseEvent(self, e):
        d, self.drag = self.drag, None
        if not d:
            return
        f = self.f
        x = e.position().x()
        alt = bool(e.modifiers() & Qt.AltModifier)
        if d.get("cue") is not None:
            if abs(x - d["x0"]) < 3:
                f.drop_selection()
                t = f.cur
                c = t.cue(d["cue"])
                if c is not None:
                    f.cursor = max(0.0, t.cue_time(c, f.synced) if d["flag"] else self.x2t(x))
                if d["flag"]:
                    f.ascolta_da_cursore()   # clic sulla bandierina: ascolto dal cue
                else:
                    f.seek_cursore()
                f.ridisegna()
            else:
                f.sposta_cue(d["cue"], self.x2t(x), aggancia=not alt)
            return
        if d.get("sel"):
            if abs(x - d["x0"]) < SEL_MIN_PX:
                f.drop_selection()
                f.ridisegna()
            else:
                f.set_selection(d["t0"], self.x2t(x))
                f.cursor = max(0.0, f.sel[0])
                f.ridisegna()
            return
        if "i" in d:
            if abs(x - d["x0"]) < 2:         # clic su una linea senza trascinarla
                f.drop_selection()
                f.cursor = max(0.0, self.x2t(x))
                f.seek_cursore()
                f.ridisegna()
            else:
                f.sposta_battito(d["i"], self.x2t(x), tutti_dopo=d["shift"])

    def leaveEvent(self, _e):
        self.f.spiega_limite(None)

    def wheelEvent(self, e):
        d = e.angleDelta().y() or e.angleDelta().x()
        if not d:
            return
        if e.modifiers() & Qt.ControlModifier:
            self.f.zoom(1 / 1.25 if d > 0 else 1.25, centro=self.x2t(e.position().x()))
        else:
            self.f.scorri(-0.12 if d > 0 else 0.12)
        e.accept()


class Panoramica(_Disegnata):
    """Tutto il brano in piccolo; il riquadro arancio è la parte visibile. Clic o
    trascinamento: si va lì."""

    def __init__(self, f):
        super().__init__()
        self.f = f
        self.setFixedHeight(42)
        self.setCursor(Qt.PointingHandCursor)

    def _disegna(self, p):
        c = qt_tema.colori()
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(c["grafico"]))
        t = self.f.cur
        if w < 20 or not (t and t.loaded):
            return
        synced = self.f.synced
        pk = self.f.peaks(t, synced)
        if pk is None:
            return
        dur = self.f.durata()
        mn, mx, _l1, _l2 = pk.columns(0, dur, w)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["griglia"]))
        p.drawPolygon(_poligono(np.arange(w, dtype=float), mx, mn, h / 2, h / 2 * 0.9))
        if t.plan is not None:
            p.setPen(QPen(QColor(c["rosso"]), 1))
            for i in t.plan.flagged_bars:
                a, _b = self.f.bar_span(t, i)
                if a is not None:
                    x = a / dur * w
                    p.drawLine(QPointF(x, 0), QPointF(x, h))
        if t.analyzed:
            for cue in t.cues:
                x = t.cue_time(cue, synced) / dur * w
                p.setPen(QPen(QColor(cue_hex(cue["color"])), 2))
                p.drawLine(QPointF(x, 0), QPointF(x, h))
        v0, v1 = self.f.view
        p.setPen(QPen(QColor(c["accento"]), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(v0 / dur * w, 1, max(3.0, (v1 - v0) / dur * w), h - 2))
        return True

    def _disegna_testina(self, p):
        pa = self.f.posizione_ascolto()
        dur = self.f.durata()
        if pa is not None and dur:
            x = pa / dur * self.width()
            p.setPen(QPen(QColor(qt_tema.colori()["testo"]), 1))
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))

    def _vai(self, x):
        dur = self.f.durata()
        self.f.centra(dur * x / max(1, self.width()))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._vai(e.position().x())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._vai(e.position().x())


class GraficoStretch(QWidget):
    """Stretch di ogni battuta: rosso oltre il limite, arancio le battute visibili.
    Clic su una barra: si va a quella battuta."""

    SINISTRA = 40

    def __init__(self, f):
        super().__init__()
        self.f = f
        self.setFixedHeight(70)
        self.setMouseTracking(True)

    def paintEvent(self, _e):
        p = QPainter(self)
        try:
            self._disegna(p)
        finally:
            p.end()

    def _disegna(self, p):
        c = qt_tema.colori()
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(c["grafico"]))
        p.setFont(_font_piccolo(p))
        t = self.f.cur
        if w < 60 or not (t and t.plan is not None):
            p.setPen(QColor(c["testo2"]))
            p.drawText(self.rect(), Qt.AlignCenter, T("Il grafico compare dopo l'analisi"))
            return
        pl = t.plan
        s = np.asarray(pl.bar_stretch_pct, float)
        lim = t.settings.max_stretch
        scale = max(float(np.abs(s).max()) if len(s) else 0.0, lim) * 1.15
        xl, xr = self.SINISTRA, w - 6
        mid = h / 2
        k = (h / 2 - 8) / scale
        for v in (lim, -lim):
            y = mid - v * k
            p.setPen(QPen(QColor(c["rosso"]), 1, Qt.DashLine))
            p.drawLine(QPointF(xl, y), QPointF(xr, y))
            p.drawText(QRectF(0, y - 8, xl - 4, 16), Qt.AlignRight | Qt.AlignVCenter,
                       f"{v:+g}%")
        p.setPen(QPen(QColor(c["testo2"]), 1))
        p.drawLine(QPointF(xl, mid), QPointF(xr, mid))
        p.drawText(QRectF(0, mid - 8, xl - 4, 16), Qt.AlignRight | Qt.AlignVCenter, "0")
        n = len(s)
        if not n:
            return
        bw = (xr - xl) / n
        p.setPen(Qt.NoPen)
        v0, v1 = self.f.view
        rossi = set(pl.flagged_bars)
        for i, v in enumerate(s):
            a, _b = self.f.bar_span(t, i)
            visibile = a is not None and v0 <= a <= v1
            col = c["rosso"] if i in rossi else (c["accento"] if visibile else c["onda"])
            x = xl + i * bw
            y = mid - v * k
            p.fillRect(QRectF(x + bw * 0.12, min(mid, y), max(1.0, bw * 0.76), abs(mid - y)),
                       QColor(col))

    def battuta_a(self, x):
        t = self.f.cur
        if not (t and t.plan is not None):
            return None
        n = len(t.plan.bar_stretch_pct)
        if not n or x < self.SINISTRA - 2:
            return None
        return int(min(n - 1, max(0, (x - self.SINISTRA) / max(1, self.width() - 6 -
                                                                self.SINISTRA) * n)))

    def mousePressEvent(self, e):
        i = self.battuta_a(e.position().x())
        if i is not None and e.button() == Qt.LeftButton:
            self.f.vai_alla_battuta(i)

    def mouseMoveEvent(self, e):
        i = self.battuta_a(e.position().x())
        t = self.f.cur
        if i is None or t is None:
            QToolTip.hideText()
            return
        v = t.plan.bar_stretch_pct[i]
        testo = T(f"Battuta {i + 1}: stretch {v:+.2f}%".replace(".", ","))
        if i in t.plan.flagged_bars:
            testo += " · " + T(f"oltre il limite di ±{t.settings.max_stretch:g}%"
                               .replace(".", ","))
        QToolTip.showText(e.globalPosition().toPoint(), testo, self)
