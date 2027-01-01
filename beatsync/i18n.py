"""Lingua dell'interfaccia: italiano (quella del codice) o inglese.

Il codice resta scritto in italiano. In inglese ogni testo mostrato passa da T():
- testi fissi: tabella EN (italiano → inglese);
- testi con numeri o nomi dentro (es. «Cue 3 rimosso»): espressioni in PATTERNS;
- testi composti («0:21 · 44100 Hz · tagliato», più righe): si traducono i pezzi.

install_tk() aggancia T() ai punti in cui Tk riceve un testo da mostrare (opzioni
text/label/values dei widget e dei menu, StringVar, titoli delle finestre, finestre
di dialogo), così non serve toccare ogni riga dell'interfaccia.
La lingua si sceglie nella finestra «Info» e vale dal riavvio successivo.
"""
import re

LANG = "it"
LANGS = [("it", "Italiano"), ("en", "English")]
misses = set()           # testi italiani senza traduzione (per i test)

_IT_NOTES = {"Do": "C", "Do#": "C#", "Re": "D", "Mi♭": "E♭", "Mi": "E", "Fa": "F", "Fa#": "F#",
             "Sol": "G", "La♭": "A♭", "La": "A", "Si♭": "B♭", "Si": "B"}

EN = {
    # --------------------------------------------------------------- titolo, barra
    "Griglia e Sincronizzazione": "Grid and Synchronization",
    "📂  Apri brani": "📂  Open tracks",
    "Apri cartella": "Open folder",
    "Rimuovi": "Remove",
    "Rianalizza": "Analyze again",
    "▶  Ascolta": "▶  Play",
    "■  Stop": "■  Stop",
    "✨ Effetti": "✨ Effects",
    "Metronomo": "Metronome",
    "Segui": "Follow",
    "Originale": "Original",
    "Sincronizzato": "Synced",
    "8 battute": "8 bars",
    "Tutto": "All",
    "✂  Taglia": "✂  Cut",
    "↶  Annulla": "↶  Undo",
    "◆  Cue": "◆  Cue",
    "💾  Esporta": "💾  Export",
    "Esporta tutti": "Export all",
    "◐  Tema": "◐  Theme",
    "ⓘ  Info": "ⓘ  About",
    "BRANI": "TRACKS",
    "● pronto   ⚠ avvisi\n✓ esportato   ✗ errore\n… in analisi\npallino: verde ok,\n"
    "  giallo controlla,\n  rosso correggi":
        "● ready   ⚠ warnings\n✓ exported   ✗ error\n… analyzing\ndot: green ok,\n"
        "  yellow check,\n  red fix",
    "Nessun brano": "No track",
    "Apri un brano per vedere forma d'onda e griglia": "Open a track to see waveform and grid",
    "STRETCH PER BATTUTA  (clic su una barra per andarci · rosso = oltre il limite)":
        "STRETCH PER BAR  (click a bar to go there · red = over the limit)",
    "Pronto. Apri uno o più brani per iniziare.": "Ready. Open one or more tracks to start.",
    "⚠ ffmpeg non trovato: posso aprire solo file WAV. Per MP3/FLAC: winget install ffmpeg "
    "(poi riavvia).": "⚠ ffmpeg not found: only WAV files can be opened. For MP3/FLAC: "
                      "winget install ffmpeg (then restart).",
    "⚠ Nessun motore audio per l'ascolto trovato.": "⚠ No audio engine found for playback.",
    # --------------------------------------------------------------- schede
    "Griglia": "Grid", "Correzioni": "Corrections", "Effetti": "Effects", "Export": "Export",
    "Analisi": "Analysis",
    "Per battuta – conserva il groove": "Per bar – keeps the groove",
    "Per battito – tutto quantizzato": "Per beat – fully quantized",
    "Battiti per battuta": "Beats per bar",
    "BPM finale": "Final BPM",
    "Arrotonda a": "Round to",
    "Limite stretch %": "Stretch limit %",
    "Intro": "Intro",
    "Cambio di BPM": "BPM change",
    "Tempo di riferimento": "Reference tempo",
    "Mediana": "Median", "Media": "Mean",
    "Rileva i cambi di tempo voluti": "Detect intended tempo changes",
    "Solo griglia elastica": "Elastic grid only",
    "Riferimento": "Reference",
    "ogni battuta": "every bar",
    "ogni battito": "every beat",
    "Griglia elastica: audio originale, la griglia segue i battiti":
        "Elastic grid: original audio, the grid follows the beats",
    "Con «Solo griglia elastica» il brano non si taglia":
        "With «Elastic grid only» the track can't be cut",
    "Salva la copia con griglia elastica (audio identico all'originale)":
        "Save the copy with elastic grid (audio identical to the original)",
    ("il brano ha dei tagli: annullali («Annulla tutti» nella scheda Correzioni), la griglia "
     "elastica usa il file intero"):
        "the track has cuts: undo them («Undo all» in the Corrections tab), the elastic grid "
        "uses the whole file",
    "scegli un nome diverso dall'originale: l'originale non si tocca":
        "choose a name different from the original: the original is never touched",
    "servono almeno due battute per la griglia elastica":
        "the elastic grid needs at least two bars",
    "«1» con l'AI": "«1» with AI",
    "trova l'«1» anche con un levare; più lento": "finds the «1» even with a pickup; slower",
    "Griglia con l'AI": "Grid with AI",
    "Battiti confermati dall'AI": "Beats confirmed by AI",
    "battiti e «1» dall'AI; più lento": "beats and «1» from the AI; slower",
    "Sposta «1»": "Move «1»",
    "oppure tasto destro sulla forma d'onda (vista Originale)":
        "or right-click on the waveform (Original view)",
    "Battiti spostati a mano": "Beats moved by hand",
    "Annulla": "Undo",
    "Trascina una linea della griglia per spostare un battito; con Maiusc sposti anche tutti "
    "quelli dopo.": "Drag a grid line to move a beat; with Shift all the following ones move too.",
    "BPM letto": "Detected BPM",
    "Tagli": "Cuts",
    "Annulla tutti": "Undo all",
    "nessun taglio": "no cuts",
    "Seleziona trascinando sulla forma d'onda, poi «✂ Taglia» o Canc; Ctrl+Z annulla.":
        "Select by dragging on the waveform, then «✂ Cut» or Del; Ctrl+Z undoes.",
    "Tonalità": "Key",
    "automatica": "automatic",
    "Effetti attivi": "Effects on",
    "Accende tutti quelli abilitati qui sotto.": "Turns on all those enabled below.",
    "Ampiezza stereo": "Stereo width", "Calore": "Warmth", "Compressore": "Compressor",
    "Equalizzazione": "Equalizer", "Azzera": "Reset",
    "Bassi 80 Hz": "Bass 80 Hz", "Medio-bassi 250 Hz": "Low mids 250 Hz", "Medi 1 kHz": "Mids 1 kHz",
    "Medio-alti 3,5 kHz": "High mids 3.5 kHz", "Alti 10 kHz": "Highs 10 kHz",
    "Filtri a fase zero, senza distorsione; bassi al centro. Doppio clic su un cursore EQ = 0 dB.":
        "Zero-phase filters, no distortion; bass kept centered. Double-click an EQ slider = 0 dB.",
    "Formato": "Format", "File": "File", "Bit": "Bits",
    "Motore stretch": "Stretch engine",
    "Rubber Band trovato ✓ (facoltativo)": "Rubber Band found ✓ (optional)",
    "Trasparente: il 98% del brano resta identico all'originale":
        "Transparent: 98% of the track stays identical to the original",
    "Marker per ogni battuta": "Marker for every bar",
    "Copia con metronomo": "Copy with metronome",
    "Report e grafico": "Report and chart",
    "Griglia e cue per i software DJ": "Grid and cues for DJ software",
    "Volume finale": "Final volume",
    "Tutti i brani alla stessa forza (LUFS), alzando o abbassando il volume senza limiter; "
    "il picco resta sotto −0,3 dB.": "All tracks at the same loudness (LUFS), raising or lowering "
                                     "the volume without a limiter; the peak stays below −0.3 dB.",
    "File mono: l'ampiezza stereo non ha effetto.": "Mono file: stereo width has no effect.",
    # --------------------------------------------------------------- opzioni
    "nessuno": "none", "automatico": "automatic", "completa la battuta": "complete the bar",
    "taglia": "cut", "32 bit float": "32-bit float", "16 bit": "16-bit", "24 bit": "24-bit",
    "come un giradischi": "like a turntable", "mantieni intonazione": "keep pitch",
    "−14 LUFS (consigliato)": "−14 LUFS (recommended)",
    "solo picco a −0,3 dB": "peak only at −0.3 dB",
    "Trasparente (consigliato)": "Transparent (recommended)",
    "0,5 BPM": "0.5 BPM", "0,1 BPM": "0.1 BPM",
    # --------------------------------------------------------------- analisi
    "BPM mediana": "Median BPM", "BPM media": "Mean BPM", "Battute": "Bars",
    "Stretch": "Stretch", "Deriva tempo": "Tempo drift", "Tempo originale": "Original tempo",
    "già fisso (solo adattato al BPM)": "already steady (only adapted to the BPM)",
    "variabile": "variable", "Primo «1»": "First «1»", "Affidabilità «1»": "«1» reliability",
    "Battute oltre limite": "Bars over limit", "Semaforo": "Traffic light",
    "impostato a mano": "set by hand", "alta": "high", "media": "medium",
    "bassa – controlla": "low – check", "verde": "green",
    "giallo – controlla": "yellow – check", "rosso – da correggere": "red – needs fixing",
    "Analisi in corso…": "Analyzing…", "Caricamento…": "Loading…", "Carico…": "Loading…",
    "per battuta": "per bar", "per battito": "per beat",
    "«1» corretto a mano": "«1» corrected by hand", "tagliato": "cut",
    "battute stirate oltre il 25%: forse BPM doppio o dimezzato":
        "bars stretched over 25%: maybe double or half BPM",
    "posizione dell'«1» incerta": "position of the «1» uncertain",
    "posizione dell'«1» abbastanza sicura, meglio controllare":
        "position of the «1» fairly sure, better check",
    "molti battiti senza un attacco netto": "many beats without a clear attack",
    "Troppo poche battute rilevate per creare la griglia.":
        "Too few bars detected to build the grid.",
    "Alcune battute richiedono stretch >25%: forse il BPM è stato rilevato doppio/metà. "
    "Prova --min-bpm/--max-bpm o --bpm.": "Some bars need more than 25% stretch: the BPM may have "
                                         "been detected double/half. Use ÷2 / ×2.",
    "Ogni sezione viene messa a tempo fisso per conto suo.":
        "Each section gets its own steady tempo.",
    # --------------------------------------------------------------- vista
    "Apri un brano con «📂 Apri brani»  (Ctrl+O)": "Open a track with «📂 Open tracks»  (Ctrl+O)",
    "Creo l'anteprima sincronizzata…": "Creating the synced preview…",
    "ORIGINALE · battiti rilevati": "ORIGINAL · detected beats",
    "SINCRONIZZATO · griglia fissa": "SYNCED · fixed grid",
    "anteprima veloce, l'export userà Rubber Band": "quick preview, export will use Rubber Band",
    "Il grafico compare dopo l'analisi": "The chart appears after the analysis",
    # --------------------------------------------------------------- messaggi
    "Scegli i brani": "Choose tracks", "Audio": "Audio", "Tutti i file": "All files",
    "Scegli la cartella con i brani": "Choose the folder with the tracks",
    "Nella cartella non ci sono brani audio.": "There are no audio tracks in the folder.",
    "ffmpeg mancante": "ffmpeg missing",
    "Senza ffmpeg posso aprire solo file WAV.\n\nInstalla ffmpeg dal Prompt dei comandi con:\n"
    "  winget install ffmpeg\ne poi riapri BeatSync.":
        "Without ffmpeg only WAV files can be opened.\n\nInstall ffmpeg from the Command Prompt "
        "with:\n  winget install ffmpeg\nthen reopen BeatSync.",
    "(dalla memoria, senza rianalizzare)": "(from memory, without re-analyzing)",
    "Spostamenti dei battiti annullati": "Beat moves undone",
    "Canc = taglia": "Del = cut",
    "Esc = togli selezione": "Esc = clear selection",
    "Prima seleziona un tratto: trascina sulla forma d'onda":
        "First select a section: drag on the waveform",
    "Non puoi tagliare tutto il brano": "You can't cut the whole track",
    "Tratto troppo corto: niente da tagliare": "Section too short: nothing to cut",
    "Nessun taglio da annullare": "No cut to undo",
    "Tutti i tagli annullati": "All cuts undone", "Ultimo taglio annullato": "Last cut undone",
    "Per correggere l'«1» passa alla vista Originale": "To correct the «1» switch to the Original view",
    "Per correggere l'«1» o la prima battuta passa alla vista Originale":
        "To correct the «1» or the first bar switch to the Original view",
    "«1» qui": "«1» here",
    "Prima battuta qui": "First bar here",
    "Conta le battute dall'inizio": "Count bars from the start",
    "Battute contate di nuovo dall'inizio del brano": "Bars counted again from the start of the track",
    "Apri e analizza un brano prima di mettere i cue": "Open and analyze a track before adding cues",
    "Ci sono già 8 cue: tasto destro su un cue per toglierlo":
        "There are already 8 cues: right-click a cue to remove it",
    "Vai al cue": "Go to cue", "Colore": "Color", "Rimuovi questo cue": "Remove this cue",
    "Rimuovi tutti i cue": "Remove all cues", "Cue": "Cue", "Cue rimossi": "Cues removed",
    "rosso": "red", "arancione": "orange", "giallo": "yellow", "azzurro": "light blue",
    "blu": "blue", "viola": "purple", "rosa": "pink",
    "Ascolto": "Playback", "Nessun motore audio disponibile.": "No audio engine available.",
    "Nessun motore audio disponibile per l'ascolto.": "No audio engine available for playback.",
    "Preparo l'ascolto…": "Preparing playback…",
    "Apri e analizza un brano prima di esportare.": "Open and analyze a track before exporting.",
    "Esporta": "Export", "Salva il brano sincronizzato": "Save the synced track",
    "Salvare ogni file nella stessa cartella del brano originale?\n\nSì = stessa cartella   ·   "
    "No = scegli una cartella": "Save each file in the same folder as the original track?\n\n"
                                "Yes = same folder   ·   No = choose a folder",
    "Cartella di destinazione": "Destination folder", "Esporto…": "Exporting…",
    "Effetti disattivati": "Effects off",
    "Effetti attivi ma nessuno abilitato (o tutti a zero)":
        "Effects on but none enabled (or all at zero)",
    "volume finale: picco a −0,3 dB": "final volume: peak at −0.3 dB",
    "Scarico l'aggiornamento…": "Downloading the update…",
    "Aggiorna BeatSync": "Update BeatSync",
    "Cerca aggiornamenti": "Check for updates",
    "AI non necessaria: analisi classica sicura": "AI not needed: classic analysis is sure",
    "Taglia": "Cut", "Annulla taglio": "Undo cut", "Stretch per battuta": "Stretch per bar",
    "Ascolta dal punto di ascolto (barra spaziatrice)": "Play from the playback point (space bar)",
    "Clic su ogni battito durante l'ascolto": "A click on every beat while playing",
    "Durante l'ascolto la forma d'onda segue la riproduzione":
        "While playing, the waveform follows playback",
    "Passa tra originale e sincronizzato senza fermare l'ascolto":
        "Switch between original and synced without stopping playback",
    "Volume del metronomo": "Metronome volume",
    "Passare alla finestra nuova? Con «Finestra classica» torni qui.\n\nBeatSync si riapre.":
        "Switch to the new window? «Classic window» brings you back here.\n\nBeatSync restarts.",
    "Preparo l'altra versione per A/B…": "Preparing the other version for A/B…",
    "Aggiorno l'ascolto…": "Updating playback…",
    "l'AI propone un altro «1»: controlla": "the AI suggests another «1»: check it",
    "Finestra nuova: per tornare a quella di prima c'è «Finestra classica» in alto a destra.":
        "New window: to go back to the previous one there's «Classic window» at the top right.",
    "Allineamento": "Alignment", "Altri file": "Other files", "Suono": "Sound",
    "Marcatori": "Markers", "Tempo letto": "Detected tempo", "«1» e battiti": "«1» and beats",
    "Inizio e cambi di tempo": "Start and tempo changes",
    "Audio non modificato: la griglia segue i battiti": "Audio unchanged: the grid follows the beats",
    "Audio non modificato: la griglia segue i battiti. Spegne i comandi che non servono.":
        "Audio unchanged: the grid follows the beats. Turns off the controls that aren't needed.",
    "Avanti di un battito": "One beat later", "Indietro di un battito": "One beat earlier",
    "Doppio del tempo": "Double the tempo", "Metà del tempo": "Half the tempo",
    "Torna alla ricerca normale": "Back to the normal search",
    "Nessun battito spostato a mano": "No beat moved by hand",
    "BeatSync mette i brani a tempo fisso.": "BeatSync puts tracks on a fixed tempo.",
    "Scrive in Engine DJ la griglia dei brani esportati":
        "Writes the grid of the exported tracks into Engine DJ",
    "Rekordbox, Traktor e VirtualDJ: griglia e cue scritti nel file (WAV, MP3, AIFF, FLAC).":
        "Rekordbox, Traktor and VirtualDJ: grid and cues written in the file (WAV, MP3, AIFF, FLAC).",
    "Seleziona trascinando sulla forma d'onda, poi «Taglia» o Canc; Ctrl+Z annulla.":
        "Select by dragging on the waveform, then «Cut» or Del; Ctrl+Z undoes.",
    "«auto» o un numero, es. 124": "«auto» or a number, e.g. 124",
    "Allontana (Ctrl+rotella)": "Zoom out (Ctrl+wheel)", "Avvicina (Ctrl+rotella)": "Zoom in (Ctrl+wheel)",
    "Anteprima non riuscita: ": "Preview failed: ",
    "clic su una barra per andarci · rosso = oltre il limite":
        "click a bar to go there · red = over the limit",
    "Apri un brano con «Apri brani» (Ctrl+O) o trascinalo qui":
        "Open a track with «Open tracks» (Ctrl+O) or drag it here",
    "Mette un cue nel punto di ascolto, sul battito più vicino":
        "Puts a cue at the playback point, on the nearest beat",
    "Taglia il tratto selezionato (trascina sulla forma d'onda)":
        "Cuts the selected part (drag on the waveform)",
    "Annulla l'ultimo taglio (Ctrl+Z)": "Undoes the last cut (Ctrl+Z)",
    "l'AI non è d'accordo con i battiti": "the AI disagrees with the beats",
    # finestra nuova (PySide6, dalla 0.9.6)
    "Apri brani": "Open tracks", "Brani": "Tracks", "Registro": "Log", "Tema": "Theme",
    "Pronto": "Ready", "errore": "error", "Errore: ": "Error: ",
    "Affidabile": "Reliable", "Da controllare": "Check it", "Da correggere": "Needs fixing",
    "Finestra classica": "Classic window", "Finestra nuova": "New window",
    "Prova la finestra nuova": "Try the new window",
    "Tema chiaro o scuro": "Light or dark theme",
    "Torna alla finestra di prima (BeatSync si riapre)":
        "Back to the previous window (BeatSync restarts)",
    "Apri uno o più brani (Ctrl+O); puoi anche trascinarli qui":
        "Open one or more tracks (Ctrl+O); you can also drag them here",
    "Apri dei brani con «Apri brani», «Apri cartella» o trascinandoli qui.":
        "Open tracks with «Open tracks», «Open folder» or by dragging them here.",
    "Qui arriveranno la forma d'onda con la griglia, i cue, la selezione e il grafico dello "
    "stretch (prossimo passo).\nPer ascoltare e correggere la griglia, per ora usa la "
    "«Finestra classica».":
        "The waveform with grid, cues, selection and stretch graph will come here (next "
        "step).\nTo listen and fix the grid, use the «Classic window» for now.",
    "In arrivo nel passo 4.\n\nIntanto valgono le impostazioni salvate: per cambiarle usa "
    "la «Finestra classica».":
        "Coming in step 4.\n\nMeanwhile the saved settings apply: to change them use the "
        "«Classic window».",
    "Finestra nuova (in costruzione): lista dei brani, analisi ed esportazione. Forma "
    "d'onda, impostazioni e ascolto arrivano nei prossimi passi.":
        "New window (under construction): track list, analysis and export. Waveform, "
        "settings and playback come in the next steps.",
    "⚠ ffmpeg non trovato: posso aprire solo file WAV.":
        "⚠ ffmpeg not found: I can only open WAV files.",
    "Senza ffmpeg posso aprire solo file WAV.": "Without ffmpeg I can only open WAV files.",
    "Al prossimo avvio si apre la finestra classica":
        "The classic window opens at the next start",
    "Chiudi e riapri BeatSync per tornare alla finestra classica.":
        "Close and reopen BeatSync to go back to the classic window.",
    "La finestra nuova richiede la versione completa di BeatSync 0.9.6 o più recente.":
        "The new window needs the full BeatSync 0.9.6 package or newer.",
    "Provare la finestra nuova? È ancora in costruzione: per ora ci sono la lista dei brani, "
    "l'analisi e l'esportazione. Con «Finestra classica» torni qui.\n\nBeatSync si riapre.":
        "Try the new window? It is still under construction: for now it has the track list, "
        "analysis and export. «Classic window» brings you back here.\n\nBeatSync restarts.",
    "Salvare ogni file nella stessa cartella del brano originale?\n\n"
    "Sì = stessa cartella   ·   No = scegli una cartella":
        "Save each file in the same folder as the original track?\n\n"
        "Yes = same folder   ·   No = choose a folder", "Cerco aggiornamenti…": "Checking for updates…",
    "È disponibile un aggiornamento: premi il pulsante «⬆» nella barra in alto.":
        "An update is available: press the «⬆» button in the top bar.",
    "Per salvare in AIFF, FLAC o MP3 serve ffmpeg.": "ffmpeg is needed to save AIFF, FLAC or MP3.",
    "BeatSync – errore all'avvio": "BeatSync – startup error",
    # --------------------------------------------------------------- Info e guida
    "Info su BeatSync": "About BeatSync",
    "BeatSync mette i brani a tempo fisso. Trova i battiti e l'«1» di ogni battuta, porta tutte "
    "le battute alla stessa durata e salva un file pronto per il tuo software DJ o la tua DAW, "
    "con la griglia già al suo posto.":
        "BeatSync puts tracks on a steady tempo. It finds the beats and the «1» of every bar, "
        "makes all bars the same length and saves a file ready for your DJ software or DAW, "
        "with the grid already in place.",
    "I brani già a tempo fisso vengono solo ricampionati. Quelli suonati dal vivo vengono seguiti "
    "battuta per battuta, senza tagli quando il tempo varia di poco. Il file originale non viene "
    "mai modificato.":
        "Tracks that already have a steady tempo are only resampled. Live-played ones are "
        "followed bar by bar, without cuts when the tempo varies a little. The original file is "
        "never modified.",
    "Gratuito. Funziona tutto sul tuo computer, anche senza internet.":
        "Free. Everything runs on your computer, even offline.",
    "Codice, aggiornamenti e guida:": "Code, updates and guide:",
    "Battiti e «1» con l'AI: modello Beat This! dell'Università di Linz (licenza MIT).\n"
    "Realizzato con Python, NumPy, SciPy, ffmpeg e ONNX Runtime.":
        "Beats and «1» with AI: Beat This! model by the University of Linz (MIT license).\n"
        "Built with Python, NumPy, SciPy, ffmpeg and ONNX Runtime.",
    "Realizzato da AudioLab": "Made by AudioLab",
    # finestra Informazioni della finestra nuova (qt_info.py)
    "ⓘ  Informazioni": "ⓘ  About",
    "Versione, guida, aggiornamenti, tema e finestra classica":
        "Version, guide, updates, theme and classic window",
    "BeatSync · Informazioni": "BeatSync · About",
    "Informazioni": "About", "Impostazioni": "Settings",
    "Versione %s · build %s": "Version %s · build %s",
    "BeatSync mette i brani a tempo fisso e scrive la griglia per i programmi DJ. Battiti e "
    "«1» li trova l'AI; tutto funziona sul tuo computer, senza internet.":
        "BeatSync puts tracks on a steady tempo and writes the grid for DJ software. The AI "
        "finds the beats and the «1»; everything runs on your computer, offline.",
    "Apri la guida (PDF)": "Open the guide (PDF)",
    "La guida arriva con un prossimo aggiornamento": "The guide comes with a future update",
    "Pagina su GitHub": "GitHub page",
    "battiti e «1» con l'AI (Università di Linz)": "AI beats and «1» (University of Linz)",
    "esegue il modello AI": "runs the AI model",
    "lettura e scrittura dei formati audio": "reads and writes audio formats",
    "interfaccia": "interface", "calcolo": "math", "filtri e analisi": "filters and analysis",
    "ascolto (PortAudio)": "playback (PortAudio)", "sito": "website",
    "Licenza GPL-3.0. Puoi usare, studiare, modificare e ridistribuire il programma; chi "
    "distribuisce versioni modificate deve pubblicarne anche il codice. Realizzato da AudioLab.":
        "GPL-3.0 license. You can use, study, change and share the program; whoever shares "
        "changed versions must publish their source code too. Made by AudioLab.",
    "Realizzato con": "Built with", "Aspetto": "Appearance", "TEMA": "THEME",
    "Scuro": "Dark", "Chiaro": "Light", "Finestra": "Window", "Nuova": "New",
    "Classica": "Classic",
    "Importa hot cue e loop": "Import hot cues and loops",
    "Non importare niente": "Don't import anything",
    "Traktor": "Traktor", "VirtualDJ": "VirtualDJ", "rekordbox": "rekordbox",
    "Tag nel file": "Tags in the file", "tag nel file": "tags in the file", "Scegli il file": "Choose the file",
    "dentro il file del brano": "inside the track file",
    "non trovato (si guarda anche sul disco del brano)":
        "not found (the track's drive is checked too)",
    "scegli il file XML esportato da rekordbox": "choose the XML file exported from rekordbox",
    "non trovato": "not found",
    "Quando apri un brano per la prima volta, BeatSync prende hot cue e loop dalla prima "
    "fonte spuntata che ne ha (▲▼ cambiano l'ordine). Nel file esportato finiscono sugli "
    "stessi colpi.": "When you open a track for the first time, BeatSync takes hot cues and "
                    "loops from the first ticked source that has them (▲▼ change the order). "
                    "In the exported file they land on the same hits.",
    "Uscita audio": "Audio output", "Predefinita del sistema": "System default",
    "Se un programma DJ (per esempio Traktor) tiene occupata la scheda, fai suonare BeatSync "
    "su un'altra uscita.": "If a DJ program (for example Traktor) keeps the audio device busy, "
                          "let BeatSync play on another output.",
    "Cambia uscita": "Change output",
    "⏳  PREPARO L'ASCOLTO…": "⏳  PREPARING PLAYBACK…",
    "Cartelle": "Folders", "Apri brani parte da": "Open tracks starts from",
    "Salva i brani esportati in": "Save exported tracks to",
    "l'ultima cartella usata": "the last folder used",
    "accanto al brano originale": "next to the original track",
    "Scegli…": "Choose…", "Togli": "Clear",
    "Cartella di partenza per «Apri brani»": "Start folder for «Open tracks»",
    "Cartella dove salvare i brani esportati": "Folder for exported tracks",
    "Senza una cartella di partenza «Apri brani» riparte dall'ultima cartella usata. Con una "
    "cartella di destinazione «Esporta» la propone e «Esporta tutti» salva lì senza chiedere.":
        "Without a start folder «Open tracks» starts from the last folder used. With a "
        "destination folder «Export» suggests it and «Export all» saves there without asking.",
    "Aggiornamenti": "Updates", "Ricevi le build di prova": "Get test builds",
    "Con la casella accesa «Cerca aggiornamenti» propone anche le versioni di prova "
    "(pre-release su GitHub), con l'aggiornamento leggero. Le versioni normali arrivano sempre.":
        "When ticked, «Check for updates» also offers test versions (pre-releases on GitHub), "
        "with the light update. Normal versions always arrive.",
    "Scegliendo «Classica» BeatSync si riapre con la finestra di prima; da lì torni qui con "
    "«Prova la finestra nuova».":
        "Choosing «Classic» reopens BeatSync with the previous window; from there «Try the new "
        "window» brings you back here.",
    "Chiudi": "Close",
    "Lingua / Language": "Language / Lingua",
    "La nuova lingua vale dal prossimo avvio di BeatSync.\nThe new language applies the next "
    "time BeatSync starts.": "La nuova lingua vale dal prossimo avvio di BeatSync.\nThe new "
                             "language applies the next time BeatSync starts.",
    "Guida rapida": "Quick guide",
    "1. «Apri brani»: scegli uno o più file (MP3, WAV, FLAC…).\n2. Controlla la griglia: le linee "
    "gialle sono gli «1» di ogni battuta.\n   Se l'«1» è sbagliato: tasto destro sul colpo giusto, "
    "oppure ◀ ▶.\n   Se il BPM è doppio o dimezzato: ÷2 / ×2.\n3. Passa a «Sincronizzato» per "
    "vedere e ascoltare il risultato.\n   Attiva «Metronomo» per verificare a orecchio.\n4. «Esporta»"
    ": salva il WAV a tempo fisso con BPM e marker.\n\nTagliare un tratto (per esempio l'inizio): "
    "trascina sulla forma d'onda per\nselezionarlo, poi «✂ Taglia» o Canc. Ctrl+Z annulla l'ultimo "
    "taglio.\n\nMouse: clic = punto di ascolto · rotellina = scorri · Ctrl+rotellina = zoom\n"
    "Tastiera: Spazio = play/stop · ←/→ = scorri · +/− = zoom · Tab o B = cambia vista (anche "
    "ascoltando: confronto A/B)\nCue: «◆ Cue» o tasti 1–8 = hot cue nel punto attuale, sul battito "
    "più vicino · trascina un cue per spostarlo (Alt = senza aggancio) · tasto destro su un cue = colore, vai, rimuovi\nCtrl+O = apri · Ctrl+S = esporta":
        "1. «Open tracks»: choose one or more files (MP3, WAV, FLAC…).\n2. Check the grid: the "
        "yellow lines are the «1» of every bar.\n   If the «1» is wrong: right-click the right hit, "
        "or ◀ ▶.\n   If the BPM is double or half: ÷2 / ×2.\n3. Switch to «Synced» to see and hear "
        "the result.\n   Turn on «Metronome» to check by ear.\n4. «Export»: saves the steady-tempo "
        "WAV with BPM and markers.\n\nCutting a section (for example the start): drag on the "
        "waveform to\nselect it, then «✂ Cut» or Del. Ctrl+Z undoes the last cut.\n\nMouse: "
        "click = playback point · wheel = scroll · Ctrl+wheel = zoom\nKeyboard: Space = play/stop "
        "· ←/→ = scroll · +/− = zoom · Tab or B = switch view (also while playing: A/B "
        "comparison)\nCue: «◆ Cue» or keys 1–8 = hot cue at the current point, on the nearest "
        "beat · drag a cue to move it (Alt = no snapping) · right-click a cue = color, go, remove\nCtrl+O = open · Ctrl+S = export",
    # Engine DJ (beta)
    "Griglia in Engine DJ (BETA)": "Grid in Engine DJ (BETA)",
    "Aggiorna": "Update",
    "Engine DJ – funzione BETA": "Engine DJ – BETA feature",
    ("«Griglia in Engine DJ» è una funzione BETA: scrive la griglia di BeatSync dentro il "
     "database di Engine DJ (il file «Engine Library/Database2/m.db»), dove ci sono anche "
     "cue, loop e playlist.\n\n"
     "Prima di usarla:\n"
     "1. fai una copia di tutta la cartella «Engine Library»;\n"
     "2. chiudi Engine DJ;\n"
     "3. prova con un brano solo e controlla la griglia in Engine DJ.\n\n"
     "BeatSync fa comunque una copia di sicurezza del database prima di modificarlo e non "
     "scrive se Engine DJ è aperto.\n\nAttivare la funzione?"):
    ("«Grid in Engine DJ» is a BETA feature: it writes the BeatSync grid into the Engine DJ "
     "database (the file «Engine Library/Database2/m.db»), which also holds your cues, loops "
     "and playlists.\n\n"
     "Before using it:\n"
     "1. make a copy of the whole «Engine Library» folder;\n"
     "2. close Engine DJ;\n"
     "3. try with a single track and check the grid in Engine DJ.\n\n"
     "BeatSync still makes a backup of the database before changing it and does not write "
     "while Engine DJ is open.\n\nTurn the feature on?"),
    "Attiva prima «Griglia in Engine DJ (BETA)».": "First turn on «Grid in Engine DJ (BETA)».",
    "Esporta prima i brani: la griglia scritta in Engine DJ è quella del file esportato.":
        "Export the tracks first: the grid written to Engine DJ is the one of the exported file.",
    "✗ Engine DJ è aperto: chiudilo e riprova.": "✗ Engine DJ is open: close it and try again.",
    "Aggiorno Engine DJ…": "Updating Engine DJ…",
    "esporta prima il brano": "export the track first",
    "questo non sembra un database di Engine DJ": "this does not look like an Engine DJ database",
    "database di Engine DJ senza versione": "Engine DJ database without a version",
    "tabella dei brani di Engine DJ non riconosciuta": "Engine DJ track table not recognised",
    "non trovo dove Engine DJ tiene la griglia in questo database":
        "cannot find where Engine DJ keeps the grid in this database",
    "Engine DJ è aperto: chiudilo e riprova (scrivere con Engine DJ aperto può rovinare la libreria)":
        "Engine DJ is open: close it and try again (writing while Engine DJ is open can damage the library)",
    "non trovo nessuna libreria di Engine DJ (cartella «Engine Library»)":
        "no Engine DJ library found («Engine Library» folder)",
    "Engine DJ non ha ancora analizzato il brano: aprilo in Engine DJ, lascia finire l'analisi, "
    "chiudi Engine DJ e riprova":
        "Engine DJ has not analysed the track yet: open it in Engine DJ, let the analysis finish, "
        "close Engine DJ and try again",
    "formato della griglia di Engine DJ non riconosciuto (la rilettura non torna): non tocco niente":
        "Engine DJ grid format not recognised (re-reading does not match): nothing changed",
    "Engine DJ non indica la frequenza del brano": "Engine DJ does not give the track's sample rate",
    "il brano non è nella libreria di Engine DJ: aggiungilo in Engine DJ, lascialo analizzare, "
    "chiudi Engine DJ e riprova":
        "the track is not in the Engine DJ library: add it in Engine DJ, let it be analysed, "
        "close Engine DJ and try again",
}

# testi con numeri o nomi: (espressione sull'italiano, inglese con \\1, \\2…)
_P = [
    # Engine DJ (beta): prima di «✓/✗ nome: messaggio», che la prenderebbe
    (r"([✓✗]) (.+) → Engine DJ: (.+)", lambda m: f"{m[1]} {m[2]} → Engine DJ: {T(m[3])}"),
    (r"BeatSync (\S+) – Griglia e Sincronizzazione", r"BeatSync \1 – Grid and Synchronization"),
    (r"ricerca BPM (.+)", r"BPM search \1"),
    (r"⬆ Nuova versione (\S+)", r"⬆ New version \1"),
    (r"È disponibile BeatSync (\S+): (.+)", r"BeatSync \1 is available: \2"),
    (r"La cartella contiene (\d+) brani\. Aprirli tutti\?", r"The folder contains \1 tracks. Open them all?"),
    (r"Cartella (.+): (\d+) brani", r"Folder \1: \2 tracks"),
    (r"Carico (.+)…", r"Loading \1…"),
    (r"Analizzo( \d+/\d+)? (.+)…", r"Analyzing\1 \2…"),
    (r"(.+?)( \(dalla memoria, senza rianalizzare\))?: ([\d.]+) BPM → ([\d.]+) BPM, (\d+) "
     r"battute, stretch (.+)%",
     lambda m: f"{m[1]}{' (from memory, without re-analyzing)' if m[2] else ''}: {m[3]} BPM → "
     f"{m[4]} BPM, {m[5]} bars, stretch {m[6]}%"),
    (r"Tonalità automatica", r"Key automatic"),
    (r"Tonalità a mano: (.+)", lambda m: "Key by hand: " + T(m[1])),
    (r"automatica: (\S+), incerta", r"automatic: \1, uncertain"),
    (r"automatica: (\S+)", r"automatic: \1"),
    (r"stereo (\d+)%", r"stereo \1%"), (r"calore (\d+)%", r"warmth \1%"),
    (r"compressore (\d+)%", r"compressor \1%"),
    (r"Effetti attivi: (.+)", lambda m: "Effects on: " + T(m[1])),
    (r"volume finale a (.+) LUFS", r"final volume at \1 LUFS"),
    (r"«1» spostato di (.+) battito", r"«1» moved by \1 beat"),
    (r"Rianalizzo cercando circa (.+) BPM", r"Re-analyzing around \1 BPM"),
    (r"Creo l'anteprima di (.+)…", r"Creating the preview of \1…"),
    (r"Battiti dal n\. (\d+) in poi non spostati: il battito n\. (\d+) è a (\d+) ms "
     r"\(servono almeno (\d+) ms tra due battiti\)",
     r"Beats from no. \1 on not moved: beat no. \2 is \3 ms away (beats must be at least \4 ms apart)"),
    (r"Battito a (.+) non spostato: il battito n\. (\d+) è a (\d+) ms "
     r"\(servono almeno (\d+) ms tra due battiti\)",
     r"Beat at \1 not moved: beat no. \2 is \3 ms away (beats must be at least \4 ms apart)"),
    (r"Battiti dal n\. (\d+) in poi spostati di (\S+) ms invece di (\S+) "
     r"\(fermati a (\d+) ms dal battito n\. (\d+)\)",
     r"Beats from no. \1 on moved by \2 ms instead of \3 (stopped \4 ms from beat no. \5)"),
    (r"Battito a (.+) spostato di (\S+) ms invece di (\S+) "
     r"\(fermato a (\d+) ms dal battito n\. (\d+)\)",
     r"Beat at \1 moved by \2 ms instead of \3 (stopped \4 ms from beat no. \5)"),
    (r"Battiti dal n\. (\d+) in poi spostati di (.+) ms", r"Beats from no. \1 on moved by \2 ms"),
    (r"Battito a (.+) spostato di (.+) ms", r"Beat at \1 moved by \2 ms"),
    (r"Selezione (.+) – (.+) \((.+) s\)", r"Selection \1 – \2 (\3 s)"),
    (r"Tagliati (.+) s all'inizio(.*)", lambda m: f"Cut {m[1]} s at the start" + T(m[2])),
    (r"Tagliati (.+) s alla fine(.*)", lambda m: f"Cut {m[1]} s at the end" + T(m[2])),
    (r"Tagliati (.+) s a (.+?)( \(Ctrl\+Z per annullare\))?",
     lambda m: f"Cut {m[1]} s at {m[2]}" + (" (Ctrl+Z to undo)" if m[3] else "")),
    (r"\(Ctrl\+Z per annullare\)", r"(Ctrl+Z to undo)"),
    (r"Taglio (.+)…", r"Cutting \1…"),
    (r"Annullo il taglio di (.+)…", r"Undoing the cut of \1…"),
    (r"«1» impostato a mano vicino a (.+)", r"«1» set by hand near \1"),
    (r"Rianalizzo (.+) da capo", r"Analyzing \1 again from scratch"),
    (r"Prima battuta a (.+): quello che c'è prima resta come intro",
     r"First bar at \1: what comes before stays as an intro"),
    (r"Cue (\d+) messo a (.+)", r"Cue \1 set at \2"),
    (r"Cue (\d+) spostato a (.+) \(senza aggancio\)", r"Cue \1 moved to \2 (no snapping)"),
    (r"Cue (\d+) spostato a (.+)", r"Cue \1 moved to \2"),
    (r"Cue (\d+) rimosso", r"Cue \1 removed"),
    (r"Cue (\d+)", r"Cue \1"),
    (r"Rimuovere tutti i (\d+) cue di questo brano\?", r"Remove all \1 cues of this track?"),
    (r"●  (\S+)", lambda m: "●  " + T(m[1])),
    (r"● (.+)", lambda m: "● " + T(m[1])),
    (r"⚠ (.+)", lambda m: "⚠ " + T(m[1])),
    (r"Battuta (\d+): stretch (.+)%, oltre il limite di ±(.+)% · controlla la griglia qui "
     r"\(vista Originale\) o alza «Limite stretch %»",
     r"Bar \1: stretch \2%, over the ±\3% limit · check the grid here (Original view) "
     r"or raise «Stretch limit %»"),
    (r"Battuta (\d+): stretch (.+)%", r"Bar \1: stretch \2%"),
    (r"Esporto (\d+)/(\d+): (.+) con Rubber Band \(qualità alta, può richiedere qualche minuto\)…",
     r"Exporting \1/\2: \3 with Rubber Band (high quality, may take a few minutes)…"),
    (r"Esporto (\d+)/(\d+): (.+)…", r"Exporting \1/\2: \3…"),
    (r"✓ (.+) → (.+)  \[motore: (.+)\]", lambda m: f"✓ {m[1]} → {m[2]}  [engine: {T(m[3])}]"),
    (r"✓ (.+) → (.+)  \[griglia elastica: copia identica all'originale\]",
     r"✓ \1 → \2  [elastic grid: copy identical to the original]"),
    (r"griglia scritta \(elastica\) (.+)", lambda m: "elastic " + T("griglia scritta " + m[1])),
    (r"   griglia DJ: Serato nel file, Rekordbox in (.+)", r"   DJ grid: Serato in the file, Rekordbox in \1"),
    (r"\(griglia e cue per Serato non scritti nel file: (.+)\)", r"(Serato grid and cues not written to the file: \1)"),
    (r"   griglia DJ: Traktor in (.+)", r"   DJ grid: Traktor in \1"),
    (r"   griglia DJ: Rekordbox in (.+)", r"   DJ grid: Rekordbox in \1"),
    (r"\(file per Traktor non scritto: (.+)\)", r"(Traktor file not written: \1)"),
    (r"\(rekordbox\.xml non scritto: (.+)\)", r"(rekordbox.xml not written: \1)"),
    (r"Esportati (\d+) file\.(.*)", lambda m: f"Exported {m[1]} files.{m[2]}"),
    (r"(\d+) Hz", r"\1 Hz"),
    (r"allineamento (.+)", lambda m: "alignment " + T(m[1])),
    (r"(\d+) taglio, (.+) s tolti", r"\1 cut, \2 s removed"),
    (r"(\d+) tagli, (.+) s tolti", r"\1 cuts, \2 s removed"),
    (r"(\d+) \((.+) s tolti\)", r"\1 (\2 s removed)"),
    (r"Anteprima non riuscita: (.+)", r"Preview failed: \1"),
    (r"Tema chiaro", r"Light theme"), (r"Tema scuro", r"Dark theme"),
    (r"ERRORE: (.+)", r"ERROR: \1"), (r"Errore: (.+)", r"Error: \1"),
    (r"✗ (.+): (.+)", lambda m: f"✗ {m[1]}: {T(m[2])}"),
    (r"⬆ Aggiorna a (\S+)", r"⬆ Update to \1"),
    (r"(\d+) brani · (\d+) analizzati", r"\1 tracks · \2 analyzed"),
    (r"L'AI propone un altro «1» \((\d+)% d'accordo\): resta quello classico, controlla",
     r"The AI suggests another «1» (\1% agreement): the classic one stays, check it"),
    (r"«1» confermato dall'AI \((\d+)% d'accordo\)", r"«1» confirmed by the AI (\1% agreement)"),
    (r"✗ Ascolto: (.+)", r"✗ Playback: \1"),
    (r"oltre il limite di ±(\S+)%", r"over the ±\1% limit"),
    (r"Tempi: (.+)", lambda m: "Times: " + T(m[1])),
    (r"L'AI non è d'accordo con questi battiti \(solo (\d+)% vicini, l'AI legge circa (\d+) "
     r"BPM\): controlla la griglia", r"The AI disagrees with these beats (only \1% close, the "
                                      r"AI reads about \2 BPM): check the grid"),
    (r"L'AI non è d'accordo con questi battiti \(solo (\d+)% vicini\): controlla la griglia",
     r"The AI disagrees with these beats (only \1% close): check the grid"),
    (r"(caricamento modello AI|caricamento|analisi|tonalità|battiti AI|attesa AI|griglia|memoria|totale) (\d+),(\d) s",
     lambda m: {"caricamento": "loading", "analisi": "analysis", "tonalità": "key",
                "caricamento modello AI": "AI model loading", "battiti AI": "AI beats",
                "attesa AI": "AI wait", "griglia": "grid", "memoria": "memory",
                "totale": "total"}[m[1]] + f" {m[2]}.{m[3]} s"),
    (r"Chiudi e riapri BeatSync\.\n\((.+)\)", r"Close and reopen BeatSync.\n(\1)"),
    (r"Nessun aggiornamento: hai già l'ultima versione \((\S+), build (\d+)\)",
     r"No updates: you already have the latest version (\1, build \2)"),
    (r"Hai già l'ultima versione \((\S+), build (\d+)\)\.",
     r"You already have the latest version (\1, build \2)."),
    (r"È disponibile BeatSync (\S+) \(build (\d+)\): aggiornamento leggero, pochi KB",
     r"BeatSync \1 (build \2) is available: light update, a few KB"),
    (r"Si scarica solo il programma \(pochi KB\): al termine BeatSync si riapre da solo\. "
     r"Le impostazioni restano\.", r"Only the program is downloaded (a few KB): when it's done "
                                     r"BeatSync restarts by itself. Your settings are kept."),
    (r"Aggiornamento (\S+) \(build (\d+)\) installato: riapro BeatSync",
     r"Update \1 (build \2) installed: restarting BeatSync"),
    (r"Aggiornamento installato: chiudi e riapri BeatSync per usarlo\.\n\((.+)\)",
     r"Update installed: close and reopen BeatSync to use it.\n(\1)"),
    (r"BeatSync (\S+) \(build (\d+)\): aggiornamento (\S+) \((\S+)\)",
     r"BeatSync \1 (build \2): update \3 (\4)"),
    (r"L'aggiornamento (\S+) \(build (\d+)\) non si avvia \((.+)\): messo da parte\.",
     r"Update \1 (build \2) does not start (\3): set aside."),
    (r"Scaricare BeatSync (\S+) \((.+)\)\?\n\n(.+)",
     lambda m: f"Download BeatSync {m[1]} ({m[2]})?\n\n{T(m[3])}"),
    (r"Al termine si apre il Finder con la nuova app: trascinala in Applicazioni al posto della "
     r"vecchia\.", r"When it's done the Finder opens with the new app: drag it into Applications "
                   r"to replace the old one."),
    (r"Al termine parte l'installer e BeatSync si chiude: le impostazioni restano\.",
     r"When it's done the installer starts and BeatSync closes: your settings are kept."),
    (r"Scarico l'aggiornamento… (\d+)%", r"Downloading the update… \1%"),
    (r"Aggiornamento (\S+): installer avviato", r"Update \1: installer started"),
    (r"Aggiornamento (\S+): (.+)", r"Update \1: \2"),
    (r"Aggiornamento non riuscito \((.+)\): apro la pagina della versione",
     r"Update failed (\1): opening the release page"),
    # analisi, avvisi
    (r"più sezioni: (.+)", r"several sections: \1"),
    (r"scelto dall'AI \((.+)\)", r"chosen by AI (\1)"),
    (r"(\d+) battute oltre il limite di stretch", r"\1 bars over the stretch limit"),
    (r"«1» dell'AI non del tutto sicuro \((.+)\)", r"AI «1» not fully sure (\1)"),
    (r"il tempo deriva del (.+)%", r"the tempo drifts by \1%"),
    (r"errore: (.+)", r"error: \1"),
    (r"Più tempi nel brano: (.+)\. Ogni sezione viene messa a tempo fisso per conto suo\.",
     lambda m: "Several tempos in the track: " + re.sub(r"battuta (\d+)", r"bar \1", m[1])
     + ". Each section gets its own steady tempo."),
    (r"(\d+) battute oltre il limite di ±(.+)%: probabile errore di rilevamento o cambio di tempo "
     r"voluto\. Controlla il grafico/report\.",
     r"\1 bars over the ±\2% limit: probably a detection error or an intended tempo change. "
     r"Check the chart/report."),
    (r"Il tempo deriva del (.+)% dall'inizio alla fine: con un solo BPM l'inizio e la fine "
     r"verranno stirati molto\. Valuta di dividere il brano\.",
     r"The tempo drifts by \1% from start to end: with a single BPM the start and the end will "
     r"be stretched a lot. Consider splitting the track."),
    (r"Cambio di tempo da (.+) a (.+) BPM \((.+)%, intonazione invariata\)\.",
     r"Tempo change from \1 to \2 BPM (\3%, pitch unchanged)."),
    (r"Cambio di tempo da (.+) a (.+) BPM \((.+)%, come un giradischi, cambia anche "
     r"l'intonazione\)\.", r"Tempo change from \1 to \2 BPM (\3%, like a turntable, the pitch "
                          r"changes too)."),
    (r"(.+) \+ cambio di tempo \((.+)\)", lambda m: f"{T(m[1])} + tempo change ({T(m[2])})"),
    (r"splice \(ricampionamento: brano già a tempo fisso\)", r"splice (resampling: track already steady)"),
    (r"splice \(ricampionamento a velocità variabile\)", r"splice (variable-speed resampling)"),
    (r"splice \(Rubber Band non riuscito(.*)\)", r"splice (Rubber Band failed\1)"),
    (r"giradischi", r"turntable"),
    (r"Apri brani: parto da (.+)", r"Open tracks: starting from \1"),
    (r"(.+): collection\.nml trovato", r"\1: collection.nml found"),
    (r"(.+) trovato", r"\1 found"),
    (r"Importati da (.+): (\d+) hot cue, (\d+) loop",
     lambda m: f"Imported from {T(m[1])}: {m[2]} hot cues, {m[3]} loops"),
    (r"Importati da (.+): (\d+) hot cue", lambda m: f"Imported from {T(m[1])}: {m[2]} hot cues"),
    (r"La scheda audio (.+) è occupata da un altro programma \(per esempio Traktor\) o non è "
     r"disponibile\. Chiudi l'altro programma oppure scegli un'altra uscita in Informazioni → "
     r"Impostazioni → Uscita audio\. \((.*)\)",
     lambda m: f"The {'default' if m[1] == 'predefinita' else m[1]} audio device is busy with "
               f"another program (for example Traktor) or not available. Close the other program "
               f"or choose another output in About → Settings → Audio output. ({m[2]})"),
    (r"⚠ (.+)", lambda m: "⚠ " + T(m[1])),
    (r"Ascolto in un processo separato: niente gracchi",
     r"Playback in a separate process: no crackles"),
    (r"Ascolto nel programma \(il processo audio non è partito: (.+)\)",
     r"Playback in the program (the audio process did not start: \1)"),
    (r"Apri cartella: parto da (.+)", r"Open folder: starting from \1"),
    (r"Esporta tutti: salvo in (.+)", r"Export all: saving to \1"),
    # AI
    (r"AI non usata: errore \((.+)\)", r"AI not used: error (\1)"),
    (r"AI non usata: disattivata \(BEATSYNC_NO_AI\)", r"AI not used: disabled (BEATSYNC_NO_AI)"),
    (r"AI non usata: modello non incluso in questa versione",
     r"AI not used: model not included in this version"),
    (r"AI non usata: non disponibile su questo sistema \(serve macOS 11 o più recente\)",
     r"AI not used: not available on this system (macOS 11 or newer needed)"),
    (r"AI non usata: (.+)", r"AI not used: \1"),
    (r"Controllo battiti: (\d+) doppi tolti, (\d+) mancanti aggiunti",
     r"Beat check: \1 doubles removed, \2 missing added"),
    (r"Griglia dell'AI: (\d+) battiti, (\d+)% agganciati all'attacco \(uguali all'analisi classica: (\d+)%\)",
     r"AI grid: \1 beats, \2% locked to the attack (same as classic analysis: \3%)"),
    (r", 1 tratto irregolare rifatto", r", 1 irregular section redone"),
    (r", (\d+) tratti irregolari rifatti", r", \1 irregular sections redone"),
    (r"«1» dell'AI \((\d+)% d'accordo\)", r"AI «1» (\1% agreement)"),
    (r"«1» classico \(l'AI è incerta: (\d+)%\)", r"classic «1» (AI unsure: \1%)"),
    (r"AI: troppo pochi battiti, tenuta l'analisi classica", r"AI: too few beats, classic analysis kept"),
    (r"L'AI proponeva di correggere 1 tratto, ma la griglia peggiorava: tenuti i battiti classici",
     r"The AI suggested fixing 1 section, but the grid got worse: classic beats kept"),
    (r"L'AI proponeva di correggere (\d+) tratti, ma la griglia peggiorava: tenuti i battiti classici",
     r"The AI suggested fixing \1 sections, but the grid got worse: classic beats kept"),
    (r"Battiti corretti dall'AI in 1 tratto \((\d+) battiti\)",
     r"Beats fixed by AI in 1 section (\1 beats)"),
    (r"Battiti corretti dall'AI in (\d+) tratti \((\d+) battiti\)",
     r"Beats fixed by AI in \1 sections (\2 beats)"),
    (r"AI incerta sull'«1» \((.+)\): resta la scelta classica",
     r"AI unsure about the «1» (\1): the classic choice stays"),
    (r"«1» scelto dall'AI \((.+) d'accordo\); diverso da quello classico",
     r"«1» chosen by AI (\1 agree); different from the classic one"),
    (r"«1» scelto dall'AI \((.+) d'accordo\); uguale a quello classico",
     r"«1» chosen by AI (\1 agree); same as the classic one"),
    # tonalità: «8A · La minore (Am)»
    (r"(\d+[AB]) · (Do#?|Re|Mi♭?|Fa#?|Sol|La♭?|Si♭?) (maggiore|minore) \((\S+)\)( · a mano)?",
     lambda m: f"{m[1]} · {_IT_NOTES[m[2]]} {'major' if m[3] == 'maggiore' else 'minor'} ({m[4]})"
     + (" · by hand" if m[5] else "")),
    (r"(\d+[AB] \S+) \(a mano\)", r"\1 (by hand)"),
    (r"\(rekordbox\.xml non scritto: (.+)\)", r"(rekordbox.xml not written: \1)"),
    # Engine DJ (beta)
    (r"Griglia scritta in Engine DJ per (\d+) brani su (\d+)\.\nDettagli nel registro\.",
     r"Grid written to Engine DJ for \1 of \2 tracks.\nDetails in the log."),
    (r"\(Engine DJ: (.+)\)", lambda m: f"(Engine DJ: {T(m[1])})"),
    (r"griglia scritta in Engine DJ \((.+)\); copia di sicurezza: (.+)",
     r"grid written to Engine DJ (\1); backup: \2"),
    (r"griglia scritta in Engine DJ \((.+)\)", r"grid written to Engine DJ (\1)"),
    (r"versione del database di Engine DJ non supportata \((.+)\)",
     r"Engine DJ database version not supported (\1)"),
    (r"formato della griglia di Engine DJ non riconosciuto \((.+)\)",
     r"Engine DJ grid format not recognised (\1)"),
    (r"verifica dopo la scrittura non riuscita: ripristina la copia di sicurezza ?(.*)",
     r"check after writing failed: restore the backup \1"),
    (r"database di Engine DJ non accessibile: (.+)", r"Engine DJ database not accessible: \1"),
    (r"errore inatteso, Engine DJ non modificato \((.+)\)",
     r"unexpected error, Engine DJ not changed (\1)"),
]
PATTERNS = [(re.compile(p, re.S), r) for p, r in _P]
_EN_VALUES = set(EN.values())
_WORD = re.compile(r"[A-Za-zÀ-ÿ]{3,}")
# parole uguali nelle due lingue (nomi, sigle) e parole inglesi già tradotte: un testo fatto
# solo di queste non ha bisogno di traduzione
_NEUTRAL = {"bpm", "lufs", "wav", "aiff", "flac", "mp3", "rubber", "band", "wsola", "cue",
            "stretch", "beatsync", "serato", "rekordbox", "engine", "ffmpeg", "intro", "export",
            "audio", "github", "com", "paolopapinutto", "rgb", "info", "float", "stop", "dbfs",
            "onnx", "runtime", "python", "numpy", "scipy", "splice", "ctrl", "tab", "alt",
            "audiolab", "the", "and", "major", "minor", "ok", "auto", "english", "italiano"}
_EN_WORDS = set()
for _v in list(EN.values()) + [r for _, r in _P if isinstance(r, str)]:
    _EN_WORDS.update(w.lower() for w in _WORD.findall(_v))
_IT_ONLY = {w.lower() for k in EN for w in _WORD.findall(k)} - _EN_WORDS


def _is_neutral(s):
    """Nessuna parola italiana: nomi, sigle, numeri, oppure testo già in inglese."""
    # nomi di tonalità come «Bbm», «Ebm» non sono parole
    words = [w.lower() for w in _WORD.findall(s) if not re.fullmatch(r"[A-G][b#]?m?", w)]
    return all(w in _NEUTRAL or (w in _EN_WORDS and w not in _IT_ONLY) for w in words)


def set_language(lang):
    global LANG
    LANG = lang if lang in dict(LANGS) else "it"


def T(s):
    """Testo nella lingua scelta (in italiano: s così com'è)."""
    if LANG == "it" or not isinstance(s, str) or not s:
        return s
    return _tr(s)


def _tr(s, depth=0):
    if s in EN:
        return EN[s]
    if s in _EN_VALUES or _is_neutral(s):
        return s
    for rx, rep in PATTERNS:
        m = rx.fullmatch(s)
        if m:
            return rep(m) if callable(rep) else m.expand(rep)
    if depth < 4:
        # testi composti: righe, poi pezzi separati da « · », «; », «  »
        for sep in ("\n", " · ", "; ", "  ", ", "):
            if sep in s:
                parts = s.split(sep)
                return sep.join(_tr(p, depth + 1) if p.strip() else p for p in parts)
        lead = len(s) - len(s.lstrip())
        if 0 < lead < len(s) or s.rstrip() != s:
            core = s.strip()
            return s[:lead] + _tr(core, depth + 1) + s[lead + len(core):]
    misses.add(s)
    return s


def opts(lst):
    """Elenchi di opzioni [(testo, valore)] con il testo tradotto."""
    return [(T(a), b) for a, b in lst]


def install_tk():
    """Fa passare da T() i testi che Tk mostra. Solo in inglese; si chiama una volta."""
    if LANG == "it" or getattr(install_tk, "done", False):
        return
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    keys = ("text", "label", "title")

    def fix(d):
        if not d:
            return d
        d = dict(d)
        for k in keys:
            if isinstance(d.get(k), str):
                d[k] = T(d[k])
        if isinstance(d.get("values"), (list, tuple)):
            d["values"] = [T(v) if isinstance(v, str) else v for v in d["values"]]
        if isinstance(d.get("filetypes"), (list, tuple)):
            d["filetypes"] = [(T(a), b) for a, b in d["filetypes"]]
        return d

    orig_options = tk.Misc._options

    def _options(self, cnf, kw=None):
        if isinstance(cnf, dict):
            cnf = fix(cnf)
        return orig_options(self, cnf, fix(kw) if kw else kw)
    tk.Misc._options = _options

    orig_fmt = ttk._format_optdict

    def _format_optdict(optdict, script=False, ignore=None):
        return orig_fmt(fix(optdict), script, ignore)
    ttk._format_optdict = _format_optdict

    orig_set = tk.StringVar.set
    tk.StringVar.set = lambda self, value: orig_set(self, T(value))

    orig_title = tk.Wm.wm_title
    tk.Wm.wm_title = tk.Wm.title = lambda self, string=None: orig_title(self, T(string))

    def wrap_dialog(fn):
        def inner(title=None, message=None, **kw):
            return fn(T(title), T(message), **fix(kw))
        return inner
    for name in ("showinfo", "showwarning", "showerror", "askyesno", "askyesnocancel",
                 "askokcancel", "askquestion", "askretrycancel"):
        setattr(messagebox, name, wrap_dialog(getattr(messagebox, name)))

    def wrap_file(fn):
        return lambda **kw: fn(**fix(kw))
    for name in ("askopenfilename", "askopenfilenames", "asksaveasfilename", "askdirectory"):
        setattr(filedialog, name, wrap_file(getattr(filedialog, name)))
    install_tk.done = True
