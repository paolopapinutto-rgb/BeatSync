"""Finestra nuova (PySide6): apre, analizza ed esporta un brano; tema; inglese; scelta della
finestra all'avvio. Gira senza schermo (Qt «offscreen»).
Con BEATSYNC_SHOTS=cartella salva gli screenshot (tema scuro e chiaro, in inglese)."""
import os
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication(["BeatSync"])


def _pump(app, until=lambda: True, timeout=120, at_least=0.0):
    t0 = time.time()
    while True:
        app.processEvents()
        if time.time() - t0 >= at_least and until():
            break
        if time.time() - t0 > timeout:
            raise TimeoutError
        time.sleep(0.02)
    app.processEvents()


def _shot(w, name):
    d = os.environ.get("BEATSYNC_SHOTS")
    if d:
        os.makedirs(d, exist_ok=True)
        w.grab().save(os.path.join(d, f"qt_{name}.png"))


def _brano(tmp_path, name="prova.wav", bars=10):
    import synth
    from beatsync.wavtags import write_wav
    audio, sr, _ = synth.live(bars=bars)
    src = tmp_path / name
    write_wav(str(src), audio, sr, bits=16)
    return src


def _finestra(app, monkeypatch, lingua="it"):
    from beatsync import config, i18n, qt_finestra, qt_tema
    monkeypatch.setenv("BEATSYNC_NO_UPDATE", "1")
    config.save_value("lingua", lingua)
    i18n.set_language(lingua)
    qt_tema.applica(app, config.load_value("tema", "scuro"))
    w = qt_finestra.Finestra()
    w.resize(1360, 860)
    w.show()
    _pump(app, at_least=0.2)
    return w


def test_analizza_ed_esporta(app, tmp_path, monkeypatch):
    from beatsync import config, qt_tema
    src = _brano(tmp_path)
    out = tmp_path / "uscita" / "prova_sync.wav"
    out.parent.mkdir()
    infos = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: infos.append(a))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(out), "WAV"))
    w = _finestra(app, monkeypatch)
    try:
        assert w.lbl_brano.text() == "Nessun brano" and not w.btn_export.isEnabled()
        _shot(w, "vuota")
        w.aggiungi([str(src)])
        _pump(app, lambda: w.cur is not None and w.cur.plan is not None and w._active == 0)
        t = w.cur
        assert w.lst.count() == 1 and w.lbl_brano.text() == "prova.wav"
        assert w.lbl_bpm.text() == f"{t.plan.bpm_target:.2f}"
        assert w.tab_an.rowCount() == len(t.summary_lines()) >= 10
        assert w.btn_export.isEnabled()
        # le cinque schede stanno tutte nella riga, con il nome intero
        for b in w.tabs.pulsanti:
            assert b.geometry().right() <= w.tabs.barra.width(), b.text()
            if sys.platform.startswith("linux"):   # «offscreen» su Windows ha caratteri enormi
                assert b.fontMetrics().horizontalAdvance(b.text()) <= b.width(), \
                    (b.text(), b.width())
        assert "1 brani · 1 analizzati" == w.lbl_conta.text()
        assert w.colore_stato(t) in ("verde", "giallo", "rosso")
        _shot(w, "scuro")
        # lo stesso brano due volte: non si aggiunge
        w.aggiungi([str(src)])
        assert w.lst.count() == 1
        w.esporta_corrente()
        _pump(app, lambda: w._active == 0 and infos)
        assert out.is_file() and out.stat().st_size > 1000
        assert "✓ prova.wav" in w.registro.toPlainText()
        # tema chiaro, salvato per il prossimo avvio
        w.cambia_tema()
        _pump(app, at_least=0.2)
        assert qt_tema.nome_attuale == "chiaro" and config.load_value("tema") == "chiaro"
        _shot(w, "chiaro")
        w.cambia_tema()
        assert qt_tema.nome_attuale == "scuro"
        # rimuovi
        w.rimuovi()
        _pump(app, at_least=0.1)
        assert w.lst.count() == 0 and w.cur is None
    finally:
        w.close()


def _mouse(w, tipo, x, y=None, mod=None):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    y = w.height() / 2 if y is None else y
    tipi = {"press": QEvent.MouseButtonPress, "move": QEvent.MouseMove,
            "release": QEvent.MouseButtonRelease}
    btn = Qt.NoButton if tipo == "move" else Qt.LeftButton
    ev = QMouseEvent(tipi[tipo], QPointF(x, y), w.mapToGlobal(QPointF(x, y)), btn,
                     Qt.LeftButton if tipo != "release" else Qt.NoButton,
                     mod if mod is not None else Qt.NoModifier)
    {"press": w.mousePressEvent, "move": w.mouseMoveEvent,
     "release": w.mouseReleaseEvent}[tipo](ev)


def test_forma_d_onda(app, tmp_path, monkeypatch):
    """Passo 3: vista Originale e Sincronizzato, selezione col mouse, taglio e annullo,
    cue, battito trascinato, «1» a mano, zoom, grafico dello stretch."""
    import numpy as np
    src = _brano(tmp_path, bars=16)
    w = _finestra(app, monkeypatch)
    try:
        w.aggiungi([str(src)])
        _pump(app, lambda: w.cur is not None and w.cur.plan is not None and w._active == 0)
        t = w.cur
        onda = w.onda
        # dopo l'analisi la vista mostra le prime 8 battute
        assert 0 < w.view[1] - w.view[0] < t.duration
        _shot(w, "onda_originale")
        # zoom
        span = w.view[1] - w.view[0]
        w.zoom(1 / 1.5)
        assert w.view[1] - w.view[0] < span
        w.zoom_tutto()
        assert w.view[0] <= 0.01 and w.view[1] >= t.duration * 0.99
        w.zoom_battute(2, inizio=True)
        # selezione trascinando su un punto senza linee (a più di 6 px da ogni battito)
        xs = onda.t2x(t.grid_beats())
        vuoti = [x for x in range(40, onda.width() - 40, 2)
                 if np.min(np.abs(xs - x)) > 8]
        x0 = vuoti[0]
        x1 = next(x for x in vuoti if x > x0 + 40)
        _mouse(onda, "press", x0)
        _mouse(onda, "move", x1)
        _mouse(onda, "release", x1)
        assert w.sel and w.sel[1] - w.sel[0] > 0.02
        assert "Selezione" in w.lbl_stato.text()
        # un clic semplice la toglie
        _mouse(onda, "press", x0)
        _mouse(onda, "release", x0)
        assert w.sel is None
        # selezione, taglio e annullo
        w.zoom_battute(8, inizio=True)
        w.set_selection(w.view[0] + 1.0, w.view[0] + 2.0)
        dur = t.duration
        w.taglia()
        _pump(app, lambda: w._active == 0 and t.cuts)
        assert len(t.cuts) == 1 and t.duration < dur - 0.9 and w.btn_annulla.isEnabled()
        w.annulla_taglio()
        _pump(app, lambda: w._active == 0 and not t.cuts)
        assert abs(t.duration - dur) < 0.01
        # cue nel punto di ascolto
        w.cursor = float(t.grid_beats()[6])
        c = w.aggiungi_cue()
        assert c is not None and len(t.cues) == 1
        w.sposta_cue(c["num"], float(t.grid_beats()[10]))
        assert abs(t.cue_time(t.cue(c["num"]), False) - float(t.grid_beats()[10])) < 0.05
        # battito trascinato (vista Originale)
        b = float(t.grid_beats()[12])
        w.sposta_battito(12, b + 0.02)
        assert "spostato" in w.registro.toPlainText()
        # «1» a mano
        w._uno_qui(t, float(t.grid_beats()[9]))
        assert "«1» impostato a mano" in w.registro.toPlainText()
        # grafico dello stretch: barra sotto il mouse
        assert w.grafico.battuta_a(w.grafico.width() - 10) == len(t.plan.bar_stretch_pct) - 1
        # vista Sincronizzato: anteprima, poi la griglia fissa
        w.set_vista(True)
        _pump(app, lambda: w._active == 0 and w.peaks(t, True) is not None)
        assert w.btn_sync.isChecked() and not w.btn_orig.isChecked()
        _shot(w, "onda_sincronizzata")
        w.set_vista(False)
        assert w.btn_orig.isChecked()
        w.ridisegna()
        _pump(app, at_least=0.2)
    finally:
        w.close()


def test_impostazioni(app, tmp_path, monkeypatch):
    """Passo 4: le schede mostrano le impostazioni del brano e le modifiche valgono per lui
    (effetti senza nuova griglia, battiti per battuta con rianalisi), diventano quelle
    predefinite; griglia elastica spegne i comandi; Engine DJ chiede conferma."""
    from beatsync import config
    src = _brano(tmp_path, bars=16)
    w = _finestra(app, monkeypatch)
    pn = w.pannello
    try:
        w.aggiungi([str(src)])
        _pump(app, lambda: w.cur is not None and w.cur.plan is not None and w._active == 0)
        t = w.cur
        assert pn.sp_bpb.value() == t.settings.bpb == 4
        _shot(w, "scheda_griglia")
        # solo effetti: niente rianalisi, descrizione nel registro
        pn.sw_effetti.setChecked(True)
        pn.fx["width"][0].setChecked(True)
        pn.fx["width"][1].setValue(140)
        _pump(app, lambda: not w._timer_imp.isActive() and w._active == 0, at_least=0.6)
        assert t.settings.fx_enabled and abs(t.settings.fx_width - 1.4) < 1e-6
        assert "stereo 140%" in w.registro.toPlainText()
        assert w.defaults.fx_width == t.settings.fx_width
        # battiti per battuta: nuova analisi con 3
        pn.sp_bpb.setValue(3)
        _pump(app, lambda: not w._timer_imp.isActive() and w._active == 0
              and w.cur.plan is not None and w.cur.analysis.bpb == 3, at_least=0.6)
        assert t.settings.bpb == 3
        pn.sp_bpb.setValue(4)
        _pump(app, lambda: not w._timer_imp.isActive() and w._active == 0
              and w.cur.analysis.bpb == 4, at_least=0.6)
        # salvate come predefinite
        _pump(app, lambda: not w._timer_salva.isActive(), timeout=10)
        assert config.load_defaults(type(t.settings)).fx_width == t.settings.fx_width
        # griglia elastica: comandi spenti, vista Originale
        w.set_vista(True)
        pn.sw_elastica.setChecked(True)
        _pump(app, lambda: not w._timer_imp.isActive() and w._active == 0, at_least=0.6)
        assert t.settings.elastic and not w.synced
        assert not pn.seg_modo.isEnabled() and not pn.sw_effetti.isEnabled()
        assert pn.cb_marcatori.isEnabled() and pn.sp_bpb.isEnabled()
        pn.sw_elastica.setChecked(False)
        _pump(app, lambda: not w._timer_imp.isActive() and w._active == 0, at_least=0.6)
        assert pn.seg_modo.isEnabled() and not t.settings.elastic
        # Engine DJ: con Annulla resta spento
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.Cancel)
        pn.sw_engine.setChecked(True)
        assert not pn.sw_engine.isChecked()
        # correzioni: «1» di un battito, tonalità a mano
        w.sposta_uno(1)
        assert "«1» spostato di +1" in w.registro.toPlainText()
        w.tonalita_scelta(3)
        assert t.key_manual is not None
        w.tonalita_scelta(0)
        assert t.key_manual is None
        for i in range(4):
            w.tabs.setCurrentIndex(i)
            _pump(app, at_least=0.05)
            _shot(w, f"scheda_{i}")
    finally:
        w.close()


def test_esporta_tutti_senza_doppioni(app, tmp_path, monkeypatch):
    from beatsync import qt_finestra
    from beatsync.session import Settings, Track
    a = Track(str(tmp_path / "brano.wav"), Settings())
    b = Track(str(tmp_path / "brano.mp3"), Settings())
    nomi = [os.path.basename(o) for _t, o in qt_finestra.nomi_di_uscita([a, b])]
    assert len(set(n.lower() for n in nomi)) == 2, nomi


def test_cartella(app, tmp_path, monkeypatch):
    from beatsync import qt_finestra
    d = tmp_path / "musica"
    (d / "sotto").mkdir(parents=True)
    for n in ("a.wav", "sotto/b.mp3", "a_sync.wav", "._c.wav", "note.txt"):
        (d / n).write_bytes(b"x")
    trovati = sorted(os.path.relpath(p, d).replace("\\", "/") for p in qt_finestra._audio_in(d))
    assert trovati == ["a.wav", "sotto/b.mp3"]


def test_in_inglese(app, tmp_path, monkeypatch):
    """In inglese nessun testo della finestra resta in italiano."""
    from beatsync import i18n
    from PySide6.QtWidgets import QLabel, QPushButton
    src = _brano(tmp_path)
    w = _finestra(app, monkeypatch, "en")
    try:
        i18n.misses.clear()
        w.aggiungi([str(src)])
        _pump(app, lambda: w.cur is not None and w.cur.plan is not None and w._active == 0)
        w.aggiorna_tutto()
        _shot(w, "inglese")
        testi = [x.text() for x in w.findChildren(QLabel) + w.findChildren(QPushButton)]
        testi += [w.tabs.tabText(i) for i in range(w.tabs.count())]
        assert "Open tracks" in testi and "ⓘ  About" in testi and "Analysis" in testi
        left = sorted(m for m in i18n.misses if not m.lower().endswith((".wav", ".wav…")))
        assert not left, left
    finally:
        w.close()
        i18n.set_language("it")


def test_scelta_della_finestra(monkeypatch):
    """Con «finestra: nuova» si apre la finestra Qt; se non parte si torna alla classica."""
    from beatsync import config, gui, qt_finestra
    config.save_value("finestra", "nuova")
    aperta = []
    monkeypatch.setattr(qt_finestra, "main", lambda: aperta.append(1))
    assert gui._finestra_nuova() is True and aperta == [1]

    def rotta():
        raise RuntimeError("prova")
    monkeypatch.setattr(qt_finestra, "main", rotta)
    assert gui._finestra_nuova() is False
    assert config.load_value("finestra") == "classica"


def test_logo_qt_con_la_finestra_nuova(app, monkeypatch):
    """Con la finestra nuova il logo di avvio è disegnato con Qt (niente Tk)."""
    from beatsync import config, splash
    config.save_value("finestra", "nuova")
    sp = splash.show()
    assert sp is not None and hasattr(sp[0], "passo")
    assert splash.load_while(sp, lambda: 42) == 42
    sp[0].t0 -= 1.3                      # barra bianca a un terzo della forma d'onda
    sp[0].passo()
    _shot(sp[0], "logo_avvio")
    splash.close(sp, min_s=0.1)
    config.save_value("finestra", "classica")


class FintoLettore:
    available = True

    def __init__(self):
        self.playing = False
        self.started, self.seeks, self.switches, self.gain = [], [], [], 0.0
        self.clicks = []

    def play(self, y, sr, start, prepared=False, click=None, click_gain=0.0):
        self.playing = True
        self.started.append(start)
        self.click, self.gain = click, click_gain

    def set_click_gain(self, g):
        self.gain = g
        return True

    def seek(self, pos):
        self.seeks.append(pos)
        return self.playing

    def set_click(self, click):
        self.clicks.append(click)
        return self.playing

    def switch(self, y, sr, pos, prepared=False, click=None):
        if not self.playing:
            return False
        self.switches.append(pos)
        return True

    def stop(self):
        self.playing = False

    def position(self):
        return 4.0 if self.playing else None


def test_ascolto(app, tmp_path, monkeypatch):
    """Passo 5: Ascolta/Stop, A/B dallo stesso punto, clic durante l'ascolto = salto,
    metronomo dal vivo, lucina del battito."""
    src = _brano(tmp_path, bars=16)
    w = _finestra(app, monkeypatch)
    fp = FintoLettore()
    w.player = fp
    try:
        w.aggiungi([str(src)])
        _pump(app, lambda: w.cur is not None and w.cur.plan is not None and w._active == 0)
        t = w.cur
        w.cursor = 4.0
        w.toggle_play()
        _pump(app, lambda: len(fp.started) == 1 and w._active == 0)
        assert fp.playing and fp.started[0] == 4.0 and "Stop" in w.btn_play.text()
        assert w.posizione_ascolto() == 4.0
        _pump(app, at_least=0.15)
        assert w.led.stato in (None, "down", "beat")
        # A/B: l'altra versione si prepara mentre si ascolta, poi lo scambio è senza
        # interruzioni (il lettore non riparte) e dallo stesso punto del brano
        _pump(app, lambda: w.ascolto.busy == 0 and True in w.ascolto._audio, timeout=60)
        w.set_vista(True)
        assert fp.playing and w.play_synced and len(fp.started) == 1
        assert abs(fp.switches[-1] - w.map_time(t, 4.0, True)) < 0.01
        _shot(w, "ascolto")
        w.set_vista(False)
        assert len(fp.started) == 1 and len(fp.switches) == 2 and not w.play_synced
        # lettore senza scambio (altri motori audio): si ferma e riparte dallo stesso punto
        fp.switch = lambda *a, **k: False
        w.set_vista(True)
        _pump(app, lambda: len(fp.started) == 2 and w._active == 0, timeout=60)
        assert fp.playing and w.play_synced
        w.set_vista(False)
        _pump(app, lambda: len(fp.started) == 3 and w._active == 0)
        # metronomo acceso e volume, dal vivo
        w.cb_metro.setChecked(True)
        assert fp.gain == w.sl_metro.value() / 100.0
        w.sl_metro.setValue(150)
        assert abs(fp.gain - 1.5) < 1e-9
        # clic sull'onda durante l'ascolto: salto senza ripartire
        n = len(fp.started)
        w.cursor = 6.0
        w.seek_cursore()
        assert fp.seeks[-1] == 6.0 and len(fp.started) == n
        # correzione durante l'ascolto (Originale): si continua, cambia solo il metronomo
        fp.switch = FintoLettore.switch.__get__(fp)
        n = len(fp.started)
        w.sposta_battito(10, float(t.grid_beats()[10]) + 0.02)
        _pump(app, lambda: w.ascolto.busy == 0 and fp.clicks, timeout=60)
        assert fp.playing and len(fp.started) == n and len(fp.clicks) == 1
        # effetti cambiati durante l'ascolto: audio nuovo senza fermarsi
        k = len(fp.switches)
        w.pannello.sw_effetti.setChecked(True)
        w.pannello.fx["warmth"][0].setChecked(True)
        _pump(app, lambda: w.ascolto.busy == 0 and len(fp.switches) > k and w._active == 0,
              timeout=60, at_least=0.6)
        assert fp.playing and len(fp.started) == n
        # Stop: il punto di ascolto resta dove era arrivato
        w.toggle_play()
        assert not fp.playing and w.cursor == 4.0 and "Ascolta" in w.btn_play.text()
        # stessa vista e niente cambiato: riparte subito con l'audio già pronto
        w.toggle_play()
        assert len(fp.started) == n + 1 and w._active == 0
        w.toggle_play()
    finally:
        w.close()


def test_bpm_tonalita_metronomo_allineati(app, monkeypatch):
    """BPM, tonalità e metronomo: titoli sulla stessa riga, BPM e tonalità appoggiati
    sulla stessa linea in basso, cursore del volume sulla riga dei valori."""
    w = _finestra(app, monkeypatch)
    try:
        w.resize(1400, 860)
        w.show()
        w.lbl_bpm.setText("124.00")
        w.lbl_key.setText("7B")
        app.processEvents()

        def basso(x):
            return x.mapTo(w, x.rect().bottomLeft()).y()

        def alto(x):
            return x.mapTo(w, x.rect().topLeft()).y()

        assert abs(basso(w.lbl_bpm) - basso(w.lbl_key)) <= 2
        assert alto(w.cb_metro) < alto(w.sl_metro)
        assert alto(w.sl_metro) >= basso(w.cb_metro) - 2       # cursore sotto la casella
    finally:
        w.close()


def test_icona_del_programma(app):
    """La «Q» quadrata come icona di finestra e barra delle applicazioni."""
    from beatsync import qt_finestra
    ic = qt_finestra.icona()
    assert not ic.isNull()
    img = ic.pixmap(48, 48).toImage()
    colori = {img.pixelColor(x, y).name() for x in range(48) for y in range(48)}
    assert "#ff8a3d" in colori and "#ffffff" in colori and "#0c0d10" in colori


def test_finestra_informazioni(app, monkeypatch, tmp_path):
    """Informazioni come in AudioOptimizer: guida PDF, aggiornamenti, crediti; nella scheda
    Impostazioni il tema e la finestra classica. In inglese nessun testo resta in italiano."""
    from beatsync import config, i18n, qt_info, qt_tema
    from PySide6.QtWidgets import QDialog, QLabel, QPushButton
    for lingua in ("it", "en"):
        w = _finestra(app, monkeypatch, lingua)
        try:
            i18n.misses.clear()
            visti = []

            def finto_exec(d):
                visti.append(d)
                d.show()
                _pump(app, at_least=0.1)
                testi = [x.text() for x in d.findChildren(QLabel) + d.findChildren(QPushButton)]
                testi += [d.schede.tabText(i) for i in range(d.schede.count())]
                d._testi = testi
                _shot(d, "info_" + lingua)
                d.schede.setCurrentIndex(1)
                _pump(app, at_least=0.1)
                _shot(d, "impostazioni_" + lingua)
                b_chiaro = [b for b in d.gruppo_tema.buttons() if b.property("chiave") == "chiaro"][0]
                b_chiaro.click()
                d.close()
                return 0
            monkeypatch.setattr(QDialog, "exec", finto_exec)
            w.info()
            d = visti[0]
            assert d.btn_guida.isEnabled() and qt_info.percorso_guida()
            assert qt_tema.nome_attuale == "chiaro" and config.load_value("tema") == "chiaro"
            if lingua == "en":
                assert "Open the guide (PDF)" in d._testi and "Settings" in d._testi
                left = sorted(i18n.misses)
                assert not left, left
            else:
                assert "Apri la guida (PDF)" in d._testi and "Impostazioni" in d._testi
            w.cambia_tema("scuro")
        finally:
            w.close()
            i18n.set_language("it")
            config.save_value("lingua", "it")


def test_informazioni_finestra_classica(app, monkeypatch):
    """«Classica» nella scheda Impostazioni salva la scelta e riavvia."""
    from beatsync import config, qt_finestra
    from PySide6.QtWidgets import QDialog
    w = _finestra(app, monkeypatch, "it")
    riavvii = []
    monkeypatch.setattr(qt_finestra, "riavvia", lambda: riavvii.append(1) or True)
    try:
        def finto_exec(d):
            b = [b for b in d.gruppo_finestra.buttons() if b.property("chiave") == "classica"][0]
            b.click()
            return 0
        monkeypatch.setattr(QDialog, "exec", finto_exec)
        w.info(1)
        assert config.load_value("finestra") == "classica" and riavvii == [1]
    finally:
        config.save_value("finestra", "nuova")
        w.close()


def test_informazioni_build_di_prova(app, monkeypatch):
    """Casella «Ricevi le build di prova»: spenta di base, la scelta resta salvata."""
    from beatsync import config, update
    from PySide6.QtWidgets import QDialog
    w = _finestra(app, monkeypatch, "it")
    stati = []
    try:
        def finto_exec(d):
            stati.append(d.chk_prove.isChecked())
            d.chk_prove.setChecked(True)
            return 0
        monkeypatch.setattr(QDialog, "exec", finto_exec)
        w.info(1)
        assert stati == [False]
        assert config.load_value("build_prova") is True and update.ricevi_prove()
        w.info(1)
        assert stati == [False, True]
    finally:
        config.save_value("build_prova", False)
        w.close()


def test_apri_brani_ricorda_la_cartella(app, monkeypatch, tmp_path):
    """«Apri brani», «Apri cartella» e la destinazione di «Esporta tutti» ripartono
    dall'ultima cartella usata."""
    from beatsync import config, qt_finestra
    w = _finestra(app, monkeypatch, "it")
    cartella = tmp_path / "musica"
    cartella.mkdir()
    brano = _brano(cartella)
    visti = []
    try:
        monkeypatch.setattr(w, "aggiungi", lambda paths: None)
        monkeypatch.setattr(qt_finestra.QFileDialog, "getOpenFileNames",
                            lambda *a: (visti.append(a[2]) or ([str(brano)], "")))
        w.apri_brani()
        w.apri_brani()
        assert visti[0] == "" and os.path.normpath(visti[1]) == str(cartella)
        monkeypatch.setattr(qt_finestra.QFileDialog, "getExistingDirectory",
                            lambda *a: (visti.append(a[2]) or ""))
        w.apri_cartella()
        assert os.path.normpath(visti[-1]) == str(cartella)
        assert config.ultima_cartella("cartella_esporta") == ""
        config.ricorda_cartella("cartella_esporta", str(tmp_path))
        assert config.ultima_cartella("cartella_esporta") == str(tmp_path)
    finally:
        config.save_value("cartella_brani", "")
        config.save_value("cartella_esporta", "")
        w.close()


def test_ascolto_ridisegna_solo_la_linea(app, tmp_path, monkeypatch):
    """Durante l'ascolto onda e panoramica non si ridisegnano da capo a ogni passo (era la
    causa dei gracchi): si muove solo la linea dell'ascolto sopra il disegno pronto."""
    src = _brano(tmp_path, bars=12)
    w = _finestra(app, monkeypatch)
    try:
        w.aggiungi([str(src)])
        _pump(app, lambda: w.cur is not None and w.cur.plan is not None and w._active == 0)
        onda, pano = w.onda, w.pano
        conta = {"onda": 0, "pano": 0}
        vera_o, vera_p = onda._disegna, pano._disegna

        def co(p):
            conta["onda"] += 1
            return vera_o(p)

        def cp(p):
            conta["pano"] += 1
            return vera_p(p)
        monkeypatch.setattr(onda, "_disegna", co)
        monkeypatch.setattr(pano, "_disegna", cp)
        onda.repaint()
        pano.repaint()
        assert conta == {"onda": 1, "pano": 1}
        teste = []
        monkeypatch.setattr(w, "posizione_ascolto", lambda: (teste.append(1), 1.0)[1])
        for _ in range(10):
            onda.testina()
            pano.testina()
            _pump(app, at_least=0.03)
        assert conta["onda"] <= 2 and conta["pano"] <= 2 and len(teste) >= 10
        prima = conta["onda"]
        w.view = [w.view[0] + 0.5, w.view[1] + 0.5]       # la vista cambia: si ridisegna
        onda.testina()
        _pump(app, at_least=0.05)
        assert conta["onda"] > prima
        prima = conta["onda"]
        onda.update()                                       # qualsiasi altro cambiamento
        _pump(app, at_least=0.05)
        assert conta["onda"] > prima
    finally:
        w.close()


def test_cartelle_nelle_impostazioni(app, monkeypatch, tmp_path):
    """Informazioni → Impostazioni: cartella di partenza per «Apri brani» e cartella di
    destinazione; con la destinazione «Esporta tutti» salva lì senza chiedere."""
    from beatsync import config, qt_finestra, qt_info
    from PySide6.QtWidgets import QDialog
    partenza, dest = tmp_path / "partenza", tmp_path / "esportati"
    partenza.mkdir()
    dest.mkdir()
    w = _finestra(app, monkeypatch, "it")
    try:
        scelte = iter([str(partenza), str(dest)])
        monkeypatch.setattr(qt_info.QFileDialog, "getExistingDirectory",
                            lambda *a: next(scelte))
        testi = []

        def finto_exec(d):
            d._scegli("cartella_partenza", "x")
            d._scegli("cartella_destinazione", "x")
            testi.append(d.cartelle["cartella_destinazione"][0].text())
            return 0
        monkeypatch.setattr(QDialog, "exec", finto_exec)
        w.info(1)
        assert testi == [str(dest)]
        assert config.cartella_impostata("cartella_partenza") == str(partenza)
        visti = []
        monkeypatch.setattr(qt_finestra.QFileDialog, "getOpenFileNames",
                            lambda *a: (visti.append(a[2]) or ([], "")))
        w.apri_brani()
        assert [os.path.normpath(v) for v in visti] == [str(partenza)]
        # «Esporta tutti»: nessuna domanda, si salva nella destinazione
        w.tracks = [types_brano(tmp_path / "uno.wav")]
        monkeypatch.setattr(qt_finestra.QMessageBox, "question",
                            lambda *a: (_ for _ in ()).throw(AssertionError("domanda")))
        fatti = []
        monkeypatch.setattr(w, "_esporta", lambda items: fatti.extend(items))
        monkeypatch.setattr(w, "_applica_ora", lambda: None)
        w.esporta_tutti()
        assert fatti and os.path.dirname(fatti[0][1]) == str(dest)
    finally:
        for k in ("cartella_partenza", "cartella_destinazione"):
            config.save_value(k, "")
        w.tracks = []
        w.close()


def types_brano(path):
    import types
    return types.SimpleNamespace(error=None, name=path.name,
                                 default_output=lambda cartella=None: os.path.join(
                                     cartella or str(path.parent), "uno_sync.wav"))


def test_scheda_occupata_e_uscita_audio(app, monkeypatch, tmp_path):
    """Scheda occupata (Traktor): messaggio chiaro con «Cambia uscita», che apre la scheda
    Impostazioni con la scelta dell'uscita audio. Mentre l'audio si prepara, l'avviso
    lampeggiante sopra l'onda."""
    from beatsync import config, qt_finestra
    from PySide6.QtWidgets import QDialog, QMessageBox
    src = _brano(tmp_path, bars=8)
    w = _finestra(app, monkeypatch, "it")
    try:
        w.aggiungi([str(src)])
        _pump(app, lambda: w.cur is not None and w.cur.plan is not None and w._active == 0)
        aperte = []

        def finto_box_exec(box):
            aperte.append(box.text())
            for b in box.buttons():
                if b.text() == "Cambia uscita":
                    box._cliccato = b
            return 0
        monkeypatch.setattr(QMessageBox, "exec", finto_box_exec)
        monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: box._cliccato)
        schede = []

        def finto_info_exec(d):
            schede.append(d.schede.currentIndex())
            assert d.cmb_uscita.count() >= 1
            assert d.cmb_uscita.itemData(0) == ""
            return 0
        monkeypatch.setattr(QDialog, "exec", finto_info_exec)
        w._scheda_occupata("La scheda audio predefinita è occupata da un altro programma "
                           "(per esempio Traktor)")
        assert aperte and "Traktor" in aperte[0] and schede == [1]
        # uscita scelta: vale per il lettore
        w._cambia_uscita("Casse")
        assert w.player.uscita == "Casse"
        # avviso lampeggiante mentre l'audio si prepara
        w.ascolto.in_preparazione = True
        w.onda.testina()
        _pump(app, at_least=0.1)
        _shot(w, "prepara_ascolto")
        w.ascolto.in_preparazione = False
    finally:
        config.save_value("uscita_audio", "")
        w.close()


def test_impostazioni_importa_cue(app, monkeypatch, tmp_path):
    """Informazioni → Impostazioni → Importa hot cue e loop: fonti spuntabili, ordine con
    ▲▼, file scelto a mano, «Non importare niente»."""
    from beatsync import config, qt_info
    from PySide6.QtWidgets import QDialog
    xml = tmp_path / "rekordbox.xml"
    xml.write_text("<DJ_PLAYLISTS/>", encoding="utf-8")
    w = _finestra(app, monkeypatch, "it")
    try:
        monkeypatch.setattr(qt_info.QFileDialog, "getOpenFileName", lambda *a: (str(xml), ""))
        visti = []

        def finto_exec(d):
            assert list(d.chk_fonti) == ["traktor", "virtualdj", "rekordbox", "tag"]
            assert not d.chk_fonti["rekordbox"].isChecked()
            d._cue_scegli("rekordbox")                  # scelto il file: si accende
            d._cue_sposta(2, -1)
            d._cue_sposta(1, -1)                        # rekordbox in cima
            visti.append(list(d.chk_fonti))
            d.chk_fonti["traktor"].setChecked(False)
            return 0
        monkeypatch.setattr(QDialog, "exec", finto_exec)
        w.info(1)
        assert visti == [["rekordbox", "traktor", "virtualdj", "tag"]]
        assert config.fonti_cue() == [("rekordbox", str(xml)), ("virtualdj", ""), ("tag", "")]

        def nessuna(d):
            d.chk_nessuna.setChecked(True)
            return 0
        monkeypatch.setattr(QDialog, "exec", nessuna)
        w.info(1)
        assert config.fonti_cue() == []
    finally:
        config.save_value("importa_cue", None)
        w.close()


def test_cue_importati_all_apertura(app, monkeypatch, tmp_path):
    """Aprendo un brano con i cue Serato nel file: importati e scritti nel registro."""
    from beatsync.wavtags import write_wav
    p = tmp_path / "con_cue.wav"
    y = _brano(tmp_path, bars=12)
    from beatsync.audio_io import load_audio
    audio, sr = load_audio(str(y))
    write_wav(str(p), audio, sr, bits=16, bpm=120.0, serato_first_beat=0.5,
              serato_cues=[(0, 1.0, 0, "", 0.0), (1, 4.0, 1, "Giro", 2.0)])
    w = _finestra(app, monkeypatch, "it")
    try:
        righe = []
        vero = w.log
        monkeypatch.setattr(w, "log", lambda m: (righe.append(m), vero(m)))
        w.aggiungi([str(p)])
        _pump(app, lambda: w.cur is not None and w.cur.plan is not None and w._active == 0)
        _pump(app, at_least=0.2)
        assert [c["len"] > 0 for c in w.cur.cues] == [False, True]
        assert any("Importati da tag nel file: 1 hot cue, 1 loop" in r for r in righe)
        _shot(w, "cue_importati")
    finally:
        w.close()
