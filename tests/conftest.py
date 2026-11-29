"""Ogni test usa una cartella sua per le impostazioni generali (mai quelle vere)."""
import pytest


@pytest.fixture(autouse=True)
def _config_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("BEATSYNC_CONFIG_DIR", str(tmp_path / "config_beatsync"))
