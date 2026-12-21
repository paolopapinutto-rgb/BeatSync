"""Ascolto in un processo separato (0.9.11), con una scheda audio finta nel processo."""
import os
import sys
import time

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from beatsync import audio_processo as ap  # noqa: E402
from beatsync.player import Player  # noqa: E402


def _aspetta(cond, t=10.0):
    fine = time.monotonic() + t
    while time.monotonic() < fine:
        if cond():
            return True
        time.sleep(0.01)
    return False


def _player(monkeypatch):
    monkeypatch.setattr(Player, "PROCESSO", True)
    monkeypatch.setattr(Player, "FINTO", True)
    p = Player()
    p.backend = "sounddevice"          # anche senza scheda audio vera
    return p


def test_codice_del_processo_si_compila():
    compile(ap.CODICE, "audio_processo", "exec")


def test_play_salto_ab_stop_nel_processo(monkeypatch):
    p = _player(monkeypatch)
    sr = 1000
    a = Player.prepare(np.full(20 * sr, 0.25, np.float32))
    b = Player.prepare(np.full(20 * sr, -0.5, np.float32))
    try:
        p.play(a, sr, 2.0, prepared=True)
        assert p.in_processo, p.motivo_locale
        assert p.playing
        assert _aspetta(lambda: p.position() is not None and p.position() > 2.1)
        assert _aspetta(lambda: abs(p._remoto.st[ap.S_PROVA] - 0.25) < 1e-6)
        # salto: subito la posizione nuova, poi avanza da lì
        assert p.seek(10.0)
        assert abs(p.position() - 10.0) < 0.05
        assert _aspetta(lambda: p.position() > 10.05)
        # A/B: altro audio dallo stesso punto, senza fermarsi
        assert p.switch(b, sr, 12.0, prepared=True)
        assert _aspetta(lambda: abs(p._remoto.st[ap.S_PROVA] + 0.5) < 1e-6)
        assert p.position() >= 11.9
        # metronomo mixato dal vivo
        click = np.full(20 * sr, 0.1, np.float32)
        assert p.set_click(click) and p.set_click_gain(1.0)
        assert _aspetta(lambda: abs(p._remoto.st[ap.S_PROVA] + 0.4) < 1e-6)
        p.stop()
        assert not p.playing and p.position() is None
        # di nuovo play dopo lo stop
        p.play(a, sr, 0.0, prepared=True)
        assert _aspetta(lambda: p.position() is not None and p.position() > 0.05)
    finally:
        p.stop()
        if p._remoto is not None:
            p._remoto.chiudi()


def test_fine_del_brano(monkeypatch):
    p = _player(monkeypatch)
    sr = 1000
    a = Player.prepare(np.full(1 * sr, 0.25, np.float32))
    try:
        p.play(a, sr, 0.5, prepared=True)
        assert p.in_processo
        assert _aspetta(lambda: not p.playing, 5)
    finally:
        if p._remoto is not None:
            p._remoto.chiudi()


def test_se_il_processo_non_parte_si_suona_come_prima(monkeypatch):
    """Il processo non parte: si torna all'ascolto nel processo del programma."""
    from beatsync import audio_processo
    p = _player(monkeypatch)

    def rotto(*a, **k):
        raise RuntimeError("niente processo")
    monkeypatch.setattr(audio_processo, "Remoto", rotto)
    usati = []
    monkeypatch.setattr(p, "_play_stream", lambda full, sr, i0: usati.append(i0))
    p.play(np.zeros(2000, np.float32), 1000, 1.0)
    assert usati == [1000] and not p.in_processo and "niente processo" in p.motivo_locale


def test_processo_morto_si_torna_qui(monkeypatch):
    p = _player(monkeypatch)
    sr = 1000
    a = Player.prepare(np.full(20 * sr, 0.25, np.float32))
    p.play(a, sr, 0.0, prepared=True)
    assert p.in_processo
    p._remoto.proc.terminate()
    p._remoto.proc.join(5)
    assert not p.playing and not p.in_processo
    usati = []
    monkeypatch.setattr(p, "_play_stream", lambda full, sr, i0: usati.append(i0))
    p.play(a, sr, 1.0, prepared=True)
    assert usati == [1000]


@pytest.mark.skipif(sys.platform == "win32", reason="memoria condivisa liberata da Windows")
def test_memoria_condivisa_liberata(monkeypatch):
    from multiprocessing import shared_memory
    p = _player(monkeypatch)
    sr = 1000
    a = Player.prepare(np.full(5 * sr, 0.25, np.float32))
    p.play(a, sr, 0.0, prepared=True)
    nomi = [v[2][0] for v in p._remoto._mem.values()]
    p.stop()
    p._remoto.chiudi()
    for n in nomi:
        with pytest.raises(FileNotFoundError):
            shared_memory.SharedMemory(name=n)


def test_scheda_occupata_dal_processo(monkeypatch):
    """La scheda non si apre (Traktor la tiene): messaggio chiaro, il processo resta."""
    from beatsync.player import SchedaOccupata
    p = _player(monkeypatch)
    sr = 1000
    a = Player.prepare(np.full(5 * sr, 0.25, np.float32))
    try:
        p.uscita = "__occupata__"
        with pytest.raises(SchedaOccupata) as e:
            p.play(a, sr, 0.0, prepared=True)
        assert "Traktor" in str(e.value) and "Uscita audio" in str(e.value)
        assert p.in_processo and not p.playing
        p.uscita = ""                      # un'altra uscita: suona
        p.play(a, sr, 0.0, prepared=True)
        assert _aspetta(lambda: abs(p._remoto.st[ap.S_PROVA] - 0.25) < 1e-6)
    finally:
        p.stop()
        if p._remoto is not None:
            p._remoto.chiudi()


def test_audio_pronto_in_anticipo(monkeypatch):
    """precarica: l'audio va nella memoria del processo prima del play (che non copia più)."""
    p = _player(monkeypatch)
    sr = 1000
    a = Player.prepare(np.full(5 * sr, 0.25, np.float32))
    k = np.zeros(5 * sr, np.float32)
    try:
        p.precarica(a, k)
        assert len(p._remoto._mem) == 2
        copie = []
        vera = ap._Memoria
        monkeypatch.setattr(ap, "_Memoria", lambda n: copie.append(n) or vera(n))
        p.play(a, sr, 0.0, prepared=True, click=k)
        assert copie == [] and p.playing
    finally:
        p.stop()
        if p._remoto is not None:
            p._remoto.chiudi()


def test_scheda_occupata_nel_programma(monkeypatch):
    """Anche suonando nel programma, la scheda che non si apre dà il messaggio chiaro."""
    from beatsync.player import SchedaOccupata

    class SD:
        def query_devices(self):
            return []

        class OutputStream:
            def __init__(self, **kw):
                raise RuntimeError("Device unavailable [PaErrorCode -9985]")
    p = Player()
    p._sd, p.backend = SD(), "sounddevice"
    with pytest.raises(SchedaOccupata) as e:
        p.play(np.zeros(2000, np.float32), 1000, 0.0)
    assert "Traktor" in str(e.value)


def test_ascolto_avvisa_la_finestra(monkeypatch):
    """Ascolto: la scheda occupata arriva alla finestra (on_errore), niente eccezioni."""
    import types
    from beatsync import ascolto as mod
    from beatsync.player import SchedaOccupata

    class P:
        playing = False

        def play(self, *a, **k):
            raise SchedaOccupata("occupata")

        def stop(self):
            pass
    errori = []
    a = mod.Ascolto(post=lambda fn: fn(), player=P(), on_errore=errori.append)
    a.in_preparazione = True
    t = types.SimpleNamespace(sr=1000)
    a._suona(t, False, np.zeros((10, 1), np.float32), None, 0.0)
    assert errori == ["occupata"] and not a.in_preparazione
