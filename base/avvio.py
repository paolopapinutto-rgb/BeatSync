"""Avvio di BeatSync (la «base»).

L'exe contiene Python, le librerie, ffmpeg, il modello AI e una copia interna del
programma (il pacchetto `beatsync`). Gli aggiornamenti leggeri (BeatSync_App.zip,
pochi KB) vanno nella cartella `app` dei dati dell'utente:

    Windows  %LOCALAPPDATA%\\BeatSync\\app
    Mac      ~/Library/Application Support/BeatSync/app

All'avvio si usa il codice della cartella `app` solo se è più nuovo della copia
interna (numero di compilazione più alto) e se questa base gli basta. Se non si
avvia, la cartella viene messa da parte (`app_non_funziona`), si prova
`app_precedente` e alla fine si usa la copia interna: BeatSync parte sempre.
"""
import importlib.abc
import importlib.machinery
import os
import re
import shutil
import sys

BASE_VERSIONE = 1
PACCHETTO = "beatsync"

sys.dont_write_bytecode = True        # nella cartella app non si scrivono file .pyc


def cartella_dati():
    """Cartella dei dati di BeatSync (la stessa di update.app_root())."""
    env = os.environ.get("BEATSYNC_APP_DIR")
    if env:
        return env
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "BeatSync")
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "BeatSync")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or
                        os.path.join(os.path.expanduser("~"), ".local", "share"), "BeatSync")


def leggi_info(cartella):
    """Da <cartella>/beatsync/__init__.py: dict(versione, build, base) o None."""
    try:
        with open(os.path.join(cartella, PACCHETTO, "__init__.py"), encoding="utf-8") as f:
            testo = f.read()
    except OSError:
        return None

    def campo(nome, predefinito):
        m = re.search(r"^%s\s*=\s*['\"]?([^'\"\n#]+?)['\"]?\s*(#.*)?$" % nome, testo, re.M)
        return m.group(1).strip() if m else predefinito
    try:
        return {"versione": campo("__version__", "?"),
                "build": int(campo("__build__", "0")),
                "base": int(campo("BASE_MINIMA", "1"))}
    except ValueError:
        return None


class _CercaApp(importlib.abc.MetaPathFinder):
    """Fa trovare il pacchetto beatsync nella cartella app prima della copia interna."""

    def __init__(self, cartella):
        self.cartella = cartella

    def find_spec(self, nome, path=None, target=None):
        if nome != PACCHETTO and not nome.startswith(PACCHETTO + "."):
            return None
        if nome == PACCHETTO:
            path = [self.cartella]
        return importlib.machinery.PathFinder.find_spec(nome, path)


def _togli_moduli():
    for n in list(sys.modules):
        if n == PACCHETTO or n.startswith(PACCHETTO + "."):
            del sys.modules[n]
    sys.meta_path[:] = [m for m in sys.meta_path if not isinstance(m, _CercaApp)]


def _build_interna():
    """Numero di compilazione della copia interna (importa solo beatsync/__init__)."""
    _togli_moduli()
    import beatsync
    b = getattr(beatsync, "__build__", 0)
    _togli_moduli()
    return b


def candidati():
    """Cartelle app da provare, in ordine: [(nome, cartella, info)].
    Solo quelle più nuove della copia interna e compatibili con questa base."""
    dati = cartella_dati()
    interna = _build_interna()
    out = []
    for nome in ("app", "app_precedente"):
        c = os.path.join(dati, nome)
        info = leggi_info(c)
        if info and info["build"] > interna and info["base"] <= BASE_VERSIONE:
            out.append((nome, c, info))
    return out


def _metti_da_parte(cartella):
    """Una cartella app che non si avvia non va riprovata a ogni avvio."""
    dest = os.path.join(os.path.dirname(cartella), "app_non_funziona")
    try:
        shutil.rmtree(dest, ignore_errors=True)
        os.replace(cartella, dest)
    except OSError:
        pass


def carica(importa):
    """Esegue importa() (che importa il programma) dalla cartella app più nuova, o
    dalla copia interna se nessuna va. → (risultato, origine, avviso)."""
    avvisi = []
    for nome, cartella, info in candidati():
        sys.meta_path.insert(0, _CercaApp(cartella))
        try:
            return importa(), "aggiornamento %s (%s)" % (info["versione"], nome), " ".join(avvisi)
        except Exception as e:  # noqa: BLE001  qualsiasi errore: si passa al prossimo
            _togli_moduli()
            _metti_da_parte(cartella)
            avvisi.append("L'aggiornamento %s (build %d) non si avvia (%s: %s): messo da parte."
                          % (info["versione"], info["build"], type(e).__name__, e))
    _togli_moduli()
    return importa(), "interna", " ".join(avvisi)


def _importa_gui():
    from beatsync.gui import main
    return main


def _importa_splash():
    """Il modulo del logo di avvio: è piccolo e non serve provarlo a fondo."""
    for _nome, cartella, _info in candidati():
        sys.meta_path.insert(0, _CercaApp(cartella))
        try:
            from beatsync import splash
            return splash
        except Exception:  # noqa: BLE001
            _togli_moduli()
    _togli_moduli()
    from beatsync import splash
    return splash


def avvia(argv=None):
    import multiprocessing
    multiprocessing.freeze_support()
    argv = list(sys.argv[1:] if argv is None else argv)
    if not getattr(sys, "frozen", False):       # dal codice: il pacchetto è nella cartella sopra
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.environ["BEATSYNC_BASE"] = str(BASE_VERSIONE)

    if len(argv) == 2 and argv[0] == "--versione":         # prova della compilazione
        main, origine, avviso = carica(_importa_gui)
        import beatsync
        with open(argv[1], "w", encoding="utf-8") as f:
            f.write("app %s\nbuild %s\nbase %d\norigine %s\n"
                    % (beatsync.__version__, beatsync.__build__, BASE_VERSIONE, origine))
            if avviso:
                f.write("avviso %s\n" % avviso)
        return 0
    if len(argv) == 2 and argv[0] == "--verifica-qt":     # Qt (nuova finestra) nella base
        try:
            from PySide6 import QtCore, QtWidgets
            app = QtWidgets.QApplication(["BeatSync"])
            w = QtWidgets.QLabel("BeatSync")
            w.show()
            app.processEvents()
            w.close()
            esito = "ok\nQt %s\n" % QtCore.qVersion()
        except Exception as e:  # noqa: BLE001
            esito = "errore %s: %s\n" % (type(e).__name__, e)
        with open(argv[1], "w", encoding="utf-8") as f:
            f.write(esito)
        return 0
    if len(argv) == 2 and argv[0] == "--verifica-audio":  # processo audio separato
        carica(lambda: __import__("beatsync.audio_processo"))
        from beatsync import audio_processo
        audio_processo.verifica(argv[1])
        return 0
    if len(argv) == 2 and argv[0] == "--verifica-ai":     # prova del modello AI
        carica(lambda: __import__("beatsync.ai"))
        from beatsync import ai
        ai.self_test(argv[1])
        return 0

    # logo di avvio subito (dall'aggiornamento più nuovo, se c'è), poi il programma
    # e le librerie pesanti in sottofondo
    splash = _importa_splash()
    sp = splash.show()
    main, origine, avviso = splash.load_while(sp, lambda: carica(_importa_gui))
    splash.close(sp)
    os.environ["BEATSYNC_ORIGINE"] = origine
    if avviso:
        os.environ["BEATSYNC_AVVISO"] = avviso
    main()
    return 0


if __name__ == "__main__":
    sys.exit(avvia())
