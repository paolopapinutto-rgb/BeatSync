## BeatSync

Scarica il pacchetto per il tuo sistema (qui sotto, sezione **Assets**):

- **BeatSync_Windows_Setup.exe** – Windows 10 e 11 (64 bit), installer (consigliato)
- **BeatSync_Windows.zip** – Windows 10 e 11 (64 bit), versione portatile
- **BeatSync_Mac_Intel.zip** – Mac con processore Intel (anche Hackintosh)
- **BeatSync_Mac_AppleSilicon.zip** – Mac con chip M1, M2, M3, M4…

Non serve installare niente: Python e ffmpeg sono già inclusi. Le istruzioni sono nel file LEGGIMI e nella guida PDF dentro ogni pacchetto; la guida si può scaricare anche da sola: **BeatSync_Guida.pdf**.

> **Attenzione – per passare alla 0.9.7 scarica il pacchetto completo**: **BeatSync_Windows_Setup.exe** su Windows (installalo sopra la versione che hai), oppure lo zip per il tuo Mac. L'aggiornamento automatico dalla 0.9.6 (soprattutto dalle versioni di prova) non propone la 0.9.7. Dalla 0.9.7 in poi gli aggiornamenti leggeri tornano a funzionare.

### Novità della 0.9.13
- **Hot cue e loop importati**: aprendo un brano che in BeatSync non ha ancora cue, BeatSync prende quelli che ci hai già messo in **Traktor** (collection.nml, trovata da sola), **VirtualDJ** (database.xml, anche quello sul disco del brano), **rekordbox** (il file XML esportato con File → Esporta la collezione in formato xml) o nei **tag Serato dentro il file** (li scrivono anche VirtualDJ ed Engine). Il registro dice da dove arrivano.
- **Opzioni in Informazioni → Impostazioni → Importa hot cue e loop**: fonti da spuntare, ordine con ▲▼ (vince la prima che ha cue per quel brano), «Scegli…» per indicare un file diverso, stato «trovato / non trovato», e «Non importare niente».
- **Loop**: si vedono sulla forma d'onda come fascia colorata con «↻» e il nome; nel file esportato finiscono sugli stessi colpi anche se il tempo è cambiato, e vengono scritti nei tag Serato (letti anche da VirtualDJ), nell'XML per rekordbox e nell'NML per Traktor. Come in Traktor e rekordbox un loop occupa uno degli 8 posti dei hot cue.
- Guida PDF aggiornata.

### Novità della 0.9.12
- **Uscita audio a scelta**: in Informazioni → Impostazioni scegli su quale scheda suona BeatSync (di base quella predefinita del sistema).
- **Scheda occupata**: se un altro programma tiene la scheda tutta per sé (per esempio Traktor con driver ASIO o WASAPI esclusivo), invece di non suonare BeatSync lo dice chiaramente e con **«Cambia uscita»** porta alla scelta dell'uscita.
- **Avviso mentre prepara l'ascolto**: la scritta «⏳ PREPARO L'ASCOLTO…» lampeggia, grande, sopra la forma d'onda finché l'audio non parte.
- **Play più pronto**: l'audio preparato passa subito al processo dell'ascolto, invece che al momento del play.
- Guida PDF aggiornata.

### Novità della 0.9.11
- **L'audio suona in un processo separato**, che fa solo quello: l'analisi dei brani, la preparazione dell'A/B, la forma d'onda e il resto del programma non possono più interromperlo, quindi niente più gracchi o inciampi. Play, salti, A/B e metronomo funzionano come prima. All'avvio il registro scrive «Ascolto in un processo separato: niente gracchi».
- Se il processo audio non dovesse partire, BeatSync suona come prima e lo scrive nel registro con il motivo.
- Consigliato installare il pacchetto completo (Setup o zip) almeno una volta: con l'aggiornamento leggero su una base vecchia funziona lo stesso, ma la base nuova è stata provata apposta per il processo audio.
- Guida PDF aggiornata.

### Novità della 0.9.10
- **Niente gracchi durante l'ascolto**: mentre suona, la forma d'onda e la panoramica restano disegnate e si muove solo la linea dell'ascolto (prima si ridisegnava tutto 25 volte al secondo e l'audio restava senza dati). Il buffer della scheda audio passa a 0,25 s.
- **Cartelle in Informazioni → Impostazioni**: *Apri brani parte da* (la cartella da cui partire a ogni avvio; senza, si riparte dall'ultima usata, e finché il programma resta aperto vale sempre l'ultima) e *Salva i brani esportati in* (senza, accanto al brano originale). Con una cartella di destinazione «Esporta» la propone e «Esporta tutti» salva lì senza chiedere.
- Nel registro una riga dice da quale cartella parte «Apri brani».
- Guida PDF aggiornata.

### Novità della 0.9.9
- **Finestra Informazioni** (pulsante «ⓘ Informazioni» in alto a destra, al posto di Info, Tema e Finestra classica), come in AudioOptimizer. Scheda *Informazioni*: versione, **Apri la guida (PDF)**, «Cerca aggiornamenti», pagina su GitHub, i programmi con cui è fatto BeatSync e la licenza. Scheda *Impostazioni*: tema scuro o chiaro, finestra Nuova o Classica. La guida arriva anche con l'aggiornamento leggero, così si apre sempre quella della versione installata.
- **Build di prova a scelta**: in Informazioni → Impostazioni la casella **«Ricevi le build di prova»** (spenta di base). Accesa, «Cerca aggiornamenti» propone anche le versioni di prova, con l'aggiornamento leggero. Le versioni di prova ora vedono anche la versione normale quando esce.
- **Griglia più precisa sui brani suonati a mano**: i battiti che l'AI metteva a più di 35 ms dal colpo vengono agganciati con un secondo passaggio. Su «Love of the Common People» (Paul Young) i «1» entro 5 ms dal colpo passano dal 75% al 98%, su «In Zaire» (Johnny Wakelin) dal 67% all'89%; sugli altri brani di prova restano uguali o migliorano. Per i brani già analizzati: tasto destro sul brano → **Rianalizza**.
- **Ascolto senza gracchi**: la scheda audio lavora con un buffer più ampio (0,15 s, la linea di ascolto ne tiene conto), l'audio entra con una dissolvenza di 10 ms e i salti nella forma d'onda sono una breve dissolvenza incrociata. L'altra versione per l'A/B si prepara un secondo dopo l'avvio, così il play parte pulito.
- **«Apri brani» ricorda l'ultima cartella**, e così «Apri cartella» e la cartella di destinazione di «Esporta tutti».
- **Logo di avvio nuovo**: dalla versione 1.0 BeatSync si chiamerà **Quadra-BeatGrid**. Il logo di avvio lo annuncia già.
- Guida PDF aggiornata.

### Novità della 0.9.8
- **Griglia dell'AI corretta sui battiti doppi**: in alcuni tratti l'AI mette due battiti attaccati (il battito e un altro 80 ms prima). Nella 0.9.7 questo creava finti cambi di tempo (es. 92 → 140 → 118 BPM) e stretch fino al 20–38%. Ora il battito in più viene tolto prima di agganciare i battiti ai colpi, seguendo la griglia che viene da prima del tratto. Provato su Deborah Haslam «Let Me Trouble» (ora 92 BPM unico, stretch entro ±1,2%) e Gaznevada «Special Agent Man» (100 BPM unico, entro ±2%).
- Le analisi fatte con la 0.9.7 vengono rifatte da sole alla prima apertura (le correzioni a mano su quei brani vanno rifatte).
- Guida PDF: avviso sui file NML/XML da importare in Traktor, Rekordbox ed Engine DJ, e nota su «Per battuta» nei programmi DJ.

### Novità della 0.9.7
- **La griglia la mette l'AI**: con «Griglia con l'AI» (scheda Griglia, acceso di base) battiti e «1» sono quelli trovati dal modello Beat This!, e ogni battito viene **agganciato all'attacco del colpo** (l'AI lavora a passi di 20 ms; agganciati, cadono sul colpo entro pochi millisecondi). Sui brani suonati a mano funziona molto meglio: per esempio l'intro di «Spank» (Jimmy Bo Horne) non finisce più sui levare. L'«1» lo decide l'AI a maggioranza su tutto il brano; se l'AI è incerta resta quello dell'analisi classica.
- **Tratti irregolari dell'AI rifatti**: dove l'AI conta un battito in più o legge un rullo di tamburi come battiti, il tratto viene rifatto regolare tra il battito giusto prima e quello dopo. Il registro dice quanti.
- **Fissa o elastica, come prima**: se i battiti stanno su una linea dritta il brano viene solo ricampionato (già a tempo fisso), altrimenti la griglia segue il batterista battuta per battuta.
- **Analisi classica di riserva**: spegnendo «Griglia con l'AI», o dove l'AI non c'è (Mac con macOS più vecchio di 11), resta l'analisi di prima, con l'intro misurata col tempo della musica e il controllo del «tempo fisso» su tutti i battiti.
- **Forma d'onda a tre colori** nella finestra nuova: acuti (grigio), medi (blu) e bassi (arancio). L'attacco del battito si vede come un bordo netto e la nota del basso, che arriva dopo, non inganna più.
- **Finestra nuova più ordinata**: BPM, tonalità e metronomo allineati; **icona di BeatSync** (la Q quadrata) nella barra del titolo.
- Le analisi salvate vengono rifatte da sole alla prima apertura.
- Guida PDF aggiornata.

### Novità della 0.9.6
- **Finestra nuova**, più ordinata, con la stessa grafica di AudioOptimizer (tema scuro o chiaro con l'arancio di BeatSync): lista dei brani con il semaforo a sinistra, forma d'onda al centro, cinque schede a pastiglie a destra con interruttori al posto delle caselle. È quella che si apre; **«Finestra classica»** (in alto a destra) riapre BeatSync con la finestra di prima, e da lì Info → «Prova la finestra nuova» torna alla nuova. I brani si aprono anche **trascinandoli** nella finestra.
- **Aggiornamenti leggeri**: dalla 0.9.6 le versioni nuove si scaricano in **pochi KB** (solo il programma, non Python e le librerie). BeatSync controlla il file scaricato, si riapre da solo e tiene da parte la versione di prima; se quella nuova non partisse, riparte con quella interna. In Info c'è «Cerca aggiornamenti». La 0.9.6 va scaricata intera una volta sola (è più grande per via della nuova grafica).
- **Tempo giusto anche tra due misure**: un battito che cade a metà tra due «frame» dell'analisi (es. 116 BPM) non perde più contro i due terzi del tempo (77 BPM). Le analisi salvate prima vengono rifatte da sole.
- **AI più veloce**: lavora insieme all'analisi classica e alla tonalità, e si ferma quando l'analisi classica è già sicura (pallino verde). Il registro dice quanto dura ogni fase e scrive «Battiti confermati dall'AI» solo quando l'AI è davvero d'accordo (altrimenti avvisa e il pallino diventa giallo).
- **«1» con l'AI più prudente**: se l'«1» trovato dall'analisi classica è sicuro, l'AI lo cambia solo se è d'accordo con sé stessa almeno all'80%; altrimenti resta quello classico e il registro invita a controllare.
- **A/B senza interruzioni**: mentre ascolti si prepara l'altra versione, e A/B (anche B o Tab) passa da Originale a Sincronizzato senza buchi nell'audio.
- **Correzioni durante l'ascolto**: spostare battiti o l'«1» e cambiare gli effetti non ferma più la musica; il metronomo cambia al volo e l'audio nuovo arriva appena pronto, nello stesso punto.
- Mac Intel: serve macOS 11 (Big Sur) o più recente, per la nuova grafica.
- Guida PDF aggiornata.

### Novità della 0.9.5
- **Battiti con l'AI** (scheda Griglia, acceso di base): il modello grande di Beat This! (Università di Linz) controlla i battiti trovati e **corregge da solo i tratti fuori tempo**, tipici degli intro lenti o poco ritmati. Dove l'analisi normale e l'AI sono d'accordo restano i battiti normali, agganciati al colpo al millisecondo. Il registro dice quanti tratti ha corretto. L'analisi richiede qualche decina di secondi in più; l'app è più grande per via del modello.
- **Griglia fluida** con «Solo griglia elastica»: la griglia segue una curva di tempo liscia invece dei singoli battiti, così nei programmi DJ in sync il **pitch non salta più** da un battito all'altro (sui brani di prova lo sbalzo è sceso da circa il 3% a meno dello 0,2%). I battiti spostati a mano restano esatti.
- **Marcatori ogni battuta / ogni battito** per la griglia elastica (Engine DJ, Traktor Pro 4, rekordbox).
- **Controllo dei battiti**: niente battiti doppi né buchi nella griglia.
- **Prima battuta qui** (tasto destro sulla forma d'onda, vista Originale): il colpo scelto diventa la battuta 1; quello che c'è prima resta nel file come intro e non conta come battute (lo toglie solo «Intro: taglia», se lo scegli tu). Torna indietro con «Conta le battute dall'inizio».
- **Rianalizza** (tasto destro su un brano della lista): analisi da capo con le impostazioni attuali.
- **Registro più onesto**: trascinando un battito, il registro dice di quanto si è spostato davvero e quale battito vicino l'ha fermato (prima scriveva lo spostamento chiesto anche se la linea restava ferma).
- Guida PDF aggiornata.

### Novità della 0.9.4
- **Solo griglia elastica** (scheda Griglia, in alto): il brano **non viene modificato**. BeatSync salva una copia identica bit per bit dell'originale («nome_griglia», stesso formato) e una griglia che **segue il tempo battuta per battuta**, anche quando ondeggia (batteria suonata, disco, funk). I comandi che servono a cambiare l'audio si spengono da soli e si riaccendono togliendo la modalità.
  - **Engine DJ** (con «Griglia in Engine DJ (BETA)»): un marcatore su ogni «1»; aggiungi la copia a Engine DJ, lasciala analizzare, chiudi Engine DJ e premi **Aggiorna**.
  - **Traktor Pro 4** (con «Griglia e cue per i software DJ»): BeatSync_traktor.nml con le griglie flessibili di Traktor 4 e gli hot cue.
  - **rekordbox**: BeatSync_rekordbox.xml con un punto di tempo su ogni «1» e gli hot cue.
  - Serato non ancora.
- **Slider arancio** nel tema scuro (prima il cursore si confondeva con la barra); da spenti diventano grigi.
- **Tema scuro**: i comandi spenti si vedono scuri e grigi (prima pallini bianchi e menu che sembravano accesi).
- Corretto un blocco della finestra che poteva capitare ridisegnando a metà analisi (soprattutto sui Mac lenti).

### Novità della 0.9.3
- **Griglia e cue in tutti i formati**: griglia e hot cue vengono scritti dentro il file esportato anche in **MP3, AIFF e FLAC** (prima solo nel WAV). Li leggono Serato DJ e VirtualDJ (che prende i cue dai dati Serato).
- **Traktor**: accanto ai brani esportati c'è il nuovo file **BeatSync_traktor.nml** con BPM, griglia e hot cue. In Traktor: tasto destro su *Track Collection* → *Import another Collection* → scegli il file.
- La casella nella scheda Export si chiama ora **«Griglia e cue per i software DJ»** (Serato, VirtualDJ, Rekordbox, Traktor).
- Guida PDF aggiornata, con un capitolo sulle novità delle ultime versioni.

### Novità della 0.9.2
- **Griglia in Engine DJ (BETA)**: torna la scrittura della griglia direttamente nel database di Engine DJ (Denon, Engine Prime), ora su Windows e Mac. È **spenta di base**: si accende nella scheda Export, con un avviso. Prima di usarla fai una copia della cartella «Engine Library», chiudi Engine DJ e prova con un brano solo. BeatSync fa comunque una copia di sicurezza del database e non scrive se Engine DJ è aperto. Il modo sicuro resta l'import da BeatSync_rekordbox.xml.

### Novità della 0.9.1
- **Griglia giusta anche verso la fine**: nei brani quasi a tempo fisso in cui il tempo scivola piano in un tratto (per esempio verso la fine), BeatSync non li tratta più come «già a tempo» e li sincronizza battuta per battuta, così i colpi restano sulle linee fino all'ultimo.
- **Linee della griglia sempre visibili**: sono disegnate sopra la forma d'onda e non vengono più coperte dove l'onda è alta.
- **Cue sulla griglia**: un cue nuovo o spostato cade esattamente su una linea della griglia, anche nel file esportato per Serato e Rekordbox (prima poteva finire tra due linee).
- **Cue trascinabili**: prendi un cue con il mouse (linea o bandierina) e trascinalo; quando lo lasci si aggancia alla linea più vicina. Con **Alt** premuto resta esattamente dove lo lasci. Un clic sulla bandierina porta l'ascolto sul cue.
- **Clic durante l'ascolto**: la riproduzione salta subito nel punto cliccato, senza fermarsi. Per spostare una linea della griglia bisogna trascinarla, un clic semplice sposta l'ascolto.
- **Play più rapido**: l'audio pronto resta in memoria, quindi ripartire, cambiare vista (A/B) e saltare sono immediati.
- **Metronomo regolabile**: il clic si sente sopra la musica, con il suo volume da 0 a 200% (accanto al BPM, in alto a destra; resta ricordato). Accenderlo, spegnerlo o cambiarne il volume non interrompe l'ascolto.
- **LED del battito** accanto al BPM: lampeggia a ogni battito che si sente, rosso sul «1» e verde sugli altri.
- **Logo di avvio** «BeatSync by AudioLab» mentre il programma si carica.

### Novità della 0.9
- **Barra più ordinata**: i pulsanti dello stesso gruppo (Originale | Sincronizzato, Taglia | Annulla, zoom…) restano sempre sulla stessa riga, hanno tutti la stessa altezza e sono larghi quanto il loro testo.
- **Semaforo** accanto a ogni brano: verde = analisi sicura, giallo = da controllare, rosso = quasi certamente da correggere. I motivi sono nella scheda Analisi; le correzioni fatte a mano contano come sicure.
- **Ascolto A/B**: durante l'ascolto **⇄ A/B** (o i tasti B e Tab) passa da Originale a Sincronizzato e l'ascolto continua dallo stesso punto del brano.
- **Hot cue a mano**: **◆ Cue** o i tasti **1–8** mettono un cue nel punto in cui stai ascoltando, sul battito più vicino. Fino a 8 cue, ognuno col suo colore; tasto destro su un cue per cambiare colore, andarci o rimuoverlo. Seguono i tagli, restano ricordati e vanno nell'export: nel WAV per Serato e nel file Rekordbox (hot cue A–H con colore; Engine DJ li prende importando quel file).
- **Tonalità** in notazione Camelot (es. 8A = La minore), trovata all'analisi: nella lista accanto al BPM, nella scheda Analisi, nei tag (TKEY) e nel file Rekordbox. Giusta in circa 3 brani su 4: nella scheda Correzioni si sceglie a mano.
- **Volume finale in LUFS** (scheda Export): tutti i brani alla stessa forza percepita, di base −14 LUFS (anche −12 e −10), misurata come nella norma EBU R128. Solo volume, senza limiter: il picco resta sotto −0,3 dB. «Solo picco a −0,3 dB» funziona come prima.
- **Copertina** dell'originale anche nei WAV esportati.
- **Aggiornamento in un clic**: il pulsante «⬆ Nuova versione» scarica il pacchetto giusto e lo apre (Windows: parte l'installer; Mac: la nuova app compare nel Finder).
- **Interfaccia in inglese**: si sceglie nella finestra **ⓘ Info** (Lingua / Language) e vale dal riavvio successivo.
- La barra del titolo mostra la versione e il pulsante **ⓘ Info** presenta BeatSync, con il link a GitHub.
- Corretto un difetto raro: sui Mac lenti l'apertura di una cartella poteva bloccarsi.

### Novità della 0.8.1
- La barra del titolo mostra la versione: «BeatSync 0.8.1 – Griglia e Sincronizzazione».
- Nuovo pulsante **ⓘ Info** nella barra in alto: cos'è BeatSync, il link alla pagina GitHub (codice, aggiornamenti e guida) e i crediti.
- **Suono più fedele**: i brani già a tempo fisso vengono ricampionati fino all'1% (prima solo fino allo 0,3%) e i brani suonati dal vivo che variano di poco (entro il 3%) vengono ricampionati a velocità variabile, battuta per battuta. In entrambi i casi niente tagli né dissolvenze; l'intonazione si sposta di pochi centesimi di semitono, che non si sentono. Le cuciture restano solo per i brani che variano di più.

### Novità della 0.8
- **↶ Annulla** nella barra in alto, accanto a ✂ Taglia: annulla l'ultimo taglio (si attiva solo quando c'è un taglio).
- **◐ Tema**: passa dal tema scuro a quello chiaro, grigio come Windows 98 (pulsanti in rilievo, campi bianchi), al volo; la scelta resta.
- **«1» con l'AI** (scheda Griglia, spento di default): l'«1» di ogni battuta lo sceglie il modello Beat This! (Università di Linz, licenza MIT). Trova l'«1» giusto anche nei brani che iniziano con un levare. Gira tutto sul computer, senza internet; i battiti restano quelli dell'analisi normale. Sui Mac serve macOS 11 o più recente.

### Novità della 0.7.1
- **Seleziona e taglia**, come in un editor audio: trascina sulla forma d'onda per selezionare un tratto (per esempio l'inizio) e premi **✂ Taglia** nella barra in alto, oppure Canc. Maiusc+clic allunga la selezione, Esc la toglie.
- Dove i due pezzi si uniscono c'è una dissolvenza brevissima, quindi non si sente nessun clic. Dopo il taglio il brano viene rianalizzato da solo.
- **Ctrl+Z** annulla l'ultimo taglio; nella scheda Correzioni c'è anche «Annulla tutti». Il file originale non viene mai modificato e i tagli restano ricordati quando riapri il brano.
- **Volume finale a −0,3 dB** (scheda Export): il brano viene alzato o abbassato tutto allo stesso modo finché il picco è a −0,3 dB, anche con gli effetti spenti.
- **Compressore** leggero negli effetti, con la sua casella: al massimo 6 dB sui colpi più forti, attacco e rilascio morbidi, il picco resta dov'era.
- Le impostazioni generali (formato, bit, modalità, limite, effetti…) restano anche chiudendo BeatSync: un brano mai aperto prima parte da quelle usate l'ultima volta.

### Novità della 0.7
- **Equalizzazione** a 5 bande (Bassi 80 Hz, Medio-bassi 250 Hz, Medi 1 kHz, Medio-alti 3,5 kHz, Alti 10 kHz, da −6 a +6 dB) nella scheda Effetti.
- Ampiezza stereo, Calore ed Equalizzazione hanno ognuno la sua casella per abilitarli; «Effetti» li accende e spegne tutti insieme.
- **Finestra ridimensionabile**: se è stretta i pulsanti vanno a capo, così resta tutto a vista. Le impostazioni sono divise in cinque schede più corte: Griglia, Correzioni, Effetti, Export, Analisi.
- **Memoria delle analisi**: riaprendo una cartella i brani già analizzati non vengono rianalizzati, e tornano le correzioni a mano e le impostazioni di ogni brano. Se un file cambia viene rianalizzato da solo.
- Senza effetti il risultato è identico a quello della 0.6.

### Novità della 0.6
- Ascolto: il suono resta allineato alla linea di avanzamento (nuovo motore audio, che tiene conto della latenza della scheda).
- Barra spaziatrice: play/pausa sempre, anche dopo aver cliccato un pulsante; la pausa riparte dal punto in cui si era fermata.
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
