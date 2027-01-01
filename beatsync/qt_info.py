"""Finestra «Informazioni» della finestra nuova, come quella di AudioOptimizer.

Due schede:
  Informazioni  versione, descrizione, guida PDF, aggiornamenti, GitHub, crediti, licenza
  Impostazioni  tema (scuro / chiaro), finestra (nuova / classica), cartelle di partenza e
                di destinazione, build di prova

La guida (BeatSync_Guida.pdf) si cerca prima accanto a questo file (arriva anche con
l'aggiornamento leggero, dentro BeatSync_App.zip), poi nella copia interna del programma,
accanto all'exe / all'app del Mac e nella cartella docs/ dei sorgenti.
"""
import os
import sys

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
                               QScrollArea, QToolButton,
                               QHBoxLayout, QLabel, QPushButton, QTabWidget, QVBoxLayout,
                               QWidget)

from . import __build__, __version__, config, qt_tema
from .i18n import T

URL_GITHUB = "https://github.com/paolopapinutto-rgb/BeatSync"
NOME_GUIDA = "BeatSync_Guida.pdf"

CREDITI = [
    ("Beat This!", "battiti e «1» con l'AI (Università di Linz)", "MIT",
     "https://github.com/CPJKU/beat_this"),
    ("ONNX Runtime", "esegue il modello AI", "MIT", "https://onnxruntime.ai"),
    ("FFmpeg", "lettura e scrittura dei formati audio", "LGPL/GPL", "https://ffmpeg.org"),
    ("Qt / PySide6", "interfaccia", "LGPL", "https://www.qt.io/qt-for-python"),
    ("NumPy", "calcolo", "BSD", "https://numpy.org"),
    ("SciPy", "filtri e analisi", "BSD", "https://scipy.org"),
    ("sounddevice", "ascolto (PortAudio)", "MIT", "https://python-sounddevice.readthedocs.io"),
]


def percorsi_guida():
    """Dove può stare la guida, nell'ordine in cui si cerca."""
    qui = os.path.dirname(os.path.abspath(__file__))
    posti = [qui]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        posti.append(os.path.join(meipass, "beatsync"))
    if getattr(sys, "frozen", False):
        exe = os.path.dirname(os.path.abspath(sys.executable))
        posti.append(exe)                                   # Windows: accanto a BeatSync.exe
        if sys.platform == "darwin":                        # Mac: accanto a BeatSync.app
            posti.append(os.path.abspath(os.path.join(exe, "..", "..", "..")))
    posti.append(os.path.join(os.path.dirname(qui), "docs"))     # sorgenti
    return [os.path.join(p, NOME_GUIDA) for p in posti]


def percorso_guida():
    for p in percorsi_guida():
        if os.path.isfile(p):
            return p
    return None


def apri_guida():
    p = percorso_guida()
    if p:
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))
    return p is not None


def _label(testo, nome=None, a_capo=True):
    lb = QLabel(testo)
    if nome:
        lb.setObjectName(nome)
    lb.setWordWrap(a_capo)
    return lb


def _separatore():
    f = QFrame()
    f.setObjectName("separatore")
    f.setFixedHeight(1)
    return f


def _segmenti(voci, attuale, gruppo):
    """Pulsanti a pastiglia uno accanto all'altro; voci = [(chiave, testo), …]."""
    riga = QHBoxLayout()
    riga.setSpacing(0)
    for i, (k, t) in enumerate(voci):
        b = QPushButton(T(t))
        b.setCheckable(True)
        b.setObjectName("segmento")
        b.setProperty("chiave", k)
        b.setCursor(Qt.PointingHandCursor)
        if i == 0:
            b.setStyleSheet("border-top-left-radius: 8px; border-bottom-left-radius: 8px;")
        if i == len(voci) - 1:
            b.setStyleSheet("border-top-right-radius: 8px; border-bottom-right-radius: 8px;")
        b.setChecked(k == attuale)
        gruppo.addButton(b)
        riga.addWidget(b, 1)
    return riga


class FinestraInfo(QDialog):
    """Informazioni e Impostazioni. Chi la apre collega i segnali."""

    tema_cambiato = Signal(str)          # "scuro" / "chiaro"
    uscita_cambiata = Signal(str)        # nome dell'uscita audio ("" = predefinita)
    finestra_classica = Signal()
    cerca_aggiornamenti = Signal()

    def __init__(self, parent=None, scheda=0):
        super().__init__(parent)
        self.setWindowTitle(T("BeatSync · Informazioni"))
        self.setMinimumWidth(560)
        self.schede = QTabWidget()
        self.schede.setDocumentMode(True)
        self.schede.addTab(self._informazioni(), T("Informazioni"))
        self.schede.addTab(self._impostazioni(), T("Impostazioni"))
        self.schede.setCurrentIndex(scheda)
        chiudi = QPushButton(T("Chiudi"))
        chiudi.setObjectName("primario")
        chiudi.clicked.connect(self.accept)
        basso = QHBoxLayout()
        basso.addStretch(1)
        basso.addWidget(chiudi)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(self.schede, 1)
        lay.addLayout(basso)

    # ------------------------------------------------------------------
    def _informazioni(self):
        from .qt_finestra import Logo
        testa = QHBoxLayout()
        testa.addWidget(Logo(64))
        testa.addSpacing(12)
        nomi = QVBoxLayout()
        nomi.setSpacing(2)
        nomi.addWidget(_label("AUDIOLAB", "sottotitolo"))
        nomi.addWidget(_label("BeatSync", "titolo"))
        nomi.addWidget(_label(T("Versione %s · build %s") % (__version__, __build__), "etichetta"))
        testa.addLayout(nomi, 1)

        descr = _label(T("BeatSync mette i brani a tempo fisso e scrive la griglia per i "
                         "programmi DJ. Battiti e «1» li trova l'AI; tutto funziona sul tuo "
                         "computer, senza internet."))

        self.btn_guida = QPushButton(T("Apri la guida (PDF)"))
        self.btn_guida.setObjectName("primario")
        self.btn_guida.setCursor(Qt.PointingHandCursor)
        self.btn_guida.clicked.connect(apri_guida)
        if not percorso_guida():
            self.btn_guida.setEnabled(False)
            self.btn_guida.setToolTip(T("La guida arriva con un prossimo aggiornamento"))
        self.btn_aggiorna = QPushButton(T("Cerca aggiornamenti"))
        self.btn_aggiorna.setCursor(Qt.PointingHandCursor)
        self.btn_aggiorna.clicked.connect(self.cerca_aggiornamenti.emit)
        btn_github = QPushButton(T("Pagina su GitHub"))
        btn_github.setCursor(Qt.PointingHandCursor)
        btn_github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(URL_GITHUB)))
        pulsanti = QHBoxLayout()
        pulsanti.addWidget(self.btn_guida)
        pulsanti.addWidget(self.btn_aggiorna)
        pulsanti.addWidget(btn_github)
        pulsanti.addStretch(1)

        col = qt_tema.colori()["accento"]
        crediti = "<br>".join(
            "<b>%s</b> — %s · %s · <a style='color:%s; text-decoration:none' href='%s'>%s</a>"
            % (n, T(a), lic, col, u, T("sito")) for n, a, lic, u in CREDITI)
        lbl_crediti = _label(crediti)
        lbl_crediti.setTextFormat(Qt.RichText)
        lbl_crediti.setOpenExternalLinks(True)
        lbl_crediti.setObjectName("crediti")

        licenza = _label(T("Licenza GPL-3.0. Puoi usare, studiare, modificare e ridistribuire il "
                           "programma; chi distribuisce versioni modificate deve pubblicarne "
                           "anche il codice. Realizzato da AudioLab."), "etichetta")

        lay = QVBoxLayout()
        lay.setContentsMargins(4, 14, 4, 6)
        lay.setSpacing(12)
        lay.addLayout(testa)
        lay.addWidget(descr)
        lay.addLayout(pulsanti)
        lay.addWidget(_separatore())
        lay.addWidget(_label(T("Realizzato con"), "sezione"))
        lay.addWidget(lbl_crediti)
        lay.addWidget(_separatore())
        lay.addWidget(licenza)
        lay.addStretch(1)
        w = QWidget()
        w.setLayout(lay)
        return w

    # ------------------------------------------------------------------
    def _impostazioni(self):
        lay = QVBoxLayout()
        lay.setContentsMargins(4, 14, 4, 6)
        lay.setSpacing(10)

        lay.addWidget(_label(T("Aspetto"), "sezione"))
        lay.addWidget(_label(T("TEMA"), "etichetta"))
        self.gruppo_tema = QButtonGroup(self)
        lay.addLayout(_segmenti([("scuro", "Scuro"), ("chiaro", "Chiaro")],
                                qt_tema.nome_attuale, self.gruppo_tema))
        self.gruppo_tema.buttonClicked.connect(
            lambda b: self.tema_cambiato.emit(b.property("chiave")))

        lay.addWidget(_separatore())
        lay.addWidget(_label(T("Finestra"), "sezione"))
        self.gruppo_finestra = QButtonGroup(self)
        lay.addLayout(_segmenti([("nuova", "Nuova"), ("classica", "Classica")],
                                "nuova", self.gruppo_finestra))
        self.gruppo_finestra.buttonClicked.connect(self._finestra)
        lay.addWidget(_label(T("Scegliendo «Classica» BeatSync si riapre con la finestra di "
                               "prima; da lì torni qui con «Prova la finestra nuova»."),
                             "etichetta"))

        lay.addWidget(_separatore())
        lay.addWidget(_label(T("Uscita audio"), "sezione"))
        from .player import uscite
        self.cmb_uscita = QComboBox()
        self.cmb_uscita.addItem(T("Predefinita del sistema"), "")
        attuale = config.load_value("uscita_audio", "") or ""
        nomi = uscite()
        if attuale and attuale not in nomi:
            nomi.append(attuale)               # scheda scollegata: la scelta resta
        for n in nomi:
            self.cmb_uscita.addItem(n, n)
        self.cmb_uscita.setCurrentIndex(max(0, self.cmb_uscita.findData(attuale)))
        self.cmb_uscita.currentIndexChanged.connect(self._uscita)
        lay.addWidget(self.cmb_uscita)
        lay.addWidget(_label(T("Se un programma DJ (per esempio Traktor) tiene occupata la "
                               "scheda, fai suonare BeatSync su un'altra uscita."), "etichetta"))

        lay.addWidget(_separatore())
        lay.addWidget(_label(T("Cartelle"), "sezione"))
        self.cartelle = {}
        for chiave, titolo, vuota, scelta in (
                ("cartella_partenza", "Apri brani parte da", "l'ultima cartella usata",
                 "Cartella di partenza per «Apri brani»"),
                ("cartella_destinazione", "Salva i brani esportati in",
                 "accanto al brano originale", "Cartella dove salvare i brani esportati")):
            lay.addWidget(_label(T(titolo).upper(), "etichetta"))
            riga = QHBoxLayout()
            percorso = _label("", None, a_capo=True)
            percorso.setTextInteractionFlags(Qt.TextSelectableByMouse)
            b_scegli = QPushButton(T("Scegli…"))
            b_togli = QPushButton(T("Togli"))
            riga.addWidget(percorso, 1)
            riga.addWidget(b_scegli)
            riga.addWidget(b_togli)
            lay.addLayout(riga)
            self.cartelle[chiave] = (percorso, b_togli, vuota)
            b_scegli.clicked.connect(lambda _=False, k=chiave, tit=scelta: self._scegli(k, tit))
            b_togli.clicked.connect(lambda _=False, k=chiave: self._imposta(k, ""))
            self._mostra(chiave)
        lay.addWidget(_label(T("Senza una cartella di partenza «Apri brani» riparte dall'ultima "
                               "cartella usata. Con una cartella di destinazione «Esporta» la "
                               "propone e «Esporta tutti» salva lì senza chiedere."), "etichetta"))

        lay.addWidget(_separatore())
        lay.addWidget(_label(T("Importa hot cue e loop"), "sezione"))
        self._cue_imp = config.cue_impostazioni()
        self.chk_nessuna = QCheckBox(T("Non importare niente"))
        self.chk_nessuna.setChecked(self._cue_imp["nessuna"])
        self.chk_nessuna.toggled.connect(self._cue_nessuna)
        lay.addWidget(self.chk_nessuna)
        self._box_fonti = QVBoxLayout()
        self._box_fonti.setSpacing(4)
        contenitore = QWidget()
        contenitore.setLayout(self._box_fonti)
        self._w_fonti = contenitore
        lay.addWidget(contenitore)
        self._righe_fonti()
        lay.addWidget(_label(T("Quando apri un brano per la prima volta, BeatSync prende hot cue "
                               "e loop dalla prima fonte spuntata che ne ha (▲▼ cambiano "
                               "l'ordine). Nel file esportato finiscono sugli stessi colpi."),
                             "etichetta"))

        lay.addWidget(_separatore())
        lay.addWidget(_label(T("Aggiornamenti"), "sezione"))
        from .update import ricevi_prove
        self.chk_prove = QCheckBox(T("Ricevi le build di prova"))
        self.chk_prove.setChecked(ricevi_prove())
        self.chk_prove.toggled.connect(lambda v: config.save_value("build_prova", bool(v)))
        lay.addWidget(self.chk_prove)
        lay.addWidget(_label(T("Con la casella accesa «Cerca aggiornamenti» propone anche le "
                               "versioni di prova (pre-release su GitHub), con l'aggiornamento "
                               "leggero. Le versioni normali arrivano sempre."), "etichetta"))
        lay.addStretch(1)
        w = QWidget()
        w.setLayout(lay)
        scorri = QScrollArea()                 # tante impostazioni: la scheda scorre
        scorri.setWidgetResizable(True)
        scorri.setFrameShape(QFrame.NoFrame)
        scorri.setWidget(w)
        return scorri

    # ------------------------------------------------------------------ fonti dei cue
    def _righe_fonti(self):
        from . import importa_cue as imp
        while self._box_fonti.count():
            it = self._box_fonti.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        imp_cfg = self._cue_imp
        self.chk_fonti = {}
        self.lbl_fonti = {}
        ordine = imp_cfg["ordine"]
        for i, f in enumerate(ordine):
            riga = QWidget()
            h = QHBoxLayout(riga)
            h.setContentsMargins(0, 0, 0, 0)
            chk = QCheckBox(T(imp.NOMI[f].capitalize() if f == "tag" else imp.NOMI[f]))
            chk.setChecked(imp_cfg["attive"].get(f, False))
            chk.toggled.connect(lambda v, f=f: self._cue_attiva(f, v))
            stato = _label(T(imp.stato(f, imp_cfg["percorsi"].get(f, ""))), "etichetta")
            h.addWidget(chk)
            h.addWidget(stato, 1)
            if f != "tag":
                b = QPushButton(T("Scegli…"))
                b.clicked.connect(lambda _=False, f=f: self._cue_scegli(f))
                h.addWidget(b)
            su, giu = QToolButton(), QToolButton()
            su.setText("▲")
            giu.setText("▼")
            su.setEnabled(i > 0)
            giu.setEnabled(i < len(ordine) - 1)
            su.clicked.connect(lambda _=False, i=i: self._cue_sposta(i, -1))
            giu.clicked.connect(lambda _=False, i=i: self._cue_sposta(i, +1))
            h.addWidget(su)
            h.addWidget(giu)
            self._box_fonti.addWidget(riga)
            self.chk_fonti[f] = chk
            self.lbl_fonti[f] = stato
        self._w_fonti.setEnabled(not imp_cfg["nessuna"])

    def _cue_salva(self):
        config.salva_cue_impostazioni(self._cue_imp)

    def _cue_nessuna(self, v):
        self._cue_imp["nessuna"] = bool(v)
        self._w_fonti.setEnabled(not v)
        self._cue_salva()

    def _cue_attiva(self, fonte, v):
        self._cue_imp["attive"][fonte] = bool(v)
        self._cue_salva()

    def _cue_sposta(self, i, d):
        o = self._cue_imp["ordine"]
        j = i + d
        if 0 <= j < len(o):
            o[i], o[j] = o[j], o[i]
            self._cue_salva()
            self._righe_fonti()

    def _cue_scegli(self, fonte):
        filtri = {"traktor": "Traktor (collection.nml *.nml)",
                  "virtualdj": "VirtualDJ (database.xml *.xml)",
                  "rekordbox": "rekordbox (*.xml)"}[fonte]
        p, _ = QFileDialog.getOpenFileName(self, T("Scegli il file"), "", filtri)
        if p:
            self._cue_imp["percorsi"][fonte] = os.path.abspath(p)
            self._cue_imp["attive"][fonte] = True
            self._cue_salva()
            self._righe_fonti()

    def _uscita(self, _i):
        nome = self.cmb_uscita.currentData() or ""
        config.save_value("uscita_audio", nome)
        self.uscita_cambiata.emit(nome)

    def _mostra(self, chiave):
        percorso, b_togli, vuota = self.cartelle[chiave]
        c = config.cartella_impostata(chiave)
        percorso.setText(os.path.normpath(c) if c else T(vuota))
        b_togli.setEnabled(bool(c))

    def _scegli(self, chiave, titolo):
        partenza = config.cartella_impostata(chiave) or config.ultima_cartella("cartella_brani")
        c = QFileDialog.getExistingDirectory(self, T(titolo), partenza.replace("\\", "/"))
        if c:
            self._imposta(chiave, c)

    def _imposta(self, chiave, cartella):
        config.save_value(chiave, os.path.abspath(cartella) if cartella else "")
        self._mostra(chiave)

    def _finestra(self, b):
        if b.property("chiave") == "classica":
            self.finestra_classica.emit()
