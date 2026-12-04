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
