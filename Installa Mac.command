#!/bin/bash
# Installa tutto il necessario per BeatSync su macOS. Doppio clic nel Finder.
cd "$(dirname "$0")" || exit 1
pausa() { echo; read -n 1 -s -r -p "Premi un tasto per chiudere"; echo; }
echo
echo " ===== Installazione di BeatSync (Mac) ====="
echo
echo "[1/4] Controllo Homebrew..."
if ! command -v brew >/dev/null; then
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)"; done
fi
if ! command -v brew >/dev/null; then
  echo "  Homebrew non trovato: lo installo (ti verra' chiesta la password del Mac)."
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || { echo "Errore nell'installazione di Homebrew."; pausa; exit 1; }
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)"; done
fi
echo
echo "[2/4] Installo ffmpeg e Rubber Band..."
brew install ffmpeg rubberband || { echo "Errore con brew."; pausa; exit 1; }
echo
echo "[3/4] Controllo Python con Tkinter..."
if ! python3 -c "import tkinter" >/dev/null 2>&1; then
  echo "  Installo Python con Tkinter..."
  brew install python python-tk || { echo "Errore con brew."; pausa; exit 1; }
  hash -r
fi
echo
echo "[4/4] Installo le librerie Python..."
python3 -m pip install -r requirements.txt 2>/dev/null \
  || python3 -m pip install --user -r requirements.txt 2>/dev/null \
  || python3 -m pip install --break-system-packages -r requirements.txt \
  || { echo "Errore con pip: copia i messaggi e mandali a Claude."; pausa; exit 1; }
echo
echo " FATTO. Ora fai doppio clic su \"Crea app Mac.command\" per creare BeatSync.app,"
echo " oppure avvia subito con:  python3 -m beatsync"
pausa
