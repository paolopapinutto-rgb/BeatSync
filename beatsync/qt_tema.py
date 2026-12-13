"""Tema della finestra nuova (PySide6): scuro o chiaro, accento arancio di BeatSync.

Stessa impostazione grafica di AudioOptimizer: schede con angoli arrotondati su fondo
scuro, pulsanti «primario» pieni, «piccolo», «segmento» a pastiglia.
Il tema scelto si salva nelle impostazioni («tema»: «scuro» o «chiaro»), lo stesso
valore della finestra classica.
"""
import sys

from PySide6.QtGui import QColor, QFont, QPalette

SCURO = {
    "sfondo": "#15171b",
    "pannello": "#1e2127",
    "pannello2": "#272b32",
    "campo": "#15171b",
    "bordo": "#323740",
    "testo": "#e8eaed",
    "testo2": "#9aa2ad",
    "accento": "#ff8a3d",
    "accento_hover": "#ffa063",
    "accento_testo": "#16120e",
    "accento_scritte": "#ff8a3d",     # testo arancio su fondo (es. il BPM grande)
    "selezione": "#2b2f37",
    "verde": "#3ddc97",
    "giallo": "#ffc24b",
    "rosso": "#ff5c5c",
    "onda": "#3d7bd9",
    "grafico": "#181a1f",
    "griglia": "#4a5363",
    "badge_ok": "#173a2b",
    "badge_ok_testo": "#5ee0a6",
    "badge_avviso": "#3a2f16",
    "badge_avviso_testo": "#ffc27a",
}

CHIARO = {
    "sfondo": "#eef0f3",
    "pannello": "#ffffff",
    "pannello2": "#f1f3f6",
    "campo": "#ffffff",
    "bordo": "#d3d8df",
    "testo": "#1c1f24",
    "testo2": "#5a626d",
    "accento": "#ff8a3d",
    "accento_hover": "#ff9d5c",
    "accento_testo": "#16120e",
    "accento_scritte": "#d25f12",     # più scuro: sul bianco l'arancio chiaro si legge male
    "selezione": "#ffeadb",
    "verde": "#16a86a",
    "giallo": "#c48a00",
    "rosso": "#e5484d",
    "onda": "#3b78d8",
    "grafico": "#f7f8fa",
    "griglia": "#c5cbd4",
    "badge_ok": "#dcf5e8",
    "badge_ok_testo": "#0f7346",
    "badge_avviso": "#fff1d6",
    "badge_avviso_testo": "#8a5a00",
}

_attuale = dict(SCURO)
nome_attuale = "scuro"


def colori():
    return _attuale


def colore(nome):
    return QColor(_attuale[nome])


def _foglio_stile(c):
    return """
    QWidget { color: %(testo)s; }
    QMainWindow, QWidget#radice { background: %(sfondo)s; }
    QFrame#scheda { background: %(pannello)s; border: 1px solid %(bordo)s; border-radius: 12px; }
    QFrame#riquadro { background: %(grafico)s; border: 1px solid %(bordo)s; border-radius: 8px; }
    QFrame#separatore { background: %(bordo)s; border: none; }
    QLabel { background: transparent; }
    QLabel#titolo { font-size: 20px; font-weight: 700; }
    QLabel#sottotitolo { color: %(testo2)s; font-size: 11px; letter-spacing: 1px; }
    QLabel#sezione { font-size: 13px; font-weight: 600; }
    QLabel#etichetta { color: %(testo2)s; font-size: 12px; }
    QLabel#nota { color: %(testo2)s; font-size: 11px; }
    QLabel#brano { font-size: 18px; font-weight: 600; }
    QLabel#bpm { font-size: 30px; font-weight: 700; color: %(accento_scritte)s; }
    QLabel#valore { font-size: 20px; font-weight: 600; }
    QLabel#segnaposto { color: %(testo2)s; font-size: 13px; }
    QLabel#badge_ok {
        background: %(badge_ok)s; color: %(badge_ok_testo)s; border-radius: 11px;
        padding: 3px 10px; font-size: 12px;
    }
    QLabel#badge_avviso {
        background: %(badge_avviso)s; color: %(badge_avviso_testo)s; border-radius: 11px;
        padding: 3px 10px; font-size: 12px;
    }
    QLabel#avvisi { color: %(badge_avviso_testo)s; font-size: 12px; }
    QLabel#stato { color: %(testo2)s; font-size: 12px; }

    QPushButton {
        background: %(pannello2)s; border: 1px solid %(bordo)s; border-radius: 8px;
        padding: 7px 14px; min-height: 20px;
    }
    QPushButton:hover { border-color: %(accento)s; }
    QPushButton:pressed { background: %(bordo)s; }
    QPushButton:disabled { color: %(testo2)s; background: %(pannello)s; border-color: %(bordo)s; }
    QPushButton#primario {
        background: %(accento)s; color: %(accento_testo)s; border: none; font-weight: 600;
        padding: 8px 18px;
    }
    QPushButton#primario:hover { background: %(accento_hover)s; }
    QPushButton#primario:disabled { background: %(bordo)s; color: %(testo2)s; }
    QPushButton#piccolo {
        background: transparent; color: %(testo2)s; padding: 5px 12px; font-size: 12px;
    }
    QPushButton#piccolo:hover { color: %(testo)s; }
    QPushButton#segmento { padding: 6px 10px; }
    QPushButton#zoom { padding: 5px 9px; font-size: 12px; }
    QPushButton#segmento:checked {
        background: %(accento)s; color: %(accento_testo)s; border-color: %(accento)s;
    }
    QPushButton#aggiorna {
        background: %(accento)s; color: %(accento_testo)s; border: none; font-weight: 600;
        padding: 5px 12px; font-size: 12px;
    }

    QScrollArea, QWidget#radice_scheda { background: transparent; }
    QComboBox, QSpinBox, QDoubleSpinBox {
        background: %(campo)s; border: 1px solid %(bordo)s; border-radius: 8px;
        padding: 5px 8px; min-height: 20px;
    }
    QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover { border-color: %(accento)s; }
    QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { color: %(testo2)s; }
    QComboBox::drop-down { border: none; width: 22px; }
    QComboBox::down-arrow, QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
        image: url(%(freccia_giu)s); width: 10px; height: 6px;
    }
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
        image: url(%(freccia_su)s); width: 10px; height: 6px;
    }
    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
        border: none; width: 22px; background: transparent;
    }
    QComboBox QAbstractItemView {
        background: %(pannello)s; border: 1px solid %(bordo)s; selection-background-color: %(accento)s;
        selection-color: %(accento_testo)s; outline: none;
    }
    QSlider::groove:horizontal { height: 4px; background: %(bordo)s; border-radius: 2px; }
    QSlider::sub-page:horizontal { background: %(accento)s; border-radius: 2px; }
    QSlider::handle:horizontal {
        background: %(accento)s; width: 14px; height: 14px; margin: -6px 0; border-radius: 7px;
    }
    QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled {
        background: %(bordo)s;
    }
    QCheckBox { spacing: 8px; }
    QCheckBox::indicator {
        width: 16px; height: 16px; border-radius: 4px; border: 1px solid %(bordo)s;
        background: %(campo)s;
    }
    QCheckBox::indicator:checked { background: %(accento)s; border-color: %(accento)s; }
    QCheckBox:disabled { color: %(testo2)s; }
    QListWidget {
        background: transparent; border: none; outline: none;
    }
    QListWidget::item { border-radius: 8px; }

    QFrame#barra_schede {
        background: %(campo)s; border: 1px solid %(bordo)s; border-radius: 8px;
    }
    QPushButton#scheda {
        background: transparent; border: none; border-radius: 6px; color: %(testo2)s;
        padding: 6px 2px; font-size: 12px;
    }
    QPushButton#scheda:hover { color: %(testo)s; background: %(pannello2)s; }
    QPushButton#scheda:checked { background: %(accento)s; color: %(accento_testo)s; }
    QTabWidget::pane { border: none; }
    QTabBar::tab {
        background: transparent; color: %(testo2)s; padding: 6px 7px; margin-right: 2px;
        border-radius: 6px; font-size: 12px;
    }
    QTabBar::tab:selected { background: %(accento)s; color: %(accento_testo)s; font-weight: 600; }
    QTabBar::tab:hover:!selected { background: %(pannello2)s; color: %(testo)s; }

    QTableWidget {
        background: transparent; border: none; gridline-color: transparent;
    }
    QTableWidget::item { padding: 4px 2px; border-bottom: 1px solid %(bordo)s; }
    QPlainTextEdit {
        background: %(grafico)s; border: 1px solid %(bordo)s; border-radius: 8px;
        padding: 6px; font-family: "Consolas", "Menlo", monospace; font-size: 11px;
        color: %(testo2)s;
    }
    QProgressBar {
        background: %(pannello2)s; border: 1px solid %(bordo)s; border-radius: 5px;
        max-height: 10px; text-align: center; color: transparent;
    }
    QProgressBar::chunk { background: %(accento)s; border-radius: 4px; }
    QScrollBar:vertical { background: transparent; width: 8px; margin: 4px 2px; }
    QScrollBar::handle:vertical { background: %(bordo)s; border-radius: 3px; min-height: 30px; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
    QMenu { background: %(pannello)s; border: 1px solid %(bordo)s; padding: 4px; }
    QMenu::item { padding: 6px 18px; border-radius: 6px; }
    QMenu::item:selected { background: %(accento)s; color: %(accento_testo)s; }
    QToolTip {
        background: %(pannello)s; color: %(testo)s; border: 1px solid %(bordo)s;
        padding: 4px 6px; border-radius: 6px;
    }
    QMessageBox, QDialog { background: %(pannello)s; }
    """ % c


def _frecce(colore):
    """Frecce dei menu e dei numeri: piccoli PNG disegnati qui (i fogli di stile di Qt
    vogliono un'immagine) e salvati nella cartella temporanea."""
    import os
    import tempfile
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QImage, QPolygonF
    from PySide6.QtGui import QPainter as _P
    d = os.path.join(tempfile.gettempdir(), "beatsync_tema")
    os.makedirs(d, exist_ok=True)
    out = []
    for nome, punti in (("giu", ((0, 0), (10, 0), (5, 6))), ("su", ((0, 6), (10, 6), (5, 0)))):
        path = os.path.join(d, f"freccia_{nome}_{colore.lstrip('#')}.png")
        if not os.path.exists(path):
            img = QImage(20, 12, QImage.Format_ARGB32)
            img.fill(Qt.transparent)
            p = _P(img)
            p.setRenderHint(_P.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(colore))
            p.drawPolygon(QPolygonF([QPointF(x * 2, y * 2) for x, y in punti]))
            p.end()
            img.save(path, "PNG")
        out.append(path.replace("\\", "/"))
    return out


def applica(app, nome="scuro"):
    """Applica il tema «scuro» o «chiaro» a tutta l'applicazione."""
    global _attuale, nome_attuale
    nome_attuale = "chiaro" if nome == "chiaro" else "scuro"
    c = CHIARO if nome_attuale == "chiaro" else SCURO
    _attuale = dict(c)

    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(c["sfondo"]))
    pal.setColor(QPalette.WindowText, QColor(c["testo"]))
    pal.setColor(QPalette.Base, QColor(c["campo"]))
    pal.setColor(QPalette.AlternateBase, QColor(c["pannello2"]))
    pal.setColor(QPalette.Text, QColor(c["testo"]))
    pal.setColor(QPalette.Button, QColor(c["pannello2"]))
    pal.setColor(QPalette.ButtonText, QColor(c["testo"]))
    pal.setColor(QPalette.Highlight, QColor(c["accento"]))
    pal.setColor(QPalette.HighlightedText, QColor(c["accento_testo"]))
    pal.setColor(QPalette.ToolTipBase, QColor(c["pannello"]))
    pal.setColor(QPalette.ToolTipText, QColor(c["testo"]))
    pal.setColor(QPalette.PlaceholderText, QColor(c["testo2"]))
    for ruolo in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, ruolo, QColor(c["testo2"]))
    app.setPalette(pal)

    font = QFont("Segoe UI" if sys.platform == "win32" else app.font().family())
    font.setPointSize(10 if sys.platform == "win32" else 13)
    app.setFont(font)
    v = dict(c)
    try:
        v["freccia_giu"], v["freccia_su"] = _frecce(c["testo2"])
    except Exception:  # noqa: BLE001  senza frecce si usa lo stesso
        v["freccia_giu"] = v["freccia_su"] = ""
    app.setStyleSheet(_foglio_stile(v))
