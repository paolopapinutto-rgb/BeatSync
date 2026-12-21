"""Ascolto: audio pronto, metronomo, A/B e correzioni senza fermarsi. Usato dalle due
finestre (classica Tk e nuova Qt).

- L'audio con gli effetti e il metronomo si preparano e si tengono da parte separati:
  una correzione della griglia cambia solo il metronomo (vista Originale), quindi non si
  rifanno gli effetti su tutto il brano.
- La preparazione gira in un thread suo («corsia dell'ascolto»), così non aspetta e non
  fa aspettare l'analisi e le altre operazioni della finestra.
- Mentre si ascolta, l'altra versione (Originale/Sincronizzata) si prepara per l'A/B.
- Dopo una correzione o un cambio di effetti si continua ad ascoltare: il metronomo
  cambia al volo; se cambia l'audio, quello nuovo si prepara e il lettore ci passa senza
  interruzioni (Player.switch), nello stesso punto del brano.

La finestra passa `post(fn)`, che esegue fn nel thread dell'interfaccia, e riceve
notizie con `on_change()` (pulsante Ascolta/Stop, lucina) e `on_status(testo)`.
"""
import queue
import threading
import time
import traceback

import numpy as np

from . import effects
from .player import Player, SchedaOccupata
from .session import FX_FIELDS, click_track


class _Uguale:
    """Confronto per identità dentro una chiave (un oggetto è uguale solo a sé stesso)."""
    __slots__ = ("obj",)

    def __init__(self, obj):
        self.obj = obj

    def __eq__(self, other):
        return isinstance(other, _Uguale) and other.obj is self.obj

    def __hash__(self):
        return id(self.obj)


def chiave_audio(t, synced):
    """Cosa determina l'audio con gli effetti: il brano (anche tagliato), la versione,
    la griglia solo per la versione sincronizzata, gli effetti."""
    s = t.settings
    fx = tuple(repr(getattr(s, f, None)) for f in FX_FIELDS)
    griglia = t._key() if (synced and t.analyzed) else None
    return (_Uguale(t), _Uguale(t.audio), bool(synced), griglia, fx, bool(s.elastic))


def chiave_click(t, synced):
    """Cosa determina il metronomo: il brano, la versione e la griglia."""
    return (_Uguale(t), _Uguale(t.audio), bool(synced), t._key() if t.analyzed else None)


def griglia(t, synced):
    if not t.analyzed:
        return [], []
    times, down, _ = t.grid_synced() if synced else t.grid_original()
    return np.asarray(times, float), np.asarray(down, bool)


class Ascolto:
    ATTESA_ALTRA = 1.0     # s dopo il play prima di preparare l'altra versione per l'A/B

    def __init__(self, post, on_change=None, on_status=None, player=None, on_errore=None):
        self.player = player if player is not None else Player()
        self.post = post
        self.on_change = on_change or (lambda: None)
        self.on_status = on_status or (lambda testo: None)
        # la scheda audio non si apre (occupata da un altro programma): la finestra lo dice
        self.on_errore = on_errore or (lambda testo: self.on_status("✗ " + testo))
        self.in_preparazione = False   # play chiesto, audio ancora da preparare (avviso)
        self.track = None          # brano che si sta ascoltando
        self.synced = False        # versione che si sta ascoltando
        self.led_grid = None       # (tempi, «1») della griglia che si sente, per la lucina
        self.click_gain = 0.0
        self._audio = {}           # versione -> (chiave, audio pronto)
        self._click = {}           # versione -> (chiave, metronomo)
        self._ancore = None        # (src, tgt) del piano della versione sincronizzata in ascolto
        self._audio_id = None      # audio del brano in ascolto (un taglio lo cambia)
        self._gen = 0              # richiesta più recente: le vecchie non partono più
        self.busy = 0
        self._q = queue.Queue()
        threading.Thread(target=self._corsia, daemon=True, name="BeatSync-ascolto").start()

    # ------------------------------------------------------------ corsia dell'ascolto
    def _corsia(self):
        while True:
            testo, fn, done = self._q.get()
            if testo:
                self.post(lambda testo=testo: self.on_status(testo))
            try:
                res = fn()
                self.post(lambda res=res, done=done: self._fine(done, res, None))
            except Exception as e:  # noqa: BLE001
                tb = traceback.format_exc()
                self.post(lambda e=e, tb=tb, done=done: self._fine(done, None, (e, tb)))

    def _fine(self, done, res, err):
        self.busy = max(0, self.busy - 1)
        if not self.busy:
            self.on_status(None)
        if err is not None:
            self.in_preparazione = False
            self.on_status(f"✗ Ascolto: {err[0]}")
            self.on_change()
            return
        if done:
            done(res)

    def _in_corsia(self, testo, fn, done):
        self.busy += 1
        self._q.put((testo, fn, done))

    def svuota(self):
        """Brano cambiato: l'audio pronto non serve più."""
        self._audio, self._click = {}, {}

    # ------------------------------------------------------------ preparazione
    def _pronto(self, t, synced):
        """(audio, metronomo) se già pronti per lo stato attuale del brano, altrimenti None."""
        a = self._audio.get(synced)
        c = self._click.get(synced)
        if a is None or a[0] != chiave_audio(t, synced):
            return None
        if c is None or c[0] != chiave_click(t, synced):
            return None
        return a[1], c[1]

    def _prepara(self, t, synced, ka, kc):
        """Nel thread dell'ascolto: rifà solo quello che è cambiato. → (ka, y, kc, click)."""
        a = self._audio.get(synced)
        if a is not None and a[0] == ka:
            y = a[1]
        else:
            if synced:
                y = t.render_preview(fast=True)
            else:
                y = t.audio
            if not t.settings.elastic:
                y, _ = effects.apply(y, t.sr, t.settings)
            y = Player.prepare(y)
        c = self._click.get(synced)
        if c is not None and c[0] == kc:
            click = c[1]
        else:
            times, down = griglia(t, synced)
            click = click_track(len(y), t.sr, times, down, gain=1.0) if len(times) else None
        # subito nella memoria del processo audio: il play non dovrà copiarlo
        precarica = getattr(self.player, "precarica", None)
        if precarica is not None:
            precarica(y, click)
        return ka, y, kc, click

    def _metti(self, t, synced, res):
        ka, y, kc, click = res
        self._audio[synced] = (ka, y)
        self._click[synced] = (kc, click)

    # ------------------------------------------------------------ comandi
    @property
    def playing(self):
        return bool(self.player.playing)

    def position(self):
        return self.player.position() if self.player.playing else None

    def play(self, t, synced, start):
        """Ascolta t (versione synced) da start (s)."""
        self._gen += 1
        gen = self._gen
        pronto = self._pronto(t, synced)
        if pronto is not None:
            self._suona(t, synced, pronto[0], pronto[1], start)
            return
        self.player.stop()
        self.in_preparazione = True
        self.on_change()
        ka, kc = chiave_audio(t, synced), chiave_click(t, synced)

        def done(res):
            self._metti(t, synced, res)
            if gen == self._gen:
                self._suona(t, synced, res[1], res[3], start)
        self._in_corsia("Preparo l'ascolto…", lambda: self._prepara(t, synced, ka, kc), done)

    def _suona(self, t, synced, y, click, start):
        self.in_preparazione = False
        try:
            self.player.play(y, t.sr, start, prepared=True, click=click,
                             click_gain=self.click_gain)
        except SchedaOccupata as e:
            self.on_change()
            self.on_errore(str(e))
            return
        self._segna(t, synced)
        self.on_change()
        self.prepara_altra()

    def _segna(self, t, synced):
        """Cosa si sta ascoltando: brano, versione, griglia della lucina, piano."""
        self.track, self.synced = t, bool(synced)
        self.led_grid = griglia(t, synced) if t.analyzed else None
        self._audio_id = t.audio
        p = t.plan
        self._ancore = ((np.array(p.src_anchor, float), np.array(p.tgt_anchor, float))
                        if (synced and p is not None) else None)

    def stop(self):
        self._gen += 1
        self.in_preparazione = False
        self.player.stop()
        self.on_change()

    def seek(self, pos):
        return self.player.seek(pos)

    def set_click_gain(self, g):
        self.click_gain = float(g)
        return self.player.set_click_gain(self.click_gain)

    def prepara_altra(self):
        """Mentre si ascolta una versione, l'altra si prepara (per l'A/B)."""
        t = self.track
        if t is None or not t.analyzed:
            return
        altra = not self.synced
        if altra and t.settings.elastic:
            return
        if self._pronto(t, altra) is not None:
            return
        ka, kc = chiave_audio(t, altra), chiave_click(t, altra)
        t_play = time.monotonic()

        def prepara():
            # lascia partire bene l'ascolto prima di mettersi a calcolare (i primi
            # blocchi audio devono arrivare in tempo alla scheda)
            attesa = self.ATTESA_ALTRA - (time.monotonic() - t_play)
            if attesa > 0:
                time.sleep(attesa)
            return self._prepara(t, altra, ka, kc)
        self._in_corsia("Preparo l'altra versione per A/B…", prepara,
                        lambda res: self._metti(t, altra, res))

    def scambia(self, t, synced, pos):
        """A/B senza interruzioni, se l'altra versione è pronta. → True se fatto."""
        pronto = self._pronto(t, synced)
        cambia = getattr(self.player, "switch", None)
        if pronto is None or cambia is None or not self.player.playing:
            return False
        if not cambia(pronto[0], t.sr, pos, prepared=True, click=pronto[1]):
            return False
        self._segna(t, synced)
        self.on_change()
        return True

    def _pos_originale(self, pos):
        """Posizione nell'originale della posizione pos della versione che si sente."""
        if not self.synced or self._ancore is None:
            return pos
        src, tgt = self._ancore
        sr = self.track.sr
        return float(np.interp(pos * sr, tgt, src) / sr)

    def rinnova(self, map_to_synced):
        """Dopo una correzione o un cambio di effetti del brano in ascolto: si continua
        ad ascoltare. Solo il metronomo è cambiato → cambia al volo. Anche l'audio →
        si prepara e poi si passa a quello nuovo senza interruzioni.
        map_to_synced(t, s): posizione nell'originale → nella versione sincronizzata
        (piano attuale del brano)."""
        t = self.track
        if not (self.player.playing and t is not None):
            return
        if t.audio is not self._audio_id or (self.synced and not t.analyzed):
            self.stop()                    # tagliato: il tempo del brano è un altro
            return
        synced = self.synced
        self._gen += 1
        gen = self._gen
        ka, kc = chiave_audio(t, synced), chiave_click(t, synced)
        a = self._audio.get(synced)
        stesso_audio = a is not None and a[0] == ka

        def done(res):
            self._metti(t, synced, res)
            if gen != self._gen or self.track is not t or self.synced != synced \
                    or not self.player.playing:
                return
            if stesso_audio and hasattr(self.player, "set_click"):
                if self.player.set_click(res[3]):
                    self._segna(t, synced)
                    self.on_change()
                    self.prepara_altra()
                    return
            pos = self.player.position()
            if pos is None:
                return
            nuova = map_to_synced(t, self._pos_originale(pos)) if synced else pos
            cambia = getattr(self.player, "switch", None)
            if cambia is not None and cambia(res[1], t.sr, nuova, prepared=True, click=res[3]):
                self._segna(t, synced)
                self.on_change()
                self.prepara_altra()
                return
            self.play(t, synced, nuova)        # altri motori audio: si riparte da lì
        self._in_corsia("Aggiorno l'ascolto…" if not stesso_audio else None,
                        lambda: self._prepara(t, synced, ka, kc), done)
