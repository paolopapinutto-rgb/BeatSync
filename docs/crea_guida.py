"""Genera docs/BeatSync_Guida.pdf (versione 0.5). Uso: python docs/crea_guida.py docs/BeatSync_Guida.pdf  (richiede reportlab)."""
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
    c.drawString(20 * mm, 12 * mm, "BeatSync 0.5 – Guida all'uso")
    c.drawRightString(A4[0] - 20 * mm, 12 * mm, str(d.page))
    c.setStrokeColor(ACC)
    c.setLineWidth(2)
    c.line(20 * mm, A4[1] - 14 * mm, 40 * mm, A4[1] - 14 * mm)
    c.restoreState()


s = []
s += [P("BeatSync", h1),
      P("Guida all'uso: mettere un brano a tempo fisso e salvarlo perfettamente "
        "sincronizzato per qualsiasi software audio. Versione 0.5, per Windows e Mac.", sub)]
s += [P("BeatSync trova i battiti di un brano e capisce dove cade l'«1» di ogni battuta. Poi "
        "porta tutte le battute alla stessa durata. Il risultato è un file WAV a BPM costante, "
        "con il primo «1» esattamente su una battuta della griglia: lo apri in Ableton, FL Studio, "
        "Logic, Cubase, Reaper, Rekordbox, Serato o VirtualDJ ed è già a tempo dall'inizio alla fine."),
      P("Se il brano è già a tempo fisso (quasi tutta la musica elettronica) BeatSync se ne accorge "
        "e non taglia niente: lo adatta al BPM con un unico ricampionamento che non si sente. Se il "
        "brano è suonato dal vivo, corregge il tempo con piccoli tagli nascosti nelle code dei suoni, "
        "e solo dove serve davvero.")]
s += [P("In breve", h2),
      table([["", ""],
             ["Cosa ti serve", "Windows 10 o 11 a 64 bit, oppure un Mac (Intel o Apple Silicon). "
                               "Non serve installare Python né ffmpeg: sono già dentro il programma."],
             ["Windows", "estrai <b>BeatSync_Windows.zip</b> e fai doppio clic su <b>BeatSync.exe</b>"],
             ["Mac", "estrai lo zip giusto per il tuo Mac e trascina <b>BeatSync.app</b> in Applicazioni"],
             ["Formati letti", "WAV, AIFF, MP3, FLAC, M4A, OGG e altri"],
             ["Risultato", "<b>nomebrano_sync.wav</b> nella cartella dell'originale (o dove scegli)"]],
            [0.24, 0.76], header=False)]

s += [P("1. Installazione", h2), P("Windows", h3)]
s += steps([
    ("Estrai il pacchetto",
     "Fai tasto destro su <b>BeatSync_Windows.zip</b> → <i>Estrai tutto</i>. Puoi mettere la cartella "
     "dove vuoi, anche su una chiavetta: non si installa niente nel sistema."),
    ("Avvia BeatSync.exe",
     "Doppio clic su <b>BeatSync.exe</b>. Il primo avvio può richiedere 10-20 secondi, perché il "
     "programma si scompatta nella cartella temporanea; dal secondo avvio è più veloce."),
    ("Se Windows lo blocca",
     "Il programma non è firmato digitalmente. Se compare <i>Windows ha protetto il PC</i>, premi "
     "<b>Ulteriori informazioni</b> → <b>Esegui comunque</b>. Se l'antivirus lo mette in quarantena, "
     "ripristinalo da <i>Sicurezza di Windows → Protezione da virus e minacce → Cronologia "
     "protezione</i>: è un falso allarme frequente con i programmi creati con PyInstaller."),
    ("Collegamento sul Desktop (facoltativo)",
     "Tasto destro su BeatSync.exe → <i>Invia a</i> → <i>Desktop (crea collegamento)</i>."),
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
        "(<font face='M'>brew install rubberband</font>). Riapri BeatSync: nella scheda Suono comparirà "
        "«Rubber Band trovato ✓».")]

s += [P("2. La finestra", h2),
      table([["Zona", "A cosa serve"],
             ["Barra strumenti", "Aprire i brani, ascoltare (con o senza metronomo), attivare e disattivare gli "
              "Effetti, passare dalla vista Originale a quella Sincronizzata, zoom, esportare. «?» apre la guida rapida."],
             ["Lista brani", "Tutti i brani aperti. Simboli: ● pronto · ⚠ con avvisi · ✓ esportato · ✗ errore · … in "
              "analisi. A destra del nome c'è il BPM finale."],
             ["Titolo e BPM", "Nome del brano, durata, modalità e, in grande, il BPM finale."],
             ["Panoramica", "Tutto il brano in piccolo. Il riquadro arancione è la parte visibile: clicca o trascina per "
              "spostarti. Le linee rosse segnano le battute oltre il limite."],
             ["Forma d'onda", "Blu = suono completo, arancione = cassa e bassi. Linee gialle numerate = «1» di ogni "
              "battuta, linee grigie = gli altri battiti. Sfondo rosso = battuta con stretch oltre il limite."],
             ["Stretch per battuta", "Quanto viene allungata (sopra lo zero) o accorciata (sotto) ogni battuta. Rosso = "
              "oltre il limite. Clicca una barra per andare a quella battuta. Con un brano già a tempo fisso le barre "
              "sono tutte uguali e vicinissime allo zero."],
             ["Scheda Griglia", "Modalità, battiti per battuta, BPM, arrotondamento, limite, intro, mediana/media "
              "(capitolo 4). Sotto: Correzioni (spostare l'«1», BPM doppio o dimezzato)."],
             ["Scheda Suono", "Effetti Stereo + Calore con i due cursori, ed Export: formato, motore di stretch, marker, "
              "copia con metronomo, report."],
             ["Scheda Analisi", "BPM mediana/media/finale, battute, stretch minimo e massimo, deriva del tempo, "
              "<b>Tempo originale</b> (già fisso o variabile), affidabilità dell'«1», avvisi."],
             ["Registro", "Cosa ha fatto il programma, file salvati (con il motore usato) ed eventuali errori."]],
            [0.24, 0.76])]

s += [P("3. Lavorare con un brano, passo per passo", h2)]
s += steps([
    ("Apri i brani", "Clicca <b>Apri brani</b> (o Ctrl+O) e scegli uno o più file. L'analisi parte da sola: per un "
     "brano di 4 minuti servono pochi secondi."),
    ("Controlla la griglia nella vista Originale", "Le linee gialle devono cadere sui colpi principali (di solito "
     "la cassa) all'inizio di ogni battuta. Guarda anche la scheda Analisi: se l'affidabilità dell'«1» è «bassa», "
     "controlla con più attenzione."),
    ("Correggi se serve", "«1» nel posto sbagliato: tasto destro sul colpo che dovrebbe essere l'«1», oppure ◀ ▶ "
     "in Correzioni. BPM doppio (es. 184 invece di 92): premi ÷2. BPM dimezzato: premi ×2. Con ↺ torni alla "
     "ricerca normale (70–180 BPM)."),
    ("Ascolta e verifica", "Clicca sulla forma d'onda per scegliere da dove partire, attiva <b>Metronomo</b> e premi "
     "Spazio. Nella vista Originale il metronomo segue i battiti rilevati, così senti subito se la griglia è giusta."),
    ("Passa alla vista Sincronizzata", "Clicca <b>Sincronizzato</b> (o premi Tab): BeatSync crea l'anteprima del "
     "risultato. Le linee gialle diventano equidistanti e i colpi ci cadono sopra. Col metronomo deve restare "
     "agganciato dall'inizio alla fine, senza salti."),
    ("Esporta", "<b>Esporta</b> (Ctrl+S) salva il brano selezionato e ti chiede dove. <b>Esporta tutti</b> salva "
     "tutta la lista, nella cartella di ogni originale oppure in una cartella che scegli."),
])
s += note("<b>Effetti Stereo + Calore.</b> Il pulsante Effetti nella barra in alto li attiva e disattiva al volo, "
          "anche durante l'ascolto. Usano solo filtri lineari a fase zero: niente distorsione né compressione. Se il "
          "volume finale supererebbe 0 dB viene abbassato in modo uniforme, e il report indica di quanto.")

s += [P("4. Impostazioni", h2),
      P("Le modifiche si applicano subito: grafico, valori e anteprima si aggiornano da soli. Ogni brano ricorda le "
        "sue impostazioni, e un brano aperto dopo parte da quelle che stai usando."),
      table([["Impostazione", "Cosa fa", "Consiglio"],
             ["Per battuta / Per battito", "Per battuta: allinea l'inizio di ogni battuta e lascia il groove del "
              "batterista dentro la battuta. Per battito: allinea ogni battito, tutto quantizzato.",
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
             ["Formato", "16 bit, 24 bit o 32 bit float.", "24 bit"],
             ["Motore stretch", "<b>Trasparente</b> (automatico): se il brano è già a tempo fisso lo ricampiona "
              "in un colpo solo, senza tagli; altrimenti copia l'originale e corregge il tempo con piccoli tagli "
              "nelle code dei suoni (capitolo 5). <b>Rubber Band</b>: alternativa esterna, più lenta. <b>WSOLA</b>: "
              "elabora tutto il suono, meno limpido.", "Trasparente"],
             ["Ampiezza stereo", "100% = originale, fino a 160%. Allarga l'immagine stereo solo sopra i 150 Hz: i "
              "bassi restano al centro e il brano resta compatibile in mono.", "120–135%"],
             ["Calore", "0–100%. Fino a +3 dB verso i 120 Hz e fino a −2 dB sopra gli 8 kHz.", "30–50%"],
             ["Marker per ogni battuta", "Scrive un marker «Bar 1, Bar 2…» nel WAV (Reaper, Audition, Wavelab).",
              "attivo"],
             ["Copia con metronomo", "Salva anche nome_sync_click.wav con il metronomo sopra.", "a piacere"],
             ["Report e grafico", "Salva un report JSON e un'immagine con lo stretch per battuta.", "attivo"]],
            [0.22, 0.53, 0.25])]

s += [P("5. Come BeatSync corregge il tempo", h2),
      table([["Caso", "Cosa fa BeatSync"],
             ["Brano già a tempo fisso (elettronica, brani suonati col click)",
              "Lo riconosce perché tutti i battiti stanno su una retta, a meno di pochi millisecondi di errore di "
              "misura. Non taglia niente: ricampiona tutto il brano in una volta sola per portarlo al BPM finale. "
              "La differenza è al massimo dello 0,3%, cioè pochi centesimi di semitono, che non si sentono. "
              "Nella scheda Analisi compare «Tempo originale: già fisso»."],
             ["Brano suonato dal vivo",
              "Copia l'originale campione per campione e interviene solo quando lo scarto dalla griglia supera "
              "3 ms. Il taglio (o la ripetizione) cade nella coda del suono, nel punto in cui le due forme d'onda "
              "combaciano, con un crossfade di 10 ms; il tratto saltato o ripetuto non contiene mai un colpo. Se "
              "il taglio si sentirebbe viene rimandato al battito dopo. Gli «1» restano in media entro circa 1 ms "
              "dalla griglia."],
             ["Ritmi sincopati (cassa in 3+3+2, levare forti)",
              "Il rilevamento può agganciarsi per qualche battuta al contrattempo. BeatSync se ne accorge e "
              "riporta tutto il brano sulla stessa fase prima di creare la griglia, così non nascono battute "
              "finte più lunghe o più corte da «correggere»."]],
            [0.28, 0.72])]

s += [P("6. Cosa viene salvato", h2),
      table([["File", "Contenuto"],
             ["nome_sync.wav", "Il brano a tempo fisso, con il BPM nei tag (chunk ACID e ID3 TBPM) e un marker per battuta."],
             ["nome_sync_click.wav", "La stessa versione con il metronomo (solo se attivato)."],
             ["nome_sync_report.json", "BPM, battute, stretch di ogni battuta, motore usato, tempo già fisso sì/no, "
              "effetti applicati, avvisi."],
             ["nome_sync_battute.png", "Grafico della durata delle battute prima e dopo."]],
            [0.3, 0.7])]
s += note("Il file originale non viene mai modificato. Nel software audio imposta il progetto allo stesso BPM del "
          "file: molti programmi, come Ableton e FL Studio, lo leggono da soli dal tag ACID.")

s += [P("7. Comandi rapidi", h2),
      KeepTogether(table([["Comando", "Azione"],
             ["Clic sulla forma d'onda", "Sceglie il punto da cui parte l'ascolto"],
             ["Tasto destro", "Imposta qui l'«1» (solo nella vista Originale)"],
             ["Rotellina / Ctrl + rotellina", "Scorre / zoom attorno al puntatore"],
             ["Spazio", "Play / Stop"],
             ["← / →", "Scorre la vista"],
             ["+ / −", "Zoom avanti / indietro"],
             ["Tab", "Passa da Originale a Sincronizzato e viceversa"],
             ["Ctrl+O / Ctrl+S", "Apri brani / Esporta"],
             ["«8 battute» / «Tutto»", "Mostra 8 battute / tutto il brano"]],
            [0.35, 0.65]))]

s += [P("8. Problemi comuni", h2),
      table([["Problema", "Soluzione"],
             ["Windows: «Windows ha protetto il PC»", "Ulteriori informazioni → Esegui comunque (capitolo 1)."],
             ["BeatSync.exe sparisce dopo averlo copiato", "L'antivirus l'ha messo in quarantena: ripristinalo dalla "
              "Cronologia protezione di Sicurezza di Windows."],
             ["Mac: «sviluppatore non identificato» o «app danneggiata»", "Tasto destro → Apri → Apri, oppure "
              "Privacy e sicurezza → Apri comunque, oppure il comando xattr del capitolo 1."],
             ["Il BPM è il doppio o la metà", "Premi ÷2 o ×2 in Correzioni."],
             ["L'«1» cade sul 2, 3 o 4", "Tasto destro sul colpo giusto nella vista Originale, oppure ◀ ▶."],
             ["Molte battute rosse", "Il brano cambia tempo di proposito (rallentando, break) oppure c'è un errore di "
              "rilevamento in quel punto. Clicca le barre rosse e ascolta."],
             ["Avviso «il tempo deriva»", "Il brano accelera o rallenta molto dall'inizio alla fine: con un solo BPM gli "
              "estremi vengono stirati molto. Valuta di dividerlo."],
             ["Il risultato «saltella»", "Controlla nella vista Originale che le linee gialle siano sui colpi giusti e "
              "correggi l'«1». Usa la modalità Per battuta e il motore Trasparente."],
             ["Non si sente nulla", "Controlla il volume e l'uscita audio predefinita del sistema."],
             ["Il programma non si apre o si chiude", "Il dettaglio dell'errore è in "
              "%LOCALAPPDATA%\\BeatSync\\beatsync.log (Windows). Mandalo a chi ti ha dato il programma."]],
            [0.34, 0.66])]

s += [P("9. Per chi sviluppa: creare i pacchetti", h2),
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
        "<b>BeatSync_Windows.zip</b>, <b>BeatSync_Mac_Intel.zip</b> e <b>BeatSync_Mac_AppleSilicon.zip</b>, tutti "
        "con ffmpeg incluso. Si scaricano dalla scheda <b>Actions</b> del repository, aprendo l'ultima esecuzione "
        "riuscita (sezione <i>Artifacts</i>). Creando un tag <font face='M'>v0.5</font>, <font face='M'>v0.6</font>… "
        "i tre file vengono pubblicati anche nella scheda <b>Releases</b>."),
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
