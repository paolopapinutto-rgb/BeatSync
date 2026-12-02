# Da fare – prossima release

0.9.2 (ramo lavoro-0.9.2), richiesta da Paolo il 02/12/2026: Engine DJ (beta) nella
build normale, spenta di base e con avviso – FATTO, da provare con l'exe di prova.

0.9.1 (ramo fix-0.9.1, unito in main), richiesta da Paolo il 01/12/2026 – FATTO,
pubblicazione programmata il 02/12/2026 alle 12:00 (suo ok):
griglia che deriva verso la fine, griglia sopra l'onda, cue sulla griglia e
trascinabili, clic che sposta l'ascolto, metronomo con volume e LED, logo di avvio.
Ancora da fare (approvato da Paolo, non ancora fatto):
- trascinare le linee della griglia anche nella vista Sincronizzato (ora solo Originale);
- cambiando un effetto durante l'ascolto c'è ancora una pausa (la nuova combinazione va
  elaborata la prima volta) → elaborare a pezzi dal punto di ascolto.

0.9 (ramo lavoro-0.9), richiesta da Paolo il 01/12/2026 – FATTO, da pubblicare con il suo ok:
bottoni allineati, semaforo, ascolto A/B, cue manuali colorati, tonalità Camelot,
volume in LUFS (−14 di base), copertina nei WAV, aggiornamento in un clic, inglese.
Da provare a mano: cue in Serato e Rekordbox, import in Engine DJ, aggiornamento in
un clic con una release vera.

Già pronto sul ramo main (non ancora pubblicato):
- Impostazioni generali ricordate tra un avvio e l'altro (impostazioni.json).

In prova (ramo beta-engine, beta solo per Paolo):
- Griglia scritta nel database di Engine DJ: da confermare su Engine DJ vero prima di
  portarla in main.

Richiesto da Paolo (29/11/2026) – FATTO sul ramo effetti-0.7.1:
- **Gain finale a 0 dB**: opzione per portare il volume finale al massimo senza
  distorcere (normalizzazione del picco a **−0,3 dBFS**, deciso da Paolo il 29/11/2026:
  margine per lettori e MP3).
- **Compressore negli effetti**: leggero, "senza stravolgere" il brano (pochi dB di
  riduzione, attacco/rilascio morbidi), con la sua casella per abilitarlo come gli
  altri effetti, e senza toccare il risultato quando è spento.
