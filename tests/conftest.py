"""Ogni test usa una cartella sua per le impostazioni generali (mai quelle vere)."""
import pytest


@pytest.fixture(autouse=True)
def _config_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("BEATSYNC_CONFIG_DIR", str(tmp_path / "config_beatsync"))


@pytest.fixture(autouse=True)
def _gc_main_thread():
    """Dopo ogni test raccoglie la spazzatura nel thread principale: gli oggetti Tk delle
    finestre chiuse non devono essere distrutti da un thread qualsiasi (su Windows Tcl si
    ferma con «fatal exception 0x80000003»). Riguarda solo i test, che aprono molte finestre."""
    import gc
    yield
    gc.collect()


@pytest.fixture(autouse=True)
def _ascolto_senza_attesa(monkeypatch):
    """Nei test l'altra versione per l'A/B si prepara subito (nel programma aspetta un
    secondo, per lasciar partire bene l'ascolto). test_player lo prova a parte."""
    try:
        from beatsync.ascolto import Ascolto
    except Exception:  # noqa: BLE001
        return
    monkeypatch.setattr(Ascolto, "ATTESA_ALTRA", 0.0)


@pytest.fixture(autouse=True)
def _ascolto_nel_processo_dei_test(monkeypatch):
    """Nei test l'ascolto resta nel processo (scheda finta); il processo audio separato
    lo prova test_audio_processo."""
    try:
        from beatsync.player import Player
    except Exception:  # noqa: BLE001
        return
    monkeypatch.setattr(Player, "PROCESSO", False)
