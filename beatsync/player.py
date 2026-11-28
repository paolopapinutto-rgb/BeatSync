"""Riproduzione audio senza dipendenze obbligatorie.

Ordine dei motori: sounddevice (se installato) → winsound (Windows) →
afplay (Mac) / ffplay / aplay (Linux).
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
        return self._pos0 + (time.monotonic() - self._t_start)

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
        if self.backend == "sounddevice":
            self._sd.play(seg, sr)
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
        if self.backend == "sounddevice" and self._sd:
            try:
                self._sd.stop()
            except Exception:
                pass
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
