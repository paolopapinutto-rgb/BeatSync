"""Memoria delle analisi: riaprendo una cartella i brani non vengono rianalizzati.

Per ogni cartella di brani c'è un file nascosto ``.beatsync_memoria.json`` con,
per ogni file audio: dimensione e data di modifica (per capire se è cambiato),
la versione dell'analisi, il risultato dell'analisi, le correzioni manuali e le
impostazioni del brano.

Se la cartella non è scrivibile (chiavetta protetta, cartella di sistema...) il
file va in una cartella dell'utente:
- Windows: %LOCALAPPDATA%\\BeatSync\\memoria
- Mac: ~/Library/Caches/BeatSync/memoria
- Linux: ~/.cache/beatsync/memoria

Un file di memoria rovinato viene ignorato (e riscritto alla prima occasione):
nel peggiore dei casi il brano viene semplicemente rianalizzato.
"""
import hashlib
import json
import os
import sys
import tempfile
import threading
import time

import numpy as np

from . import __version__

FILE_NAME = ".beatsync_memoria.json"
# Da aumentare quando cambia il modo in cui l'analisi calcola i battiti: le
# memorie vecchie vengono ignorate e i brani rianalizzati.
ANALYSIS_VERSION = 3   # 2: battiti corretti dall'AI (0.9.5); 3: tempo a quarti di frame (0.9.6)
FORMAT = 1

_lock = threading.RLock()


def analysis_tag():
    """Versione dell'analisi salvata nella memoria (anche la versione del programma:
    un aggiornamento rianalizza, per sicurezza)."""
    return f"{__version__}/{ANALYSIS_VERSION}"


def disabled():
    return os.environ.get("BEATSYNC_NO_MEMORY", "").strip() not in ("", "0")


def fallback_dir():
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
        return os.path.join(base, "BeatSync", "memoria")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Caches/BeatSync/memoria")
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(base, "beatsync", "memoria")


def _folder_file(folder):
    return os.path.join(folder, FILE_NAME)


def _fallback_file(folder):
    h = hashlib.sha1(os.path.normcase(os.path.abspath(folder)).encode("utf-8")).hexdigest()[:16]
    return os.path.join(fallback_dir(), f"{h}.json")


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("formato") == FORMAT \
                and isinstance(data.get("brani"), dict):
            return data
    except (OSError, ValueError, UnicodeDecodeError):
        pass
    return None


def _hide(path):
    """Su Windows il file diventa nascosto (su Mac e Linux lo è già per il punto)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)   # FILE_ATTRIBUTE_HIDDEN
        except Exception:  # noqa: BLE001
            pass


def _write(path, data):
    """Scrittura sicura: file temporaneo e poi sostituzione (mai un file a metà)."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".beatsync_", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        if sys.platform.startswith("win") and os.path.exists(path):
            # un file nascosto non si può sostituire con os.replace su Windows
            try:
                import ctypes
                ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x80)   # NORMAL
            except Exception:  # noqa: BLE001
                pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    _hide(path)


def file_id(path):
    """Impronta del file audio: se cambia, la memoria non vale più."""
    st = os.stat(path)
    return {"dimensione": int(st.st_size), "modificato_ns": int(st.st_mtime_ns)}


def _locations(folder):
    return [_folder_file(folder), _fallback_file(folder)]


def load(path, any_version=False):
    """Voce salvata per il file audio `path`, o None se manca o non vale più.
    any_version=True: va bene anche una voce di una versione precedente del programma
    (per riprendere i tagli, non l'analisi)."""
    if disabled():
        return None
    folder, name = os.path.split(os.path.abspath(path))
    try:
        fid = file_id(path)
    except OSError:
        return None
    best = None
    with _lock:
        for loc in _locations(folder):
            data = _read(loc)
            if not data:
                continue
            e = data["brani"].get(name)
            if not isinstance(e, dict):
                continue
            if e.get("file") == fid and (any_version or e.get("versione_analisi") == analysis_tag()):
                if best is None or float(e.get("salvato", 0)) > float(best.get("salvato", 0)):
                    best = e
    return best


def save(path, entry):
    """Salva (o aggiorna) la voce del file audio. Restituisce il file di memoria usato,
    o None se non è stato possibile salvarla (il programma continua comunque)."""
    if disabled():
        return None
    folder, name = os.path.split(os.path.abspath(path))
    try:
        entry = dict(entry, file=file_id(path), versione_analisi=analysis_tag(),
                     salvato=time.time())
    except OSError:
        return None
    with _lock:
        for loc in _locations(folder):
            data = _read(loc) or {"formato": FORMAT, "programma": "BeatSync", "brani": {}}
            data["brani"][name] = entry
            # via le voci di file che non esistono più
            if loc == _folder_file(folder):
                data["brani"] = {k: v for k, v in data["brani"].items()
                                 if os.path.exists(os.path.join(folder, k))}
            try:
                _write(loc, data)
            except OSError:
                continue
            # una sola memoria per cartella: quella di ripiego si toglie se ora si
            # scrive nella cartella dei brani
            if loc == _folder_file(folder):
                _drop(_fallback_file(folder), name)
            return loc
    return None


def _drop(loc, name):
    data = _read(loc)
    if data and name in data["brani"]:
        del data["brani"][name]
        try:
            if data["brani"]:
                _write(loc, data)
            else:
                os.remove(loc)
        except OSError:
            pass


# ------------------------------------------------------------ conversioni
def arr(a):
    # precisione piena: JSON rilegge esattamente lo stesso numero, quindi la griglia
    # ricalcolata dalla memoria è identica a quella della prima analisi
    return [float(v) for v in np.asarray(a, dtype=np.float64)]


def bools(a):
    return [bool(v) for v in np.asarray(a)]
