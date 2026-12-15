"""Picchi della forma d'onda precalcolati per un disegno veloce a qualsiasi zoom."""
import numpy as np
from scipy import signal

BLOCK = 64


def _band_rms(mono, sr, n, lo_hz, hi_hz, chunk=BLOCK * 16384):
    """Energia (RMS) di una banda per blocco di BLOCK campioni, filtrando a pezzi per non
    occupare troppa memoria con i brani lunghi."""
    sos = []
    if hi_hz:
        sos.append(signal.butter(2, hi_hz / (sr / 2), "low", output="sos"))
    if lo_hz:
        sos.append(signal.butter(2, lo_hz / (sr / 2), "high", output="sos"))
    sos = np.vstack(sos)
    zi = np.zeros((sos.shape[0], 2))
    out = np.empty(n, np.float32)
    for a in range(0, n * BLOCK, chunk):
        x = np.asarray(mono[a:min(a + chunk, n * BLOCK)], np.float64)
        y, zi = signal.sosfilt(sos, x, zi=zi)
        k = len(y) // BLOCK
        out[a // BLOCK:a // BLOCK + k] = np.sqrt((y[:k * BLOCK].reshape(k, BLOCK) ** 2).mean(axis=1))
    return out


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
        # energia per banda (bassi < 180 Hz, medi, acuti > 2,5 kHz), ognuna sulla sua
        # scala: nella vista ingrandita l'attacco del battito si vede netto
        bands = []
        for lo_hz, hi_hz in ((None, 180.0), (180.0, 2500.0), (2500.0, None)):
            r = _band_rms(mono, sr, n, lo_hz, hi_hz)
            if n >= 4:
                r = np.convolve(r, np.ones(4, np.float32) / 4, "same")
            top = float(np.percentile(r, 99.7)) if n else 0.0
            bands.append(np.clip(r / top, 0, 1).astype(np.float32) if top > 0 else r)
        self.band_low, self.band_mid, self.band_high = bands

    def bands(self, t0, t1, width):
        """Energia (0–1) per colonna di pixel: bassi, medi, acuti."""
        return self._columns(t0, t1, width, (self.band_low, self.band_mid, self.band_high),
                             reducers=(np.maximum,) * 3)

    def columns(self, t0, t1, width):
        """min/max per colonna di pixel tra t0 e t1 (secondi).

        Restituisce 4 array lunghi `width`: mn, mx, low_mn, low_mx (zero fuori dal brano).
        """
        return self._columns(t0, t1, width, (self.mn, self.mx, self.lmn, self.lmx))

    def _columns(self, t0, t1, width, arrays, reducers=None):
        reducers = reducers or tuple(np.minimum if k % 2 == 0 else np.maximum
                                     for k in range(len(arrays)))
        width = max(1, int(width))
        edges = np.linspace(t0, t1, width + 1) * self.sr / BLOCK
        edges = np.clip(np.round(edges).astype(np.int64), 0, self.n_blocks)
        out = [np.zeros(width, np.float32) for _ in range(len(arrays))]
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
        for k, (arr, red) in enumerate(zip(arrays, reducers)):
            ext = np.append(arr, 0.0)      # sentinella: b può valere n_blocks
            out[k][valid] = red.reduceat(ext, idx)[0::2]
        return out
