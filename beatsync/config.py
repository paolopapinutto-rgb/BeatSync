"""Impostazioni generali del programma, ricordate tra un avvio e l'altro.

Sono le impostazioni da cui parte un brano mai aperto prima (le impostazioni di
ogni singolo brano stanno invece nella memoria delle analisi, vedi memoria.py).

File: impostazioni.json nella cartella del programma
- Windows: %LOCALAPPDATA%\\BeatSync
- Mac e Linux: ~/BeatSync
(BEATSYNC_CONFIG_DIR sceglie un'altra cartella, per esempio per i test.)
"""
import json
import os
import tempfile

FILE_NAME = "impostazioni.json"

# valgono solo per il singolo brano: non diventano impostazioni generali
PER_TRACK = ("bpm", "min_bpm", "max_bpm")


def app_dir():
    d = os.environ.get("BEATSYNC_CONFIG_DIR")
    if not d:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "BeatSync")
    return d


def path():
    return os.path.join(app_dir(), FILE_NAME)


def load_defaults(settings_cls):
    """Impostazioni generali salvate (quelle di fabbrica se il file manca o è rovinato)."""
    base = settings_cls()
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
        d = data.get("impostazioni_generali", {})
        if not isinstance(d, dict):
            return base
        d = {k: v for k, v in d.items() if k not in PER_TRACK}
        return settings_cls.from_dict(d, base)
    except (OSError, ValueError, AttributeError, TypeError):
        return base


def save_defaults(settings):
    """Salva le impostazioni generali. Restituisce True se è andata bene (un errore non
    ferma mai il programma)."""
    try:
        d = settings.to_dict()
        for k in PER_TRACK:
            d.pop(k, None)
        folder = app_dir()
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".impostazioni_", suffix=".tmp", dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"formato": 1, "impostazioni_generali": d}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path())
        return True
    except (OSError, TypeError, ValueError):
        try:
            os.remove(tmp)
        except (OSError, UnboundLocalError, NameError):
            pass
        return False
