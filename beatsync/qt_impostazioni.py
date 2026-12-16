"""Schede delle impostazioni della finestra nuova (PySide6): Griglia, Correzioni, Effetti,
Export. La scheda Analisi la costruisce la finestra (qt_finestra).

Il pannello mostra le impostazioni del brano scelto (carica) e le rilegge (leggi); a ogni
modifica emette `cambiato` e la finestra, dopo una breve pausa, le applica al brano come la
finestra classica: solo effetti → niente nuova griglia; analisi → rianalisi; il resto → nuova
griglia. I pulsanti della scheda Correzioni chiamano direttamente la finestra (`f`).
"""
from PySide6.QtCore import QLocale, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QAbstractButton, QBoxLayout, QButtonGroup, QCheckBox, QComboBox,
                               QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import qt_tema
from .effects import EQ_BANDS, EQ_MAX_DB
from .i18n import T
from .key import KEY_IDS, key_label
from .warp import rubberband_available

# stesse scelte della finestra classica (etichetta in italiano, valore)
ROUND_OPTS = [("1 BPM", 1.0), ("0,5 BPM", 0.5), ("0,1 BPM", 0.1), ("nessuno", 0.0)]
INTRO_OPTS = [("automatico", "auto"), ("completa la battuta", "pad"), ("taglia", "cut")]
BITS_OPTS = [("16 bit", 16), ("24 bit", 24), ("32 bit float", 32)]
FORMAT_OPTS = [("WAV", "wav"), ("AIFF", "aiff"), ("FLAC", "flac"), ("MP3 320k", "mp3")]
PITCH_OPTS = [("mantieni intonazione", True), ("come un giradischi", False)]
NORM_OPTS = [("−14 LUFS (consigliato)", ("lufs", -14.0)), ("−12 LUFS", ("lufs", -12.0)),
             ("−10 LUFS", ("lufs", -10.0)), ("solo picco a −0,3 dB", ("peak", -14.0))]
MARKS_OPTS = [("ogni battuta", False), ("ogni battito", True)]
ENGINE_OPTS = [("Trasparente (consigliato)", "auto"), ("Rubber Band", "rubberband"),
               ("WSOLA", "wsola")]

ENGINE_WARNING = (
    "«Griglia in Engine DJ» è una funzione BETA: scrive la griglia di BeatSync dentro il "
    "database di Engine DJ (il file «Engine Library/Database2/m.db»), dove ci sono anche "
    "cue, loop e playlist.\n\n"
    "Prima di usarla:\n"
    "1. fai una copia di tutta la cartella «Engine Library»;\n"
    "2. chiudi Engine DJ;\n"
    "3. prova con un brano solo e controlla la griglia in Engine DJ.\n\n"
    "BeatSync fa comunque una copia di sicurezza del database prima di modificarlo e non "
    "scrive se Engine DJ è aperto.\n\nAttivare la funzione?")


# ------------------------------------------------------------------ comandi
class Interruttore(QAbstractButton):
    """Opzione sì/no a interruttore: testo a sinistra, levetta a destra (clic ovunque)."""

    def __init__(self, testo, aiuto=None):
        super().__init__()
        self.setText(T(testo))
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        if aiuto:
            self.setToolTip(T(aiuto))

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.text()) + 56, max(30, fm.height() + 12))

    def minimumSizeHint(self):
        return QSize(80, self.sizeHint().height())

    def paintEvent(self, _e):
        c = qt_tema.colori()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        acceso = self.isChecked()
        attivo = self.isEnabled()
        p.setPen(QColor(c["testo"] if attivo else c["testo2"]))
        p.drawText(r.adjusted(0, 0, -50, 0), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap,
                   self.text())
        w, h = 38, 22
        x, y = r.right() - w, r.center().y() - h / 2 + 1
        fondo = QColor(c["accento"] if acceso else c["bordo"])
        if not attivo:
            fondo.setAlpha(110)
        p.setPen(Qt.NoPen)
        p.setBrush(fondo)
        p.drawRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
        p.setBrush(QColor("#ffffff") if attivo else QColor(c["testo2"]))
        p.drawEllipse(QRectF(x + (w - h + 2 if acceso else 2), y + 2, h - 4, h - 4))
        p.end()

    def hitButton(self, pos):
        return self.rect().contains(pos)


class Segmenti(QWidget):
    """Scelta tra poche voci a pastiglie (una sola accesa). valore()/imposta(v)."""
    cambiato = Signal()

    def __init__(self, voci):
        super().__init__()
        self.valori = [v for _t, v in voci]
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        self.gruppo = QButtonGroup(self)
        self.gruppo.setExclusive(True)
        for i, (testo, _v) in enumerate(voci):
            b = QPushButton(T(testo))
            b.setObjectName("segmento")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.gruppo.addButton(b, i)
            h.addWidget(b)
        self.gruppo.button(0).setChecked(True)
        self.gruppo.idClicked.connect(lambda _i: self.cambiato.emit())

    def valore(self):
        return self.valori[max(0, self.gruppo.checkedId())]

    def imposta(self, v):
        i = self.valori.index(v) if v in self.valori else 0
        self.gruppo.button(i).setChecked(True)


class Scelta(QComboBox):
    """Menu a tendina con le voci tradotte e il loro valore."""

    def __init__(self, voci, larga=False):
        super().__init__()
        self.valori = []
        for testo, v in voci:
            self.addItem(T(testo))
            self.valori.append(v)
        self.setSizePolicy(QSizePolicy.Expanding if larga else QSizePolicy.Preferred,
                           QSizePolicy.Fixed)

    def valore(self):
        return self.valori[max(0, self.currentIndex())]

    def imposta(self, v, testo_altro=None):
        if v in self.valori:
            self.setCurrentIndex(self.valori.index(v))
        elif testo_altro is not None:                 # valore fuori elenco
            self.addItem(testo_altro)
            self.valori.append(v)
            self.setCurrentIndex(len(self.valori) - 1)


class CursoreEQ(QSlider):
    """Cursore dell'equalizzatore: passi di 0,5 dB; doppio clic = 0 dB."""

    def __init__(self):
        super().__init__(Qt.Horizontal)
        n = int(EQ_MAX_DB * 2)
        self.setRange(-n, n)
        self.setPageStep(2)

    def mouseDoubleClickEvent(self, _e):
        self.setValue(0)


def _nota(testo):
    lb = QLabel(T(testo))
    lb.setObjectName("nota")
    lb.setWordWrap(True)
    return lb


def _titolo(testo):
    lb = QLabel(T(testo))
    lb.setObjectName("sezione")
    return lb


def _linea():
    f = QFrame()
    f.setObjectName("separatore")
    f.setFixedHeight(1)
    return f


def _piccolo(testo, azione, aiuto=None):
    b = QPushButton(T(testo))
    b.setObjectName("zoom")
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(azione)
    if aiuto:
        b.setToolTip(T(aiuto))
    return b


def _db(v):
    return (("+" if v > 0 else "") + f"{v:.1f} dB").replace(".", ",")


# ------------------------------------------------------------------ schede
class Schede(QWidget):
    """Schede a pastiglie (una riga di pulsanti larghi uguali) sopra il contenuto.
    Al posto di QTabWidget: la riga non esce mai dal pannello, qualunque sia il carattere
    del sistema. Stessi metodi usati di QTabWidget: addTab, setCurrentIndex, currentIndex,
    count, tabText."""
    currentChanged = Signal(int)

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.barra = QFrame()
        self.barra.setObjectName("barra_schede")
        self._fila = QHBoxLayout(self.barra)
        self._fila.setContentsMargins(3, 3, 3, 3)
        self._fila.setSpacing(2)
        v.addWidget(self.barra)
        self.pila = QStackedWidget()
        v.addWidget(self.pila, 1)
        self.gruppo = QButtonGroup(self)
        self.gruppo.setExclusive(True)
        self.gruppo.idClicked.connect(self.setCurrentIndex)
        self.pulsanti = []

    def addTab(self, w, testo):
        i = len(self.pulsanti)
        b = QPushButton(testo)
        b.setObjectName("scheda")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)   # larghe uguali, mai fuori
        self.gruppo.addButton(b, i)
        self._fila.addWidget(b, 1)
        self.pulsanti.append(b)
        self.pila.addWidget(w)
        if i == 0:
            b.setChecked(True)
        return i

    def setCurrentIndex(self, i):
        if 0 <= i < len(self.pulsanti):
            self.pulsanti[i].setChecked(True)
            if self.pila.currentIndex() != i:
                self.pila.setCurrentIndex(i)
                self.currentChanged.emit(i)

    def currentIndex(self):
        return self.pila.currentIndex()

    def count(self):
        return len(self.pulsanti)

    def tabText(self, i):
        return self.pulsanti[i].text()


# ------------------------------------------------------------------ pannello
class PannelloImpostazioni(Schede):
    cambiato = Signal()

    def __init__(self, f):
        super().__init__()
        self.f = f
        self._carico = False
        self._spenti_elastica = []         # comandi che con «Solo griglia elastica» si spengono
        self.addTab(self._scorre(self._griglia()), T("Griglia"))
        self.addTab(self._scorre(self._correzioni()), T("Correzioni"))
        self.addTab(self._scorre(self._effetti()), T("Effetti"))
        self.addTab(self._scorre(self._export()), T("Export"))
        self._collega()

    @staticmethod
    def _scorre(w):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setWidget(w)
        w.setObjectName("radice_scheda")
        return sa

    @staticmethod
    def _colonna():
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(4, 12, 10, 8)
        v.setSpacing(8)
        return w, v

    @staticmethod
    def _righe(v):
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(6)
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        v.addLayout(g)
        return g

    def _riga(self, g, testo, w, spegni=True):
        r = g.rowCount()
        lb = QLabel(T(testo))
        lb.setObjectName("etichetta")
        g.addWidget(lb, r, 0)
        g.addWidget(w, r, 1)
        if spegni:
            self._spenti_elastica.append(w)
        return w

    # ---------------------------------------------------------- Griglia
    def _griglia(self):
        w, v = self._colonna()
        box = QFrame()
        box.setObjectName("riquadro")
        bv = QVBoxLayout(box)
        bv.setContentsMargins(12, 8, 12, 10)
        bv.setSpacing(6)
        self.sw_elastica = Interruttore("Solo griglia elastica",
                                        "Audio non modificato: la griglia segue i battiti")
        bv.addWidget(self.sw_elastica)
        r = QHBoxLayout()
        lb = QLabel(T("Marcatori"))
        lb.setObjectName("etichetta")
        r.addWidget(lb)
        self.cb_marcatori = Scelta(MARKS_OPTS)
        r.addWidget(self.cb_marcatori, 1)
        bv.addLayout(r)
        bv.addWidget(_nota("Audio non modificato: la griglia segue i battiti. Spegne i "
                           "comandi che non servono."))
        v.addWidget(box)

        v.addWidget(_titolo("Allineamento"))
        self.seg_modo = Segmenti([("Per battuta – conserva il groove", "bar"),
                                  ("Per battito – tutto quantizzato", "beat")])
        self.seg_modo.layout().setDirection(QBoxLayout.TopToBottom)
        self._spenti_elastica.append(self.seg_modo)
        v.addWidget(self.seg_modo)
        v.addWidget(_linea())

        v.addWidget(_titolo("Tempo"))
        g = self._righe(v)
        self.sp_bpb = QSpinBox()
        self.sp_bpb.setRange(2, 12)
        self._riga(g, "Battiti per battuta", self.sp_bpb, spegni=False)
        self.cb_bpm = QComboBox()
        self.cb_bpm.setEditable(True)
        self.cb_bpm.addItem("auto")
        self.cb_bpm.setToolTip(T("«auto» o un numero, es. 124"))
        self._riga(g, "BPM finale", self.cb_bpm)
        self.cb_arrotonda = self._riga(g, "Arrotonda a", Scelta(ROUND_OPTS))
        self.seg_rif = self._riga(g, "Riferimento", Segmenti([("Mediana", "median"),
                                                               ("Media", "mean")]))
        self.sp_limite = QDoubleSpinBox()
        self.sp_limite.setRange(0.5, 25.0)
        self.sp_limite.setSingleStep(0.5)
        self.sp_limite.setDecimals(1)
        self.sp_limite.setLocale(QLocale(QLocale.Italian))      # 4,0 e non 4.0
        self._riga(g, "Limite stretch %", self.sp_limite)
        v.addWidget(_linea())

        v.addWidget(_titolo("Inizio e cambi di tempo"))
        g = self._righe(v)
        self.cb_intro = self._riga(g, "Intro", Scelta(INTRO_OPTS))
        self.cb_pitch = self._riga(g, "Cambio di BPM", Scelta(PITCH_OPTS))
        self.sw_sezioni = Interruttore("Rileva i cambi di tempo voluti")
        self._spenti_elastica.append(self.sw_sezioni)
        v.addWidget(self.sw_sezioni)
        from . import ai
        self.ai_ok, ai_why = ai.available()
        self.sw_ai_battiti = Interruttore("Griglia con l'AI")
        self.sw_ai_uno = Interruttore("«1» con l'AI")
        for sw in (self.sw_ai_battiti, self.sw_ai_uno):
            sw.setEnabled(self.ai_ok)
            v.addWidget(sw)
        v.addWidget(_nota("battiti e «1» trovati dall'AI; spento: analisi classica" if self.ai_ok else ai_why))
        v.addStretch(1)
        return w

    # ---------------------------------------------------------- Correzioni
    def _correzioni(self):
        w, v = self._colonna()
        f = self.f

        def riga(testo, *bottoni):
            r = QHBoxLayout()
            lb = QLabel(T(testo))
            r.addWidget(lb, 1)
            for b in bottoni:
                r.addWidget(b)
            v.addLayout(r)
            return lb

        v.addWidget(_titolo("«1» e battiti"))
        riga("Sposta «1»", _piccolo("◀", lambda: f.sposta_uno(-1), "Indietro di un battito"),
             _piccolo("▶", lambda: f.sposta_uno(1), "Avanti di un battito"))
        v.addWidget(_nota("oppure tasto destro sulla forma d'onda (vista Originale)"))
        riga("Battiti spostati a mano", _piccolo("Annulla", f.annulla_battiti))
        v.addWidget(_nota("Trascina una linea della griglia per spostare un battito; con "
                          "Maiusc sposti anche tutti quelli dopo."))
        v.addWidget(_linea())
        v.addWidget(_titolo("Tempo letto"))
        riga("BPM letto", _piccolo("÷2", lambda: f.scala_tempo(0.5), "Metà del tempo"),
             _piccolo("×2", lambda: f.scala_tempo(2.0), "Doppio del tempo"),
             _piccolo("↺", f.ripristina_ricerca, "Torna alla ricerca normale"))
        self.lbl_ricerca = _nota("")
        v.addWidget(self.lbl_ricerca)
        v.addWidget(_linea())
        v.addWidget(_titolo("Tagli"))
        riga("Tagli", _piccolo("↶", f.annulla_taglio, "Annulla l'ultimo taglio (Ctrl+Z)"),
             _piccolo("Annulla tutti", lambda: f.annulla_taglio(True)))
        self.lbl_tagli = _nota("nessun taglio")
        v.addWidget(self.lbl_tagli)
        v.addWidget(_nota("Seleziona trascinando sulla forma d'onda, poi «Taglia» o Canc; "
                          "Ctrl+Z annulla."))
        v.addWidget(_linea())
        v.addWidget(_titolo("Tonalità"))
        self.cb_tonalita = QComboBox()
        self.cb_tonalita.addItem(T("automatica"))
        for k in KEY_IDS:
            self.cb_tonalita.addItem(T(key_label(k)))
        self.cb_tonalita.activated.connect(lambda i: f.tonalita_scelta(i))
        v.addWidget(self.cb_tonalita)
        v.addStretch(1)
        return w

    # ---------------------------------------------------------- Effetti
    def _effetti(self):
        w, v = self._colonna()
        self.sw_effetti = Interruttore("Effetti attivi")
        f = self.sw_effetti.font()
        f.setBold(True)
        self.sw_effetti.setFont(f)
        v.addWidget(self.sw_effetti)
        v.addWidget(_nota("Accende tutti quelli abilitati qui sotto."))
        v.addWidget(_titolo("Suono"))
        g = QGridLayout()
        g.setHorizontalSpacing(8)
        g.setColumnStretch(1, 1)
        self.fx = {}
        for r, (nome, testo, lo, hi) in enumerate((("width", "Ampiezza stereo", 100, 160),
                                                   ("warmth", "Calore", 0, 100),
                                                   ("comp", "Compressore", 0, 100))):
            cb = QCheckBox(T(testo))
            sl = QSlider(Qt.Horizontal)
            sl.setRange(lo, hi)
            lb = QLabel("")
            lb.setObjectName("etichetta")
            lb.setMinimumWidth(42)
            lb.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            g.addWidget(cb, r, 0)
            g.addWidget(sl, r, 1)
            g.addWidget(lb, r, 2)
            self.fx[nome] = (cb, sl, lb)
            self._spenti_elastica += [cb, sl]
        v.addLayout(g)
        v.addWidget(_linea())
        r = QHBoxLayout()
        self.cb_eq = QCheckBox(T("Equalizzazione"))
        f2 = self.cb_eq.font()
        f2.setBold(True)
        self.cb_eq.setFont(f2)
        r.addWidget(self.cb_eq, 1)
        azzera = _piccolo("Azzera", self.azzera_eq)
        r.addWidget(azzera)
        v.addLayout(r)
        self._spenti_elastica += [self.cb_eq, azzera]
        g = QGridLayout()
        g.setHorizontalSpacing(8)
        g.setColumnStretch(1, 1)
        self.eq = []
        for r, (_f0, _k, testo) in enumerate(EQ_BANDS):
            lb = QLabel(T(testo))
            lb.setObjectName("etichetta")
            sl = CursoreEQ()
            val = QLabel(_db(0.0))
            val.setObjectName("etichetta")
            val.setMinimumWidth(56)
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            g.addWidget(lb, r, 0)
            g.addWidget(sl, r, 1)
            g.addWidget(val, r, 2)
            self.eq.append((sl, val))
            self._spenti_elastica.append(sl)
        v.addLayout(g)
        v.addWidget(_nota("Filtri a fase zero, senza distorsione; bassi al centro. Doppio "
                          "clic su un cursore EQ = 0 dB."))
        self.lbl_mono = QLabel("")
        self.lbl_mono.setObjectName("avvisi")
        self.lbl_mono.setWordWrap(True)
        v.addWidget(self.lbl_mono)
        self._spenti_elastica.append(self.sw_effetti)
        v.addStretch(1)
        return w

    # ---------------------------------------------------------- Export
    def _export(self):
        w, v = self._colonna()
        v.addWidget(_titolo("File"))
        g = self._righe(v)
        self.cb_formato = self._riga(g, "Formato", Scelta(FORMAT_OPTS))
        self.cb_bit = self._riga(g, "Bit", Scelta(BITS_OPTS))
        self.cb_motore = self._riga(g, "Motore stretch", Scelta(ENGINE_OPTS))
        v.addWidget(_nota("Rubber Band trovato ✓ (facoltativo)" if rubberband_available()
                          else "Trasparente: il 98% del brano resta identico all'originale"))
        v.addWidget(_linea())
        v.addWidget(_titolo("Volume"))
        self.sw_volume = Interruttore("Volume finale")
        v.addWidget(self.sw_volume)
        self.cb_volume = Scelta(NORM_OPTS, larga=True)
        v.addWidget(self.cb_volume)
        v.addWidget(_nota("Tutti i brani alla stessa forza (LUFS), alzando o abbassando il "
                          "volume senza limiter; il picco resta sotto −0,3 dB."))
        self._spenti_elastica += [self.sw_volume, self.cb_volume]
        v.addWidget(_linea())
        v.addWidget(_titolo("Software DJ"))
        self.sw_dj = Interruttore("Griglia e cue per i software DJ")
        v.addWidget(self.sw_dj)
        v.addWidget(_nota("Rekordbox, Traktor e VirtualDJ: griglia e cue scritti nel file "
                          "(WAV, MP3, AIFF, FLAC)."))
        r = QHBoxLayout()
        self.sw_engine = Interruttore("Griglia in Engine DJ (BETA)")
        r.addWidget(self.sw_engine, 1)
        r.addWidget(_piccolo("Aggiorna", self.f.aggiorna_engine,
                             "Scrive in Engine DJ la griglia dei brani esportati"))
        v.addLayout(r)
        v.addWidget(_linea())
        v.addWidget(_titolo("Altri file"))
        self.sw_marker = Interruttore("Marker per ogni battuta")
        self.sw_click = Interruttore("Copia con metronomo")
        self.sw_report = Interruttore("Report e grafico")
        for sw in (self.sw_marker, self.sw_click, self.sw_report):
            v.addWidget(sw)
            self._spenti_elastica.append(sw)
        v.addStretch(1)
        return w

    # ---------------------------------------------------------- collegamenti
    def _collega(self):
        def cambio(*_a):
            self._etichette()
            if not self._carico:
                self.cambiato.emit()
        for sw in (self.sw_elastica, self.sw_sezioni, self.sw_ai_battiti, self.sw_ai_uno,
                   self.sw_effetti, self.sw_volume, self.sw_dj, self.sw_marker,
                   self.sw_click, self.sw_report):
            sw.toggled.connect(cambio)
        self.sw_engine.toggled.connect(self._engine_acceso)
        self.sw_elastica.toggled.connect(lambda _on: self._stato_elastica())
        for cb in (self.cb_marcatori, self.cb_arrotonda, self.cb_intro, self.cb_pitch,
                   self.cb_formato, self.cb_bit, self.cb_motore, self.cb_volume):
            cb.currentIndexChanged.connect(cambio)
        for seg in (self.seg_modo, self.seg_rif):
            seg.cambiato.connect(cambio)
        self.sp_bpb.valueChanged.connect(cambio)
        self.sp_limite.valueChanged.connect(cambio)
        self.cb_bpm.lineEdit().editingFinished.connect(cambio)
        self.cb_bpm.activated.connect(cambio)
        for cb, sl, _lb in self.fx.values():
            cb.toggled.connect(cambio)
            sl.valueChanged.connect(cambio)
        self.cb_eq.toggled.connect(cambio)
        for sl, _lb in self.eq:
            sl.valueChanged.connect(cambio)

    def _engine_acceso(self, on):
        """Accendendo la funzione beta: avviso ogni volta; con Annulla resta spenta."""
        from PySide6.QtWidgets import QMessageBox
        if on and not self._carico:
            r = QMessageBox.warning(self, T("Engine DJ – funzione BETA"), T(ENGINE_WARNING),
                                    QMessageBox.Ok | QMessageBox.Cancel)
            if r != QMessageBox.Ok:
                self.sw_engine.blockSignals(True)
                self.sw_engine.setChecked(False)
                self.sw_engine.blockSignals(False)
                self.sw_engine.update()
                return
        if not self._carico:
            self.cambiato.emit()

    def _stato_elastica(self):
        on = self.sw_elastica.isChecked()
        for w in self._spenti_elastica:
            w.setEnabled(not on)
        self.cb_marcatori.setEnabled(on)

    def _etichette(self):
        for nome, (_cb, sl, lb) in self.fx.items():
            lb.setText(f"{sl.value()}%")
        for sl, lb in self.eq:
            lb.setText(_db(sl.value() / 2))

    def azzera_eq(self):
        for sl, _lb in self.eq:
            sl.setValue(0)

    # ---------------------------------------------------------- dati
    def carica(self, s):
        """Mostra le impostazioni s (senza far partire modifiche)."""
        self._carico = True
        try:
            self.sw_elastica.setChecked(bool(getattr(s, "elastic", False)))
            self.cb_marcatori.imposta(bool(getattr(s, "elastic_beats", False)))
            self.seg_modo.imposta(s.mode)
            self.sp_bpb.setValue(int(s.bpb))
            self.cb_bpm.setEditText("auto" if not s.bpm else f"{s.bpm:g}")
            self.cb_arrotonda.imposta(s.round_to)
            self.seg_rif.imposta(s.target)
            self.sp_limite.setValue(float(s.max_stretch))
            self.cb_intro.imposta(s.intro)
            self.cb_pitch.imposta(bool(getattr(s, "keep_pitch", True)))
            self.sw_sezioni.setChecked(bool(getattr(s, "sections", True)))
            self.sw_ai_battiti.setChecked(bool(getattr(s, "ai_beats", True)) and self.ai_ok)
            self.sw_ai_uno.setChecked(bool(getattr(s, "ai_downbeat", False)) and self.ai_ok)
            self.sw_effetti.setChecked(bool(s.fx_enabled))
            for nome, on, val in (("width", s.fx_width_on, s.fx_width),
                                  ("warmth", s.fx_warmth_on, s.fx_warmth),
                                  ("comp", getattr(s, "fx_comp_on", False),
                                   getattr(s, "fx_comp", 0.3))):
                cb, sl, _lb = self.fx[nome]
                cb.setChecked(bool(on))
                sl.setValue(round(float(val) * 100))
            self.cb_eq.setChecked(bool(s.fx_eq_on))
            for (sl, _lb), g in zip(self.eq, s.fx_eq):
                sl.setValue(round(float(g) * 2))
            self.cb_formato.imposta(getattr(s, "out_format", "wav"))
            self.cb_bit.imposta(s.bits)
            self.cb_motore.imposta(s.engine)
            self.sw_volume.setChecked(bool(getattr(s, "normalize", False)))
            how = (getattr(s, "norm_mode", "lufs"), float(getattr(s, "lufs_target", -14.0)))
            if how[0] == "peak":
                how = ("peak", -14.0)
            self.cb_volume.imposta(how, f"{how[1]:g} LUFS".replace("-", "−"))
            self.sw_dj.setChecked(bool(getattr(s, "dj_grid", True)))
            self.sw_engine.setChecked(bool(getattr(s, "engine_dj", False)))
            self.sw_marker.setChecked(bool(s.markers))
            self.sw_click.setChecked(bool(s.click_copy))
            self.sw_report.setChecked(bool(s.report))
            self._etichette()
            self._stato_elastica()
            for w in self.findChildren(Interruttore):   # (QTableWidget.update() su alcune
                w.update()                              # versioni di Qt vuole un argomento)
        finally:
            self._carico = False

    def leggi(self, base):
        """Nuove impostazioni: quelle di base con i valori dei comandi."""
        s = base.copy()
        s.elastic = self.sw_elastica.isChecked()
        s.elastic_beats = bool(self.cb_marcatori.valore())
        s.mode = self.seg_modo.valore()
        s.bpb = int(self.sp_bpb.value())
        b = self.cb_bpm.currentText().strip().lower().replace(",", ".")
        if b in ("", "auto"):
            s.bpm = 0.0
        else:
            try:
                x = float(b)
                if 40.0 <= x <= 300.0:
                    s.bpm = x
            except ValueError:
                pass
        s.round_to = self.cb_arrotonda.valore()
        s.target = self.seg_rif.valore()
        s.max_stretch = float(self.sp_limite.value())
        s.intro = self.cb_intro.valore()
        s.keep_pitch = bool(self.cb_pitch.valore())
        s.sections = self.sw_sezioni.isChecked()
        s.ai_beats = self.sw_ai_battiti.isChecked() and self.ai_ok
        s.ai_downbeat = self.sw_ai_uno.isChecked() and self.ai_ok
        s.fx_enabled = self.sw_effetti.isChecked()
        s.fx_width_on = self.fx["width"][0].isChecked()
        s.fx_width = self.fx["width"][1].value() / 100.0
        s.fx_warmth_on = self.fx["warmth"][0].isChecked()
        s.fx_warmth = self.fx["warmth"][1].value() / 100.0
        s.fx_comp_on = self.fx["comp"][0].isChecked()
        s.fx_comp = self.fx["comp"][1].value() / 100.0
        s.fx_eq_on = self.cb_eq.isChecked()
        s.fx_eq = tuple(sl.value() / 2 for sl, _lb in self.eq)
        s.out_format = self.cb_formato.valore()
        s.bits = self.cb_bit.valore()
        s.engine = self.cb_motore.valore()
        s.normalize = self.sw_volume.isChecked()
        modo, lufs = self.cb_volume.valore()
        s.norm_mode = modo
        if modo == "lufs":
            s.lufs_target = lufs
        s.dj_grid = self.sw_dj.isChecked()
        s.engine_dj = self.sw_engine.isChecked()
        s.markers = self.sw_marker.isChecked()
        s.click_copy = self.sw_click.isChecked()
        s.report = self.sw_report.isChecked()
        return s

    def mostra_correzioni(self, t):
        """Testi della scheda Correzioni per il brano t."""
        if t is None:
            self.lbl_ricerca.setText("")
            self.lbl_tagli.setText(T("nessun taglio"))
            self.cb_tonalita.setCurrentIndex(0)
            self.lbl_mono.setText("")
            return
        s = t.settings
        self.lbl_ricerca.setText(T(f"ricerca BPM {s.min_bpm:g}–{s.max_bpm:g}"))
        n = len(t.cuts)
        self.lbl_tagli.setText(T("nessun taglio" if not n else
                                 (f"{n} {'taglio' if n == 1 else 'tagli'}, "
                                  f"{t.cut_seconds:.1f} s tolti").replace(".", ",")))
        km = getattr(t, "key_manual", None)
        self.cb_tonalita.setCurrentIndex(0 if km is None else KEY_IDS.index(km) + 1)
        mono = t.loaded and t.audio.shape[1] < 2
        self.lbl_mono.setText(T("File mono: l'ampiezza stereo non ha effetto.") if mono else "")
