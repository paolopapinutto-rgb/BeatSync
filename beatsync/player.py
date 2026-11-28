"""Riproduzione audio.

Ordine dei motori: sounddevice (incluso nell'exe e nell'app) → winsound (Windows) →
afplay (Mac) / ffplay / aplay (Linux).

Con sounddevice la posizione mostrata segue i campioni che arrivano davvero alle
casse (contando la latenza della scheda audio), quindi la linea di ascolto e il
suono restano allineati. Con gli altri motori la posizione è solo stimata.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from .wavtags import write_wav


class Player:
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
        self._buf = None
        self._idx = 0               # prossimo campione da mandare alla scheda
        self._cb_frame = 0          # primo campione dell'ultimo blocco mandato
        self._cb_dac = 0.0          # quando quel blocco arriva alle casse (orologio dello stream)
        self._t_start = None
        self._pos0 = 0.0
        self._dur = 0.0
        self.backend = self._detect()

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
        st = self._stream
        if st is not None:
            try:
                if self._cb_dac > 0:
                    heard = self._cb_frame / self._sr + (st.time - self._cb_dac)
                else:                        # la scheda non dà i tempi: si usa la latenza
                    heard = self._idx / self._sr - float(st.latency)
            except Exception:
                heard = self._idx / self._sr
            return self._pos0 + min(max(0.0, heard), self._dur)
        return self._pos0 + (time.monotonic() - self._t_start)

    def _play_stream(self, seg, sr):
        sd = self._sd
        self._buf, self._idx, self._sr = seg, 0, sr
        self._cb_frame, self._cb_dac = 0, 0.0

        def callback(outdata, frames, time_info, status):
            i = self._idx
            n = max(0, min(frames, len(self._buf) - i))
            outdata[:n] = self._buf[i:i + n]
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

        self._stream = sd.OutputStream(samplerate=sr, channels=seg.shape[1], dtype="float32",
                                       callback=callback, latency="low")
        self._stream.start()

    def play(self, audio, sr, start=0.0):
        self.stop()
        if not self.available:
            raise RuntimeError("Nessun motore audio disponibile per l'ascolto.")
        i0 = int(max(0.0, start) * sr)
        seg = np.clip(audio[i0:], -1, 1).astype(np.float32)
        if len(seg) == 0:
            return
        self._pos0 = i0 / sr
        self._dur = len(seg) / sr
        if seg.ndim == 1:
            seg = seg[:, None]
        if self.backend == "sounddevice":
            self._play_stream(np.ascontiguousarray(seg), sr)
        else:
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

    def stop(self):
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
