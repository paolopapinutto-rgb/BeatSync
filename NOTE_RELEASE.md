## BeatSync

Scarica il pacchetto per il tuo sistema (qui sotto, sezione **Assets**):

- **BeatSync_Windows.zip** – Windows 10 e 11 (64 bit)
- **BeatSync_Mac_Intel.zip** – Mac con processore Intel (anche Hackintosh)
- **BeatSync_Mac_AppleSilicon.zip** – Mac con chip M1, M2, M3, M4…

Non serve installare niente: Python e ffmpeg sono già inclusi. Le istruzioni sono nel file LEGGIMI e nella guida PDF dentro ogni pacchetto.

### Novità della 0.5.1
- Mac: l'app ora si apre anche sui Mac Intel e sugli Hackintosh con macOS precedenti al 14 (prima si chiudeva subito). Versione minima: macOS 10.13 su Intel, macOS 12.3 su Apple Silicon.

### Novità della 0.5
- Lo stretch non "saltella" più: i salti di fase sui ritmi sincopati vengono corretti prima di creare la griglia.
- I brani già a tempo fisso vengono solo ricampionati, senza nessun taglio.
- Motore a tagli più pulito: interviene solo oltre 3 ms di scarto e non salta né ripete mai un colpo.
- Guida PDF aggiornata (Windows, Mac, compilazione).
