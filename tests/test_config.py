"""Impostazioni generali ricordate tra un avvio e l'altro."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from beatsync import config  # noqa: E402
from beatsync.session import Settings  # noqa: E402


def test_factory_settings_when_missing():
    assert not os.path.exists(config.path())
    assert config.load_defaults(Settings) == Settings()


def test_save_and_load_roundtrip():
    s = Settings()
    s.out_format, s.bits, s.mode, s.max_stretch = "flac", 16, "beat", 6.5
    s.fx_enabled, s.fx_eq_on, s.fx_eq = True, True, (1.0, 0.0, -2.5, 0.0, 3.0)
    assert config.save_defaults(s)
    back = config.load_defaults(Settings)
    for k in ("out_format", "bits", "mode", "max_stretch", "fx_enabled", "fx_eq_on", "fx_eq"):
        assert getattr(back, k) == getattr(s, k), k


def test_per_track_values_not_saved():
    s = Settings()
    s.bpm, s.min_bpm, s.max_bpm = 128.0, 100.0, 150.0
    config.save_defaults(s)
    data = json.load(open(config.path(), encoding="utf-8"))["impostazioni_generali"]
    assert "bpm" not in data and "min_bpm" not in data
    back = config.load_defaults(Settings)
    assert back.bpm == 0.0 and back.min_bpm == Settings().min_bpm


def test_corrupted_file_gives_factory_settings():
    os.makedirs(config.app_dir(), exist_ok=True)
    open(config.path(), "w").write("{ rotto")
    assert config.load_defaults(Settings) == Settings()
    assert config.save_defaults(Settings())          # e si riscrive senza errori
    assert config.load_defaults(Settings) == Settings()


def test_ultima_cartella(tmp_path, monkeypatch):
    """Una cartella ricordata che non esiste più non si propone."""
    from beatsync import config
    c = tmp_path / "brani"
    c.mkdir()
    config.ricorda_cartella("cartella_brani", str(c))
    assert config.ultima_cartella("cartella_brani") == str(c)
    c.rmdir()
    assert config.ultima_cartella("cartella_brani") == ""
    config.ricorda_cartella("cartella_brani", str(tmp_path / "non_c_e"))
    assert config.ultima_cartella("cartella_brani") == ""
    config.save_value("cartella_brani", "")


def test_cartella_di_partenza(tmp_path):
    """Aperto il programma: la cartella di partenza scelta, se no l'ultima usata; poi, finché
    resta aperto, quella usata prima."""
    from beatsync import config
    a, b, c = (tmp_path / n for n in "abc")
    for d in (a, b, c):
        d.mkdir()
    assert config.cartella_di_partenza() == ""
    config.ricorda_cartella("cartella_brani", str(a))
    assert config.cartella_di_partenza() == str(a)
    config.save_value("cartella_partenza", str(b))
    assert config.cartella_di_partenza() == str(b)
    assert config.cartella_di_partenza(str(c)) == str(c)
    config.save_value("cartella_partenza", "")
    config.save_value("cartella_brani", "")
