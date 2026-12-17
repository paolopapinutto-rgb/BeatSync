"""Crea BeatSync_App.zip: solo il codice del programma (aggiornamento leggero).

    python scripts/crea_app_zip.py BeatSync_App.zip

Dentro c'è la cartella app/beatsync/ con i file .py del pacchetto, così come sono
(versione e numero di compilazione compresi), e la guida BeatSync_Guida.pdf, così
«Apri la guida» apre sempre quella della versione installata. I modelli AI, ffmpeg e
le librerie restano nella base e non vanno nello zip.
"""
import os
import sys
import zipfile

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


GUIDA = os.path.join(RADICE, "docs", "BeatSync_Guida.pdf")


def crea(dest, sorgente=None, guida=GUIDA):
    sorgente = sorgente or os.path.join(RADICE, "beatsync")
    nomi = sorted(n for n in os.listdir(sorgente) if n.endswith(".py"))
    if "__init__.py" not in nomi:
        raise SystemExit("manca beatsync/__init__.py")
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n in nomi:
            z.write(os.path.join(sorgente, n), "app/beatsync/" + n)
        if guida and os.path.isfile(guida):
            z.write(guida, "app/beatsync/" + os.path.basename(guida))
            nomi.append(os.path.basename(guida))
    return nomi


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    nomi = crea(sys.argv[1])
    print("%s: %d file, %d KB" % (sys.argv[1], len(nomi), os.path.getsize(sys.argv[1]) // 1024))
