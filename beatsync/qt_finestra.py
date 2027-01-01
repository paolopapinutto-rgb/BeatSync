"""Finestra nuova di BeatSync (PySide6), con la grafica di AudioOptimizer.

In costruzione, un passo alla volta (dalla 0.9.6):
  2. tema, barra in alto, lista dei brani, apertura, analisi ed esportazione
  3. forma d'onda con griglia, cue, selezione e grafico dello stretch (qt_onda.py)
  4. le cinque schede delle impostazioni (qt_impostazioni.py)
  5. ascolto, A/B, metronomo con lucina, logo di avvio  ← qui
Finché non è completa si apre solo se scelta dalla finestra classica (Info → «Prova la
finestra nuova»); «Classica» in Informazioni → Impostazioni riporta a quella di prima.

Il lavoro pesante (caricamento, analisi, esportazione) gira in un thread a parte, uno alla
volta come nella finestra classica; l'interfaccia legge i messaggi ogni 40 ms.
"""
import os
import queue
import subprocess
import sys
import threading
import time
import traceback

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QGridLayout, QAbstractItemView, QApplication, QCheckBox, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSlider,
                               QStyle, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)

import numpy as np

from . import __build__, __version__, config, i18n, qt_tema
from .audio_io import AUDIO_EXT, find_tool
from .djgrid import CUE_COLORS, cue_hex
from .i18n import T
from .key import camelot
from .effects import active_effects
from .key import KEY_IDS
from .qt_impostazioni import PannelloImpostazioni
from .ascolto import Ascolto
from .qt_onda import GraficoStretch, Onda, Panoramica, fmt_time
from .session import (DEFAULT_MAX_BPM, DEFAULT_MIN_BPM, MIN_BEAT_GAP, Settings,
                      Track)
from .warp import rubberband_available
from .waveform import Peaks

GITHUB = "https://github.com/paolopapinutto-rgb/BeatSync"


# ------------------------------------------------------------------ pezzi dell'interfaccia
def _scheda(nome="scheda"):
    f = QFrame()
    f.setObjectName(nome)
    return f


def _etichetta(testo="", nome=None, a_capo=False):
    lb = QLabel(T(testo) if testo else "")
    if nome:
        lb.setObjectName(nome)
    lb.setWordWrap(a_capo)
    return lb


def _bottone(testo, azione=None, nome=None, suggerimento=None):
    b = QPushButton(T(testo))
    if nome:
        b.setObjectName(nome)
    if azione:
        b.clicked.connect(azione)
    if suggerimento:
        b.setToolTip(T(suggerimento))
    b.setCursor(Qt.PointingHandCursor)
    return b


class Logo(QWidget):
    """La «Q» quadrata: quadrato bianco con il quadratino arancio, su fondo nero."""

    def __init__(self, lato=30):
        super().__init__()
        self.setFixedSize(lato, lato)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.width()
        p.setPen(QPen(qt_tema.colore("bordo"), 1))
        p.setBrush(QColor("#0c0d10"))
        p.drawRoundedRect(QRectF(0.5, 0.5, s - 1, s - 1), s * 0.27, s * 0.27)
        k = s / 30.0
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#ffffff"), 3 * k))
        p.drawRect(QRectF(8.5 * k, 8.5 * k, 11 * k, 11 * k))
        p.fillRect(QRectF(19 * k, 19 * k, 5 * k, 5 * k), QColor("#ff8a3d"))
        p.end()


def icona():
    """Icona del programma per la barra del titolo e la barra delle applicazioni: la «Q»
    quadrata del logo, disegnata qui (così arriva anche con l'aggiornamento leggero)."""
    ic = QIcon()
    for lato in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(lato, lato)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0c0d10"))
        p.drawRoundedRect(QRectF(0, 0, lato, lato), lato * 0.22, lato * 0.22)
        k = lato / 30.0
        spessore = max(1.5, 3.4 * k)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#ffffff"), spessore))
        p.drawRect(QRectF(7.5 * k, 7.5 * k, 12.5 * k, 12.5 * k))
        p.fillRect(QRectF(19 * k, 19 * k, 5.5 * k, 5.5 * k), QColor("#ff8a3d"))
        p.end()
        ic.addPixmap(pm)
    return ic


class Led(QWidget):
    """Lucina del battito: rossa sul «1», verde sugli altri battiti, spenta tra uno e
    l'altro."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(14, 14)
        self.stato = None

    def imposta(self, stato):
        self.stato = stato
        self.update()

    def paintEvent(self, _e):
        c = qt_tema.colori()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        col = {"down": c["rosso"], "beat": c["verde"]}.get(self.stato, c["bordo"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(col))
        p.drawEllipse(QRectF(1, 1, 12, 12))
        p.end()


class DelegatoBrani(QStyledItemDelegate):
    """Riga della lista: pallino del semaforo, nome, BPM e tonalità a destra."""

    def __init__(self, finestra):
        super().__init__()
        self.f = finestra

    def sizeHint(self, option, index):
        return QSize(200, 40)

    def paint(self, p, option, index):
        t = index.data(Qt.UserRole)
        if t is None:
            return
        c = qt_tema.colori()
        r = option.rect.adjusted(2, 1, -2, -1)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if option.state & QStyle.State_Selected:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["selezione"]))
            p.drawRoundedRect(QRectF(r), 8, 8)
        elif option.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["pannello2"]))
            p.drawRoundedRect(QRectF(r), 8, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c[self.f.colore_stato(t)]))
        p.drawEllipse(QRectF(r.left() + 10, r.center().y() - 5, 10, 10))
        destra = self.f.testo_destra(t)
        fm = option.fontMetrics
        p.setPen(QColor(c["testo2"]))
        f2 = p.font()
        f2.setPointSizeF(max(7.0, f2.pointSizeF() - 1))
        p.setFont(f2)
        wd = p.fontMetrics().horizontalAdvance(destra) if destra else 0
        if destra:
            p.drawText(QRectF(r.right() - wd - 10, r.top(), wd + 2, r.height()),
                       Qt.AlignVCenter | Qt.AlignLeft, destra)
        p.setFont(option.font)
        p.setPen(QColor(c["testo"]))
        spazio = r.width() - 30 - wd - 22
        nome = fm.elidedText(t.name, Qt.ElideMiddle, max(20, spazio))
        p.drawText(QRectF(r.left() + 30, r.top(), spazio, r.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, nome)
        p.restore()


class Finestra(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"BeatSync {__version__} – " + T("Griglia e Sincronizzazione"))
        self.tracks = []
        self.cur = None
        self.defaults = config.load_defaults(Settings)
        self.jobs = queue.Queue()
        self.ui_q = queue.Queue()
        self._pending = set()
        self._active = 0
        self._an_done = self._an_total = 0
        self._job_label, self._job_t0 = "", None
        self._update_info = None
        # vista della forma d'onda: tratto visibile (s), punto di ascolto, versione, selezione
        self.view = [0.0, 10.0]
        self.cursor = 0.0
        self.synced = False
        self.sel = None
        self.sel_synced = False
        self._msg_limite = None
        # ascolto (audio pronto, A/B e correzioni senza fermarsi: ascolto.py)
        self.ascolto = Ascolto(post=lambda fn: self.ui_q.put(("call", fn)),
                               on_change=self._ascolto_cambiato,
                               on_status=self._ascolto_stato,
                               on_errore=self._scheda_occupata)
        self.ascolto.player.uscita = config.load_value("uscita_audio", "") or ""
        self._led_stato = None
        self._costruisci()
        self.setAcceptDrops(True)
        threading.Thread(target=self._worker, daemon=True, name="BeatSync-lavori").start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)
        self.aggiorna_tutto()
        self.log("Finestra nuova: per tornare a quella di prima c'è «Classica» in "
                 "Informazioni → Impostazioni.")
        if not find_tool("ffmpeg"):
            self.log("⚠ ffmpeg non trovato: posso aprire solo file WAV.")
        QTimer.singleShot(3000, self.cerca_aggiornamenti)
        threading.Thread(target=self._avvia_audio, daemon=True,
                         name="BeatSync-avvio-audio").start()

    def _avvia_audio(self):
        """Avvia subito il processo audio separato (0.9.11), così il primo play è pronto."""
        p = self.player
        p.prepara_processo()
        if p.in_processo:
            self.ui_q.put(("log", "Ascolto in un processo separato: niente gracchi"))
        elif p.motivo_locale:
            self.ui_q.put(("log", "Ascolto nel programma (il processo audio non è partito: "
                                  f"{p.motivo_locale})"))

    # ============================================================ costruzione
    def _costruisci(self):
        radice = QWidget()
        radice.setObjectName("radice")
        self.setCentralWidget(radice)
        v = QVBoxLayout(radice)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(12)
        v.addWidget(self._testata())
        corpo = QHBoxLayout()
        corpo.setSpacing(12)
        corpo.addWidget(self._lista(), 0)
        corpo.addWidget(self._centro(), 1)
        corpo.addWidget(self._impostazioni(), 0)
        v.addLayout(corpo, 1)
        v.addWidget(self._piede())
        self.resize(1360, 880)
        self.setMinimumSize(1180, 700)
        QShortcut(QKeySequence(QKeySequence.Open), self).activated.connect(self.apri_brani)
        QShortcut(QKeySequence(Qt.Key_Delete), self).activated.connect(self._tasto_canc)
        QShortcut(QKeySequence(Qt.Key_Escape), self).activated.connect(self._tasto_esc)
        QShortcut(QKeySequence(QKeySequence.Undo), self).activated.connect(self.annulla_taglio)
        QShortcut(QKeySequence(Qt.Key_Space), self).activated.connect(self.toggle_play)
        QShortcut(QKeySequence(QKeySequence.Save), self).activated.connect(self.esporta_corrente)
        for tasto in (Qt.Key_B, Qt.Key_Tab):            # A/B come nella finestra classica
            QShortcut(QKeySequence(tasto), self).activated.connect(
                lambda: self.set_vista(not self.synced))
        for n in range(8):                              # 1–8: hot cue in quel punto
            QShortcut(QKeySequence(str(n + 1)), self).activated.connect(
                lambda n=n: self.aggiungi_cue(n))

    def _testata(self):
        s = _scheda()
        h = QHBoxLayout(s)
        h.setContentsMargins(16, 10, 16, 10)
        h.setSpacing(10)
        h.addWidget(Logo())
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(_etichetta("BeatSync", "titolo"))
        sub = QLabel(T("Griglia e Sincronizzazione").upper() + f" · {__version__}")
        sub.setObjectName("sottotitolo")
        col.addWidget(sub)
        h.addLayout(col)
        h.addSpacing(16)
        h.addWidget(_bottone("Apri brani", self.apri_brani, "primario",
                             "Apri uno o più brani (Ctrl+O); puoi anche trascinarli qui"))
        h.addWidget(_bottone("Apri cartella", self.apri_cartella))
        self.btn_export = _bottone("Esporta", self.esporta_corrente, "primario")
        h.addWidget(self.btn_export)
        self.btn_export_all = _bottone("Esporta tutti", self.esporta_tutti)
        h.addWidget(self.btn_export_all)
        h.addStretch(1)
        self.btn_update = _bottone("Aggiorna", self.installa_aggiornamento, "aggiorna")
        self.btn_update.hide()
        h.addWidget(self.btn_update)
        h.addWidget(_bottone("ⓘ  Informazioni", self.info, "piccolo",
                             "Versione, guida, aggiornamenti, tema e finestra classica"))
        return s

    def _lista(self):
        s = _scheda()
        s.setFixedWidth(250)
        v = QVBoxLayout(s)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(10)
        r = QHBoxLayout()
        r.addWidget(_etichetta("Brani", "sezione"))
        r.addStretch(1)
        self.lbl_conta = _etichetta("", "nota")
        r.addWidget(self.lbl_conta)
        v.addLayout(r)
        self.lst = QListWidget()
        self.lst.setItemDelegate(DelegatoBrani(self))
        self.lst.setMouseTracking(True)
        self.lst.setSelectionMode(QAbstractItemView.SingleSelection)
        self.lst.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lst.customContextMenuRequested.connect(self._menu_lista)
        self.lst.currentRowChanged.connect(self._riga_scelta)
        v.addWidget(self.lst, 1)
        self.lbl_vuota = _etichetta("Apri dei brani con «Apri brani», «Apri cartella» "
                                    "o trascinandoli qui.", "nota", a_capo=True)
        v.addWidget(self.lbl_vuota)
        return s

    def _centro(self):
        s = _scheda()
        v = QVBoxLayout(s)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(18)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.lbl_brano = _etichetta("Nessun brano", "brano")
        self.lbl_brano.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col.addWidget(self.lbl_brano)
        self.lbl_sub = _etichetta("Apri un brano per vedere forma d'onda e griglia", "etichetta")
        self.lbl_sub.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        col.addWidget(self.lbl_sub)
        top.addLayout(col, 1)

        # BPM, tonalità e metronomo in una griglia a due righe: titoli sulla stessa
        # riga, valori appoggiati sulla stessa linea in basso
        dati = QGridLayout()
        dati.setHorizontalSpacing(18)
        dati.setVerticalSpacing(0)
        sotto = Qt.AlignLeft | Qt.AlignBottom
        for colonna, titolo in enumerate(("BPM", "Tonalità")):
            dati.addWidget(_etichetta(titolo, "etichetta"), 0, colonna, sotto)
        self.lbl_bpm = _etichetta("–", "bpm")
        self.lbl_key = _etichetta("–", "valore")
        dati.addWidget(self.lbl_bpm, 1, 0, sotto)
        dati.addWidget(self.lbl_key, 1, 1, sotto)
        # metronomo: casella, lucina del battito, volume
        self.cb_metro = QCheckBox(T("Metronomo"))
        self.cb_metro.setToolTip(T("Clic su ogni battito durante l'ascolto"))
        self.cb_metro.toggled.connect(self._metro_cambiato)
        dati.addWidget(self.cb_metro, 0, 2, sotto)
        mr = QHBoxLayout()
        mr.setSpacing(6)
        self.led = Led()
        mr.addWidget(self.led)
        self.sl_metro = QSlider(Qt.Horizontal)
        self.sl_metro.setRange(0, 200)
        self.sl_metro.setFixedWidth(84)
        self.sl_metro.setToolTip(T("Volume del metronomo"))
        try:
            vol = float(config.load_value("volume_metronomo", 100))
        except (TypeError, ValueError):
            vol = 100.0
        self.sl_metro.setValue(int(min(200, max(0, vol))))
        self.sl_metro.valueChanged.connect(self._metro_volume)
        mr.addWidget(self.sl_metro)
        dati.addLayout(mr, 1, 2, Qt.AlignLeft | Qt.AlignVCenter)
        top.addLayout(dati)
        self._timer_metro = QTimer(self)
        self._timer_metro.setSingleShot(True)
        self._timer_metro.setInterval(500)
        self._timer_metro.timeout.connect(
            lambda: config.save_value("volume_metronomo", int(self.sl_metro.value())))
        self.lbl_badge = _etichetta("", "badge_ok")
        self.lbl_badge.hide()
        top.addWidget(self.lbl_badge, 0, Qt.AlignVCenter)
        v.addLayout(top)

        barra = QHBoxLayout()
        barra.setSpacing(6)
        self.btn_play = _bottone("▶  Ascolta", self.toggle_play, "primario",
                                 "Ascolta dal punto di ascolto (barra spaziatrice)")
        self.btn_play.setMinimumWidth(110)
        barra.addWidget(self.btn_play)
        self.btn_ab = _bottone("A/B", lambda: self.set_vista(not self.synced), None,
                               "Passa tra originale e sincronizzato senza fermare l'ascolto")
        barra.addWidget(self.btn_ab)
        barra.addSpacing(10)
        self.btn_orig = _bottone("Originale", lambda: self.set_vista(False), "segmento")
        self.btn_sync = _bottone("Sincronizzato", lambda: self.set_vista(True), "segmento")
        for b in (self.btn_orig, self.btn_sync):
            b.setCheckable(True)
        self.btn_orig.setChecked(True)
        barra.addWidget(self.btn_orig)
        barra.addWidget(self.btn_sync)
        barra.addSpacing(10)
        self.btn_cue = _bottone("Cue", self.aggiungi_cue, None,
                                "Mette un cue nel punto di ascolto, sul battito più vicino")
        self.btn_taglia = _bottone("Taglia", self.taglia, None,
                                   "Taglia il tratto selezionato (trascina sulla forma d'onda)")
        self.btn_annulla = _bottone("↶", self.annulla_taglio, None,
                                    "Annulla l'ultimo taglio (Ctrl+Z)")
        for b in (self.btn_cue, self.btn_taglia, self.btn_annulla):
            barra.addWidget(b)
        barra.addStretch(1)
        v.addLayout(barra)
        # panoramica con lo zoom accanto
        rp = QHBoxLayout()
        rp.setSpacing(6)
        self.pano = Panoramica(self)
        rp.addWidget(self.pano, 1)
        self.cb_segui = QCheckBox(T("Segui"))
        self.cb_segui.setChecked(True)
        self.cb_segui.setToolTip(T("Durante l'ascolto la forma d'onda segue la riproduzione"))
        rp.addWidget(self.cb_segui)
        for testo, azione, aiuto in (
                ("−", lambda: self.zoom(1.5), "Allontana (Ctrl+rotella)"),
                ("+", lambda: self.zoom(1 / 1.5), "Avvicina (Ctrl+rotella)"),
                ("8 battute", lambda: self.zoom_battute(8), None),
                ("Tutto", self.zoom_tutto, None)):
            rp.addWidget(_bottone(testo, azione, "zoom", aiuto))
        v.addLayout(rp)
        self.onda = Onda(self)
        v.addWidget(self.onda, 1)
        r = QHBoxLayout()
        r.addWidget(_etichetta("Stretch per battuta", "etichetta"))
        r.addWidget(_etichetta("clic su una barra per andarci · rosso = oltre il limite", "nota"))
        r.addStretch(1)
        v.addLayout(r)
        self.grafico = GraficoStretch(self)
        v.addWidget(self.grafico)

        v.addWidget(_etichetta("Registro", "sezione"))
        self.registro = QPlainTextEdit()
        self.registro.setReadOnly(True)
        self.registro.setMaximumBlockCount(2000)
        self.registro.setFixedHeight(96)
        v.addWidget(self.registro)
        return s

    def _impostazioni(self):
        s = _scheda()
        s.setFixedWidth(380)
        v = QVBoxLayout(s)
        v.setContentsMargins(14, 14, 14, 14)
        self.pannello = PannelloImpostazioni(self)
        self.tabs = self.pannello
        self._timer_imp = QTimer(self)
        self._timer_imp.setSingleShot(True)
        self._timer_imp.setInterval(400)
        self._timer_imp.timeout.connect(self.applica_impostazioni)
        self.pannello.cambiato.connect(self._timer_imp.start)
        self._timer_salva = QTimer(self)
        self._timer_salva.setSingleShot(True)
        self._timer_salva.setInterval(1500)
        self._timer_salva.timeout.connect(lambda: config.save_defaults(self.defaults))
        an = QWidget()
        al = QVBoxLayout(an)
        al.setContentsMargins(4, 12, 4, 4)
        al.setSpacing(8)
        self.lbl_an_titolo = _etichetta("", "sezione")
        al.addWidget(self.lbl_an_titolo)
        self.tab_an = QTableWidget(0, 2)
        self.tab_an.horizontalHeader().hide()
        self.tab_an.verticalHeader().hide()
        self.tab_an.setShowGrid(False)
        self.tab_an.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tab_an.setSelectionMode(QAbstractItemView.NoSelection)
        self.tab_an.setFocusPolicy(Qt.NoFocus)
        self.tab_an.setWordWrap(False)
        self.tab_an.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tab_an.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        al.addWidget(self.tab_an, 1)
        self.lbl_avvisi = _etichetta("", "avvisi", a_capo=True)
        al.addWidget(self.lbl_avvisi)
        self.tabs.addTab(an, T("Analisi"))
        self.tabs.setCurrentIndex(0)
        self.pannello.carica(self.defaults)
        v.addWidget(self.tabs)
        return s

    def _piede(self):
        s = _scheda()
        h = QHBoxLayout(s)
        h.setContentsMargins(14, 6, 14, 6)
        self.lbl_stato = _etichetta("Pronto", "stato")
        self.lbl_stato.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h.addWidget(self.lbl_stato, 1)
        self.prog = QProgressBar()
        self.prog.setFixedWidth(180)
        self.prog.setTextVisible(False)
        self.prog.hide()
        h.addWidget(self.prog)
        return s

    # ============================================================ lavori in sottofondo
    def submit(self, label, fn, on_done=None, key=None):
        if key is not None:
            if key in self._pending:
                return
            self._pending.add(key)
        self._active += 1
        self.jobs.put((label, fn, on_done, key))
        self._occupato()

    def _worker(self):
        while True:
            label, fn, on_done, key = self.jobs.get()
            self.ui_q.put(("status", label))
            try:
                res = fn()
                self.ui_q.put(("done", on_done, res, key))
            except Exception as e:  # noqa: BLE001
                self.ui_q.put(("error", label, e, traceback.format_exc(), key))

    def _post(self, kind, *args):
        self.ui_q.put((kind, *args))

    def _tick(self):
        try:
            while True:
                msg = self.ui_q.get_nowait()
                kind = msg[0]
                if kind == "status":
                    self._job_label, self._job_t0 = msg[1], time.monotonic()
                    self.lbl_stato.setText(T(msg[1]))
                elif kind == "log":
                    self.log(msg[1])
                elif kind == "progress":
                    self._passi(msg[1], msg[2])
                elif kind == "refresh":
                    self.aggiorna_tutto()
                elif kind == "update":
                    self._mostra_aggiornamento(msg[1])
                elif kind == "call":
                    msg[1]()
                elif kind in ("done", "error"):
                    self._pending.discard(msg[-1])
                    self._active = max(0, self._active - 1)
                    if kind == "done" and msg[1]:
                        msg[1](msg[2])
                    elif kind == "error":
                        self.log(f"✗ {msg[1]}: {msg[2]}")
                        print(msg[3], file=sys.stderr)
                        self.aggiorna_tutto()
                    self._occupato()
        except queue.Empty:
            pass
        self._aggiorna_ascolto()
        if self.ascolto.in_preparazione:      # avviso lampeggiante sopra l'onda
            self.onda.testina()
        if self._active > 0 and self._job_t0 is not None:
            el = int(time.monotonic() - self._job_t0)
            if el >= 2:
                self.lbl_stato.setText(f"{T(self._job_label)}  {el // 60}:{el % 60:02d}")

    def _occupato(self):
        if self._active > 0:
            self.prog.show()
            if self.prog.maximum() != 0 and self._an_total <= 1:
                self.prog.setRange(0, 0)            # in corso, senza percentuale
        else:
            self.prog.hide()
            self.prog.setRange(0, 0)
            self._an_done = self._an_total = 0
            self._job_t0 = None
            self.lbl_stato.setText(T("Pronto"))

    def _passi(self, fatti, totale):
        if totale > 1:
            self.prog.setRange(0, totale)
            self.prog.setValue(fatti)

    def log(self, testo):
        self.registro.appendPlainText(time.strftime("%H:%M:%S  ") + T(testo))

    # ============================================================ brani
    def _partenza(self, cosa):
        """Cartella da cui parte la finestra per aprire i brani (vedi
        config.cartella_di_partenza); la scrive nel registro."""
        c = config.cartella_di_partenza(getattr(self, "_cartella_sessione", ""))
        if c:
            self.log(f"{cosa}: parto da {os.path.normpath(c)}")
        return c.replace("\\", "/")

    def _usata(self, cartella):
        cartella = os.path.normpath(cartella)
        self._cartella_sessione = cartella
        config.ricorda_cartella("cartella_brani", cartella)

    def apri_brani(self):
        est = " ".join("*" + e for e in AUDIO_EXT)
        paths, _ = QFileDialog.getOpenFileNames(self, T("Scegli i brani"),
                                                self._partenza("Apri brani"),
                                                f"{T('Audio')} ({est});;{T('Tutti i file')} (*)")
        if paths:
            self._usata(os.path.dirname(paths[0]))
            self.aggiungi(paths)

    def apri_cartella(self, cartella=None):
        cartella = cartella or QFileDialog.getExistingDirectory(
            self, T("Scegli la cartella con i brani"), self._partenza("Apri cartella"))
        if not cartella:
            return
        self._usata(cartella)
        paths = _audio_in(cartella)
        if not paths:
            QMessageBox.information(self, T("Apri cartella"),
                                    T("Nella cartella non ci sono brani audio."))
            return
        if len(paths) > 200 and QMessageBox.question(
                self, T("Apri cartella"),
                T(f"La cartella contiene {len(paths)} brani. Aprirli tutti?")) \
                != QMessageBox.Yes:
            return
        self.log(f"Cartella {cartella}: {len(paths)} brani")
        self.aggiungi(paths)

    def aggiungi(self, paths):
        if not find_tool("ffmpeg") and any(
                not p.lower().endswith((".wav", ".wave")) for p in paths):
            QMessageBox.warning(self, T("ffmpeg mancante"),
                                T("Senza ffmpeg posso aprire solo file WAV."))
            paths = [p for p in paths if p.lower().endswith((".wav", ".wave"))]
        nuovi = []
        for p in paths:
            if any(t.path == p for t in self.tracks):
                continue
            s = self.defaults.copy()
            s.bpm, s.min_bpm, s.max_bpm = 0.0, DEFAULT_MIN_BPM, DEFAULT_MAX_BPM
            t = Track(p, s)
            self.tracks.append(t)
            nuovi.append(t)
        if not nuovi:
            return
        self.aggiorna_lista()
        self.seleziona(nuovi[0])
        self._an_total += len(nuovi)
        for t in nuovi:
            self._analizza(t, prima_volta=True)

    def _analizza(self, t, prima_volta=False):
        def job():
            if not t.loaded:
                self._post("status", f"Carico {t.name}…")
                t.load()
                t.peaks_orig = Peaks(t.audio, t.sr)
                self._post("refresh")
            n = f" {self._an_done + 1}/{self._an_total}" if self._an_total > 1 else ""
            ripreso = prima_volta and t.restore()
            if t.cuts:
                t.peaks_orig = Peaks(t.audio, t.sr)
            if ripreso:
                self._importa_cue(t)
                self._an_done += 1
                self._post("progress", self._an_done, self._an_total)
                return t
            self._post("status", f"Analizzo{n} {t.name}…")
            try:
                t.analyze()
            finally:
                self._an_done += 1
                self._post("progress", self._an_done, self._an_total)
            if prima_volta:
                self._importa_cue(t)
            return t

        def done(tr):
            p = tr.plan
            src = " (dalla memoria, senza rianalizzare)" if tr.from_memory else ""
            self.log(f"{tr.name}{src}: {p.bpm_raw_median:.2f} BPM → {p.bpm_target:g} BPM, "
                     f"{len(p.bar_src_durations)} battute, stretch "
                     f"{p.bar_stretch_pct.min():+.2f}…{p.bar_stretch_pct.max():+.2f}%")
            if getattr(tr, "ai_message", None):
                self.log("  " + tr.ai_message)
            if getattr(tr, "cue_message", None):
                self.log("  " + tr.cue_message)
                tr.cue_message = None
            if not tr.from_memory and tr.timings_text():
                self.log("  " + tr.timings_text())
            for w in p.warnings:
                self.log("  ⚠ " + w)
            if tr is self.cur and prima_volta:
                self.zoom_battute(inizio=True)
            self.aggiorna_tutto()
            if tr is self.cur and self.synced:
                self.ensure_preview(tr)

        t.error = None
        self.submit(f"Analizzo {t.name}…", self._con_errore(t, job), done,
                    key=("analyze", id(t)))

    @staticmethod
    def _importa_cue(t):
        """Hot cue e loop già messi nei programmi DJ (se il brano non ne ha ancora)."""
        try:
            t.importa_cue(config.fonti_cue())
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _con_errore(t, job):
        def run():
            try:
                return job()
            except Exception as e:
                t.error = str(e)
                raise
        return run

    def rimuovi(self):
        t = self.cur
        if not t:
            return
        i = self.tracks.index(t)
        self.tracks.remove(t)
        self.cur = None
        self.aggiorna_lista()
        if self.tracks:
            self.seleziona(self.tracks[min(i, len(self.tracks) - 1)])
        else:
            self.aggiorna_tutto()

    def rianalizza(self, t):
        t.from_memory = False
        t.error = None
        self.log(f"Rianalizzo {t.name} da capo")
        self._analizza(t)
        self.aggiorna_lista()

    def _menu_lista(self, pos):
        item = self.lst.itemAt(pos)
        if item is None:
            return
        t = item.data(Qt.UserRole)
        self.seleziona(t)
        m = QMenu(self)
        a1 = m.addAction(T("Rianalizza"))
        a2 = m.addAction(T("Rimuovi"))
        scelta = m.exec(self.lst.viewport().mapToGlobal(pos))
        if scelta is a1:
            self.rianalizza(t)
        elif scelta is a2:
            self.rimuovi()

    def _riga_scelta(self, riga):
        if 0 <= riga < len(self.tracks) and self.tracks[riga] is not self.cur:
            self.seleziona(self.tracks[riga])

    def seleziona(self, t):
        cambiato = t is not self.cur
        if cambiato:
            self._applica_ora()                   # modifiche in sospeso: al brano di prima
            if self.player.playing:
                self.stop_play()
            self.ascolto.svuota()
        self.cur = t
        if cambiato:
            self.sel = None
            self.cursor = 0.0
            if t is not None and t.analyzed and t.plan is not None:
                self.zoom_battute(inizio=True, ridisegna=False)
            else:
                self.view = [0.0, max(10.0, (t.duration if t and t.loaded else 0) or 10.0)]
            if t is not None and t.settings.elastic:
                self.synced = False
            if t is not None and self.synced:
                self.ensure_preview(t)
            self.pannello.carica(t.settings if t is not None else self.defaults)
        if t in self.tracks:
            i = self.tracks.index(t)
            if self.lst.currentRow() != i:
                self.lst.setCurrentRow(i)
        self.aggiorna_tutto()

    # ============================================================ esportazione
    def esporta_corrente(self):
        self._applica_ora()
        t = self.cur
        if not (t and t.analyzed):
            QMessageBox.information(self, T("Esporta"),
                                    T("Apri e analizza un brano prima di esportare."))
            return
        cartella = (config.cartella_impostata("cartella_destinazione")
                    or os.path.dirname(t.path) or ".")
        if t.settings.elastic:
            ext = os.path.splitext(t.path)[1]
            out, _ = QFileDialog.getSaveFileName(
                self, T("Salva la copia con griglia elastica (audio identico all'originale)"),
                os.path.join(cartella, os.path.basename(t.default_output())),
                f"{ext.lstrip('.').upper() or 'Audio'} (*{ext})")
        else:
            out, _ = QFileDialog.getSaveFileName(
                self, T("Salva il brano sincronizzato"),
                os.path.join(cartella, os.path.basename(t.default_output())),
                "WAV (*.wav);;AIFF (*.aiff *.aif);;FLAC (*.flac);;MP3 (*.mp3)")
        if out:
            self._esporta([(t, out)])

    def esporta_tutti(self):
        self._applica_ora()
        if not self.tracks:
            return
        fissa = config.cartella_impostata("cartella_destinazione")
        if fissa:                       # scelta in Informazioni → Impostazioni: niente domande
            self.log(f"Esporta tutti: salvo in {os.path.normpath(fissa)}")
            self._esporta(nomi_di_uscita(self.tracks, fissa))
            return
        r = QMessageBox.question(
            self, T("Esporta tutti"),
            T("Salvare ogni file nella stessa cartella del brano originale?\n\n"
              "Sì = stessa cartella   ·   No = scegli una cartella"),
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
        if r == QMessageBox.Cancel:
            return
        cartella = None
        if r == QMessageBox.No:
            cartella = QFileDialog.getExistingDirectory(self, T("Cartella di destinazione"),
                                                        config.ultima_cartella("cartella_esporta"))
            if not cartella:
                return
            config.ricorda_cartella("cartella_esporta", cartella)
        self._esporta(nomi_di_uscita(self.tracks, cartella))

    def _esporta(self, items):
        def job():
            fatti = []
            for i, (t, out) in enumerate(items, 1):
                self._post("status", f"Esporto {i}/{len(items)}: {t.name}…")
                self._post("progress", i - 1, len(items))
                try:
                    if not t.analyzed:
                        t.analyze()
                    if (not t.settings.elastic and t.settings.engine != "wsola"
                            and rubberband_available()):
                        self._post("status", f"Esporto {i}/{len(items)}: {t.name} con Rubber "
                                             "Band (qualità alta, può richiedere qualche minuto)…")
                    path, extra = t.export(out)
                    fatti.append(path)
                    if t.exported_elastic:
                        self._post("log", f"✓ {t.name} → {path}  [griglia elastica: copia "
                                          "identica all'originale]")
                    else:
                        self._post("log", f"✓ {t.name} → {path}  [motore: {t.preview_engine}]")
                    for x in extra:
                        if x.endswith("_rekordbox.xml") and t.exported_elastic:
                            self._post("log", f"   griglia DJ: Rekordbox in {x}")
                        elif x.endswith("_rekordbox.xml"):
                            self._post("log", f"   griglia DJ: Serato nel file, Rekordbox in {x}")
                        elif x.endswith("_traktor.nml"):
                            self._post("log", f"   griglia DJ: Traktor in {x}")
                        elif x.startswith("("):
                            self._post("log", f"   {x}")
                except Exception as e:  # noqa: BLE001
                    t.error = str(e)
                    self._post("log", f"✗ {t.name}: {e}")
                self._post("refresh")
            self._post("progress", len(items), len(items))
            return fatti

        def done(lst):
            self.aggiorna_tutto()
            if lst:
                QMessageBox.information(self, T("Esporta"),
                                        T(f"Esportati {len(lst)} file.") + "\n\n" +
                                        "\n".join(lst[:8]) + ("\n…" if len(lst) > 8 else ""))
        self._an_total = max(self._an_total, len(items))
        self.submit("Esporto…", job, done, key=("export",))

    # ============================================================ aggiornamento della vista
    def colore_stato(self, t):
        if t.error:
            return "rosso"
        lev, _why = t.reliability()
        if lev == "verde":
            return "verde"
        if lev == "giallo":
            return "giallo"
        if lev == "rosso":
            return "rosso"
        return "testo2"

    def testo_destra(self, t):
        if t.error:
            return T("errore")
        if t.plan is None:
            return "…" if (t.loaded or not t.analyzed) else ""
        d = f"{t.plan.bpm_target:.2f}"
        if t.key is not None:
            d += f" · {camelot(t.key)}"
        return d

    def aggiorna_lista(self):
        self.lst.blockSignals(True)
        self.lst.clear()
        for t in self.tracks:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, t)
            it.setToolTip(t.path)
            self.lst.addItem(it)
        if self.cur in self.tracks:
            self.lst.setCurrentRow(self.tracks.index(self.cur))
        self.lst.blockSignals(False)
        n = len(self.tracks)
        fatti = sum(1 for t in self.tracks if t.plan is not None)
        self.lbl_conta.setText(T(f"{n} brani · {fatti} analizzati") if n else "")
        self.lbl_vuota.setVisible(n == 0)

    def aggiorna_tutto(self):
        if self.lst.count() != len(self.tracks):
            self.aggiorna_lista()
        else:
            self.lst.viewport().update()
            n = len(self.tracks)
            fatti = sum(1 for t in self.tracks if t.plan is not None)
            self.lbl_conta.setText(T(f"{n} brani · {fatti} analizzati") if n else "")
        self.btn_export.setEnabled(bool(self.cur and self.cur.analyzed))
        self.btn_export_all.setEnabled(bool(self.tracks))
        pronto = bool(self.cur and self.cur.analyzed and self.cur.plan is not None)
        elastica = bool(self.cur and self.cur.settings.elastic)
        self.btn_cue.setEnabled(pronto)
        self.btn_taglia.setEnabled(pronto and not elastica)
        self.btn_annulla.setEnabled(bool(self.cur and self.cur.cuts))
        self.btn_sync.setEnabled(not elastica)
        self.btn_orig.setChecked(not self.synced)
        self.btn_sync.setChecked(self.synced)
        self.ridisegna()
        t = self.cur
        self.pannello.mostra_correzioni(t)
        if not t:
            self.lbl_brano.setText(T("Nessun brano"))
            self.lbl_sub.setText(T("Apri un brano per vedere forma d'onda e griglia"))
            self.lbl_bpm.setText("–")
            self.lbl_key.setText("–")
            self.lbl_badge.hide()
            self.lbl_an_titolo.setText("")
            self.tab_an.setRowCount(0)
            self.lbl_avvisi.setText("")
            return
        self.lbl_brano.setText(t.name)
        if t.error:
            sub = T("Errore: ") + t.error
        elif t.plan is not None:
            p = t.plan
            modo = "per battuta" if p.mode == "bar" else "per battito"
            sub = T(f"{_tempo(t.duration)} · {t.sr} Hz · allineamento {modo}"
                    + (" · «1» corretto a mano" if t.manual_downbeat else "")
                    + (" · tagliato" if t.cuts else ""))
        else:
            sub = T("Analisi in corso…" if t.loaded else "Caricamento…")
        self.lbl_sub.setText(sub)
        self.lbl_sub.setToolTip(t.path)
        self.lbl_bpm.setText(f"{t.plan.bpm_target:.2f}" if t.plan is not None else "–")
        self.lbl_key.setText(camelot(t.key) if (t.plan is not None and t.key is not None)
                             else "–")
        lev, why = t.reliability()
        if lev:
            testo = {"verde": "Affidabile", "giallo": "Da controllare",
                     "rosso": "Da correggere"}[lev]
            self.lbl_badge.setText(T(testo))
            self.lbl_badge.setObjectName("badge_ok" if lev == "verde" else "badge_avviso")
            self.lbl_badge.style().unpolish(self.lbl_badge)
            self.lbl_badge.style().polish(self.lbl_badge)
            self.lbl_badge.show()
        else:
            self.lbl_badge.hide()
        self.lbl_an_titolo.setText(t.name)
        righe = t.summary_lines()
        self.tab_an.setRowCount(len(righe))
        for i, (k, v) in enumerate(righe):
            a = QTableWidgetItem(T(k))
            a.setForeground(qt_tema.colore("testo2"))
            b = QTableWidgetItem(T(v))
            b.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tab_an.setItem(i, 0, a)
            self.tab_an.setItem(i, 1, b)
        self.tab_an.resizeRowsToContents()
        avvisi = ["● " + T(w) for w in why if not w.startswith("errore")] \
            if lev in ("giallo", "rosso") else []
        if t.plan is not None:
            avvisi += ["⚠ " + T(w) for w in t.plan.warnings]
        self.lbl_avvisi.setText("\n".join(avvisi))

    # ============================================================ forma d'onda: vista
    def ridisegna(self):
        for w in (self.onda, self.pano, self.grafico):
            w.update()

    def stato(self, testo):
        self.lbl_stato.setText(T(testo))

    def peaks(self, t, synced):
        if synced:
            if (t.analyzed and t.preview_fresh(True)
                    and getattr(t, "peaks_sync_key", None) == t.preview_key):
                return t.peaks_sync
            return None
        return getattr(t, "peaks_orig", None)

    @staticmethod
    def map_time(t, x, to_synced):
        p = t.plan
        if p is None:
            return x
        if to_synced:
            y = np.interp(x * t.sr, p.src_anchor, p.tgt_anchor) / t.sr
        else:
            y = np.interp(x * t.sr, p.tgt_anchor, p.src_anchor) / t.sr
        return float(max(0.0, y))

    def durata(self):
        t = self.cur
        if not (t and t.loaded):
            return 10.0
        if self.synced and t.plan is not None:
            return t.plan.out_len / t.sr
        return t.duration

    def bar_span(self, t, i):
        """(inizio, fine) della battuta i nella vista attuale, o (None, None)."""
        try:
            if self.synced:
                return t.bar_time_synced(i), t.bar_time_synced(i + 1)
            d = t.analysis.downbeats
            if i + 1 >= len(d):
                return None, None
            return float(d[i]), float(d[i + 1])
        except Exception:  # noqa: BLE001
            return None, None

    def _limita(self):
        dur = self.durata()
        span = min(max(self.view[1] - self.view[0], 0.05), dur * 1.1 + 1)
        t0 = min(max(self.view[0], -span * 0.05), dur - span * 0.95)
        self.view = [t0, t0 + span]

    def zoom(self, fattore, centro=None):
        t0, t1 = self.view
        c = (t0 + t1) / 2 if centro is None else centro
        self.view = [c - (c - t0) * fattore, c + (t1 - c) * fattore]
        self._limita()
        self.ridisegna()

    def zoom_tutto(self):
        self.view = [0.0, self.durata()]
        self._limita()
        self.ridisegna()

    def zoom_battute(self, n=8, inizio=False, ridisegna=True):
        t = self.cur
        if not (t and t.analyzed and t.plan is not None):
            return self.zoom_tutto() if ridisegna else None
        if self.synced:
            bar, start = t.plan.bar_len, t.plan.first_downbeat_out / t.sr
        else:
            bar = float(np.median(t.plan.bar_src_durations))
            start = float(t.analysis.downbeats[0])
        beat = bar / t.settings.bpb
        c0 = max(-beat * 0.5, start - beat)
        c = (self.view[0] + self.view[1]) / 2
        if inizio or c < start + n * bar / 2:
            self.view = [c0, c0 + n * bar + beat]
        else:
            self.view = [c - n * bar / 2, c + n * bar / 2]
        self._limita()
        if ridisegna:
            self.ridisegna()

    def scorri(self, frazione):
        span = self.view[1] - self.view[0]
        self.view = [self.view[0] + span * frazione, self.view[1] + span * frazione]
        self._limita()
        self.ridisegna()

    def centra(self, tm):
        span = self.view[1] - self.view[0]
        self.view = [tm - span / 2, tm + span / 2]
        self._limita()
        self.ridisegna()

    def vai(self, tm):
        span = self.view[1] - self.view[0]
        self.view = [tm - span * 0.1, tm + span * 0.9]
        self._limita()
        self.cursor = max(0.0, tm)
        self.ridisegna()

    def vai_alla_battuta(self, i):
        t = self.cur
        a, _b = self.bar_span(t, i)
        if a is None and not self.synced:
            a = t.bar_time_original(min(i, len(t.analysis.downbeats) - 1))
        if a is not None:
            self.vai(a)
            self.stato(f"Battuta {i + 1}: stretch {t.plan.bar_stretch_pct[i]:+.2f}%"
                       .replace(".", ","))

    def set_vista(self, synced):
        """Originale o Sincronizzato: si resta nello stesso punto del brano."""
        t = self.cur
        synced = bool(synced) and not (t and t.settings.elastic)
        if synced == self.synced:
            self.aggiorna_tutto()
            return
        riprendi = scambiato = False
        if self.player.playing:                   # A/B: si continua nell'altra versione
            pos = self.player.position()
            stesso = self.play_track is t and self.play_synced == self.synced
            if pos is not None and stesso and t is not None and t.analyzed:
                self.cursor = pos
                scambiato = self.ascolto.scambia(t, synced, self.map_time(t, pos, synced))
                if not scambiato:
                    self.stop_play()
                    riprendi = True
            else:
                self.stop_play()
        self.synced = synced
        if t and t.analyzed and t.plan is not None:
            span = self.view[1] - self.view[0]
            c = self.map_time(t, (self.view[0] + self.view[1]) / 2, synced)
            self.view = [c - span / 2, c + span / 2]
            self.cursor = self.map_time(t, self.cursor, synced)
            if self.sel and self.sel_synced != synced:
                self.sel = (self.map_time(t, self.sel[0], synced),
                            self.map_time(t, self.sel[1], synced))
                self.sel_synced = synced
            self._limita()
            if synced:
                self.ensure_preview(t)
        self.aggiorna_tutto()
        if riprendi:
            self.start_play()

    def ensure_preview(self, t):
        """Anteprima sincronizzata (veloce) per la vista Sincronizzato."""
        if not (t and t.analyzed):
            return
        if t.preview_fresh(True) and getattr(t, "peaks_sync_key", None) == t.preview_key:
            return
        t.preview_error = None

        def job():
            try:
                t.render_preview(fast=True)
            except Exception as e:
                t.preview_error = str(e)
                raise
            t.peaks_sync = Peaks(t.preview, t.sr)
            t.peaks_sync_key = t.preview_key
            return t

        def done(tr):
            if not tr.preview_fresh(True):            # cambiato nel frattempo
                self.ensure_preview(tr)
            self.aggiorna_tutto()
        self.submit(f"Creo l'anteprima di {t.name}…", job, done, key=("render", id(t)))

    def dopo_correzione(self):
        """Dopo una correzione della griglia: si ridisegna e si rifà l'anteprima; se si
        sta ascoltando il brano, si continua (metronomo o audio nuovi al volo)."""
        if self.player.playing and self.play_track is self.cur:
            self.ascolto.rinnova(lambda t, x: self.map_time(t, x, True))
        self.aggiorna_tutto()
        if self.cur and self.synced:
            self.ensure_preview(self.cur)

    # ============================================================ selezione e tagli
    def set_selection(self, a, b, stato=True):
        dur = self.durata()
        a, b = sorted((float(a), float(b)))
        self.sel = (max(0.0, a), min(dur, b))
        self.sel_synced = self.synced
        if stato:
            a, b = self.sel
            self.stato(f"Selezione {fmt_time(a)} – {fmt_time(b)} ({b - a:.2f} s)"
                       .replace(".", ",") + " · Canc = taglia · Esc = togli selezione")
        self.ridisegna()

    def drop_selection(self):
        if not self.sel:
            return False
        self.sel = None
        self.stato("")
        return True

    def spiega_limite(self, i):
        """Sopra una battuta oltre il limite (zona rossa): spiega cos'è nella barra in basso."""
        if self.sel or self._active:
            return
        t = self.cur
        if i is None or t is None or t.plan is None:
            if self._msg_limite and self.lbl_stato.text() == self._msg_limite:
                self.lbl_stato.setText(T("Pronto"))
            self._msg_limite = None
            return
        msg = T(f"Battuta {i + 1}: stretch {t.plan.bar_stretch_pct[i]:+.1f}%, oltre il limite "
                f"di ±{t.settings.max_stretch:g}% · controlla la griglia qui (vista Originale) "
                f"o alza «Limite stretch %»".replace(".", ","))
        self._msg_limite = msg
        self.lbl_stato.setText(msg)

    def _tasto_canc(self):
        if self.sel:
            self.taglia()
        elif self.lst.hasFocus():
            self.rimuovi()

    def _tasto_esc(self):
        if self.drop_selection():
            self.ridisegna()

    def taglia(self):
        t = self.cur
        if not (t and t.loaded):
            return
        if t.settings.elastic:
            self.stato("Con «Solo griglia elastica» il brano non si taglia")
            return
        if not self.sel or self.sel[1] - self.sel[0] < 0.01:
            self.stato("Prima seleziona un tratto: trascina sulla forma d'onda")
            return
        a, b = self.sel
        if self.sel_synced:               # nella vista Sincronizzato: tempi dell'originale
            a, b = self.map_time(t, a, False), self.map_time(t, b, False)
        if b - a >= t.duration - 2.0:
            self.stato("Non puoi tagliare tutto il brano")
            return
        self.sel = None
        alla_fine = b >= t.duration - 0.005

        def job():
            if not t.cut(a, b):
                return None
            t.peaks_orig = Peaks(t.audio, t.sr)
            return t

        def done(tr):
            if tr is None:
                self.stato("Tratto troppo corto: niente da tagliare")
                return
            dove = ("all'inizio" if a <= 0.005 else
                    ("alla fine" if alla_fine else f"a {fmt_time(a)}"))
            self.log(f"Tagliati {b - a:.2f} s {dove}".replace(".", ",")
                     + " (Ctrl+Z per annullare)")
            self._dopo_taglio(tr, a)
        self.submit(f"Taglio {t.name}…", job, done, key=("cut", id(t)))

    def annulla_taglio(self, tutti=False):
        t = self.cur
        if not (t and t.loaded and t.cuts):
            self.stato("Nessun taglio da annullare")
            return
        self.sel = None
        a = 0.0 if tutti else t.cuts[-1][0]

        def job():
            t.undo_cut(tutti)
            t.peaks_orig = Peaks(t.audio, t.sr)
            return t

        def done(tr):
            self.log("Tutti i tagli annullati" if tutti else "Ultimo taglio annullato")
            self._dopo_taglio(tr, a)
        self.submit(f"Annullo il taglio di {t.name}…", job, done, key=("cut", id(t)))

    def _dopo_taglio(self, tr, a):
        if tr is not self.cur:
            self.aggiorna_tutto()
            return
        tm = self.map_time(tr, a, True) if self.synced else a
        self.cursor = max(0.0, tm)
        span = self.view[1] - self.view[0]
        if not (self.view[0] <= tm <= self.view[1]):
            self.view = [tm - span * 0.3, tm + span * 0.7]
        self._limita()
        self.dopo_correzione()

    # ============================================================ cue e correzioni
    def aggiungi_cue(self, num=None):
        """Hot cue num (0–7, o il primo libero) dove si sta ascoltando, altrimenti sul
        punto di ascolto; si aggancia al battito più vicino. Se c'è già, si sposta lì."""
        t = self.cur
        if not (t and t.analyzed):
            self.stato("Apri e analizza un brano prima di mettere i cue")
            return None
        if num is None or isinstance(num, bool):
            num = t.next_free_cue()
        if num is None:
            self.stato("Ci sono già 8 cue: tasto destro su un cue per toglierlo")
            return None
        dove = self.posizione_ascolto()
        dove = self.cursor if dove is None else dove
        x = self.map_time(t, dove, False) if self.synced else dove
        c = t.set_cue(num, x)
        self.log(f"Cue {num + 1} messo a {fmt_time(t.cue_time(c, self.synced))}")
        self.ridisegna()
        return c

    def sposta_cue(self, num, tm, aggancia=True):
        t = self.cur
        if not (t and t.analyzed and t.cue(num) is not None):
            return
        if self.synced:
            tm = self.map_time(t, tm, False)
        c = t.set_cue(num, tm, snap=aggancia)
        self.log(f"Cue {c['num'] + 1} spostato a {fmt_time(t.cue_time(c, self.synced))}"
                 + ("" if aggancia else " (senza aggancio)"))
        self.ridisegna()

    def rimuovi_cue(self, num):
        if self.cur:
            self.cur.remove_cue(num)
            self.log(f"Cue {num + 1} rimosso")
            self.ridisegna()

    def colore_cue(self, num, colore):
        if self.cur:
            self.cur.set_cue_color(num, colore)
            self.ridisegna()

    def togli_tutti_i_cue(self):
        t = self.cur
        if t and t.cues and QMessageBox.question(
                self, T("Cue"), T(f"Rimuovere tutti i {len(t.cues)} cue di questo brano?")) \
                == QMessageBox.Yes:
            t.clear_cues()
            self.log("Cue rimossi")
            self.ridisegna()

    def menu_onda(self, onda, x, dove):
        """Tasto destro sulla forma d'onda: menu del cue, oppure «1» e prima battuta."""
        t = self.cur
        if not (t and t.analyzed and t.plan is not None):
            return
        c = onda.cue_at_x(x)
        m = QMenu(self)
        if c is not None:
            num = c["num"]
            titolo = m.addAction(T(f"Cue {num + 1}"))
            titolo.setEnabled(False)
            _azione(m, "Vai al cue", lambda: self.vai(t.cue_time(c, self.synced)))
            sub = m.addMenu(T("Colore"))
            for i, (nome, _rgb) in enumerate(CUE_COLORS):
                a = _azione(sub, "●  " + T(nome), lambda i=i: self.colore_cue(num, i))
                a.setCheckable(True)
                a.setChecked(c["color"] == i)
            _azione(m, "Rimuovi questo cue", lambda: self.rimuovi_cue(num))
            m.addSeparator()
            _azione(m, "Rimuovi tutti i cue", self.togli_tutti_i_cue)
        elif self.synced:
            self.stato("Per correggere l'«1» o la prima battuta passa alla vista Originale")
            return
        else:
            tm = onda.x2t(x)
            _azione(m, "«1» qui", lambda: self._uno_qui(t, tm))
            _azione(m, "Prima battuta qui", lambda: self._prima_battuta(t, tm))
            if t.analysis.first_bar:
                _azione(m, "Conta le battute dall'inizio", lambda: self._da_capo(t))
        m.exec(dove)

    def _uno_qui(self, t, tm):
        t.set_downbeat_near(tm)
        self.log(f"«1» impostato a mano vicino a {fmt_time(tm)}")
        self.dopo_correzione()

    def _prima_battuta(self, t, tm):
        t.set_first_bar_near(tm)
        an = t.analysis
        self.log(f"Prima battuta a {fmt_time(float(an.beats[an.first_bar]))}: "
                 "quello che c'è prima resta come intro")
        self.dopo_correzione()

    def _da_capo(self, t):
        t.clear_first_bar()
        self.log("Battute contate di nuovo dall'inizio del brano")
        self.dopo_correzione()

    def sposta_battito(self, i, new_t, tutti_dopo=False):
        """Linea della griglia trascinata (vista Originale): sposta quel battito, o con
        Maiusc quello e tutti quelli dopo."""
        t = self.cur
        if not (t and t.analyzed) or i >= len(t.analysis.beats):
            return
        old_t = float(t.grid_beats()[i])
        raw_t = float(t.analysis.beats[i])
        want = new_t - old_t
        if tutti_dopo:
            t.shift_beats_from(i, new_t - raw_t)
            what, ok, stopped = f"Battiti dal n. {i + 1} in poi", "spostati", "fermati"
        else:
            t.move_beat(i, new_t)
            what, ok, stopped = f"Battito a {fmt_time(old_t)}", "spostato", "fermato"
        g = t.grid_beats()
        fatto = (float(g[i]) - old_t) if i < len(g) else want
        self.log(_messaggio_spostamento(t, i, what, ok, stopped, want, fatto))
        self.dopo_correzione()

    # ============================================================ impostazioni
    def _applica_ora(self):
        if self._timer_imp.isActive():
            self._timer_imp.stop()
            self.applica_impostazioni()

    def applica_impostazioni(self):
        """Le impostazioni cambiate nelle schede valgono per il brano scelto e diventano
        quelle predefinite (salvate poco dopo). Solo effetti: niente nuova griglia."""
        t = self.cur
        s = self.pannello.leggi(t.settings if t else self.defaults)
        self.defaults = s.copy()
        self._timer_salva.start()
        if s.elastic and self.synced:
            self.set_vista(False)
        if not t:
            return
        if t.only_fx_changed(s):
            t.set_fx(s)
            self.log(descrizione_effetti(s))
            self.aggiorna_tutto()
            if self.player.playing and self.play_track is t:   # effetti nuovi al volo
                self.ascolto.rinnova(lambda tr, x: self.map_time(tr, x, True))
            return
        try:
            serve = t.apply_settings(s)
        except Exception as e:  # noqa: BLE001  es. troppo poche battute
            self.log(f"✗ {e}")
            return
        if serve:
            self._analizza(t)
        self.dopo_correzione()

    def sposta_uno(self, n):
        t = self.cur
        if t and t.analyzed:
            t.shift_downbeat(n)
            self.log(f"«1» spostato di {n:+d} battito")
            self.dopo_correzione()

    def annulla_battiti(self):
        t = self.cur
        if t and t.analyzed and t.beats_edited:
            t.reset_beats()
            self.log("Spostamenti dei battiti annullati")
            self.dopo_correzione()
        else:
            self.stato("Nessun battito spostato a mano")

    def scala_tempo(self, fattore):
        t = self.cur
        if not (t and t.analyzed):
            return
        target = t.analysis.tempo_estimate * fattore
        t.settings.min_bpm = round(target * 0.8, 1)
        t.settings.max_bpm = round(target * 1.25, 1)
        self.log(f"Rianalizzo cercando circa {target:.1f} BPM")
        self._analizza(t)
        self.aggiorna_tutto()

    def ripristina_ricerca(self):
        t = self.cur
        if not t:
            return
        t.settings.min_bpm, t.settings.max_bpm = DEFAULT_MIN_BPM, DEFAULT_MAX_BPM
        if t.loaded:
            self._analizza(t)
        self.aggiorna_tutto()

    def tonalita_scelta(self, i):
        t = self.cur
        if not (t and t.analyzed):
            self.pannello.cb_tonalita.setCurrentIndex(0)
            return
        t.set_key_manual(None if i == 0 else KEY_IDS[i - 1])
        self.log("Tonalità " + ("automatica" if i == 0 else
                                "a mano: " + self.pannello.cb_tonalita.currentText()))
        self.aggiorna_tutto()

    def aggiorna_engine(self):
        """BETA: scrive in Engine DJ la griglia di tutti i brani esportati della lista."""
        self._applica_ora()
        if not self.pannello.sw_engine.isChecked():
            QMessageBox.information(self, "Engine DJ",
                                    T("Attiva prima «Griglia in Engine DJ (BETA)»."))
            return
        items = [t for t in self.tracks if t.exported_to and t.plan is not None]
        if not items:
            QMessageBox.information(self, "Engine DJ",
                                    T("Esporta prima i brani: la griglia scritta in Engine DJ "
                                      "è quella del file esportato."))
            return

        def job():
            from . import engine_dj
            if engine_dj.engine_running():
                self._post("log", "✗ Engine DJ è aperto: chiudilo e riprova.")
                return 0
            ok = 0
            for t in items:
                msg = t.engine_update()
                buono = msg.startswith("griglia scritta")
                ok += buono
                self._post("log", ("✓ " if buono else "✗ ") + f"{t.name} → Engine DJ: {msg}")
            return ok

        def done(ok):
            if ok:
                QMessageBox.information(
                    self, "Engine DJ",
                    T(f"Griglia scritta in Engine DJ per {ok} brani su {len(items)}.\n"
                      "Dettagli nel registro."))
        self.submit("Aggiorno Engine DJ…", job, done, key=("engine",))

    def closeEvent(self, e):
        self.ascolto.stop()
        self._applica_ora()
        if self._timer_salva.isActive():
            self._timer_salva.stop()
            config.save_defaults(self.defaults)
        super().closeEvent(e)

    # ============================================================ ascolto
    @property
    def player(self):
        return self.ascolto.player

    @player.setter
    def player(self, p):
        self.ascolto.player = p

    @property
    def play_track(self):
        return self.ascolto.track

    @property
    def play_synced(self):
        return self.ascolto.synced

    def _ascolto_cambiato(self):
        if self.player.playing:
            self.btn_play.setText(T("■  Stop"))
        else:
            self.btn_play.setText(T("▶  Ascolta"))
            self.led.imposta(None)
            self._led_stato = None
        self.ridisegna()

    def _scheda_occupata(self, testo):
        """La scheda audio non si apre: messaggio chiaro e invito a cambiare uscita."""
        self.log("⚠ " + testo)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(T("Ascolto"))
        box.setText(T(testo))
        box.addButton(T("Cambia uscita"), QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        b = box.clickedButton()
        if b is not None and box.buttonRole(b) == QMessageBox.AcceptRole:
            self.info(1)

    def _cambia_uscita(self, nome):
        """Uscita audio scelta nelle impostazioni: vale subito (se si sta ascoltando,
        si riparte dallo stesso punto sulla nuova uscita)."""
        self.player.uscita = nome or ""
        if self.player.playing:
            pos = self.player.position()
            t, synced = self.play_track, self.play_synced
            self.ascolto.stop()
            if t is not None and pos is not None:
                self.ascolto.play(t, synced, pos)

    def _ascolto_stato(self, testo):
        if testo and testo.startswith("✗"):
            self.log(testo)
        elif testo:
            self.lbl_stato.setText(T(testo))
        elif not self._active:
            self.lbl_stato.setText(T("Pronto"))

    def posizione_ascolto(self):
        """Posizione dell'ascolto (s) nella vista attuale, o None."""
        if not self.player.playing:
            return None
        if self.play_track is not self.cur or self.play_synced != self.synced:
            return None
        return self.player.position()

    def toggle_play(self):
        """Ascolta / Stop: fermandosi, il punto di ascolto resta dov'era arrivato."""
        if self.player.playing:
            pos = self.player.position()
            stesso = self.play_track is self.cur and self.play_synced == self.synced
            self.stop_play()
            if pos is not None and stesso:
                self.cursor = pos
                self.ridisegna()
        else:
            self.start_play()

    def start_play(self):
        t = self.cur
        if not (t and t.loaded):
            return
        if not self.player.available:
            QMessageBox.information(self, T("Ascolto"), T("Nessun motore audio disponibile."))
            return
        if self.synced and not t.analyzed:
            return
        self.ascolto.click_gain = self._metro_gain()
        self.ascolto.play(t, self.synced, self.cursor)

    def stop_play(self):
        self.ascolto.stop()

    def seek_cursore(self):
        """Durante l'ascolto porta subito la riproduzione sul punto cliccato (senza
        fermarsi e senza rielaborare il brano); se non si può saltare, riparte da lì."""
        if not self.player.playing:
            return
        stesso = self.play_track is self.cur and self.play_synced == self.synced
        if stesso and self.ascolto.seek(self.cursor):
            return
        self.start_play()

    def ascolta_da_cursore(self):
        if self.player.playing:
            self.seek_cursore()
        else:
            self.start_play()

    def _riparti_se_in_ascolto(self):
        if self.player.playing:
            pos = self.player.position()
            if pos is not None:
                self.cursor = pos
            self.start_play()

    def _metro_gain(self):
        """Volume del metronomo per il lettore: 100% = clic forte, 0 = spento."""
        if not self.cb_metro.isChecked():
            return 0.0
        return self.sl_metro.value() / 100.0

    def _metro_cambiato(self, *_a):
        if self.player.playing and self.ascolto.set_click_gain(self._metro_gain()):
            return                               # acceso/spento al volo, senza pause
        self.ascolto.click_gain = self._metro_gain()
        self._riparti_se_in_ascolto()

    def _metro_volume(self, *_a):
        self.ascolto.click_gain = self._metro_gain()
        if self.cb_metro.isChecked() and self.player.playing:
            self.ascolto.set_click_gain(self._metro_gain())
        self._timer_metro.start()

    def _aggiorna_ascolto(self):
        """Ogni 40 ms: pulsante, lucina del battito, linea dell'ascolto, «Segui»."""
        if not self.player.playing:
            if self.btn_play.text() != T("▶  Ascolta"):
                self._ascolto_cambiato()
            return
        pos = self.player.position()
        stato = None
        g = self.ascolto.led_grid
        if pos is not None and g is not None and len(g[0]):
            i = int(np.searchsorted(g[0], pos, side="right")) - 1
            if i >= 0 and pos - g[0][i] < 0.1:
                stato = "down" if g[1][i] else "beat"
        if stato != self._led_stato:
            self._led_stato = stato
            self.led.imposta(stato)
        p = self.posizione_ascolto()
        if p is None:
            return
        span = self.view[1] - self.view[0]
        if self.cb_segui.isChecked() and not (self.view[0] <= p <= self.view[0] + span * 0.92):
            self.view = [p - span * 0.08, p + span * 0.92]
            self._limita()
        self.onda.testina()            # solo la linea dell'ascolto: niente gracchi
        self.pano.testina()

    # ============================================================ trascinare file
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = []
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if os.path.isdir(p):
                paths += _audio_in(p)
            elif p.lower().endswith(AUDIO_EXT):
                paths.append(p)
        if paths:
            self.aggiungi(paths)

    # ============================================================ tema, info, finestre
    def cambia_tema(self, nuovo=None):
        if nuovo not in ("scuro", "chiaro"):
            nuovo = "chiaro" if qt_tema.nome_attuale == "scuro" else "scuro"
        qt_tema.applica(QApplication.instance(), nuovo)
        config.save_value("tema", nuovo)
        self.lst.viewport().update()
        self.update()

    def info(self, scheda=0):
        """Finestra Informazioni (come in AudioOptimizer): guida PDF, aggiornamenti, GitHub,
        crediti e licenza; nella seconda scheda tema e finestra classica."""
        from .qt_info import FinestraInfo
        d = FinestraInfo(self, scheda)
        d.tema_cambiato.connect(self.cambia_tema)
        d.uscita_cambiata.connect(self._cambia_uscita)
        d.cerca_aggiornamenti.connect(lambda: self.cerca_aggiornamenti(a_mano=True))

        def classica():
            d.accept()
            self.finestra_classica()
        d.finestra_classica.connect(classica)
        self._info = d
        d.exec()
        self._info = None

    def finestra_classica(self):
        config.save_value("finestra", "classica")
        self.log("Al prossimo avvio si apre la finestra classica")
        if riavvia():
            self.close()
        else:
            QMessageBox.information(self, T("Finestra classica"),
                                    T("Chiudi e riapri BeatSync per tornare alla "
                                      "finestra classica."))

    # ============================================================ aggiornamenti
    def cerca_aggiornamenti(self, a_mano=False):
        from . import update

        def job():
            light = update.check_light(force=a_mano)
            if light:
                return light
            full = update.check(force=a_mano, with_assets=True)
            if full:
                return {"versione": full[0], "pagina": full[1], "completo": True}
            return None

        def done(info):
            if info:
                self._mostra_aggiornamento(info)
            if a_mano:
                QMessageBox.information(
                    self, T("Aggiorna BeatSync"),
                    T("È disponibile un aggiornamento: premi il pulsante «⬆» nella barra in "
                      "alto.") if info else
                    T(f"Hai già l'ultima versione ({__version__}, build {__build__})."))
        if a_mano:
            self.submit("Cerco aggiornamenti…", job, done, key=("update_check",))
        else:
            def bg():
                try:
                    r = job()
                except Exception:  # noqa: BLE001
                    r = None
                if r:
                    self._post("update", r)
            threading.Thread(target=bg, daemon=True).start()

    def _mostra_aggiornamento(self, info):
        self._update_info = info
        self.btn_update.setText(T(f"⬆ Aggiorna a {info['versione']}"))
        self.btn_update.show()
        if info.get("completo"):
            self.log(f"È disponibile BeatSync {info['versione']}: {info['pagina']}")
        else:
            self.log(f"È disponibile BeatSync {info['versione']} (build {info['build']}): "
                     "aggiornamento leggero, pochi KB")

    def installa_aggiornamento(self):
        import webbrowser
        from . import update
        info = self._update_info
        if not info:
            return
        if info.get("completo"):
            webbrowser.open(info["pagina"])
            return
        if QMessageBox.question(
                self, T("Aggiorna BeatSync"),
                T(f"Scaricare BeatSync {info['versione']} (build {info['build']})?\n\n"
                  "Si scarica solo il programma (pochi KB): al termine BeatSync si riapre da "
                  "solo. Le impostazioni restano.")) != QMessageBox.Yes:
            return
        self.btn_update.setEnabled(False)

        def job():
            return update.download_light(info)

        def done(det):
            self.log(f"Aggiornamento {det['versione']} (build {det['build']}) installato: "
                     "riapro BeatSync")
            if riavvia():
                self.close()
        self.submit("Scarico l'aggiornamento…", job, done, key=("update",))


# ------------------------------------------------------------------ funzioni di servizio
def descrizione_effetti(s):
    """«Effetti attivi: stereo 130%, …; volume finale a −14 LUFS» (come la finestra classica)."""
    act = active_effects(s)
    if not s.normalize:
        vol = ""
    elif getattr(s, "norm_mode", "lufs") == "peak":
        vol = "; volume finale: picco a −0,3 dB"
    else:
        vol = f"; volume finale a {s.lufs_target:g} LUFS".replace("-", "−")
    if not act:
        return ("Effetti disattivati" if not s.fx_enabled else
                "Effetti attivi ma nessuno abilitato (o tutti a zero)") + vol
    parti = []
    if "stereo" in act:
        parti.append(f"stereo {round(s.fx_width * 100)}%")
    if "calore" in act:
        parti.append(f"calore {round(s.fx_warmth * 100)}%")
    if "comp" in act:
        parti.append(f"compressore {round(s.fx_comp * 100)}%")
    if "eq" in act:
        parti.append("EQ " + " ".join((f"{g:+.1f}" if g else "0").replace(".", ",")
                                      for g in s.fx_eq) + " dB")
    return "Effetti attivi: " + ", ".join(parti) + vol


def _azione(menu, testo, fn):
    """Voce di menu che chiama fn() (senza l'argomento «checked» di Qt)."""
    a = menu.addAction(T(testo))
    a.triggered.connect(lambda *_: fn())
    return a


def _messaggio_spostamento(t, i, what, ok, stopped, want, done):
    """Riga del registro per un battito spostato a mano: lo spostamento fatto davvero e,
    se un battito vicino l'ha limitato, quale (come nella finestra classica)."""
    if abs(done - want) < 0.0005:
        return f"{what} {ok} di {1000 * done:+.0f} ms"
    b = t.grid_beats()
    j = i - 1 if want < 0 else i + 1
    gap = abs(float(b[j]) - float(b[i])) * 1000 if 0 <= j < len(b) and i < len(b) else 0.0
    if abs(done) < 0.0005:
        return (f"{what} non {ok}: il battito n. {j + 1} è a {gap:.0f} ms "
                f"(servono almeno {1000 * MIN_BEAT_GAP:.0f} ms tra due battiti)")
    return (f"{what} {ok} di {1000 * done:+.0f} ms invece di {1000 * want:+.0f} "
            f"({stopped} a {gap:.0f} ms dal battito n. {j + 1})")


def _tempo(t):
    t = max(0.0, float(t or 0))
    return f"{int(t // 60)}:{int(t % 60):02d}"


def _audio_in(cartella):
    """Brani audio in una cartella e nelle sottocartelle (senza le copie già esportate)."""
    paths = []
    for d, _dirs, files in os.walk(cartella):
        for f in sorted(files):
            low = f.lower()
            stem = os.path.splitext(low)[0]
            if low.endswith(AUDIO_EXT) and not stem.endswith(("_sync", "_click")) \
                    and not low.startswith("._"):
                paths.append(os.path.join(d, f))
    return paths


def nomi_di_uscita(tracks, cartella=None):
    """(brano, file di uscita) per «Esporta tutti», senza due file con lo stesso nome."""
    items, usati = [], set()
    for t in tracks:
        if t.error:
            continue
        out = t.default_output(cartella)
        if out.lower() in usati:
            stem, ext = os.path.splitext(t.name)
            oext = os.path.splitext(out)[1]
            out = os.path.join(os.path.dirname(out), f"{stem}_{ext.lstrip('.')}_sync{oext}")
        n = 2
        while out.lower() in usati:
            base, oext = os.path.splitext(out)
            out = base + f"_{n}{oext}"
            n += 1
        usati.add(out.lower())
        items.append((t, out))
    return items


def riavvia():
    """Riapre BeatSync; True se è partito (chi chiama chiude la finestra)."""
    try:
        if getattr(sys, "frozen", False):
            from . import update
            update.restart()
        else:
            subprocess.Popen([sys.executable, "-m", "beatsync"], close_fds=True,
                             cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return True
    except Exception:  # noqa: BLE001
        return False


def main():
    """Apre la finestra nuova. Restituisce il codice di uscita di Qt."""
    i18n.set_language(config.load_value("lingua", "it"))
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("BeatSync")
    app.setWindowIcon(icona())
    qt_tema.applica(app, config.load_value("tema", "scuro"))
    w = Finestra()
    w.setWindowIcon(app.windowIcon())
    w.show()
    return app.exec()
