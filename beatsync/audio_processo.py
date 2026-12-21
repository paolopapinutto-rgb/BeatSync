"""Ascolto in un processo separato (0.9.11).

L'audio non suona più nel processo del programma: lì la finestra, l'analisi e la
preparazione dell'A/B tengono occupato Python e la scheda audio, a tratti senza dati,
gracchiava. Qui suona in un processo tutto suo, che fa solo questo: niente lo può
interrompere.

- L'audio (e il metronomo) passano in memoria condivisa, una volta per versione.
- Il programma manda solo comandi: play, salto, A/B, metronomo, volume del
  metronomo, stop.
- Il processo scrive in memoria condivisa quale campione sta arrivando alle casse e
  quando: da lì il programma ricava la linea dell'ascolto.

Il codice del processo è il testo CODICE qui sotto, eseguito con exec(): così parte
anche con una base installata prima della 0.9.11 (che non contiene questo modulo),
perché non deve importare niente di BeatSync.
"""
import atexit
import os
import threading
import time

import numpy as np

# stato condiviso (float64): generazione applicata, sta suonando, primo campione
# dell'ultimo blocco, quando arriva alle casse (time.monotonic), frequenza,
# errore, ultimo campione mandato (per le prove), riservato
S_GEN, S_SUONA, S_CAMPIONE, S_QUANDO, S_SR, S_ERRORE, S_PROVA = range(7)
N_STATO = 8

CODICE = r'''
import sys
import threading
import time

import numpy as np

S_GEN, S_SUONA, S_CAMPIONE, S_QUANDO, S_SR, S_ERRORE, S_PROVA = range(7)


class _Mem:
    """Memoria condivisa aperta da qui (la crea e la libera il programma)."""
    def __init__(self, tipo, nome, size):
        self.tipo, self._f = tipo, None
        if tipo == "shm":
            from multiprocessing import shared_memory
            try:
                self._m = shared_memory.SharedMemory(name=nome, track=False)   # 3.13+
            except TypeError:
                self._m = shared_memory.SharedMemory(name=nome)
            self.buf = self._m.buf
        else:
            import mmap
            if tipo == "tag":                    # Windows: memoria con un nome
                self._m = mmap.mmap(-1, size, tagname=nome)
            else:                                # file temporaneo
                self._f = open(nome, "r+b")
                self._m = mmap.mmap(self._f.fileno(), size)
            self.buf = memoryview(self._m)

    def close(self):
        try:
            self.buf.release()
        except Exception:
            pass
        try:
            self._m.close()
        except Exception:
            pass
        if self._f is not None:
            self._f.close()


class _FintoSD:
    """Scheda audio finta per le prove: chiama la callback in un thread."""
    class CallbackStop(Exception):
        pass

    class _TI:
        def __init__(self, t):
            self.currentTime, self.outputBufferDacTime = t, t + 0.05

    class OutputStream:
        def __init__(self, samplerate, channels, dtype, callback, latency,
                     finished_callback=None, device=None):
            if device == "__occupata__":
                raise RuntimeError("Device unavailable [PaErrorCode -9985]")
            self.cb, self.ch, self.fine = callback, channels, finished_callback
            self.active, self._stop = False, False

        def start(self):
            self.active = True
            threading.Thread(target=self._giro, daemon=True).start()

        def _giro(self):
            while not self._stop:
                out = np.zeros((256, self.ch), np.float32)
                try:
                    self.cb(out, 256, _FintoSD._TI(time.monotonic()), None)
                except _FintoSD.CallbackStop:
                    break
                time.sleep(0.005)
            self.active = False
            if self.fine:
                self.fine()

        def abort(self):
            self._stop = True
            self.active = False

        def close(self):
            pass


def _uscita(sd, nome):
    """Indice dell'uscita audio con questo nome (tra quelle del sistema audio
    predefinito), o None per quella predefinita."""
    if not nome:
        return None
    try:
        api = sd.default.hostapi
        for i, d in enumerate(sd.query_devices()):
            if d["name"] == nome and d["max_output_channels"] > 0 and d["hostapi"] == api:
                return i
    except Exception:
        pass
    return None


def servi(conn, desc_stato, latenza, finto):
    shm_stato = _Mem(*desc_stato)
    st = np.ndarray((8,), np.float64, buffer=shm_stato.buf)
    try:
        if finto:
            sd = _FintoSD
        else:
            import sounddevice as sd
            sd.query_devices()
    except Exception as e:
        conn.send(("errore", "%s: %s" % (type(e).__name__, e)))
        return
    mem = {}
    S = {"buf": None, "click": None, "idx": 0, "swap": None, "gain": 0.0, "fade": 0,
         "sr": 44100, "stream": None, "gen": 0}

    def xf(sr):
        return max(8, int(round(0.01 * sr)))

    def apri(desc):
        if desc is None:
            return None
        tipo, nome, size, forma = desc
        if nome not in mem:
            shm = _Mem(tipo, nome, size)
            mem[nome] = (shm, np.ndarray(tuple(forma), np.float32, buffer=shm.buf))
        return mem[nome][1]

    def blocco(buf, click, i, n):
        g = S["gain"]
        b = np.array(buf[i:i + n], dtype=np.float32, copy=True)
        if click is not None and g > 0 and n:
            b += (g * click[i:i + n])[:, None]
            np.clip(b, -1, 1, out=b)
        return b

    def callback(outdata, frames, time_info, status):
        sw = S["swap"]
        buf = S["buf"]
        if sw is not None:
            S["swap"] = None
            nb, nk, j, gen = sw
            i_old = S["idx"]
            old = blocco(buf, S["click"], i_old, max(0, min(frames, len(buf) - i_old)))
            S["buf"], S["click"] = nb, nk
            i = j
            n = max(0, min(frames, len(nb) - i))
            new = blocco(nb, nk, i, n)
            m = min(len(old), n, xf(S["sr"]))
            if m:
                r = np.linspace(0.0, 1.0, m, dtype=np.float32)[:, None]
                new[:m] = old[:m] * (1.0 - r) + new[:m] * r
            outdata[:n] = new
            st[S_GEN] = gen
        else:
            i = S["idx"]
            n = max(0, min(frames, len(buf) - i))
            outdata[:n] = blocco(buf, S["click"], i, n)
            if st[S_GEN] != S["gen"]:
                st[S_GEN] = S["gen"]
        f = S["fade"]
        if f > 0 and n:
            tot = xf(S["sr"])
            m = min(n, f)
            a = tot - f
            outdata[:m] *= (np.arange(a, a + m, dtype=np.float32) / tot)[:, None]
            S["fade"] = f - m
        if n < frames:
            outdata[n:] = 0
        ora = time.monotonic()
        try:
            dac, cur = float(time_info.outputBufferDacTime), float(time_info.currentTime)
            quando = ora + (dac - cur) if dac > 0 and cur > 0 else ora + latenza
        except Exception:
            quando = ora + latenza
        st[S_QUANDO] = quando
        st[S_CAMPIONE] = i
        if n:
            st[S_PROVA] = float(outdata[n - 1, 0])
        S["idx"] = i + n
        if n < frames:
            raise sd.CallbackStop

    def finito_per(tok):
        def finito():          # solo se è ancora lo stream di adesso (non uno fermato)
            if S.get("tok") is tok:
                st[S_SUONA] = 0.0
        return finito

    def ferma():
        s = S["stream"]
        S["stream"] = None
        S["tok"] = None
        if s is not None:
            try:
                s.abort()
                s.close()
            except Exception:
                pass
        st[S_SUONA] = 0.0

    conn.send(("pronto", "sounddevice" if not finto else "finto"))
    while True:
        try:
            msg = conn.recv()
        except (EOFError, OSError):
            break
        tipo = msg[0]
        try:
            if tipo == "play":
                _, gen, adesc, kdesc, sr, i0, gain, uscita = msg
                ferma()
                buf = apri(adesc)
                S.update(buf=buf, click=apri(kdesc), idx=int(i0), swap=None, gain=float(gain),
                         fade=xf(sr), sr=sr, gen=gen)
                st[S_SR] = sr
                st[S_CAMPIONE] = i0
                st[S_QUANDO] = time.monotonic() + latenza
                tok = object()
                S["tok"] = tok
                try:
                    kw = {"device": uscita if finto else _uscita(sd, uscita)}
                    s = sd.OutputStream(samplerate=sr, channels=buf.shape[1], dtype="float32",
                                        callback=callback, latency=latenza,
                                        finished_callback=finito_per(tok), **kw)
                    S["stream"] = s
                    st[S_SUONA] = 1.0
                    s.start()
                except Exception as e:
                    ferma()            # la scheda non si apre (occupata da un altro programma?)
                    conn.send(("scheda", gen, "%s" % e))
                    continue
                conn.send(("ok", gen))
            elif tipo == "seek":
                _, gen, j = msg
                sw = S["swap"]
                nb, nk = (sw[0], sw[1]) if sw is not None else (S["buf"], S["click"])
                S["swap"] = (nb, nk, int(min(j, max(0, len(nb) - 1))), gen)
                S["gen"] = gen          # dopo lo scambio: la callback non lo anticipa
            elif tipo == "switch":
                _, gen, adesc, kdesc, j = msg
                nb = apri(adesc)
                S["swap"] = (nb, apri(kdesc), int(min(j, max(0, len(nb) - 1))), gen)
                S["gen"] = gen
            elif tipo == "click":
                S["click"] = apri(msg[1])
            elif tipo == "gain":
                S["gain"] = float(msg[1])
            elif tipo == "stop":
                ferma()
                S["gen"] = msg[1]
                st[S_GEN] = msg[1]
            elif tipo == "free":
                v = mem.pop(msg[1], None)
                if v is not None:
                    shm, arr = v
                    del v, arr          # prima l'array, poi la memoria sotto
                    shm.close()
            elif tipo == "quit":
                break
        except Exception as e:
            st[S_ERRORE] = 1.0
            ferma()
            try:
                conn.send(("errore", "%s: %s" % (type(e).__name__, e)))
            except Exception:
                pass
    ferma()


servi(CONN, DESC_STATO, LATENZA, FINTO)
'''


class SchedaOccupata(RuntimeError):
    """La scheda audio non si apre: di solito è occupata da un altro programma (un
    programma DJ con driver ASIO o WASAPI esclusivo, per esempio Traktor)."""


class _Memoria:
    """Memoria condivisa creata dal programma. Di solito multiprocessing.shared_memory;
    se la base installata non la contiene (aggiornamento leggero su una base vecchia):
    su Windows una memoria con un nome (mmap), altrove un file temporaneo."""

    def __init__(self, size):
        import uuid
        size = max(8, int(size))
        self.size = size
        self._f = None
        self._percorso = None
        try:
            from multiprocessing import shared_memory
            self._m = shared_memory.SharedMemory(create=True, size=size)
            self.tipo, self.nome, self.buf = "shm", self._m.name, self._m.buf
            return
        except Exception:  # noqa: BLE001
            pass
        import mmap
        nome = "BeatSync_audio_" + uuid.uuid4().hex
        if os.name == "nt":
            self._m = mmap.mmap(-1, size, tagname=nome)
            self.tipo, self.nome = "tag", nome
        else:
            import tempfile
            self._percorso = os.path.join(tempfile.gettempdir(), nome)
            self._f = open(self._percorso, "w+b")
            self._f.truncate(size)
            self._m = mmap.mmap(self._f.fileno(), size)
            self.tipo, self.nome = "file", self._percorso
        self.buf = memoryview(self._m)

    @property
    def desc(self):
        return (self.tipo, self.nome, self.size)

    def libera(self):
        try:
            self.buf.release() if self.tipo != "shm" else None
        except Exception:  # noqa: BLE001
            pass
        try:
            self._m.close()
            if self.tipo == "shm":
                self._m.unlink()
        except Exception:  # noqa: BLE001
            pass
        if self._f is not None:
            try:
                self._f.close()
                os.remove(self._percorso)
            except OSError:
                pass


class Remoto:
    """Il lato del programma: avvia il processo audio e gli manda i comandi.
    Solleva RuntimeError se il processo non parte (chi chiama torna all'ascolto
    nel processo del programma)."""

    MAX_MEMORIA = 6          # versioni di audio/metronomo tenute in memoria condivisa

    def __init__(self, latenza=0.2, finto=False, timeout=20.0):
        import multiprocessing as mp
        ctx = mp.get_context("spawn")
        self.conn, figlio = ctx.Pipe()
        self._shm_stato = _Memoria(8 * N_STATO)
        self.st = np.ndarray((N_STATO,), np.float64, buffer=self._shm_stato.buf)
        self.st[:] = 0
        glob = {"__name__": "__beatsync_audio__", "CONN": figlio,
                "DESC_STATO": self._shm_stato.desc, "LATENZA": float(latenza),
                "FINTO": bool(finto)}
        self.proc = ctx.Process(target=exec, args=(CODICE, glob), daemon=True,
                                name="BeatSync-audio")
        self.proc.start()
        figlio.close()
        self._lock = threading.Lock()
        self._lock_mem = threading.RLock()   # la copia in anticipo arriva da un altro thread
        self._mem = {}           # id(array) -> [array, shm, desc, ultimo uso]
        self.latenza = float(latenza)
        if not self.conn.poll(timeout):
            self.chiudi()
            raise RuntimeError("il processo audio non risponde")
        try:
            msg = self.conn.recv()
        except (EOFError, OSError) as e:
            self.chiudi()
            raise RuntimeError("il processo audio si è chiuso all'avvio (%s)"
                               % type(e).__name__) from e
        if msg[0] != "pronto":
            self.chiudi()
            raise RuntimeError("processo audio: %s" % (msg[1:],))
        atexit.register(self.chiudi)

    @property
    def vivo(self):
        return self.proc is not None and self.proc.is_alive()

    def manda(self, *msg):
        with self._lock:
            self.conn.send(msg)

    def risposta(self, gen, timeout=5.0):
        """Attende la conferma del play (o l'errore)."""
        fine = time.monotonic() + timeout
        while time.monotonic() < fine:
            if not self.conn.poll(max(0.0, fine - time.monotonic())):
                break
            msg = self.conn.recv()
            if msg[0] == "ok" and msg[1] == gen:
                return
            if msg[0] == "scheda" and msg[1] == gen:
                raise SchedaOccupata(msg[2])
            if msg[0] == "errore":
                raise RuntimeError(msg[1])
        raise RuntimeError("il processo audio non conferma il play")

    def desc(self, arr, in_uso=()):
        """Nome e forma della copia di arr in memoria condivisa (la crea la prima volta)."""
        if arr is None:
            return None
        with self._lock_mem:
            return self._desc(arr, in_uso)

    def _desc(self, arr, in_uso):
        k = id(arr)
        v = self._mem.get(k)
        if v is not None and v[0] is arr:
            v[3] = time.monotonic()
            return v[2]
        a = np.ascontiguousarray(arr, dtype=np.float32)
        shm = _Memoria(a.nbytes)
        np.ndarray(a.shape, np.float32, buffer=shm.buf)[...] = a
        d = shm.desc + (tuple(a.shape),)
        self._mem[k] = [arr, shm, d, time.monotonic()]
        self._libera(tenere={id(x) for x in in_uso if x is not None} | {k})
        return d

    def _libera(self, tenere):
        while len(self._mem) > self.MAX_MEMORIA:
            vecchi = sorted((v[3], k) for k, v in self._mem.items() if k not in tenere)
            if not vecchi:
                break
            k = vecchi[0][1]
            _arr, shm, d, _t = self._mem.pop(k)
            try:
                self.manda("free", d[1])
            except Exception:
                pass
            shm.libera()

    def chiudi(self):
        try:
            if self.proc is not None and self.proc.is_alive():
                try:
                    self.manda("quit")
                except Exception:
                    pass
                self.proc.join(2)
                if self.proc.is_alive():
                    self.proc.terminate()
        except Exception:
            pass
        for v in list(self._mem.values()) if hasattr(self, "_mem") else []:
            v[1].libera()
        if hasattr(self, "_mem"):
            self._mem.clear()
        self.st = None
        if getattr(self, "_shm_stato", None) is not None:
            self._shm_stato.libera()
            self._shm_stato = None
        self.proc = None


def processo_disponibile():
    """Si può usare il processo separato? (BEATSYNC_AUDIO_PROCESSO=0 lo spegne)."""
    return os.environ.get("BEATSYNC_AUDIO_PROCESSO", "1") != "0"


def verifica(path_esito):
    """Prova dell'app compilata (--verifica-audio): il processo audio parte davvero
    (con la scheda finta: sulle macchine di compilazione non c'è audio) e suona."""
    try:
        r = Remoto(finto=True, timeout=60)
        try:
            a = np.full((2000, 2), 0.25, np.float32)
            r.manda("play", 1, r.desc(a), None, 1000, 0, 0.0, "")
            r.risposta(1, timeout=20)
            fine = time.monotonic() + 20
            while time.monotonic() < fine and abs(r.st[S_PROVA] - 0.25) > 1e-6:
                time.sleep(0.02)
            if abs(r.st[S_PROVA] - 0.25) > 1e-6:
                raise RuntimeError("il processo audio non suona")
            esito = "ok\n"
        finally:
            r.chiudi()
    except Exception as e:  # noqa: BLE001
        esito = "errore %s: %s\n" % (type(e).__name__, e)
    with open(path_esito, "w", encoding="utf-8") as f:
        f.write(esito)
