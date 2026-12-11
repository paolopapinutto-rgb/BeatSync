# BeatSync – prototipo

Mette un brano a **tempo fisso** e lo allinea alla griglia, poi salva un WAV che
va a tempo in qualsiasi software (Ableton, FL Studio, Logic, Cubase, Reaper,
Rekordbox, Serato, VirtualDJ…).

## Interfaccia grafica (Windows)

1. La prima volta fai doppio clic su **Installa.bat**. Se manca, installa
   Python: in quel caso chiude la finestra, e va lanciato di nuovo. Poi
   installa le librerie, ffmpeg se manca e, se rispondi S, Rubber Band.
   Rubber Band si può installare anche in seguito, con un doppio clic su
   **Installa Rubber Band.bat**.
2. Per aprire il programma fai doppio clic su **Avvia BeatSync.bat**. Dal
   Prompt dei comandi puoi usare `py -m beatsync`.

Cosa trovi nella finestra:
- **Lista dei brani** a sinistra: puoi aprirne più di uno insieme.
- **Forma d'onda** al centro. Il blu è il suono completo, l'arancione sono
  cassa e bassi. Le linee gialle numerate sono gli «1» di ogni battuta, quelle
  grigie gli altri battiti. Le battute oltre il limite di stretch hanno lo
  sfondo rosso.
- **Originale / Sincronizzato**: passa dalla griglia rilevata sul brano
  originale al risultato a tempo fisso.
- **Ascolta** con **Metronomo**, per controllare a orecchio prima e dopo.
- **Grafico dello stretch** per battuta: clicca una barra per andare a quella
  battuta.
- **Impostazioni** a destra: si applicano subito e l'anteprima si aggiorna da
  sola.
- **Correzioni**: per spostare l'«1» fai tasto destro sul colpo giusto oppure
  usa ◀ ▶. Se il BPM è letto doppio o dimezzato usa ÷2 / ×2.
- **Seleziona e taglia**, come in un editor audio: trascina sulla forma d'onda per
  selezionare un tratto (Maiusc+clic allunga la selezione), poi **✂ Taglia** o Canc.
  Serve per esempio a togliere l'inizio. Ctrl+Z annulla l'ultimo taglio; in
  Correzioni c'è anche «Annulla tutti». Il file originale non viene toccato.
- **Esporta** salva il brano selezionato. **Esporta tutti** salva tutta la
  lista.

| Comando | Azione |
|---|---|
| Clic | punto da cui parte l'ascolto |
| Tasto destro | imposta qui l'«1» (vista Originale) |
| Rotellina / Ctrl+rotellina | scorri / zoom |
| Spazio | play / stop |
| ← → | scorri |
| + − | zoom |
| Tab | cambia vista |
| Ctrl+O / Ctrl+S | apri / esporta |

## Creare il programma da installare (exe / app)

L'eseguibile va creato sul sistema su cui verrà usato: l'exe su Windows,
l'app su un Mac.

**Windows → BeatSync.exe**
1. Fai doppio clic su **Crea EXE.bat**. Ci vogliono alcuni minuti.
2. Alla fine trovi **BeatSync.exe** nella cartella sopra `progetto`, cioè in
   Documenti\BeatSync.

È un unico file, senza finestra nera. Se ffmpeg è installato, viene incluso
dentro l'exe. Puoi copiarlo su altri PC Windows, anche senza Python. Gli
eventuali errori finiscono in `%LOCALAPPDATA%\BeatSync\beatsync.log`.
Accanto all'exe viene copiato anche **Installa Rubber Band.bat**, insieme
alla cartella `bin`, se c'è. Se porti l'exe su un altro PC, porta anche
questi.

**Mac → BeatSync.app**
1. Fai doppio clic su **Installa Mac.command**. Installa Homebrew se manca,
   poi ffmpeg, Rubber Band, Python con Tkinter e le librerie.
2. Fai doppio clic su **Crea app Mac.command**. Se macOS lo blocca, fai tasto
   destro → Apri.
3. Alla fine **BeatSync.app** è nella cartella superiore, e puoi trascinarla
   in Applicazioni.

## Novità della 0.9
- **Barra più ordinata**: i pulsanti dello stesso gruppo (Originale | Sincronizzato, Taglia | Annulla, zoom…) restano sempre sulla stessa riga, hanno tutti la stessa altezza e sono larghi quanto il loro testo.
- **Semaforo** accanto a ogni brano: verde = analisi sicura, giallo = da controllare, rosso = quasi certamente da correggere. I motivi sono nella scheda Analisi; le correzioni fatte a mano contano come sicure.
- **Ascolto A/B**: durante l'ascolto **⇄ A/B** (o i tasti B e Tab) passa da Originale a Sincronizzato e l'ascolto continua dallo stesso punto del brano.
- **Hot cue a mano**: **◆ Cue** o i tasti **1–8** mettono un cue nel punto in cui stai ascoltando, sul battito più vicino. Fino a 8 cue, ognuno col suo colore; tasto destro su un cue per cambiare colore, andarci o rimuoverlo. Seguono i tagli, restano ricordati e vanno nell'export: dentro il file per Serato (WAV, AIFF, FLAC e MP3) e nel file Rekordbox (hot cue A–H con colore; Engine DJ li prende importando quel file).
- **Tonalità** in notazione Camelot (es. 8A = La minore), trovata all'analisi: nella lista accanto al BPM, nella scheda Analisi, nei tag (TKEY) e nel file Rekordbox. Giusta in circa 3 brani su 4: nella scheda Correzioni si sceglie a mano.
- **Volume finale in LUFS** (scheda Export): tutti i brani alla stessa forza percepita, di base −14 LUFS (anche −12 e −10), misurata come nella norma EBU R128. Solo volume, senza limiter: il picco resta sotto −0,3 dB. «Solo picco a −0,3 dB» funziona come prima.
- **Copertina** dell'originale anche nei WAV esportati.
- **Aggiornamento in un clic**: il pulsante «⬆ Nuova versione» scarica il pacchetto giusto e lo apre (Windows: parte l'installer; Mac: la nuova app compare nel Finder).
- **Interfaccia in inglese**: si sceglie nella finestra **ⓘ Info** (Lingua / Language) e vale dal riavvio successivo.
- La barra del titolo mostra la versione e il pulsante **ⓘ Info** presenta BeatSync, con il link a GitHub.
- Corretto un difetto raro: sui Mac lenti l'apertura di una cartella poteva bloccarsi.

## Novità della 0.8

- **↶ Annulla** nella barra (annulla l'ultimo taglio) e **◐ Tema** chiaro/scuro (chiaro grigio
  stile Windows 98; la scelta resta in `impostazioni.json`).
- **«1» con l'AI** (`--ai`, casella nella scheda Griglia, spenta di default): modello
  Beat This! (JKU Linz, MIT) in ONNX, ricavato in compilazione dal checkpoint ufficiale
  (`scripts/esporta_modello_ai.py`). Sceglie solo la fase dell'«1» sui battiti
  dell'analisi classica; se è incerto (meno del 60% dei voti) non cambia niente.
  Offline, senza PyTorch; sui Mac da macOS 11. Disattivabile con `BEATSYNC_NO_AI=1`.

## Novità della 0.7.1

- **Seleziona e taglia** come in un editor audio, in tutte e due le viste: trascina
  sulla forma d'onda e premi **✂ Taglia** (o Canc). Dove i pezzi si uniscono c'è una
  dissolvenza di 8 ms, quindi niente clic. Dopo il taglio il brano viene rianalizzato.
  Ctrl+Z annulla l'ultimo taglio. I tagli restano nella memoria del brano.
- **Volume finale a −0,3 dB** (scheda Export, anche senza effetti) e **compressore**
  leggero negli effetti (2:1, ginocchio morbido, massimo 6 dB, picco invariato).
- Le impostazioni generali restano tra un avvio e l'altro: file `impostazioni.json` in
  `%LOCALAPPDATA%\BeatSync` (Windows) o `~/BeatSync` (Mac), cartella diversa con
  `BEATSYNC_CONFIG_DIR`.

## Novità della 0.7

- **Equalizzazione** a 5 bande (80 Hz, 250 Hz, 1 kHz, 3,5 kHz, 10 kHz, ±6 dB) nella
  scheda Effetti, accanto ad Ampiezza stereo e Calore. Ogni effetto ha la sua casella
  per abilitarlo, più l'interruttore generale «Effetti». Da riga di comando:
  `--fx --eq 0,2,0,-1,1`.
- **Finestra ridimensionabile**: con la finestra stretta la barra strumenti va a capo,
  così tutti i pulsanti restano a vista; la misura minima si calcola dal contenuto.
  Le impostazioni sono in cinque schede: Griglia, Correzioni, Effetti, Export, Analisi.
- **Memoria delle analisi**: riaprendo una cartella i brani già analizzati non vengono
  rianalizzati. Il file nascosto `.beatsync_memoria.json` nella cartella dei brani
  (o in `%LOCALAPPDATA%\BeatSync\memoria` se la cartella non è scrivibile) conserva
  analisi, correzioni manuali e impostazioni; vale solo finché il file audio non
  cambia. Si disattiva con `BEATSYNC_NO_MEMORY=1`.
- I test automatici girano su Linux, Windows e Mac, con prove della finestra a
  diverse misure.

## Novità della 0.6

- **Griglia per i software DJ**: tag «Serato BeatGrid» nel WAV e file
  `BeatSync_rekordbox.xml` (Rekordbox: Preferenze → Avanzate → rekordbox xml).
- **Griglia modificabile a mano**: trascina una linea della griglia nella vista
  Originale (con Maiusc sposti anche i battiti successivi); «Annulla» in Correzioni.
- **Più tempi nel brano**: i cambi di tempo voluti (almeno 6%, almeno 8 battute)
  diventano sezioni, ognuna a tempo fisso col suo BPM (`--one-tempo` per disattivare).
- **Formati**: WAV, AIFF, FLAC, MP3 320k, con i tag e la copertina dell'originale
  (`--format`).
- **Cambio di BPM**: con un BPM forzato lontano da quello del brano, la griglia si
  sistema al tempo naturale e poi il brano cambia velocità in modo uniforme,
  mantenendo l'intonazione o come un giradischi (`--vinyl`).
- **Apri cartella** con barra di avanzamento; **installer per Windows**; avviso
  delle nuove versioni (si disattiva con `BEATSYNC_NO_UPDATE=1`).
- **Test automatici** (`python -m pytest tests`) su brani sintetici: dal vivo,
  elettronica sincopata, cambio di tempo.

## Motore "Trasparente" ed effetti

- **Brani già a tempo fisso** (elettronica, brani suonati col click): BeatSync se
  ne accorge e non taglia niente. Ricampiona tutto il brano in una volta sola
  (al massimo ±1%: per un brano arrotondato al BPM intero sono 5–7 centesimi di semitono, che non si sentono).
- **Brani dal vivo che variano di poco** (entro ±3%): ricampionamento a velocità
  variabile, battuta per battuta, sempre senza tagli; l'intonazione segue la
  velocità di pochi centesimi di semitono. Gli «1» isolati fuori posto (fill che
  anticipano) non vengono inseguiti.
- **Motore Trasparente** (predefinito per i brani suonati dal vivo): copia il
  brano originale campione per campione e corregge il tempo con un piccolo taglio,
  o una piccola ripetizione, solo quando lo scarto dalla griglia supera 3 ms. Il
  taglio cade nella coda del suono, dove le due forme d'onda combaciano (ricerca
  entro ±6 ms), con un crossfade di 10 ms, e non salta né ripete mai un colpo. Se
  il taglio si sentirebbe viene rimandato al battito dopo. Prima di ogni «1» un
  eventuale secondo taglio, piccolo, lo riporta entro ~4 ms dalla griglia.
- **Ritmi sincopati**: se il rilevamento si aggancia per qualche battuta al
  contrattempo (cassa in 3+3+2, levare forti), il salto di fase viene corretto
  prima dello stretch.
- **✨ Effetti**: si attivano e disattivano con il pulsante nella barra, e si
  regolano nella scheda Effetti.
  - *Ampiezza stereo* (100–160%): mid/side sopra 150 Hz, con i bassi al
    centro e compatibile in mono.
  - *Calore* (0–100%): fino a +3 dB verso 120 Hz e fino a −2 dB sopra 8 kHz.
  - *Equalizzazione*: 5 bande, da −6 a +6 dB.

  Ogni effetto si abilita con la sua casella.

  Usano solo filtri a fase zero, senza distorsione. Il volume si abbassa da
  solo, in modo uniforme, se il risultato supererebbe 0 dB.
  Da riga di comando: `--fx --width 130 --warmth 40`.

## Come funziona

1. **Analisi** – trova i battiti, li sposta sull'attacco reale (precisione ~1 ms)
   e riconosce l'"1" di ogni battuta.
2. **Tempo di riferimento** – calcola la durata di ogni battuta e ne prende la
   **mediana**, così fill o battute rilevate male non la spostano. La media è
   disponibile come opzione. Il BPM viene arrotondato al valore intero più
   vicino (es. 123,96 → 124).
3. **Stretch omogeneo** – ogni battuta viene allungata o accorciata solo di
   quanto serve per arrivare alla durata di riferimento. Lo stretch usa
   un'unica mappa continua, senza tagli tra le battute, quindi niente click.
   Nei test lo stretch tipico è dell'1–3%.
4. **Allineamento** – il primo "1" cade esattamente su una battuta della
   griglia. Se prima c'è solo silenzio viene tagliato. Se c'è un'intro o un
   levare viene conservato e completato con silenzio fino a una battuta intera.
5. **Export** – WAV 24 bit con BPM nei tag (chunk ACID e ID3 TBPM) e un marker
   per ogni battuta.

Il programma segnala le battute che superano il limite (default ±4%) e i brani
il cui tempo deriva molto.

## Installazione sul PC

Serve Python 3.10 o superiore.

```bash
pip install -r requirements.txt
```

Strumenti consigliati:
- **ffmpeg**, per leggere MP3, FLAC, AIFF e M4A. Senza ffmpeg legge solo WAV.
  Su Windows: `winget install ffmpeg`. Su Mac: `brew install ffmpeg`.
- **Rubber Band**, opzionale, per uno stretch di qualità superiore. Se è
  installato viene usato in automatico, altrimenti c'è il motore WSOLA
  integrato. Su Mac: `brew install rubberband`. Su Windows: scarica la CLI da
  breakfastquay.com/rubberband e mettila nel PATH.

## Uso

Dalla cartella del progetto:

```bash
python -m beatsync brano.mp3                  # crea brano_sync.wav
python -m beatsync brano.mp3 --click          # + copia con metronomo per verificare
python -m beatsync brano.mp3 --mode beat      # allinea ogni battito (tutto quantizzato)
python -m beatsync cartella/ -o uscita/       # elabora una cartella intera
```

Accanto al WAV vengono salvati `_report.json` e `_battute.png`. Il grafico
mostra la durata di ogni battuta prima e dopo, e lo stretch applicato.

### Modalità
- `--mode bar` (default): allinea l'inizio di ogni battuta. Dentro la battuta
  resta il groove del batterista, ed è il risultato più naturale.
- `--mode beat`: allinea ogni battito. È più rigido, ma ogni colpo è sulla
  griglia.

### Correzioni manuali
- `--bpm 124`: forza il BPM finale.
- `--round 0.5` / `--round 0`: arrotonda a mezzo BPM, oppure non arrotondare.
- `--target mean`: usa la media delle battute invece della mediana.
- `--first-downbeat 12.48`: indica in secondi dove cade il primo "1" nel brano
  originale.
- `--downbeat-phase 2`: sposta l'"1" di N battiti.
- `--min-bpm` / `--max-bpm`: servono se il BPM viene letto doppio o dimezzato.
- `--intro pad|cut`: decide cosa fare con ciò che sta prima del primo "1".
- `--max-stretch 4`: soglia di avviso in %.
- `--bits 16|24|32`: formato del WAV.

## Risultati sui test

I test usano brani di batteria sintetici con tempo che oscilla di ±2 BPM e
imprecisioni umane di 6–9 ms. Nell'originale i colpi si allontanano dalla
griglia fino a 170–270 ms.

| | Downbeat dopo (max) | Battiti dopo, mode beat (max) |
|---|---|---|
| 124 BPM con levare | 1,8 ms | 2,8 ms |
| 92 BPM | 1,7 ms | – |
| 100 BPM | 2,8 ms | – |
| 174 BPM | 2,0 ms | – |

Per ripetere i test:

```bash
python tests/make_test_track.py prova.wav --bpm 124 --pickup
python tests/evaluate.py prova.wav
```

## Limiti del prototipo
- Il riconoscimento dell'"1" è euristico: usa la cassa e i cambi di armonia o
  timbro. Il report indica quanto è affidabile. Se sbaglia, correggi con
  `--first-downbeat`.
- Supporta un solo tempo per brano: i cambi di tempo voluti vengono segnalati,
  non gestiti.
- È stato verificato su batteria sintetica: va provato su brani veri.

## Prossimi passi
- Interfaccia grafica con forma d'onda e griglia da spostare a mano, come in
  VirtualDJ.
- Gestione di brani in più sezioni con tempi diversi.

## Compilazione automatica su GitHub

Ogni volta che il codice viene caricato su GitHub, GitHub Actions crea da solo:
- `BeatSync_Windows_Setup.exe` (installer: menu Start, disinstallazione) e
  `BeatSync_Windows.zip` (versione portatile), con ffmpeg incluso;
- `BeatSync_Mac_Intel.zip` e `BeatSync_Mac_AppleSilicon.zip` (BeatSync.app con
  ffmpeg incluso).

Si scaricano dalla scheda **Actions** del repository, aprendo l'ultima
esecuzione riuscita (sezione *Artifacts*). Creando un tag `v0.6`, `v0.7`…
i tre file vengono pubblicati anche nella scheda **Releases**.

## Licenza

GPL-3.0 - vedi il file [LICENSE](LICENSE).
