"""Controllo delle nuove versioni su GitHub (al massimo una volta al giorno).

Non invia niente: legge solo l'ultima release pubblica del repository.
Si disattiva con la variabile d'ambiente BEATSYNC_NO_UPDATE=1.
"""
import json
import os
import re
import time
import urllib.request

from . import __version__

REPO = "paolopapinutto-rgb/BeatSync"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases/latest"


def parse_version(v):
    """'v0.6.1' -> (0, 6, 1); testo senza numeri -> (0,)."""
    nums = [int(x) for x in re.findall(r"\d+", str(v))[:3]]
    return tuple(nums) or (0,)


def is_newer(remote, local=__version__):
    a, b = parse_version(remote), parse_version(local)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def _state_file():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "BeatSync")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "aggiornamenti.json")


def check(force=False, timeout=5.0):
    """Restituisce (versione, pagina) se su GitHub c'è una versione più nuova, altrimenti None.
    Non solleva mai eccezioni: senza rete o con GitHub irraggiungibile risponde None."""
    if os.environ.get("BEATSYNC_NO_UPDATE"):
        return None
    try:
        path = _state_file()
        state = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                state = json.load(f)
        if not force and time.time() - state.get("last_check", 0) < 24 * 3600:
            tag, url = state.get("tag"), state.get("url")
            return (tag, url) if tag and is_newer(tag) else None
        req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json",
                                                   "User-Agent": "BeatSync"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
        tag, url = data.get("tag_name", ""), data.get("html_url") or RELEASES
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"last_check": time.time(), "tag": tag, "url": url}, f)
        return (tag, url) if tag and is_newer(tag) else None
    except Exception:  # noqa: BLE001
        return None
