"""Genera docs/BeatSync_Guida.pdf (versione 0.9.13). Uso: python docs/crea_guida.py docs/BeatSync_Guida.pdf  (richiede reportlab)."""
import sys
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

D = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("S", D + "DejaVuSans.ttf"))
pdfmetrics.registerFont(TTFont("SB", D + "DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("SI", D + "DejaVuSans-Oblique.ttf"))
pdfmetrics.registerFont(TTFont("M", D + "DejaVuSansMono.ttf"))
from reportlab.pdfbase.pdfmetrics import registerFontFamily
registerFontFamily("S", normal="S", bold="SB", italic="SI", boldItalic="SB")

ACC = colors.HexColor("#E8741C")      # arancione BeatSync
INK = colors.HexColor("#1F2328")
GREY = colors.HexColor("#5B6470")
PALE = colors.HexColor("#F4F5F7")
NOTE = colors.HexColor("#FFF4E8")

body = ParagraphStyle("body", fontName="S", fontSize=10, leading=14.5, textColor=INK,
                      spaceAfter=6, alignment=TA_LEFT)
small = ParagraphStyle("small", parent=body, fontSize=9, leading=12.5, spaceAfter=0)
cell = ParagraphStyle("cell", parent=small)
cellb = ParagraphStyle("cellb", parent=small, fontName="SB")
h1 = ParagraphStyle("h1", fontName="SB", fontSize=26, leading=30, textColor=INK, spaceAfter=4)
sub = ParagraphStyle("sub", fontName="S", fontSize=12.5, leading=17, textColor=GREY, spaceAfter=14)
h2 = ParagraphStyle("h2", fontName="SB", fontSize=15, leading=19, textColor=INK,
                    spaceBefore=16, spaceAfter=8, keepWithNext=1)
h3 = ParagraphStyle("h3", fontName="SB", fontSize=11.5, leading=15, textColor=ACC,
                    spaceBefore=8, spaceAfter=4, keepWithNext=1)
code = ParagraphStyle("code", fontName="M", fontSize=9, leading=12.5, textColor=INK,
                      backColor=PALE, borderPadding=(5, 6, 5, 6), spaceBefore=4, spaceAfter=10,
                      leftIndent=6)
stepn = ParagraphStyle("stepn", fontName="SB", fontSize=13, leading=16, textColor=colors.white,
                       alignment=1)
stept = ParagraphStyle("stept", parent=body, fontName="SB", spaceAfter=2)
stepd = ParagraphStyle("stepd", parent=body, spaceAfter=0)

W = A4[0] - 40 * mm


def P(t, st=body):
    return Paragraph(t, st)


def table(rows, widths, header=True):
    data = [[P(c, cellb if (header and i == 0) else cell) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * W for w in widths], repeatRows=1 if header else 0)
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
          ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
          ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#D8DCE1"))]
    if header:
        st += [("BACKGROUND", (0, 0), (-1, 0), PALE), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK)]
    t.setStyle(TableStyle(st))
    return t


def steps(items):
    out = []
    for i, (title, text) in enumerate(items, 1):
        n = Table([[P(str(i), stepn)]], colWidths=[8 * mm], rowHeights=[8 * mm])
        n.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), ACC),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("ROUNDEDCORNERS", [4, 4, 4, 4])]))
        t = Table([[n, [P(title, stept), P(text, stepd)]]], colWidths=[12 * mm, W - 12 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
        out.append(t)
    return out


def note(t):
    x = Table([[P(t, small)]], colWidths=[W])
    x.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NOTE),
                           ("LINEBEFORE", (0, 0), (0, -1), 3, ACC),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return [Spacer(1, 4), x, Spacer(1, 8)]


def footer(c, d):
    c.saveState()
    c.setFont("S", 8)
    c.setFillColor(GREY)
    c.drawString(20 * mm, 12 * mm, "BeatSync 0.9.13 – Guida all'uso")
    c.drawRightString(A4[0] - 20 * mm, 12 * mm, str(d.page))
    c.setStrokeColor(ACC)
    c.setLineWidth(2)
    c.line(20 * mm, A4[1] - 14 * mm, 40 * mm, A4[1] - 14 * mm)
    c.restoreState()


s = []
s += [P("BeatSync", h1),
      P("Guida all'uso: mettere un brano a tempo fisso e salvarlo perfettamente "
        "sincronizzato per qualsiasi software audio. Versione 0.9.13, per Windows e Mac.", sub)]
s += [P("BeatSync trova i battiti di un brano e capisce dove cade l'«1» di ogni battuta. Poi "
        "porta tutte le battute alla stessa durata. Il risultato è un file WAV a BPM costante, "
        "con il primo «1» esattamente su una battuta della griglia: lo apri in Ableton, FL Studio, "
        "Logic, Cubase, Reaper, Rekordbox, Serato o VirtualDJ ed è già a tempo dall'inizio alla fine."),
      P("Se il brano è già a tempo fisso (quasi tutta la musica elettronica) BeatSync se ne accorge "
        "e non taglia niente: lo adatta al BPM con un unico ricampionamento che non si sente. Se il "
        "brano è suonato dal vivo ma il tempo varia di poco (entro il 3%), lo ricampiona a velocità "
        "variabile, battuta per battuta, sempre senza tagli. Solo se varia di più corregge il tempo "
        "con piccoli tagli nascosti nelle code dei suoni.")]
s += [P("In breve", h2),
      table([["", ""],
             ["Cosa ti serve", "Windows 10 o 11 a 64 bit, oppure un Mac (Intel o Apple Silicon). "
                               "Non serve installare Python né ffmpeg: sono già dentro il programma."],
             ["Windows", "installa con <b>BeatSync_Windows_Setup.exe</b>, oppure estrai la versione portatile "
                         "<b>BeatSync_Windows.zip</b> e fai doppio clic su <b>BeatSync.exe</b>"],
             ["Mac", "estrai lo zip giusto per il tuo Mac e trascina <b>BeatSync.app</b> in Applicazioni"],
             ["Formati letti", "WAV, AIFF, MP3, FLAC, M4A, OGG e altri"],
             ["Risultato", "<b>nomebrano_sync.wav</b> (oppure AIFF, FLAC, MP3) nella cartella dell'originale, "
                           "con griglia e cue già pronti per Serato, Rekordbox, Traktor e VirtualDJ"]],
            [0.24, 0.76], header=False)]
s += [P("Novità delle ultime versioni", h2),
      table([["Versione", "Cosa cambia"],
             ["0.9.13", "<b>Hot cue e loop importati</b> da Traktor, VirtualDJ, rekordbox (XML esportato) e dai "
                        "tag Serato nel file, quando apri un brano; le fonti, il loro ordine e i file si scelgono in "
                        "Informazioni → Impostazioni. I <b>loop</b> si vedono come fasce colorate e nel file "
                        "esportato finiscono sugli stessi colpi, scritti per Serato, rekordbox e Traktor."],
             ["0.9.12", "<b>Uscita audio</b> a scelta in Informazioni → Impostazioni. Se la scheda è occupata "
                        "da un altro programma (Traktor con driver ASIO o WASAPI esclusivo) un messaggio lo dice "
                        "e il pulsante «Cambia uscita» porta alla scelta. Mentre l'audio si prepara, la scritta "
                        "<b>«PREPARO L'ASCOLTO»</b> lampeggia sopra la forma d'onda; l'audio pronto passa subito "
                        "al processo dell'ascolto, così il play parte prima."],
             ["0.9.11", "<b>L'audio suona in un processo separato</b>: niente lo interrompe, qualsiasi cosa "
                        "stia facendo il programma (analisi, A/B, forma d'onda). Il registro all'avvio dice "
                        "«Ascolto in un processo separato»."],
             ["0.9.10", "<b>Niente gracchi durante l'ascolto</b>: la forma d'onda resta disegnata e si muove "
                        "solo la linea dell'ascolto. In Informazioni → Impostazioni le <b>cartelle</b>: da dove "
                        "parte «Apri brani» e dove salvare i brani esportati («Esporta tutti» salva lì senza "
                        "chiedere)."],
             ["0.9.9", "<b>Finestra Informazioni</b> (in alto a destra) con la guida PDF, «Cerca aggiornamenti», "
                       "GitHub e i programmi usati; tema e finestra classica nella scheda Impostazioni. <b>Build di "
                       "prova</b> a scelta (casella «Ricevi le build di prova»). <b>Griglia più precisa</b>: un secondo "
                       "aggancio porta sul colpo i battiti che l'AI metteva lontani (sui brani suonati a mano i «1» "
                       "cadono quasi tutti entro 5 ms). <b>Ascolto senza gracchi</b> all'avvio e nei salti. «Apri brani» "
                       "<b>ricorda l'ultima cartella</b>. Logo di avvio del nome nuovo: dalla 1.0 BeatSync si chiamerà "
                       "<b>Quadra-BeatGrid</b>."],
             ["0.9.8", "Griglia dell'AI senza <b>battiti doppi</b>: niente più finti cambi di tempo nei tratti in "
                       "cui l'AI metteva due battiti attaccati."],
             ["0.9.7", "<b>La griglia la mette l'AI</b>: battiti e «1» trovati da Beat This!, ogni battito agganciato "
                       "all'attacco del colpo; i tratti irregolari dell'AI vengono rifatti regolari. Sui brani suonati a "
                       "mano funziona molto meglio. <b>Forma d'onda a tre colori</b> (acuti, medi, bassi), BPM, tonalità "
                       "e metronomo allineati, icona di BeatSync nella barra del titolo."],
             ["0.9.6", "<b>Finestra nuova</b> più ordinata, con la grafica di AudioOptimizer: è quella che si apre "
                       "(la vecchia resta con «Finestra classica», capitolo 2). <b>Aggiornamenti leggeri</b>: le versioni "
                       "nuove si scaricano in pochi KB e BeatSync si riapre da solo. <b>Tempo giusto</b> anche quando il "
                       "battito cade tra due misure (es. 116 BPM letti come 77). <b>AI più veloce</b>: lavora insieme al "
                       "resto e si salta quando l'analisi è già sicura; i tempi di ogni fase nel registro. <b>«1» con l'AI</b> "
                       "più prudente. <b>A/B e correzioni senza interruzioni</b> durante l'ascolto."],
             ["0.9.5", "<b>Battiti con l'AI</b>: il modello grande di Beat This! controlla i battiti e corregge da solo "
                       "i tratti fuori tempo (intro poco ritmati, battiti in controtempo). <b>Griglia fluida</b>: con "
                       "«Solo griglia elastica» la griglia segue il tempo senza scalini, niente più pitch che salta nei "
                       "programmi DJ in sync; marcatori <b>ogni battuta / ogni battito</b>. <b>Controllo dei battiti</b>: "
                       "niente battiti doppi né buchi. <b>Prima battuta qui</b> e <b>Rianalizza</b> con il tasto destro. "
                       "Il registro dice di quanto si è spostato davvero un battito trascinato (capitoli 3 e 4)."],
             ["0.9.4", "<b>Solo griglia elastica</b>: l'audio resta l'originale (copia identica «nome_griglia») "
                       "e la griglia segue il tempo battuta per battuta, per Engine DJ, Traktor Pro 4 e rekordbox "
                       "(capitolo 4). Slider arancio nel tema scuro; comandi spenti più leggibili."],
             ["0.9.3", "<b>Griglia e cue in tutti i formati</b>: dentro il file esportato anche in MP3, AIFF e FLAC "
                       "(prima solo nel WAV), così li leggono Serato e VirtualDJ. <b>Traktor</b>: nuovo file "
                       "<b>BeatSync_traktor.nml</b> con BPM, griglia e hot cue, da importare in Traktor (capitolo 6). "
                       "La casella si chiama ora «Griglia e cue per i software DJ»."],
             ["0.9.2", "<b>Griglia in Engine DJ (BETA)</b>: scrittura diretta nel database di Engine DJ, spenta di "
                       "base, con avviso; da usare solo dopo una copia della cartella «Engine Library»."],
             ["0.9.1", "Griglia giusta anche quando il tempo scivola verso la fine; linee della griglia sopra "
                       "l'onda; cue agganciati alla griglia e trascinabili col mouse (Alt = senza aggancio); clic "
                       "durante l'ascolto che sposta subito la riproduzione; metronomo con il suo volume e LED del "
                       "battito accanto al BPM; logo di avvio."]],
            [0.14, 0.86])]

s += [P("1. Installazione", h2), P("Windows", h3)]
s += steps([
    ("Installer (consigliato)",
     "Doppio clic su <b>BeatSync_Windows_Setup.exe</b> e segui le istruzioni. Non servono i permessi di "
     "amministratore. Crea l'icona nel menu Start e, se vuoi, sul Desktop; si disinstalla da "
     "<i>Impostazioni → App</i> come gli altri programmi."),
    ("Oppure la versione portatile",
     "Estrai <b>BeatSync_Windows.zip</b> dove vuoi, anche su una chiavetta, e fai doppio clic su "
     "<b>BeatSync.exe</b> dentro la cartella BeatSync. Non separare BeatSync.exe dalla cartella "
     "<b>_internal</b> che gli sta accanto."),
    ("Se Windows lo blocca",
     "Il programma non è firmato digitalmente. Se compare <i>Windows ha protetto il PC</i>, premi "
     "<b>Ulteriori informazioni</b> → <b>Esegui comunque</b>. Se l'antivirus lo mette in quarantena, "
     "ripristinalo da <i>Sicurezza di Windows → Protezione da virus e minacce → Cronologia "
     "protezione</i>: è un falso allarme frequente con i programmi creati con PyInstaller."),
])
s += [P("Mac", h3)]
s += steps([
    ("Scegli il pacchetto giusto",
     "<b>BeatSync_Mac_AppleSilicon.zip</b> per i Mac con chip M1, M2, M3, M4…; "
     "<b>BeatSync_Mac_Intel.zip</b> per i Mac con processore Intel e per gli Hackintosh. "
     "Se non sai quale hai: menu Apple → <i>Informazioni su questo Mac</i>, alla voce Chip o Processore."),
    ("Copia l'app in Applicazioni",
     "Fai doppio clic sullo zip per estrarlo e trascina <b>BeatSync.app</b> nella cartella Applicazioni."),
    ("Primo avvio",
     "La prima volta fai tasto destro (o Ctrl+clic) su BeatSync.app → <b>Apri</b> → <b>Apri</b>. Se macOS "
     "dice che l'app è danneggiata o non può essere aperta, vai in <i>Impostazioni di Sistema → Privacy e "
     "sicurezza</i> e premi <b>Apri comunque</b>, oppure scrivi nel Terminale:"),
])
s += [P("xattr -dr com.apple.quarantine /Applications/BeatSync.app", code)]
s += [P("Rubber Band (facoltativo)", h3),
      P("Non è necessario: i motori interni bastano quasi sempre. Rubber Band è un'alternativa esterna, "
        "utile per stretch molto grandi. Su Windows metti <b>rubberband.exe</b> (da breakfastquay.com/rubberband) "
        "nella cartella <b>bin</b> accanto a BeatSync.exe; sul Mac installalo con Homebrew "
        "(<font face='M'>brew install rubberband</font>). Riapri BeatSync: nella scheda Export comparirà "
        "«Rubber Band trovato ✓».")]

s += [P("2. La finestra", h2),
      table([["Zona", "A cosa serve"],
             ["Barra in alto", "<b>Apri brani</b> (Ctrl+O), <b>Apri cartella</b>, <b>Esporta</b> (Ctrl+S) ed "
              "<b>Esporta tutti</b>. I brani si aprono anche <b>trascinandoli</b> nella finestra. A destra: "
              "<b>Informazioni</b>, con due schede. <i>Informazioni</i>: versione, <b>Apri la guida (PDF)</b> (questa "
              "guida, sempre quella della versione installata), «Cerca aggiornamenti», la pagina su GitHub, i "
              "programmi con cui è fatto BeatSync e la licenza. <i>Impostazioni</i>: <b>tema</b> scuro o chiaro (la "
              "scelta resta), l'<b>uscita audio</b> (su quale scheda suona BeatSync: utile se un programma DJ come "
              "Traktor tiene occupata quella predefinita), le <b>cartelle</b> (da dove parte «Apri brani» a ogni avvio; dove salvare i brani "
              "esportati: «Esporta» la propone, «Esporta tutti» salva lì senza chiedere), <b>finestra</b> Nuova o Classica (Classica riapre BeatSync con la finestra delle versioni "
              "precedenti; da lì Info → «Prova la finestra nuova» per tornare) e la casella <b>Ricevi le build di "
              "prova</b>: accesa, «Cerca aggiornamenti» propone anche le versioni di prova (pre-release su GitHub). "
              "Quando c'è una versione nuova compare «⬆ Aggiorna»: "
              "un clic scarica solo il programma (pochi KB) e BeatSync si riapre da solo; la versione di prima resta "
              "da parte e, se quella nuova non partisse, BeatSync riparte con quella interna."],
             ["Lista brani", "A sinistra, tutti i brani aperti, con BPM finale e tonalità (es. 8A). Il <b>pallino</b> "
              "è il semaforo dell'analisi: <b>verde</b> a posto, <b>giallo</b> da controllare, <b>rosso</b> quasi "
              "certamente da correggere (i motivi sono nella scheda Analisi); grigio = analisi in corso. Le "
              "correzioni fatte a mano contano come sicure. Tasto destro su un brano: <b>Rianalizza</b> o "
              "<b>Rimuovi</b> (anche con Canc)."],
             ["Comandi della forma d'onda", "<b>▶ Ascolta</b> (Spazio), <b>A/B</b> (anche B o Tab), "
              "<b>Originale | Sincronizzato</b>, <b>Cue</b> (anche i tasti 1–8), <b>Taglia</b> (Canc) e <b>↶</b> per "
              "annullare l'ultimo taglio (Ctrl+Z). Accanto alla panoramica: <b>Segui</b> (durante l'ascolto la "
              "forma d'onda va dietro alla riproduzione) e lo zoom <b>− + 8 battute Tutto</b> (anche Ctrl+rotella)."],
             ["Metronomo", "Accanto al BPM: la casella <b>Metronomo</b>, la <b>lucina</b> del battito (rossa sul «1», "
              "verde sugli altri) e il volume del clic, da 0 a 200% (resta ricordato)."],
             ["Titolo e BPM", "Nome del brano, durata, modalità e, in grande, il BPM finale."],
             ["Panoramica", "Tutto il brano in piccolo. Il riquadro arancione è la parte visibile: clicca o trascina per "
              "spostarti. Le linee rosse segnano le battute oltre il limite."],
             ["Forma d'onda", "Tre colori, come nei programmi DJ: grigio = acuti (charleston, piatti), blu = medi "
              "(rullante, voce, chitarre), arancione davanti = bassi (cassa e basso). L'attacco del battito si vede "
              "come un bordo netto dove salgono tutti i colori; il gonfiore arancione che arriva subito dopo è la "
              "coda della cassa o la nota del basso. Linee gialle numerate = «1» di ogni "
              "battuta, linee grigie = gli altri battiti. Sfondo rosso = battuta con stretch oltre il limite. Le linee "
              "colorate con la bandierina numerata sono i cue."],
             ["Stretch per battuta", "Quanto viene allungata (sopra lo zero) o accorciata (sotto) ogni battuta. Rosso = "
              "oltre il limite. Clicca una barra per andare a quella battuta. Con un brano già a tempo fisso le barre "
              "sono tutte uguali e vicinissime allo zero."],
             ["Schede a destra", "Cinque schede a pastiglie. Le opzioni sì/no sono interruttori; le modifiche valgono "
              "per il brano scelto e diventano quelle di partenza per i brani nuovi."],
             ["Scheda Griglia", "Solo griglia elastica, allineamento, battiti per battuta, BPM, arrotondamento, "
              "riferimento mediana/media, limite, intro, cambio di BPM, cambi di tempo, AI (capitolo 4)."],
             ["Scheda Correzioni", "Spostare l'«1», annullare i battiti spostati a mano, BPM doppio o dimezzato, "
              "tagli («↶» e «Annulla tutti»), tonalità automatica o scelta a mano."],
             ["Scheda Effetti", "Interruttore generale, poi Ampiezza stereo, Calore, Compressore ed Equalizzazione a 5 bande, "
              "ognuno con la sua casella per abilitarlo."],
             ["Scheda Export", "Formato e bit, motore di stretch, marker, copia con metronomo, report, griglia DJ, "
              "volume finale (LUFS o picco a −0,3 dB)."],
             ["Scheda Analisi", "BPM mediana/media/finale, battute, stretch minimo e massimo, deriva del tempo, "
              "<b>Tempo originale</b> (già fisso o variabile), tonalità, affidabilità dell'«1», semaforo, avvisi."],
             ["Registro", "Cosa ha fatto il programma, file salvati (con il motore usato) ed eventuali errori. "
              "Dopo ogni analisi una riga «Tempi» dice quanto è durata ogni fase (caricamento, analisi, tonalità, "
              "battiti AI e attesa dell'AI). «Griglia dell'AI: … battiti, …% agganciati all'attacco» dice quanti "
              "battiti dell'AI sono stati agganciati a un colpo netto (gli altri vengono messi tra i vicini agganciati) e "
              "quanti tratti irregolari sono stati rifatti."]],
            [0.24, 0.76])]

s += [P("3. Lavorare con un brano, passo per passo", h2)]
s += steps([
    ("Apri i brani", "Clicca <b>Apri brani</b> (o Ctrl+O) e scegli uno o più file, oppure <b>Apri cartella</b> per "
     "aprire tutti i brani di una cartella e delle sue sottocartelle. La finestra di scelta si apre nell'ultima "
     "cartella usata (o in quella di partenza scelta in Informazioni → Impostazioni). L'analisi parte da sola: per un brano di 4 minuti servono pochi secondi."),
    ("Controlla la griglia nella vista Originale", "Le linee gialle devono cadere sui colpi principali (di solito "
     "la cassa) all'inizio di ogni battuta. Guarda anche la scheda Analisi: se l'affidabilità dell'«1» è «bassa», "
     "controlla con più attenzione."),
    ("Correggi se serve", "«1» nel posto sbagliato: tasto destro sul colpo che dovrebbe essere l'«1» → <b>«1» qui</b>, "
     "oppure ◀ ▶ in Correzioni. Il brano comincia dopo qualche secondo di intro: tasto destro sul colpo dove "
     "parte la battuta 1 → <b>Prima battuta qui</b>; quello che c'è prima resta nel file come intro (lo toglie solo "
     "«Intro: taglia», se lo scegli tu) e non conta come battute. Per tornare indietro: tasto destro → <b>Conta le "
     "battute dall'inizio</b>. Un battito fuori posto: <b>trascina la sua linea</b> sulla forma d'onda (il puntatore diventa "
     "una doppia freccia); con <b>Maiusc</b> sposti anche tutti i battiti dopo, utile se la griglia è sfasata "
     "di poco. Due battiti non si avvicinano mai a meno di 50 ms: se un battito vicino ferma lo spostamento, "
     "il registro lo dice («fermati a 50 ms dal battito n. 4») invece di scrivere lo spostamento chiesto. "
     "<b>Annulla</b> in Correzioni toglie tutti gli spostamenti. BPM doppio (es. 184 invece di 92): "
     "premi ÷2. BPM dimezzato: premi ×2. Con ↺ torni alla ricerca normale (70–180 BPM)."),
    ("Ascolta e verifica", "Clicca sulla forma d'onda per scegliere da dove partire, attiva <b>Metronomo</b> e premi "
     "Spazio. Nella vista Originale il metronomo segue i battiti rilevati, così senti subito se la griglia è giusta. "
     "Durante l'ascolto un clic sulla forma d'onda fa saltare subito la riproduzione in quel punto. In alto a "
     "destra, accanto al BPM, c'è il volume del metronomo (0–200%) e un <b>LED</b> che lampeggia a ogni battito: "
     "rosso sul «1», verde sugli altri."),
    ("Passa alla vista Sincronizzata", "Clicca <b>Sincronizzato</b>: BeatSync crea l'anteprima del "
     "risultato. Le linee gialle diventano equidistanti e i colpi ci cadono sopra. Col metronomo deve restare "
     "agganciato dall'inizio alla fine, senza salti. <b>Confronto A/B</b>: durante l'ascolto premi <b>⇄ A/B</b> "
     "(o B, o Tab) e l'ascolto continua nell'altra versione dallo stesso punto del brano, senza interruzioni: "
     "mentre ascolti, l'altra versione si prepara in sottofondo. Anche correggendo la griglia o cambiando gli "
     "effetti durante l'ascolto la musica non si ferma: il metronomo cambia al volo e l'audio nuovo arriva "
     "appena pronto, nello stesso punto."),
    ("Metti i cue (se vuoi)", "Premi <b>◆ Cue</b> o un tasto da <b>1</b> a <b>8</b>: il cue va nel punto in cui "
     "stai ascoltando (o sul cursore), sulla linea della griglia più vicina. Per spostarlo trascinalo con il mouse "
     "(linea o bandierina): si aggancia alla linea più vicina, o resta dove lo lasci se tieni premuto <b>Alt</b>. "
     "Un clic sulla bandierina porta l'ascolto sul cue. "
     "Fino a 8 cue, ognuno con il suo colore; tasto destro su un cue per cambiare colore, andarci, rimuoverlo "
     "o rimuoverli tutti. I cue seguono i tagli e restano ricordati; nell'export vanno a Serato e Rekordbox "
     "(capitolo 6)."),
    ("Togli quello che non serve (se vuoi)", "Trascina sulla forma d'onda per selezionare un tratto, per esempio "
     "un'intro vuota o un finale troppo lungo, e premi <b>✂ Taglia</b> (o Canc). La griglia si ricalcola da sola. "
     "<b>↶ Annulla</b> nella barra (o Ctrl+Z) annulla l'ultimo taglio, uno alla volta; «Annulla tutti» nella scheda "
     "Correzioni li toglie tutti. Esc toglie la selezione. Il file originale non viene mai toccato e i tagli "
     "vengono ricordati alla riapertura."),
    ("Esporta", "<b>Esporta</b> (Ctrl+S) salva il brano selezionato e ti chiede dove. <b>Esporta tutti</b> salva "
     "tutta la lista, nella cartella di ogni originale oppure in una cartella che scegli."),
])
s += note("<b>Effetti.</b> L'interruttore «Effetti attivi» nella scheda Effetti (nella finestra classica anche il pulsante "
          "Effetti nella barra in alto) li "
          "accende e spegne tutti al volo, anche durante l'ascolto. Ogni effetto ha poi la sua casella: "
          "<b>Ampiezza stereo</b> (100–160%, i bassi restano al centro), <b>Calore</b> (0–100%: bassi caldi un po' "
          "più pieni, acuti duri un po' più morbidi), <b>Compressore</b> (0–100%: leggero, al massimo 6 dB sui "
          "colpi più forti, poi il picco torna dov'era) ed <b>Equalizzazione</b> a 5 bande: Bassi 80 Hz, Medio-bassi "
          "250 Hz, Medi 1 kHz, Medio-alti 3,5 kHz, Alti 10 kHz, da −6 a +6 dB a passi di 0,5 dB. Doppio clic su un "
          "cursore lo riporta a 0 dB, «Azzera» le riporta tutte. Usano solo filtri lineari a fase zero: niente "
          "distorsione né compressione. Se il volume finale supererebbe 0 dB viene abbassato in modo uniforme, e il "
          "report indica di quanto. Nella scheda Export, <b>Volume finale</b> porta tutti i brani alla stessa forza "
          "percepita: −14 LUFS (consigliato), −12 o −10 LUFS, misurati come nella norma EBU R128. Il brano viene "
          "solo alzato o abbassato tutto allo stesso modo, senza limiter: se un brano molto dinamico non arriva "
          "all'obiettivo senza superare −0,3 dB di picco, si ferma prima (il report lo dice). Con «solo picco a "
          "−0,3 dB» funziona come nelle versioni precedenti. Vale anche con gli effetti spenti.")
s += note("<b>Memoria delle analisi.</b> BeatSync ricorda i brani già analizzati: riaprendo una cartella (o gli "
          "stessi file) l'analisi non si rifà e tornano anche le correzioni fatte a mano e le impostazioni di ogni "
          "brano, effetti compresi. La memoria sta in un file nascosto, <b>.beatsync_memoria.json</b>, nella "
          "cartella dei brani (se la cartella è protetta da scrittura, nella cartella dell'utente: "
          "%LOCALAPPDATA%\\BeatSync\\memoria su Windows, ~/Library/Caches/BeatSync su Mac). Se un brano "
          "cambia, o arriva una nuova versione di BeatSync, quel brano viene rianalizzato da solo.")

s += [P("4. Impostazioni", h2),
      P("Le modifiche si applicano subito: grafico, valori e anteprima si aggiornano da soli. Ogni brano ricorda le "
        "sue impostazioni, e un brano aperto dopo parte da quelle che stai usando. Queste impostazioni generali "
        "restano anche chiudendo BeatSync (file impostazioni.json in %LOCALAPPDATA%\\BeatSync su Windows, "
        "~/BeatSync su Mac)."),
      table([["Impostazione", "Cosa fa", "Consiglio"],
             ["Per battuta / Per battito", "Per battuta: allinea l'inizio di ogni battuta e lascia il groove del "
              "batterista dentro la battuta. Per battito: allinea ogni battito, tutto quantizzato. "
              "Nei programmi DJ la griglia è perfettamente regolare: con <i>Per battuta</i> gli «1» cadono esatti "
              "sulle linee, mentre il 2°, 3° e 4° battito possono stare qualche millisecondo prima o dopo "
              "(con la batteria suonata a mano anche 10–15 ms), perché seguono il batterista. Per mixare non si "
              "sente: il sync lavora sugli «1». Se vuoi ogni battito sulla linea, usa <i>Per battito</i>.",
              "Per battuta. Per battito se devi tagliare loop o sovrapporre parti programmate."],
             ["Battiti per battuta", "Quanti battiti ha una battuta (4 = 4/4, 3 = valzer…).", "4"],
             ["BPM finale", "«auto» calcola il tempo dalla mediana delle battute. Puoi scrivere un numero per "
              "forzarlo (es. 124).", "auto; forzalo per un set"],
             ["Arrotonda a", "Arrotonda il BPM calcolato (es. 123,96 → 124).", "1 BPM"],
             ["Limite stretch %", "Oltre questa soglia la battuta viene segnalata in rosso. Non impedisce lo "
              "stretch: segnala soltanto.", "4%"],
             ["Intro", "Cosa fare con ciò che sta prima del primo «1». <i>completa la battuta</i>: tiene intro o levare "
              "e aggiunge silenzio fino a una battuta intera. <i>taglia</i>: elimina. <i>automatico</i>: taglia solo "
              "se è silenzio.", "automatico"],
             ["Mediana / Media", "Come calcolare il tempo di riferimento.", "Mediana: ignora fill ed errori"],
             ["Griglia con l'AI", "La griglia la mette un modello di intelligenza artificiale (Beat This!, "
              "Università di Linz, modello grande): trova i battiti e l'«1», e ogni battito viene poi agganciato "
              "all'attacco del colpo, con precisione di pochi millisecondi; un secondo aggancio trova anche i colpi che "
              "l'AI aveva messo troppo lontani. L'«1» lo decide l'AI a maggioranza su "
              "tutto il brano; se è incerta resta quello dell'analisi normale. Dove l'AI conta un battito in più o "
              "scambia un rullo di tamburi per battiti, quel tratto viene rifatto regolare. Spento: si usa l'analisi "
              "normale, come nelle versioni prima della 0.9.7. Gira tutto sul computer, senza internet; sul tuo PC "
              "richiede circa 15–30 secondi per brano. Sui Mac serve macOS 11 o più recente.",
              "acceso"],
             ["«1» con l'AI", "Conta solo con «Griglia con l'AI» spenta. L'«1» di ogni battuta lo sceglie un modello di "
              "intelligenza artificiale (Beat This!, Università di Linz). I battiti restano quelli dell'analisi "
              "normale: cambia solo dove cade l'«1». "
              "Utile soprattutto con i brani che iniziano con un levare. Gira tutto sul computer, senza internet; "
              "l'analisi richiede qualche secondo in più. Se l'AI è incerta resta la scelta normale. Sui Mac "
              "serve macOS 11 o più recente.", "spento; accendilo se l'«1» è sbagliato"],
             ["Cambio di BPM", "Se scrivi un BPM finale lontano da quello del brano (es. 98 invece di 92): "
              "<i>mantieni intonazione</i> cambia la velocità senza cambiare le note; <i>come un giradischi</i> "
              "cambia velocità e intonazione insieme, con un suono perfettamente pulito.", "a piacere"],
             ["Rileva i cambi di tempo voluti", "Se il brano cambia tempo di proposito (es. 120 e poi 100 BPM), "
              "ogni sezione viene messa a tempo fisso per conto suo. Il tempo che «respira» di un batterista "
              "resta una sezione sola.", "attivo"],
             ["File", "WAV, AIFF, FLAC o MP3 320k. Titolo, artista, album e copertina dell'originale vengono "
              "copiati (la copertina anche nel WAV); BPM e tonalità vengono scritti nei tag.", "WAV"],
             ["Bit", "16 bit, 24 bit o 32 bit float (WAV, AIFF, FLAC).", "24 bit"],
             ["Motore stretch", "<b>Trasparente</b> (automatico): se il brano è già a tempo fisso lo ricampiona "
              "in un colpo solo, senza tagli; se il tempo varia entro il 3% lo ricampiona a velocità variabile, "
              "sempre senza tagli; oltre, copia l'originale e corregge il tempo con piccoli tagli "
              "nelle code dei suoni (capitolo 5). <b>Rubber Band</b>: alternativa esterna, più lenta. <b>WSOLA</b>: "
              "elabora tutto il suono, meno limpido.", "Trasparente"],
             ["Ampiezza stereo", "100% = originale, fino a 160%. Allarga l'immagine stereo solo sopra i 150 Hz: i "
              "bassi restano al centro e il brano resta compatibile in mono.", "120–135%"],
             ["Calore", "0–100%. Fino a +3 dB verso i 120 Hz e fino a −2 dB sopra gli 8 kHz.", "30–50%"],
             ["Marker per ogni battuta", "Scrive un marker «Bar 1, Bar 2…» nel WAV (Reaper, Audition, Wavelab).",
              "attivo"],
             ["Copia con metronomo", "Salva anche nome_sync_click.wav con il metronomo sopra.", "a piacere"],
             ["Report e grafico", "Salva un report JSON e un'immagine con lo stretch per battuta.", "attivo"],
             ["Griglia e cue per i software DJ", "Scrive la griglia dei battiti e i cue nel file esportato (Serato e VirtualDJ, tutti i formati), nel file BeatSync_traktor.nml (Traktor) e nel file "
              "BeatSync_rekordbox.xml (Rekordbox). Vedi capitolo 6.", "attivo"],
             ["Volume finale", "−14 LUFS (consigliato), −12, −10 LUFS oppure solo picco a −0,3 dB. Solo volume, "
              "senza limiter; il picco resta sotto −0,3 dB.", "−14 LUFS"],
             ["Tonalità (Correzioni)", "Trovata da sola all'analisi, in notazione Camelot (8A = La minore, 8B = "
              "Do maggiore): i brani con lo stesso numero, o con un numero accanto, stanno bene insieme. Il "
              "rilevamento è giusto in circa 3 brani su 4; gli errori tipici sono la relativa (A↔B, stesso numero) "
              "o la quinta (numero accanto). Se non torna, sceglila a mano dall'elenco; «automatica» torna a "
              "quella trovata.", "automatica; controlla a orecchio"]],
            [0.22, 0.53, 0.25])]

s += [P("Solo griglia elastica", h3),
      P("In cima alla scheda Griglia. Il brano <b>non viene modificato</b>: invece di metterlo a tempo fisso, "
        "BeatSync crea una griglia che segue il tempo battuta per battuta, anche quando ondeggia (batteria "
        "suonata, disco, funk). All'export salva una <b>copia identica bit per bit</b> dell'originale, "
        "«nome_griglia» nello stesso formato, e la griglia per i software DJ; l'originale non si tocca. I comandi "
        "che servono a cambiare l'audio (tempo, tagli, effetti, volume, formato) si spengono e si riaccendono "
        "togliendo la modalità; restano ascolto, metronomo, cue, correzione dei battiti e tonalità."),
      table([["Programma", "Cosa fare"],
             ["Engine DJ", "Accendi «Griglia in Engine DJ (BETA)», esporta, aggiungi la copia a Engine DJ, lasciala "
              "analizzare, chiudi Engine DJ e premi <b>Aggiorna</b>: un marcatore su ogni «1»."],
             ["Traktor Pro 4", "Con «Griglia e cue per i software DJ» accesa: importa BeatSync_traktor.nml "
              "(Import another Collection). Usa le griglie flessibili di Traktor 4 (Traktor 3 non le ha)."],
             ["rekordbox", "Con la stessa casella: BeatSync_rekordbox.xml con un punto di tempo su ogni «1»."],
             ["Serato", "Non ancora."]],
            [0.22, 0.78])]
s += [P("Griglia fluida e marcatori", h3),
      P("Con «Solo griglia elastica» la griglia non segue i battiti uno per uno ma una <b>curva di tempo liscia</b>, "
        "come le griglie variabili dei programmi DJ più moderni. Ogni battito trovato porta con sé un piccolo errore "
        "di pochi millesimi di secondo: su un battito da mezzo secondo bastano 5 ms per far cambiare il BPM dell'1%, "
        "e un lettore in sync correggerebbe il pitch a ogni battito. La curva toglie questi errori e tiene solo le "
        "variazioni vere, quelle che durano qualche battuta (un batterista che accelera o rallenta). Sui brani di "
        "prova lo sbalzo di tempo da un battito all'altro è sceso da circa il 3% a meno dello 0,2%, con la griglia "
        "sempre entro pochi millisecondi dai colpi. I battiti spostati a mano restano esattamente dove li metti."),
      P("Accanto all'interruttore scegli i marcatori: <b>ogni battuta</b> (uno su ogni «1», di base) oppure "
        "<b>ogni battito</b> (uno su ogni colpo, la griglia segue anche i cambi più rapidi). Vale per Engine DJ, "
        "Traktor Pro 4 e rekordbox; si può cambiare dopo l'export e premere Aggiorna.")]
s += note("Il sync del lettore deve inseguire il tempo che cambia: funziona solo nei programmi con griglie "
          "variabili. Per suonare il brano ovunque, anche su lettori senza griglia flessibile, usa la modalità "
          "normale a tempo fisso. Se il brano ha dei tagli, annullali prima: la copia è sempre il file intero.")

s += [P("5. Come BeatSync corregge il tempo", h2),
      table([["Caso", "Cosa fa BeatSync"],
             ["Brano già a tempo fisso (elettronica, brani suonati col click)",
              "Lo riconosce perché tutti i battiti stanno su una retta, a meno di pochi millisecondi di errore di "
              "misura. Non taglia niente: ricampiona tutto il brano in una volta sola per portarlo al BPM finale. "
              "La differenza è al massimo dell’1% (per un brano arrotondato al BPM intero di solito 5–7 centesimi di semitono): non si sente. "
              "Nella scheda Analisi compare «Tempo originale: già fisso»."],
             ["Brano dal vivo che varia di poco (entro il 3%)",
              "Niente tagli: lo ricampiona a velocità variabile, come un giradischi il cui pitch si regola da solo "
              "battuta per battuta. Gli «1» cadono in griglia; l'intonazione segue la velocità di pochi centesimi di "
              "semitono (di solito meno di 1/10 di semitono), che non si sentono. Un «1» isolato fuori posto (per "
              "esempio un fill di batteria che anticipa) non viene inseguito, per non far ondeggiare l'intonazione."],
             ["Brano dal vivo che varia di più (oltre il 3%)",
              "Copia l'originale campione per campione e interviene solo quando lo scarto dalla griglia supera "
              "3 ms. Il taglio (o la ripetizione) cade nella coda del suono, nel punto in cui le due forme d'onda "
              "combaciano, con un crossfade di 10 ms; il tratto saltato o ripetuto non contiene mai un colpo. Se "
              "il taglio si sentirebbe viene rimandato al battito dopo. Prima di ogni «1» un eventuale secondo "
              "taglio, piccolo, lo riporta entro circa 4 ms dalla griglia."],
             ["Ritmi sincopati (cassa in 3+3+2, levare forti)",
              "Il rilevamento può agganciarsi per qualche battuta al contrattempo. BeatSync se ne accorge e "
              "riporta tutto il brano sulla stessa fase prima di creare la griglia, così non nascono battute "
              "finte più lunghe o più corte da «correggere». Il battito viene scelto sugli attacchi gravi (cassa, "
              "rullante, clap) e non sui piatti, che spesso sono più forti in levare."],
             ["Più tempi nel brano",
              "Se il BPM cambia di proposito di almeno il 6% per almeno 8 battute, il brano viene diviso in "
              "sezioni e ognuna va a tempo fisso col suo BPM. La scheda Analisi le elenca (es. «più sezioni: "
              "120 → 100»)."],
             ["BPM forzato lontano da quello del brano",
              "Prima la griglia viene sistemata al BPM naturale, con pochi tagli; poi tutto il brano cambia "
              "velocità in modo uniforme, mantenendo l'intonazione o come un giradischi."]],
            [0.28, 0.72])]

s += [P("6. Usare i brani nei software DJ", h2),
      *note("<b>Importante.</b> Per Traktor, Rekordbox ed Engine DJ la griglia di BeatSync (BPM, posizione "
           "dell'«1») e i cue <b>non stanno dentro il file esportato</b>, ma nei file "
           "<b>BeatSync_traktor.nml</b> e <b>BeatSync_rekordbox.xml</b> che BeatSync scrive nella stessa cartella. "
           "Se carichi solo il file audio, il programma rifà la griglia per conto suo: il BPM di solito è giusto "
           "(il file è a tempo fisso), ma l'«1» e le linee le mette dove crede e i cue non ci sono. Per avere "
           "griglia e cue di BeatSync importa quei file come spiegato qui sotto. Serato e VirtualDJ invece leggono "
           "griglia e cue direttamente dal file."),
      table([["Programma", "Cosa fare"],
             ["Serato DJ", "Niente: griglia e cue sono dentro il file esportato, in tutti i formati (WAV, AIFF, "
              "FLAC e MP3: dati «Serato BeatGrid» e «Serato Markers2»). Apri il file in Serato e la griglia è già "
              "allineata, con gli hot cue nei loro colori. Se il brano era già nella libreria di Serato con una "
              "sua griglia, toglilo e aggiungilo di nuovo."],
             ["Rekordbox", "Nella cartella dei file esportati c'è <b>BeatSync_rekordbox.xml</b>. In Rekordbox: "
              "<i>Preferenze → Avanzate → Database → rekordbox xml</i>, scegli quel file; poi nella colonna di "
              "sinistra apri <i>rekordbox xml → BeatSync</i>, seleziona i brani e scegli <i>Importa nella "
              "raccolta</i>. Arrivano con la griglia, la tonalità, un memory cue sul primo «1» e gli hot cue "
              "(A–H, con i loro colori). Ogni esportazione aggiunge o aggiorna i brani nello stesso file."],
             ["Engine DJ", "Importa lo stesso file <b>BeatSync_rekordbox.xml</b> (libreria Rekordbox in Engine DJ): "
              "arrivano griglia, tonalità e cue senza toccare il database di Engine."],
             ["Engine DJ – scrittura diretta (BETA)",
              "Funzione di prova, <b>spenta di base</b>. Scheda Export → <b>Griglia in Engine DJ (BETA)</b>: "
              "accendendola compare un avviso. <b>Prima fai una copia di tutta la cartella «Engine Library»</b>. "
              "1) Esporta il brano con BeatSync. 2) Aggiungi il file esportato a Engine DJ e lascialo analizzare. "
              "3) <b>Chiudi Engine DJ</b>. 4) In BeatSync premi <b>Aggiorna</b> (sotto la casella): la griglia "
              "di Engine diventa quella di BeatSync (anche con più tempi), con il BPM, e viene bloccata perché "
              "Engine non la rianalizzi. Prima della prima modifica BeatSync fa una copia di sicurezza del database "
              "accanto a m.db (m.db.beatsync_backup_data_ora). Con Engine DJ aperto non scrive niente. Se l'«1» o "
              "la griglia non tornano, chiudi Engine DJ e rimetti la copia di sicurezza al posto di m.db. Provata "
              "con Engine DJ dalla 2.0 alla 5.0; consigliati WAV, AIFF o FLAC."],
             ["Traktor Pro", "Nella cartella dei file esportati c'è <b>BeatSync_traktor.nml</b>. In Traktor: tasto "
              "destro su <b>Track Collection → Import another Collection</b> e scegli quel file. I brani che "
              "contiene prendono BPM, griglia e hot cue (posti 1–8) di BeatSync; gli altri brani non cambiano. "
              "Traktor ha un solo BPM per brano: nei brani con più tempi prende il tempo principale."],
             ["VirtualDJ", "Legge gli hot cue dai dati Serato che BeatSync scrive dentro il file (tutti i formati) e "
              "il BPM dai tag. Se il brano era già nel database di VirtualDJ, controlla nelle impostazioni "
              "l'opzione che decide quando leggere i cue dai tag dei file. Con gli MP3 i cue possono risultare "
              "spostati di pochi millesimi."],
             ["Ableton, FL Studio", "Leggono il BPM dai tag (ID3 e ACID): con un brano a tempo fisso la loro analisi "
              "trova subito la griglia giusta."]],
            [0.25, 0.75])]

s += [P("7. Cosa viene salvato", h2),
      table([["File", "Contenuto"],
             ["nome_sync.wav (o .aiff, .flac, .mp3)", "Il brano a tempo fisso, con il BPM nei tag, i tag "
              "dell'originale, la griglia e i cue per Serato e (nel WAV) un marker per battuta."],
             ["BeatSync_rekordbox.xml", "La griglia di tutti i brani esportati in quella cartella, per Rekordbox."],
             ["BeatSync_traktor.nml", "BPM, griglia e hot cue di tutti i brani esportati in quella cartella, per "
              "Traktor (Import another Collection)."],
             ["nome_griglia (stesso formato)", "Solo con «Solo griglia elastica»: copia identica dell'originale, "
              "con la griglia elastica in BeatSync_rekordbox.xml, BeatSync_traktor.nml ed Engine DJ."],
             ["nome_sync_click.wav", "La stessa versione con il metronomo (solo se attivato)."],
             ["nome_sync_report.json", "BPM, battute, stretch di ogni battuta, motore usato, tempo già fisso sì/no, "
              "tonalità, effetti applicati, volume in LUFS prima e dopo, avvisi."],
             ["nome_sync_battute.png", "Grafico della durata delle battute prima e dopo."]],
            [0.3, 0.7])]
s += note("Il file originale non viene mai modificato. Nel software audio imposta il progetto allo stesso BPM del "
          "file: molti programmi, come Ableton e FL Studio, lo leggono da soli dal tag ACID.")

s += [P("8. Comandi rapidi", h2),
      KeepTogether(table([["Comando", "Azione"],
             ["Clic sulla forma d'onda", "Sceglie il punto da cui parte l'ascolto; durante l'ascolto salta lì"],
             ["Trascina un cue", "Lo sposta sulla linea più vicina (con Alt: senza aggancio)"],
             ["Trascina su un punto vuoto", "Seleziona un tratto (Maiusc+clic allunga la selezione)"],
             ["Canc / Ctrl+Z / Esc", "Taglia la selezione / annulla l'ultimo taglio / toglie la selezione"],
             ["Trascina una linea della griglia", "Sposta quel battito (vista Originale); con Maiusc anche i successivi"],
             ["Tasto destro", "Sulla forma d'onda (vista Originale): «1» qui, Prima battuta qui; su un cue: colore, "
              "vai, rimuovi. Su un brano della lista: <b>Rianalizza</b> (analisi da capo con le impostazioni attuali, "
              "le correzioni a mano dei battiti e dell'«1» si perdono), Rimuovi"],
             ["1 … 8 / «◆ Cue»", "Hot cue 1–8 nel punto attuale (sul battito più vicino) / primo cue libero"],
             ["Hot cue e loop importati", "Aprendo un brano senza cue, BeatSync prende quelli già messi in Traktor "
              "(collection.nml), VirtualDJ (database.xml, anche quello sul disco del brano), rekordbox (File → "
              "Esporta la collezione in formato xml, poi il file si sceglie nelle impostazioni) o nei tag Serato del "
              "file, nell'ordine scelto in Informazioni → Impostazioni → Importa hot cue e loop. Vince la prima fonte "
              "che ne ha; il registro dice quale. Un loop occupa un posto dei hot cue (come in Traktor e rekordbox) e "
              "si vede come fascia colorata con «↻»; nel file esportato finisce sugli stessi colpi"],
             ["Rotellina / Ctrl + rotellina", "Scorre / zoom attorno al puntatore"],
             ["Spazio", "Play / Stop"],
             ["← / →", "Scorre la vista"],
             ["+ / −", "Zoom avanti / indietro"],
             ["Tab / B / «⇄ A/B»", "Passa da Originale a Sincronizzato e viceversa, anche ascoltando (confronto A/B)"],
             ["Ctrl+O / Ctrl+S", "Apri brani / Esporta"],
             ["«8 battute» / «Tutto»", "Mostra 8 battute / tutto il brano"]],
            [0.35, 0.65]))]

s += [P("9. Problemi comuni", h2),
      table([["Problema", "Soluzione"],
             ["Windows: «Windows ha protetto il PC»", "Ulteriori informazioni → Esegui comunque (capitolo 1)."],
             ["BeatSync.exe sparisce dopo averlo copiato", "L'antivirus l'ha messo in quarantena: ripristinalo dalla "
              "Cronologia protezione di Sicurezza di Windows."],
             ["Mac: «sviluppatore non identificato» o «app danneggiata»", "Tasto destro → Apri → Apri, oppure "
              "Privacy e sicurezza → Apri comunque, oppure il comando xattr del capitolo 1."],
             ["Il BPM è il doppio o la metà", "Premi ÷2 o ×2 in Correzioni."],
             ["Pallino giallo o rosso", "Leggi i motivi nella scheda Analisi, controlla la griglia nella vista "
              "Originale e correggi: dopo una correzione a mano il pallino tiene conto che l'hai verificata tu."],
             ["La tonalità non torna", "Scegli quella giusta nella scheda Correzioni: vale per l'export e resta "
              "ricordata."],
             ["L'«1» cade sul 2, 3 o 4", "Tasto destro sul colpo giusto nella vista Originale → «1» qui, oppure ◀ ▶."],
             ["La battuta 1 deve partire più avanti", "Tasto destro sul colpo giusto nella vista Originale → "
              "Prima battuta qui. L'intro prima resta nel file."],
             ["Molte battute rosse", "Il brano cambia tempo di proposito (rallentando, break) oppure c'è un errore di "
              "rilevamento in quel punto. Clicca le barre rosse e ascolta."],
             ["Avviso «il tempo deriva»", "Il brano accelera o rallenta molto dall'inizio alla fine: con un solo BPM gli "
              "estremi vengono stirati molto. Valuta di dividerlo."],
             ["Il risultato «saltella»", "Controlla nella vista Originale che le linee gialle siano sui colpi giusti e "
              "correggi l'«1». Usa la modalità Per battuta e il motore Trasparente."],
             ["Non si sente nulla", "Controlla il volume e l'uscita audio predefinita del sistema."],
             ["Voglio rifare l'analisi di un brano", "Premi ↺ in Correzioni: il brano viene rianalizzato da capo. "
              "Per ripartire da zero con tutta la cartella, cancella il file nascosto .beatsync_memoria.json."],
             ["Non vedo tutti i pulsanti", "Allarga la finestra o massimizzala: la finestra non si stringe sotto "
              "la misura in cui tutto sta a vista."],
             ["Il programma non si apre o si chiude", "Il dettaglio dell'errore è in "
              "%LOCALAPPDATA%\\BeatSync\\beatsync.log (Windows). Mandalo a chi ti ha dato il programma."]],
            [0.34, 0.66])]

s += [P("10. Per chi sviluppa: creare i pacchetti", h2),
      P("Il codice sta nella cartella <b>progetto</b> (e nel repository GitHub <b>beatsync</b>). I pacchetti si "
        "creano in tre modi.")]
s += [P("Windows, sul proprio PC", h3)]
s += steps([
    ("Crea EXE.bat", "Doppio clic su <b>progetto\\Crea EXE.bat</b>. Se manca Python lo installa con winget; poi "
     "installa PyInstaller e le librerie, include ffmpeg se lo trova (in <b>bin</b> o nel PATH) e crea "
     "<b>BeatSync.exe</b>. Ci vogliono alcuni minuti."),
    ("Pacchetto automatico", "Alla fine parte da solo <b>Crea pacchetto.bat</b>, che prepara la cartella "
     "<b>BeatSync_pacchetto</b> (exe, LEGGIMI, guida) e lo zip <b>BeatSync_Windows.zip</b>, pronti da "
     "copiare su altri PC."),
])
s += [P("Mac, sul proprio Mac (anche Hackintosh)", h3)]
s += steps([
    ("Installa Mac.command", "Doppio clic (se macOS lo blocca: tasto destro → Apri). Installa Homebrew se manca, "
     "poi ffmpeg, Rubber Band, Python con Tkinter e le librerie."),
    ("Crea app Mac.command", "Doppio clic. Alla fine BeatSync.app è nella cartella superiore. Nota: l'app creata "
     "così usa il ffmpeg di Homebrew; per un'app da distribuire con ffmpeg incluso usa GitHub."),
])
s += [P("GitHub, automatico per Windows e Mac", h3),
      P("Ogni volta che il codice viene caricato sul repository, GitHub Actions crea da solo "
        "<b>BeatSync_Windows_Setup.exe</b>, <b>BeatSync_Windows.zip</b>, <b>BeatSync_Mac_Intel.zip</b> e "
        "<b>BeatSync_Mac_AppleSilicon.zip</b>, tutti con ffmpeg incluso, dopo aver superato i test automatici. Si scaricano dalla scheda <b>Actions</b> del repository, aprendo l'ultima esecuzione "
        "riuscita (sezione <i>Artifacts</i>). Con <i>Actions → Compila BeatSync → Run workflow</i> e una versione (es. <font face='M'>v0.7</font>) "
        "i pacchetti vengono pubblicati anche nella scheda <b>Releases</b>."),
      ]
s += note("<b>Licenze.</b> I pacchetti contengono ffmpeg (ffmpeg.org), distribuito con licenza GNU GPL v3: il codice "
          "sorgente è disponibile su ffmpeg.org/download.html. Contengono inoltre Python (PSF), NumPy e SciPy (BSD), "
          "Matplotlib e Tcl/Tk.")

merged = []
i = 0
while i < len(s):
    f = s[i]
    if isinstance(f, Paragraph) and f.style.name in ("h2", "h3") and i + 1 < len(s):
        nxt = [s[i + 1]]
        j = i + 2
        if isinstance(s[i + 1], Paragraph) and s[i + 1].style.name in ("h3",) and j < len(s):
            nxt.append(s[j]); j += 1
        merged.append(KeepTogether([f] + nxt))
        i = j
    else:
        merged.append(f)
        i += 1
s = merged

out = sys.argv[1] if len(sys.argv) > 1 else "BeatSync_Guida.pdf"
doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                        topMargin=20 * mm, bottomMargin=20 * mm,
                        title="BeatSync – Guida all'uso", author="BeatSync")
doc.build(s, onFirstPage=footer, onLaterPages=footer)
print("ok", out)
