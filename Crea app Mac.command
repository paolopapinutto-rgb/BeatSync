#!/bin/bash
# Crea BeatSync.app su macOS. Doppio clic su questo file nel Finder.
cd "$(dirname "$0")" || exit 1
echo
echo " Creo BeatSync.app - ci vogliono alcuni minuti."
echo
if ! command -v python3 >/dev/null; then
  echo "Python 3 non trovato: installalo da python.org e riprova."
  read -n 1 -s -r -p "Premi un tasto per chiudere"; exit 1
fi
echo "[1/3] Installo PyInstaller e le librerie..."
python3 -m pip install --upgrade pyinstaller -r requirements.txt || {
  echo "Errore: copia i messaggi qui sopra e mandali a Claude."
  read -n 1 -s -r -p "Premi un tasto per chiudere"; exit 1; }
if ! command -v ffmpeg >/dev/null && [ ! -x /opt/homebrew/bin/ffmpeg ] && [ ! -x /usr/local/bin/ffmpeg ]; then
  echo
  echo "Nota: ffmpeg non trovato. Senza ffmpeg l'app apre solo WAV."
  echo "      Per MP3/FLAC installa Homebrew (brew.sh) e poi: brew install ffmpeg"
fi
echo
echo "[2/3] Creo l'app..."
python3 -m PyInstaller --noconfirm --clean --windowed --name BeatSync \
  --icon beatsync.icns --osx-bundle-identifier it.beatsync.app beatsync_app.py || {
  echo "Errore: copia i messaggi qui sopra e mandali a Claude."
  read -n 1 -s -r -p "Premi un tasto per chiudere"; exit 1; }
echo
echo "[3/3] Copio BeatSync.app nella cartella superiore..."
rm -rf ../BeatSync.app && cp -R dist/BeatSync.app ../
echo
echo " FATTO: BeatSync.app e' nella cartella BeatSync. Puoi trascinarla in Applicazioni."
echo " Se la copi su un altro Mac: la prima volta tasto destro > Apri."
echo
read -n 1 -s -r -p "Premi un tasto per chiudere"
