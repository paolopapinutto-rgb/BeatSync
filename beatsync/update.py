"""Controllo delle nuove versioni su GitHub (al massimo una volta al giorno).

Non invia niente: legge solo l'ultima release pubblica del repository.
Si disattiva con la variabile d'ambiente BEATSYNC_NO_UPDATE=1.

Aggiornamento in un clic: si scarica il pacchetto giusto per questo computer
(Windows: l'installer; Mac: lo zip per Intel o Apple Silicon) e lo si apre.
"""
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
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


def check(force=False, timeout=5.0, with_assets=False):
    """Restituisce (versione, pagina) se su GitHub c'è una versione più nuova, altrimenti None.
    Con with_assets=True: (versione, pagina, {nome file: link per scaricarlo}).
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
            tag, url, assets = state.get("tag"), state.get("url"), state.get("assets", {})
            if not (tag and is_newer(tag)):
                return None
            return (tag, url, assets) if with_assets else (tag, url)
        req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json",
                                                   "User-Agent": "BeatSync"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
        tag, url = data.get("tag_name", ""), data.get("html_url") or RELEASES
        assets = {a.get("name", ""): a.get("browser_download_url", "")
                  for a in data.get("assets", []) if a.get("browser_download_url")}
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"last_check": time.time(), "tag": tag, "url": url, "assets": assets}, f)
        if not (tag and is_newer(tag)):
            return None
        return (tag, url, assets) if with_assets else (tag, url)
    except Exception:  # noqa: BLE001
        return None


def asset_for_this_computer(assets, plat=None, machine=None):
    """Nome del pacchetto da scaricare per questo computer, oppure None."""
    plat = plat or sys.platform
    machine = (machine or platform.machine() or "").lower()
    if plat.startswith("win"):
        want = ["BeatSync_Windows_Setup.exe"]
    elif plat == "darwin":
        want = (["BeatSync_Mac_AppleSilicon.zip"] if machine in ("arm64", "aarch64")
                else ["BeatSync_Mac_Intel.zip"])
    else:
        return None
    return next((n for n in want if n in (assets or {})), None)


def can_self_update():
    """Solo il programma installato (exe o app) si aggiorna da solo; dal codice no."""
    return bool(getattr(sys, "frozen", False)) and sys.platform in ("win32", "darwin")


def download(url, dest, progress=None, timeout=30.0, chunk=1 << 16):
    """Scarica url in dest (prima in un file .part). progress(fatto, totale) se dato."""
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "BeatSync"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            b = r.read(chunk)
            if not b:
                break
            f.write(b)
            done += len(b)
            if progress:
                progress(done, total)
    if total and done != total:
        os.remove(tmp)
        raise IOError(f"scaricamento incompleto ({done} di {total} byte)")
    os.replace(tmp, dest)
    return dest


def download_folder():
    """Windows: cartella temporanea (l'installer si cancella dopo). Mac: Download."""
    if sys.platform == "darwin":
        d = os.path.join(os.path.expanduser("~"), "Downloads")
        if os.path.isdir(d):
            return d
    d = os.path.join(tempfile.gettempdir(), "BeatSync_aggiornamento")
    os.makedirs(d, exist_ok=True)
    return d


def prepare(path, tag):
    """Dopo lo scaricamento. Windows: avvia l'installer (BeatSync va chiuso: lo fa
    l'interfaccia). Mac: estrae lo zip in Download/BeatSync <versione> e mostra l'app
    nel Finder. → testo da mostrare."""
    if path.lower().endswith(".exe"):
        subprocess.Popen([path], close_fds=True)
        return "installer avviato"
    folder = os.path.join(os.path.dirname(path), f"BeatSync {tag}")
    os.makedirs(folder, exist_ok=True)
    subprocess.run(["ditto", "-x", "-k", path, folder], check=True)
    app = next((os.path.join(r, d) for r, ds, _ in os.walk(folder) for d in ds
                if d.endswith(".app")), None)
    subprocess.run(["open", "-R", app] if app else ["open", folder], check=False)
    return folder
