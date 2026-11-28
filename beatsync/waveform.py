"""Picchi della forma d'onda precalcolati per un disegno veloce a qualsiasi zoom."""
import numpy as np
from scipy import signal

BLOCK = 64


class Peaks:
    def __init__(self, audio, sr):
        self.sr = sr
        mono = audio.mean(axis=1) if audio.ndim == 2 else audio
        b, a = signal.butter(2, 180.0 / (sr / 2), "low")
        low = signal.lfilter(b, a, mono).astype(np.float32)
        n = len(mono) // BLOCK
        self.n_blocks = n
        m = mono[:n * BLOCK].reshape(n, BLOCK)
        lo = low[:n * BLOCK].reshape(n, BLOCK)
        self.mn, self.mx = m.min(axis=1), m.max(axis=1)
        self.lmn, self.lmx = lo.min(axis=1), lo.max(axis=1)
        scale = max(np.abs(self.mn).max(), np.abs(self.mx).max(), 1e-6)
        self.mn, self.mx = self.mn / scale, self.mx / scale
        self.lmn, self.lmx = self.lmn / scale, self.lmx / scale
        self.duration = len(mono) / sr

    def columns(self, t0, t1, width):
        """min/max per colonna di pixel tra t0 e t1 (secondi).

        Restituisce 4 array lunghi `width`: mn, mx, low_mn, low_mx (zero fuori dal brano).
        """
        width = max(1, int(width))
        edges = np.linspace(t0, t1, width + 1) * self.sr / BLOCK
        edges = np.clip(np.round(edges).astype(np.int64), 0, self.n_blocks)
        out = [np.zeros(width, np.float32) for _ in range(4)]
        if self.n_blocks == 0:
            return out
        a = edges[:-1]
        b = np.minimum(np.maximum(edges[1:], a + 1), self.n_blocks)
        valid = a < self.n_blocks
        if not valid.any():
            return out
        a, b = a[valid], b[valid]
        idx = np.empty(2 * len(a), np.int64)
        idx[0::2], idx[1::2] = a, b
        for k, (arr, red) in enumerate(((self.mn, np.minimum), (self.mx, np.maximum),
                                        (self.lmn, np.minimum), (self.lmx, np.maximum))):
            ext = np.append(arr, 0.0)      # sentinella: b può valere n_blocks
            out[k][valid] = red.reduceat(ext, idx)[0::2]
        return out
