## BeatSync

Scarica il pacchetto per il tuo sistema (qui sotto, sezione **Assets**):

- **BeatSync_Windows_Setup.exe** – Windows 10 e 11 (64 bit), installer (consigliato)
- **BeatSync_Windows.zip** – Windows 10 e 11 (64 bit), versione portatile
- **BeatSync_Mac_Intel.zip** – Mac con processore Intel (anche Hackintosh)
- **BeatSync_Mac_AppleSilicon.zip** – Mac con chip M1, M2, M3, M4…

Non serve installare niente: Python e ffmpeg sono già inclusi. Le istruzioni sono nel file LEGGIMI e nella guida PDF dentro ogni pacchetto; la guida si può scaricare anche da sola: **BeatSync_Guida.pdf**.

### Novità della 0.6.1
- Ascolto: il suono non è più in ritardo rispetto alla linea di avanzamento (nuovo motore audio, che tiene conto della latenza della scheda).
- Barra spaziatrice: play/pausa sempre, anche dopo aver cliccato un pulsante; la pausa riparte dal punto in cui si era fermata.

### Novità della 0.6
- Griglia pronta per i software DJ: Serato la legge dal WAV, Rekordbox dal file BeatSync_rekordbox.xml (con memory cue sul primo «1»).
- Griglia modificabile a mano: trascina un battito sulla forma d'onda (con Maiusc anche i successivi).
- Brani con più tempi: ogni sezione viene messa a tempo fisso col suo BPM.
- Esportazione anche in AIFF, FLAC e MP3, con titolo, artista, album e copertina dell'originale.
- BPM diverso da quello del brano: cambio di velocità con intonazione invariata o come un giradischi.
- «Apri cartella» e barra di avanzamento per elaborare tanti brani.
- Windows: installer, avvio più rapido (niente più scompattamento a ogni apertura), avviso quando esce una nuova versione.
- Test automatici su brani di prova a ogni modifica.

### Novità della 0.5.1
- Mac: l'app ora si apre anche sui Mac Intel e sugli Hackintosh con macOS precedenti al 14 (prima si chiudeva subito). Versione minima: macOS 10.13 su Intel, macOS 12.3 su Apple Silicon.

### Novità della 0.5
- Lo stretch non "saltella" più: i salti di fase sui ritmi sincopati vengono corretti prima di creare la griglia.
- I brani già a tempo fisso vengono solo ricampionati, senza nessun taglio.
- Motore a tagli più pulito: interviene solo oltre 3 ms di scarto e non salta né ripete mai un colpo.
- Guida PDF aggiornata (Windows, Mac, compilazione).
