"""Prova degli aggiornamenti leggeri con la base compilata (o dal codice).

    python scripts/prova_base.py <exe> <BeatSync_App.zip> [--ai]

<exe> è BeatSync.exe / BeatSync.app/Contents/MacOS/BeatSync, oppure «codice» per
usare base/avvio.py con questo Python. Prova che:
  1. senza cartella app parte la copia interna;
  2. con una cartella app più nuova parte quella (e con --ai il modello AI della
     base si trova anche quando il codice gira dalla cartella app);
  3. una cartella app che non si avvia viene messa da parte e parte la copia interna;
  4. una cartella app che chiede una base più nuova viene ignorata.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def comando(exe):
    if exe == "codice":
        return [sys.executable, os.path.join(RADICE, "base", "avvio.py")]
    return [exe]


def esegui(exe, dati, *args):
    env = dict(os.environ, BEATSYNC_APP_DIR=dati, BEATSYNC_NO_UPDATE="1")
    subprocess.run(comando(exe) + list(args), env=env, timeout=300, check=False)


def versione(exe, dati):
    out = os.path.join(dati, "versione.txt")
    if os.path.exists(out):
        os.remove(out)
    esegui(exe, dati, "--versione", out)
    if not os.path.exists(out):
        raise SystemExit("--versione non ha scritto niente")
    testo = open(out, encoding="utf-8").read()
    print(testo.strip().replace("\n", " | "))
    return dict(r.split(" ", 1) for r in testo.strip().splitlines())


def metti_app(dati, zip_path, build=None, versione_app=None, base=None, guasto=False):
    app = os.path.join(dati, "app")
    shutil.rmtree(app, ignore_errors=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dati)
    init = os.path.join(app, "beatsync", "__init__.py")
    t = open(init, encoding="utf-8").read()
    if build is not None:
        t = re.sub(r"^__build__ = .*$", "__build__ = %d" % build, t, flags=re.M)
    if versione_app:
        t = re.sub(r"^__version__ = .*$", '__version__ = "%s"' % versione_app, t, flags=re.M)
    if base is not None:
        t = re.sub(r"^BASE_MINIMA = .*$", "BASE_MINIMA = %d" % base, t, flags=re.M)
    open(init, "w", encoding="utf-8").write(t)
    if guasto:
        with open(os.path.join(app, "beatsync", "gui.py"), "a", encoding="utf-8") as f:
            f.write("\nraise RuntimeError('prova di aggiornamento guasto')\n")


def prova(exe, zip_path, ai=False):
    dati = tempfile.mkdtemp(prefix="prova_base_")
    try:
        v = versione(exe, dati)
        assert v["origine"] == "interna", v
        interna = int(v["build"])

        metti_app(dati, zip_path, build=interna + 1000, versione_app="9.9.9")
        v = versione(exe, dati)
        assert v["origine"] == "aggiornamento 9.9.9 (app)", v
        assert v["app"] == "9.9.9" and int(v["build"]) == interna + 1000, v
        if ai:
            out = os.path.join(dati, "ai.txt")
            esegui(exe, dati, "--verifica-ai", out)
            testo = open(out, encoding="utf-8").read() if os.path.exists(out) else "(niente)"
            print("AI dalla cartella app:", testo.strip().replace("\n", " | "))
            assert testo.strip().splitlines()[:1] == ["ok"], testo

        metti_app(dati, zip_path, build=interna + 1000, guasto=True)
        v = versione(exe, dati)
        assert v["origine"] == "interna", v
        assert "non si avvia" in v.get("avviso", ""), v
        assert os.path.isdir(os.path.join(dati, "app_non_funziona")), "app guasta non spostata"
        assert not os.path.isdir(os.path.join(dati, "app")), "app guasta ancora al suo posto"

        metti_app(dati, zip_path, build=interna + 1000, base=99)
        v = versione(exe, dati)
        assert v["origine"] == "interna", v
        print("ok: aggiornamenti leggeri")
    finally:
        shutil.rmtree(dati, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    prova(sys.argv[1], sys.argv[2], ai="--ai" in sys.argv[3:])
