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


def _read():
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load_value(key, default=None):
    """Altre preferenze del programma (per esempio il tema) dallo stesso file."""
    return _read().get("programma", {}).get(key, default)


def save_value(key, value):
    data = _read()
    prog = data.get("programma")
    if not isinstance(prog, dict):
        prog = {}
    prog[key] = value
    data["programma"] = prog
    data.setdefault("formato", 1)
    return _write(data)


def _write(data):
    tmp = None
    try:
        folder = app_dir()
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".impostazioni_", suffix=".tmp", dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path())
        return True
    except (OSError, TypeError, ValueError):
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return False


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
    ferma mai il programma). Le altre preferenze (tema) restano."""
    try:
        d = settings.to_dict()
    except (TypeError, ValueError, AttributeError):
        return False
    for k in PER_TRACK:
        d.pop(k, None)
    data = _read()
    data["formato"] = 1
    data["impostazioni_generali"] = d
    return _write(data)


def ultima_cartella(chiave):
    """L'ultima cartella usata in una finestra di scelta («cartella_brani» per i brani,
    «cartella_esporta» per la destinazione), se esiste ancora; altrimenti ""."""
    c = load_value(chiave, "") or ""
    return c if isinstance(c, str) and c and os.path.isdir(c) else ""


def ricorda_cartella(chiave, cartella):
    """Salva la cartella appena usata, così la prossima volta si riparte da lì."""
    if cartella and os.path.isdir(cartella):
        save_value(chiave, os.path.abspath(cartella))


def cartella_impostata(chiave):
    """Cartella scelta in Informazioni → Impostazioni («cartella_partenza» per aprire i
    brani, «cartella_destinazione» per salvarli), se esiste; altrimenti ""."""
    return ultima_cartella(chiave)


def cartella_di_partenza(gia_aperta=""):
    """Da dove parte la finestra per aprire i brani: la cartella usata prima, mentre il
    programma resta aperto; appena aperto, la cartella di partenza scelta nelle
    impostazioni o, se non c'è, l'ultima usata (anche in un avvio precedente)."""
    if gia_aperta and os.path.isdir(gia_aperta):
        return gia_aperta
    return cartella_impostata("cartella_partenza") or ultima_cartella("cartella_brani")


# ------------------------------------------------------------------ importazione dei cue
FONTI_CUE = ("traktor", "virtualdj", "rekordbox", "tag")
FONTI_CUE_ATTIVE = {"traktor": True, "virtualdj": True, "rekordbox": False, "tag": True}


def cue_impostazioni():
    """{"ordine": [...], "attive": {fonte: bool}, "percorsi": {fonte: str}, "nessuna": bool}
    come scelte in Informazioni → Impostazioni → Importa hot cue e loop."""
    v = load_value("importa_cue", None) or {}
    ordine = [f for f in v.get("ordine", []) if f in FONTI_CUE]
    ordine += [f for f in FONTI_CUE if f not in ordine]
    attive = dict(FONTI_CUE_ATTIVE)
    attive.update({k: bool(x) for k, x in (v.get("attive") or {}).items() if k in FONTI_CUE})
    percorsi = {k: str(x) for k, x in (v.get("percorsi") or {}).items() if k in FONTI_CUE and x}
    return {"ordine": ordine, "attive": attive, "percorsi": percorsi,
            "nessuna": bool(v.get("nessuna", False))}


def salva_cue_impostazioni(imp):
    save_value("importa_cue", {"ordine": list(imp["ordine"]), "attive": dict(imp["attive"]),
                               "percorsi": dict(imp["percorsi"]),
                               "nessuna": bool(imp["nessuna"])})


def fonti_cue():
    """[(fonte, percorso scelto)] da provare, nell'ordine; [] = non importare niente."""
    imp = cue_impostazioni()
    if imp["nessuna"]:
        return []
    return [(f, imp["percorsi"].get(f, "")) for f in imp["ordine"] if imp["attive"].get(f)]
