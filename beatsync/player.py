"""Riproduzione audio.

Ordine dei motori: sounddevice (incluso nell'exe e nell'app) → winsound (Windows) →
afplay (Mac) / ffplay / aplay (Linux).

Con sounddevice la posizione mostrata segue i campioni che arrivano davvero alle
casse (contando la latenza della scheda audio), quindi la linea di ascolto e il
suono restano allineati. Con gli altri motori la posizione è solo stimata.

Niente gracchi (0.9.9, 0.9.10): la scheda audio lavora con un buffer di LATENZA secondi (con
il minimo possibile, appena il programma calcola altro in sottofondo, i primi blocchi
arrivano in ritardo e si sente gracchiare); l'audio entra con una dissolvenza di 10 ms
all'avvio e ogni salto è una breve dissolvenza incrociata (niente «clic»).

Dalla 0.9.11 con sounddevice l'audio suona in un processo separato (audio_processo):
lì niente lo interrompe, qualsiasi cosa faccia il programma. Se il processo non parte
o si ferma, si torna all'ascolto nel processo del programma, come prima.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

from .wavtags import write_wav


from .audio_processo import SchedaOccupata  # noqa: E402


def uscite():
    """Nomi delle uscite audio (del sistema audio predefinito: su Windows MME, sul Mac
    Core Audio). [] se sounddevice non c'è."""
    try:
        import sounddevice as sd
        api = sd.default.hostapi
        nomi = []
        for d in sd.query_devices():
            if d["max_output_channels"] > 0 and d["hostapi"] == api and d["name"] not in nomi:
                nomi.append(d["name"])
        return nomi
    except Exception:  # noqa: BLE001
        return []


def messaggio_scheda(uscita, errore):
    quale = f"«{uscita}»" if uscita else "predefinita"
    return (f"La scheda audio {quale} è occupata da un altro programma (per esempio Traktor) "
            f"o non è disponibile. Chiudi l'altro programma oppure scegli un'altra uscita in "
            f"Informazioni → Impostazioni → Uscita audio. ({errore})")


class Player:
    PROCESSO = True          # audio in un processo separato (se sounddevice c'è)
    FINTO = False            # prove: processo con una scheda audio finta
    LATENZA_PROCESSO = 0.2   # s di buffer nel processo audio (lì niente lo interrompe)

    def __init__(self):
        self._sd = None
        try:
            import sounddevice as sd  # opzionale
            sd.query_devices()
            self._sd = sd
        except Exception:
            self._sd = None
        self._proc = None
        self._tmp = None
        self._stream = None
        self._buf = None            # tutto il brano (si salta dentro senza ripartire)
        self._idx = 0               # prossimo campione da mandare alla scheda
        self._seek_to = None        # salto chiesto, lo esegue la callback al blocco dopo
        self._swap = None           # A/B: (audio, clic, campione) da prendere al blocco dopo
        self._src = None            # (audio, sr, clic) dell'ultimo play, per gli altri motori
        self._click = None          # metronomo (mono, lungo come il brano), mixato dal vivo
        self.click_gain = 0.0       # volume del metronomo (0 = spento)
        self._fade_in = 0           # campioni di dissolvenza in entrata ancora da fare
        self._cb_frame = 0          # primo campione dell'ultimo blocco mandato
        self._cb_dac = 0.0          # quando quel blocco arriva alle casse (orologio dello stream)
        self._t_start = None
        self._pos0 = 0.0
        self._dur = 0.0
        self.backend = self._detect()
        # processo audio separato
        self._remoto = None
        self._remoto_no = False      # non è partito: non si riprova
        self._r_lock = threading.Lock()
        self._r_gen = 0
        self._r_play = False
        self._r_attesa = 0.0
        self._r_sr = 44100
        self.motivo_locale = ""      # perché si suona nel processo del programma
        self.uscita = ""             # nome dell'uscita audio ("" = quella predefinita)

    # ------------------------------------------------------------ processo audio
    def _usa_remoto(self):
        """Il processo audio, avviato la prima volta; None se non si usa."""
        if self.backend != "sounddevice" or not self.PROCESSO or self._remoto_no:
            return None
        from . import audio_processo
        if not audio_processo.processo_disponibile():
            return None
        with self._r_lock:
            if self._remoto is not None and not self._remoto.vivo:
                self._spegni_remoto("il processo audio si è fermato")
            if self._remoto is None and not self._remoto_no:
                try:
                    self._remoto = audio_processo.Remoto(self.LATENZA_PROCESSO, finto=self.FINTO)
                except Exception as e:  # noqa: BLE001
                    self._remoto_no = True
                    self.motivo_locale = f"{type(e).__name__}: {e}"
            return self._remoto

    def precarica(self, audio, click=None):
        """Mette subito l'audio pronto (e il metronomo) nella memoria del processo audio,
        così il play non deve copiarlo e parte subito. Si chiama dal thread che prepara
        l'ascolto."""
        try:
            r = self._usa_remoto()
            if r is not None:
                r.desc(audio, in_uso=(click,))
                r.desc(click, in_uso=(audio,))
        except Exception:  # noqa: BLE001
            pass

    def prepara_processo(self):
        """Avvia il processo audio in anticipo (all'apertura della finestra), così il
        primo play non aspetta."""
        try:
            self._usa_remoto()
        except Exception:  # noqa: BLE001
            pass

    def _spegni_remoto(self, motivo):
        r, self._remoto = self._remoto, None
        self._remoto_no = True
        self._r_play = False
        self.motivo_locale = str(motivo)
        if r is not None:
            try:
                r.chiudi()
            except Exception:  # noqa: BLE001
                pass

    @property
    def in_processo(self):
        """True se l'ascolto passa dal processo audio separato."""
        return self._remoto is not None

    def _r_stato(self, i):
        r = self._remoto
        return None if r is None or r.st is None else float(r.st[i])

    def _r_manda(self, *msg):
        try:
            self._remoto.manda(*msg)
            return True
        except Exception as e:  # noqa: BLE001
            self._spegni_remoto(e)
            return False

    def _detect(self):
        if self._sd:
            return "sounddevice"
        if sys.platform.startswith("win"):
            return "winsound"
        for exe in ("afplay", "ffplay", "aplay"):
            if shutil.which(exe):
                return exe
        return None

    @property
    def available(self):
        return self.backend is not None

    @property
    def playing(self):
        if self._remoto is not None:
            if not self._r_play:
                return False
            if not self._remoto.vivo:
                self._spegni_remoto("il processo audio si è fermato")
                return False
            from .audio_processo import S_GEN, S_SUONA
            if self._r_stato(S_GEN) != self._r_gen:
                return True                       # comando non ancora eseguito
            if self._r_stato(S_SUONA) != 1.0:
                self._r_play = False
                return False
            return True
        if self._stream is not None:
            try:
                return bool(self._stream.active)
            except Exception:
                return False
        if self._t_start is None:
            return False
        if time.monotonic() - self._t_start >= self._dur:
            self._t_start = None
            return False
        return True

    def position(self):
        """Posizione corrente (s) nel brano, o None se fermo."""
        if not self.playing:
            return None
        if self._remoto is not None:
            from .audio_processo import S_CAMPIONE, S_GEN, S_QUANDO
            if self._r_stato(S_GEN) != self._r_gen:
                return self._r_attesa             # play/salto/A/B non ancora eseguito
            heard = (self._r_stato(S_CAMPIONE) / self._r_sr
                     + (time.monotonic() - self._r_stato(S_QUANDO)))
            return min(max(0.0, heard), self._dur)
        st = self._stream
        if st is not None:
            if self._swap is not None:               # scambio A/B non ancora eseguito
                return self._swap[2] / self._sr
            if self._seek_to is not None:            # salto non ancora eseguito
                return self._seek_to / self._sr
            try:
                if self._cb_dac > 0:
                    heard = self._cb_frame / self._sr + (st.time - self._cb_dac)
                else:                        # la scheda non dà i tempi: si usa la latenza
                    heard = self._idx / self._sr - float(st.latency)
            except Exception:
                heard = self._idx / self._sr
            return self._pos0 + min(max(0.0, heard), self._dur)
        return self._pos0 + (time.monotonic() - self._t_start)

    def _blocco(self, buf, click, i, n):
        """n campioni da buf a partire da i, con il metronomo mixato (copia)."""
        g = self.click_gain
        blk = np.array(buf[i:i + n], dtype=np.float32, copy=True)
        if click is not None and g > 0 and n:
            blk += (g * click[i:i + n])[:, None]
            np.clip(blk, -1, 1, out=blk)
        return blk

    def _play_stream(self, seg, sr, i0=0):
        sd = self._sd
        self._buf, self._idx, self._sr = seg, i0, sr
        self._seek_to = None
        self._swap = None
        self._fade_in = self._xf(sr)
        self._cb_frame, self._cb_dac = i0, 0.0

        def callback(outdata, frames, time_info, status):
            sw = self._swap
            if sw is not None:
                # A/B: dall'audio di prima a quello nuovo, nello stesso blocco, con una
                # breve dissolvenza incrociata (niente buco e niente «clic»)
                self._swap = None
                self._seek_to = None
                nb, nk, j = sw
                i_old = self._idx
                old = self._blocco(self._buf, self._click, i_old,
                                   max(0, min(frames, len(self._buf) - i_old)))
                self._buf, self._click = nb, nk
                i = j
                n = max(0, min(frames, len(nb) - i))
                new = self._blocco(nb, nk, i, n)
                m = min(len(old), n, self._xf(self._sr))
                if m:
                    r = np.linspace(0.0, 1.0, m, dtype=np.float32)[:, None]
                    new[:m] = old[:m] * (1.0 - r) + new[:m] * r
                outdata[:n] = new
            else:
                j = self._seek_to
                if j is not None:
                    self._seek_to = None
                    i = j
                else:
                    i = self._idx
                n = max(0, min(frames, len(self._buf) - i))
                k, g = self._click, self.click_gain
                if k is not None and g > 0 and n:
                    blk = self._buf[i:i + n] + (g * k[i:i + n])[:, None]
                    np.clip(blk, -1, 1, out=blk)
                    outdata[:n] = blk
                else:
                    outdata[:n] = self._buf[i:i + n]
            f = self._fade_in
            if f > 0 and n:
                tot = self._xf(self._sr)
                m = min(n, f)
                a = tot - f
                outdata[:m] *= (np.arange(a, a + m, dtype=np.float32) / tot)[:, None]
                self._fade_in = f - m
            if n < frames:
                outdata[n:] = 0
            self._cb_frame = i
            try:
                self._cb_dac = float(time_info.outputBufferDacTime)
            except Exception:
                self._cb_dac = 0.0
            self._idx = i + n
            if n < frames:
                raise sd.CallbackStop

        kw = {}
        if self.uscita and hasattr(sd, "query_devices"):
            i = _indice_uscita(sd, self.uscita)
            if i is not None:
                kw["device"] = i
        try:
            self._stream = sd.OutputStream(samplerate=sr, channels=seg.shape[1],
                                           dtype="float32", callback=callback,
                                           latency=self.LATENZA, **kw)
            self._stream.start()
        except Exception as e:  # noqa: BLE001
            self._stream = None
            raise SchedaOccupata(messaggio_scheda(self.uscita, e)) from e

    @staticmethod
    def prepare(audio):
        """Audio pronto per la scheda (float32, canali, tra −1 e 1). Chi riproduce più
        volte lo stesso audio lo prepara una volta sola e lo passa a play()."""
        y = np.clip(audio, -1, 1).astype(np.float32, copy=False)
        if y.ndim == 1:
            y = y[:, None]
        return np.ascontiguousarray(y)

    def play(self, audio, sr, start=0.0, prepared=False, click=None, click_gain=0.0):
        """prepared=True: audio già passato da prepare() (non si copia di nuovo).
        click: metronomo mono lungo come audio, mixato dal vivo con volume click_gain
        (si cambia durante l'ascolto con set_click_gain, senza ripartire)."""
        self.stop()
        if not self.available:
            raise RuntimeError("Nessun motore audio disponibile per l'ascolto.")
        i0 = int(max(0.0, start) * sr)
        if i0 >= len(audio):
            return
        self._click = None if click is None else np.asarray(click, np.float32)
        self.click_gain = float(click_gain)
        if self.backend == "sounddevice":
            # tutto il brano nella scheda, a partire da i0: un salto è immediato (seek)
            full = audio if prepared else self.prepare(audio)
            self._src = (full, sr, self._click)
            self._pos0 = 0.0
            self._dur = len(full) / sr
            r = self._usa_remoto()
            if r is not None:
                try:
                    self._r_gen += 1
                    g = self._r_gen
                    ad = r.desc(full, in_uso=(self._click,))
                    kd = r.desc(self._click, in_uso=(full,))
                    r.manda("play", g, ad, kd, sr, i0, self.click_gain, self.uscita)
                    self._r_sr, self._r_attesa, self._r_play = sr, i0 / sr, True
                    r.risposta(g)
                    self._t_start = time.monotonic()
                    return
                except SchedaOccupata as e:
                    self._r_play = False            # il processo va: è la scheda che non si apre
                    raise SchedaOccupata(messaggio_scheda(self.uscita, e)) from e
                except Exception as e:  # noqa: BLE001
                    self._spegni_remoto(e)          # si suona qui, come prima
            self._play_stream(full, sr, i0)
            self._t_start = time.monotonic()
            return
        self._src = (audio, sr, self._click)
        seg = audio[i0:]
        if self._click is not None and self.click_gain > 0:
            seg = (seg if seg.ndim == 2 else seg[:, None]) + \
                (self.click_gain * self._click[i0:i0 + len(seg)])[:, None]
        seg = self.prepare(seg)
        self._pos0 = i0 / sr
        self._dur = len(seg) / sr
        fd, self._tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        write_wav(self._tmp, seg, sr, bits=16)
        if self.backend == "winsound":
            import winsound
            winsound.PlaySound(self._tmp, winsound.SND_FILENAME | winsound.SND_ASYNC)
        elif self.backend == "ffplay":
            self._proc = subprocess.Popen(
                ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", self._tmp])
        else:
            self._proc = subprocess.Popen([self.backend, self._tmp])
        self._t_start = time.monotonic()

    def seek(self, pos):
        """Salta a pos (s) senza fermare l'ascolto. Con sounddevice è immediato; con
        gli altri motori riparte da lì. False se non si stava ascoltando."""
        if not self.playing:
            return False
        if self._remoto is not None:
            j = int(min(max(0.0, pos) * self._r_sr, max(0, self._dur * self._r_sr - 1)))
            self._r_gen += 1
            self._r_attesa = j / self._r_sr
            return self._r_manda("seek", self._r_gen, j)
        if self._stream is not None and self._buf is not None:
            # come lo scambio A/B, ma sullo stesso audio: dissolvenza incrociata di 10 ms
            # dal punto di prima a quello nuovo (niente «clic» nel salto)
            sw = self._swap                     # uno scambio A/B ancora da fare: si salta
            nb, nk = (sw[0], sw[1]) if sw is not None else (self._buf, self._click)
            j = int(min(max(0.0, pos) * self._sr, max(0, len(nb) - 1)))
            self._swap = (nb, nk, j)
            self._cb_dac = 0.0
            return True
        if self._src is not None:
            audio, sr, click = self._src
            self.play(audio, sr, pos, prepared=True, click=click, click_gain=self.click_gain)
            return True
        return False

    XFADE = 441            # campioni di dissolvenza (10 ms a 44,1 kHz): avvio, salti, A/B
    LATENZA = 0.25         # s di buffer della scheda audio (la linea di ascolto ne tiene conto)

    @staticmethod
    def _xf(sr):
        """Campioni di dissolvenza: 10 ms alla frequenza del brano."""
        return max(8, int(round(0.01 * sr)))

    def switch(self, audio, sr, pos, prepared=False, click=None):
        """A/B: continua l'ascolto con un altro audio (stesso brano, altra versione) da
        pos (s), senza fermare l'uscita audio. True se fatto; False se con questo motore
        o in questo momento non si può (chi chiama allora riparte con play())."""
        if self._remoto is not None and self.playing and self._src is not None:
            full = audio if prepared else self.prepare(audio)
            prima = self._src[0]
            if sr != self._r_sr or full.ndim != 2 or full.shape[1] != prima.shape[1]:
                return False
            j = int(min(max(0.0, pos) * sr, max(0, len(full) - 1)))
            k = None if click is None else np.asarray(click, np.float32)
            try:
                ad = self._remoto.desc(full, in_uso=(k, prima, self._src[2]))
                kd = self._remoto.desc(k, in_uso=(full, prima, self._src[2]))
            except Exception as e:  # noqa: BLE001
                self._spegni_remoto(e)
                return False
            self._src = (full, sr, k)
            self._click = k
            self._dur = len(full) / sr
            self._r_gen += 1
            self._r_attesa = j / sr
            return self._r_manda("switch", self._r_gen, ad, kd, j)
        if not self.playing or self._stream is None or self._buf is None:
            return False
        full = audio if prepared else self.prepare(audio)
        if sr != self._sr or full.ndim != 2 or full.shape[1] != self._buf.shape[1]:
            return False
        j = int(min(max(0.0, pos) * sr, max(0, len(full) - 1)))
        k = None if click is None else np.asarray(click, np.float32)
        self._src = (full, sr, k)
        self._dur = len(full) / sr
        self._cb_dac = 0.0
        self._swap = (full, k, j)
        return True

    def set_click(self, click):
        """Nuovo metronomo durante l'ascolto (griglia corretta), senza fermarsi. True se
        fatto subito (sounddevice); False con gli altri motori."""
        if self._remoto is not None and self._src is not None:
            k = None if click is None else np.asarray(click, np.float32)
            try:
                kd = self._remoto.desc(k, in_uso=(self._src[0],))
            except Exception as e:  # noqa: BLE001
                self._spegni_remoto(e)
                return False
            self._click = k
            self._src = (self._src[0], self._src[1], k)
            return self._r_manda("click", kd)
        if self._stream is None or self._buf is None:
            return False
        self._click = None if click is None else np.asarray(click, np.float32)
        if self._src is not None:
            self._src = (self._src[0], self._src[1], self._click)
        return True

    def set_click_gain(self, gain):
        """Volume del metronomo durante l'ascolto. True se cambia subito (sounddevice);
        False se con questo motore bisogna ripartire perché si senta."""
        self.click_gain = float(gain)
        if self._remoto is not None:
            return self._r_manda("gain", self.click_gain)
        return self._stream is not None
    def stop(self):
        if self._remoto is not None and self._r_play:
            self._r_gen += 1
            self._r_play = False
            self._r_manda("stop", self._r_gen)
        if self._stream is not None:
            try:
                self._stream.abort()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        elif self.backend == "winsound":
            try:
                import winsound
                winsound.PlaySound(None, 0)
            except Exception:
                pass
        if self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None
        self._t_start = None
        if self._tmp:
            try:
                os.remove(self._tmp)
            except OSError:
                pass  # su Windows può essere ancora in uso: verrà rimosso dopo
            self._tmp = None


def _indice_uscita(sd, nome):
    """Indice dell'uscita con quel nome nel sistema audio predefinito, o None."""
    try:
        api = sd.default.hostapi
        for i, d in enumerate(sd.query_devices()):
            if d["name"] == nome and d["max_output_channels"] > 0 and d["hostapi"] == api:
                return i
    except Exception:  # noqa: BLE001
        pass
    return None
