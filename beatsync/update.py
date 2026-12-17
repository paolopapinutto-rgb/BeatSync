"""Controllo delle nuove versioni su GitHub (al massimo una volta al giorno).

Non invia niente: legge solo l'ultima release pubblica del repository.
Si disattiva con la variabile d'ambiente BEATSYNC_NO_UPDATE=1.

Aggiornamento in un clic: si scarica il pacchetto giusto per questo computer
(Windows: l'installer; Mac: lo zip per Intel o Apple Silicon) e lo si apre.

Aggiornamento leggero (dalla 0.9.6): se la release contiene BeatSync_App.zip (solo il
codice, pochi KB) e la base installata gli basta, si scarica solo quello, si controlla
(impronta SHA-256 di GitHub, contenuto, codice Python valido) e lo si mette nella
cartella app dei dati dell'utente; la versione di prima resta in app_precedente.
Al prossimo avvio la base (base/avvio.py) usa la cartella app.
"""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

from . import __build__, __canale__, __version__

REPO = "paolopapinutto-rgb/BeatSync"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases/latest"
APP_ZIP = "BeatSync_App.zip"
# riga nascosta nelle note della release, scritta da GitHub Actions
_MARK = re.compile(r"beatsync-app\s+versione=(\S+)\s+build=(\d+)\s+base=(\d+)")


def parse_version(v):
    """'v0.6.1' -> (0, 6, 1); testo senza numeri -> (0,)."""
    nums = [int(x) for x in re.findall(r"\d+", str(v))[:3]]
    return tuple(nums) or (0,)


def is_newer(remote, local=__version__):
    a, b = parse_version(remote), parse_version(local)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


PROVE = f"https://api.github.com/repos/{REPO}/releases?per_page=20"


def ricevi_prove():
    """Cercare anche le build di prova? Lo dice la casella «Ricevi le build di prova»
    (Informazioni → Impostazioni); se non è mai stata toccata: sì per le versioni di prova,
    no per le altre."""
    try:
        from . import config
        v = config.load_value("build_prova")
    except Exception:  # noqa: BLE001
        v = None
    return bool(__canale__) if v is None else bool(v)


def _state_file(prova=False):
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "BeatSync")
    os.makedirs(folder, exist_ok=True)
    # le prove tengono i loro appunti a parte: le versioni normali (anche le vecchie,
    # che leggono aggiornamenti.json) non devono mai vedere una pre-release di prova
    return os.path.join(folder, "aggiornamenti_prova.json" if prova else "aggiornamenti.json")


def api_url(prova=False):
    """Release normali: l'ultima release. Prove: la pre-release della versione di prova
    installata; per una versione normale che le riceve, la più nuova fra le pre-release."""
    if not prova:
        return API
    if __canale__:
        return f"https://api.github.com/repos/{REPO}/releases/tags/{__canale__}"
    return PROVE


def _riga_app(data):
    m = _MARK.search(data.get("body") or "")
    return ({"versione": m.group(1), "build": int(m.group(2)), "base": int(m.group(3))}
            if m else None)


def _scegli_prova(elenco):
    """Dall'elenco delle release: la pre-release di prova con il numero di build più alto."""
    migliore, build = {}, -1
    for r in elenco if isinstance(elenco, list) else []:
        app = _riga_app(r)
        if (r.get("prerelease") and "test" in str(r.get("tag_name", "")).lower()
                and app and app["build"] > build):
            migliore, build = r, app["build"]
    return migliore


def _release(force=False, timeout=5.0, prova=False):
    """Dati della release (al massimo una richiesta al giorno, il resto dalla memoria):
    dict(tag, url, assets, digests, app). Senza rete: None."""
    path = _state_file(prova)
    url = api_url(prova)
    state = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, ValueError):
            state = {}
    # le prove si controllano a ogni avvio (una nuova può arrivare dopo pochi minuti)
    durata = 0 if prova else 24 * 3600
    if (not force and state.get("api", API) == url
            and time.time() - state.get("last_check", 0) < durata):
        return state
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "BeatSync"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    if url == PROVE:
        data = _scegli_prova(data)
    assets, digests = {}, {}
    for a in data.get("assets", []):
        if a.get("browser_download_url"):
            assets[a.get("name", "")] = a["browser_download_url"]
            if str(a.get("digest") or "").startswith("sha256:"):
                digests[a.get("name", "")] = a["digest"][7:].lower()
    state = {"last_check": time.time(), "api": url, "tag": data.get("tag_name", ""),
             "url": data.get("html_url") or RELEASES, "assets": assets, "digests": digests,
             "app": _riga_app(data)}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f)
    return state


def check(force=False, timeout=5.0, with_assets=False):
    """Restituisce (versione, pagina) se su GitHub c'è una versione più nuova, altrimenti None.
    Con with_assets=True: (versione, pagina, {nome file: link per scaricarlo}).
    Guarda solo le release normali (anche dalle versioni di prova: così una prova vede
    quando esce la versione definitiva).
    Non solleva mai eccezioni: senza rete o con GitHub irraggiungibile risponde None."""
    if os.environ.get("BEATSYNC_NO_UPDATE"):
        return None
    try:
        st = _release(force, timeout)
        tag, url, assets = st.get("tag"), st.get("url"), st.get("assets", {})
        if not (tag and is_newer(tag)):
            return None
        return (tag, url, assets) if with_assets else (tag, url)
    except Exception:  # noqa: BLE001
        return None


def base_version():
    """Base (exe) in uso: la scrive base/avvio.py; 0 = programma avviato dal codice."""
    try:
        return int(os.environ.get("BEATSYNC_BASE", "0"))
    except ValueError:
        return 0


def check_light(force=False, timeout=5.0):
    """Aggiornamento leggero disponibile? → dict(versione, build, url, sha256, pagina, prova)
    oppure None (niente di nuovo, base troppo vecchia, programma dal codice, senza rete).
    Guarda sempre la release normale e, se ricevi_prove(), anche le build di prova:
    vince quella con il numero di build più alto."""
    if os.environ.get("BEATSYNC_NO_UPDATE") or not base_version():
        return None
    migliore = None
    for prova in ([False, True] if ricevi_prove() else [False]):
        try:
            st = _release(force, timeout, prova)
        except Exception:  # noqa: BLE001
            continue
        app, assets = st.get("app"), st.get("assets", {})
        if not app or APP_ZIP not in assets:
            continue
        if app["build"] <= __build__ or app["base"] > base_version():
            continue
        if not prova and not is_newer(app["versione"]) and app["versione"] != __version__:
            continue            # mai tornare a una versione più vecchia
        if migliore is None or app["build"] > migliore["build"]:
            migliore = {"versione": app["versione"], "build": app["build"],
                        "url": assets[APP_ZIP], "sha256": st.get("digests", {}).get(APP_ZIP),
                        "pagina": st.get("url"), "prova": prova}
    return migliore


def app_root():
    """Cartella dei dati di BeatSync, che contiene app e app_precedente
    (la stessa di base/avvio.py: cartella_dati)."""
    env = os.environ.get("BEATSYNC_APP_DIR")
    if env:
        return env
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "BeatSync")
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "BeatSync")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or
                        os.path.join(os.path.expanduser("~"), ".local", "share"), "BeatSync")


class UpdateError(Exception):
    pass


def _info_in(testo):
    def campo(nome):
        m = re.search(r"^%s\s*=\s*['\"]?([^'\"\n#]+?)['\"]?\s*(#.*)?$" % nome, testo, re.M)
        return m.group(1).strip() if m else None
    try:
        return {"versione": campo("__version__"), "build": int(campo("__build__") or 0),
                "base": int(campo("BASE_MINIMA") or 1)}
    except ValueError:
        raise UpdateError("numero di compilazione non valido")


def install_app_zip(zip_path, sha256=None, root=None, base=None):
    """Controlla lo zip e lo mette nella cartella app (quella di prima → app_precedente).
    → dict(versione, build). Se qualcosa non va: UpdateError e niente viene toccato."""
    root = root or app_root()
    base = base_version() if base is None else base
    if sha256:
        h = hashlib.sha256()
        with open(zip_path, "rb") as f:
            for b in iter(lambda: f.read(1 << 16), b""):
                h.update(b)
        if h.hexdigest().lower() != sha256.lower():
            raise UpdateError("lo zip scaricato non corrisponde all'impronta di GitHub")
    try:
        z = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile:
        raise UpdateError("lo zip scaricato è rovinato")
    with z:
        names = [n.replace("\\", "/") for n in z.namelist()]
        for n in names:
            if n.startswith("/") or ":" in n or ".." in n.split("/") or not n.startswith("app/"):
                raise UpdateError(f"percorso non valido nello zip: {n}")
        if z.testzip() is not None:
            raise UpdateError("lo zip scaricato è rovinato")
        try:
            info = _info_in(z.read("app/beatsync/__init__.py").decode("utf-8"))
        except KeyError:
            raise UpdateError("nello zip manca app/beatsync/__init__.py")
        if info["base"] > base:
            raise UpdateError(f"serve la base {info['base']} (questa è la {base}): "
                              "scarica il pacchetto completo")
        for n in names:                  # codice Python valido (niente file troncati)
            if n.endswith(".py"):
                try:
                    compile(z.read(n).decode("utf-8"), n, "exec")
                except (SyntaxError, UnicodeDecodeError, ValueError) as e:
                    raise UpdateError(f"{n} non è valido: {e}")
        os.makedirs(root, exist_ok=True)
        temp = tempfile.mkdtemp(prefix="aggiorna_", dir=root)
        try:
            z.extractall(temp)
            nuova = os.path.join(temp, "app")
            app = os.path.join(root, "app")
            vecchia = os.path.join(root, "app_precedente")
            if os.path.isdir(app):
                shutil.rmtree(vecchia, ignore_errors=True)
                os.replace(app, vecchia)
            try:
                os.replace(nuova, app)
            except OSError:
                if os.path.isdir(vecchia) and not os.path.isdir(app):
                    os.replace(vecchia, app)        # si rimette quella di prima
                raise
        finally:
            shutil.rmtree(temp, ignore_errors=True)
    return info


def download_light(info, progress=None):
    """Scarica e installa l'aggiornamento leggero descritto da check_light()."""
    fd, path = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    try:
        download(info["url"], path, progress)
        return install_app_zip(path, info.get("sha256"))
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def restart():
    """Riapre BeatSync (il programma compilato); chi chiama chiude la finestra."""
    exe = sys.executable
    if sys.platform == "darwin" and ".app/Contents/MacOS/" in exe:
        app = exe[:exe.index(".app/") + 4]
        subprocess.Popen(["open", "-n", app], close_fds=True)
    else:
        subprocess.Popen([exe], close_fds=True)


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
