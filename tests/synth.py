"""Brani di prova sintetici con la verità nota (tempi esatti di ogni battito).

Ogni funzione restituisce (audio stereo float32, sr, battiti veri in secondi).
Servono ai test automatici: non contengono musica di nessuno.
"""
import numpy as np
from scipy.signal import lfilter

SR = 44100


def _kick(sr, rng):
    t = np.arange(int(0.35 * sr)) / sr
    f = 50 + 90 * np.exp(-t * 35)
    ph = 2 * np.pi * np.cumsum(f) / sr
    return (np.sin(ph) * np.exp(-t * 9) + np.exp(-t * 900) * 0.5) * 0.9


def _snare(sr, rng):
    t = np.arange(int(0.25 * sr)) / sr
    n = np.diff(rng.standard_normal(len(t)), prepend=0) * 0.5
    return n * np.exp(-t * 22) * 0.5 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.5


def _hat(sr, rng, decay=90):
    t = np.arange(int(0.08 * sr)) / sr
    n = np.diff(np.diff(rng.standard_normal(len(t)), prepend=0), prepend=0)
    return n * np.exp(-t * decay) * 0.12


def _bass(freq, dur, sr):
    t = np.arange(int(dur * sr)) / sr
    saw = 2 * ((freq * t) % 1.0) - 1
    env = np.minimum(1, t / 0.01) * np.exp(-t * 1.2)
    return lfilter([0.08], [1, -0.92], saw) * env * 0.6


def _pad(freqs, dur, sr):
    t = np.arange(int(dur * sr)) / sr
    y = sum(np.sin(2 * np.pi * f * t) for f in freqs) / len(freqs)
    return y * np.minimum(1, t / 0.3) * 0.15


def _put(y, sample, t, sr, gain=1.0):
    i = int(round(t * sr))
    if 0 <= i < len(y):
        y[i:i + len(sample)] += sample[:len(y) - i] * gain


def _finish(y, sr):
    y = y / (np.abs(y).max() * 1.12)
    return np.stack([y, y * 0.98], axis=1).astype(np.float32)


def live(bpm=124.0, bars=24, drift=1.8, jitter_ms=6.0, seed=1, lead=0.35, sr=SR):
    """Batteria suonata dal vivo: il tempo respira e ogni colpo ha piccole imprecisioni."""
    rng = np.random.default_rng(seed)
    n = bars * 4
    walk = np.cumsum(rng.normal(0, 0.15, n))
    walk -= np.linspace(walk[0], walk[-1], n)
    curve = bpm + drift * np.sin(np.linspace(0, 2.3 * np.pi, n)) + walk
    dur = 60.0 / curve
    grid = lead + np.concatenate([[0], np.cumsum(dur)[:-1]])
    y = np.zeros(int((grid[-1] + 2.0) * sr))
    K, S = _kick(sr, rng), _snare(sr, rng)
    roots = [55.0, 55.0, 65.41, 49.0]
    for b in range(n):
        t = grid[b] + rng.normal(0, jitter_ms / 1000.0)
        _put(y, K if b % 4 in (0, 2) else S, t, sr, 1.0 if b % 4 in (0, 2) else 0.9)
        for h in range(2):
            _put(y, _hat(sr, rng), grid[b] + h * dur[b] / 2 + rng.normal(0, 0.004), sr,
                 1.0 if h == 0 else 0.7)
        if b % 4 == 0:
            _put(y, _bass(roots[(b // 4) % 4], sum(dur[b:b + 4]), sr), t, sr)
    return _finish(y, sr), sr, grid


def electronic_syncopated(bpm=92.03, bars=32, seed=2, lead=0.5, sr=SR):
    """Brano elettronico a tempo fisso con cassa sincopata (3+3+2 sedicesimi),
    clap sul 2 e sul 4, hi-hat aperti in levare, shaker e accordi tenuti:
    il tipo di ritmo su cui il tracciamento può agganciarsi al contrattempo."""
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    six = beat / 4
    n = bars * 4
    grid = lead + np.arange(n) * beat
    y = np.zeros(int((grid[-1] + 2.5) * sr))
    K, S = _kick(sr, rng), _snare(sr, rng)
    chords = [[110, 130.8, 164.8], [98, 123.5, 146.8], [87.3, 110, 130.8], [98, 123.5, 155.6]]
    for bar in range(bars):
        t0 = grid[bar * 4]
        for s16 in (0, 3, 6, 10, 12):                 # tresillo + spinta
            _put(y, K, t0 + s16 * six, sr, 1.0 if s16 in (0, 6) else 0.85)
        for b in (1, 3):
            _put(y, S, t0 + b * beat, sr, 0.8)
        for b in range(4):
            _put(y, _hat(sr, rng, decay=25), t0 + b * beat + beat / 2, sr, 1.3)   # levare forte
            for s in range(4):
                _put(y, _hat(sr, rng, decay=160), t0 + b * beat + s * six, sr, 0.35)
        _put(y, _pad(chords[bar % 4], 4 * beat, sr), t0, sr)
        _put(y, _bass(chords[bar % 4][0] / 2, 4 * beat, sr), t0 + 6 * six, sr, 0.8)
    return _finish(y, sr), sr, grid


def tempo_change(bpm1=120.0, bpm2=100.0, bars1=16, bars2=16, seed=3, lead=0.4, sr=SR):
    """Due sezioni a tempo fisso diverso (es. 120 poi 100 BPM)."""
    rng = np.random.default_rng(seed)
    b1, b2 = 60.0 / bpm1, 60.0 / bpm2
    g1 = lead + np.arange(bars1 * 4) * b1
    g2 = g1[-1] + b1 + np.arange(bars2 * 4) * b2
    grid = np.concatenate([g1, g2])
    y = np.zeros(int((grid[-1] + 2.0) * sr))
    K, S = _kick(sr, rng), _snare(sr, rng)
    for i, t in enumerate(grid):
        _put(y, K if i % 4 in (0, 2) else S, t, sr)
        d = b1 if i < len(g1) else b2
        _put(y, _hat(sr, rng), t + d / 2, sr, 0.7)
        if i % 4 == 0:
            _put(y, _bass(55.0, 4 * d, sr), t, sr)
    return _finish(y, sr), sr, grid


def _crash(sr, rng):
    t = np.arange(int(1.2 * sr)) / sr
    n = np.diff(rng.standard_normal(len(t)), prepend=0)
    return n * np.exp(-t * 3.5) * 0.35


def pickup(bpm=110.0, bars=20, lead=0.3, seed=13, sr=SR):
    """Inizia con un levare di 3 battiti prima del primo «1» (accordi, basso e piatto
    sull'«1»). Restituisce anche i «1» veri: (audio, sr, battiti, «1»)."""
    rng = np.random.default_rng(seed)
    chords = [(220.0, 277.18, 329.63), (196.0, 246.94, 293.66),
              (174.61, 220.0, 261.63), (164.81, 207.65, 246.94)]
    roots = [55.0, 49.0, 43.65, 41.2]
    n = bars * 4 + 3
    beat = 60.0 / bpm
    g = lead + np.arange(n) * beat
    y = np.zeros(int((g[-1] + 2.5) * sr))
    K, S, C = _kick(sr, rng), _snare(sr, rng), _crash(sr, rng)
    for b in range(3):
        _put(y, S, g[b], sr, 0.5 + 0.2 * b)
    for b in range(3, n):
        pos = (b - 3) % 4
        _put(y, K if pos in (0, 2) else S, g[b], sr)
        _put(y, _hat(sr, rng), g[b] + beat / 2, sr, 0.7)
        if pos == 0:
            bar = (b - 3) // 4
            _put(y, _bass(roots[bar % 4], 4 * beat, sr), g[b], sr)
            _put(y, _pad(chords[bar % 4], 4 * beat, sr), g[b], sr, 1.4)
            if bar % 4 == 0:
                _put(y, C, g[b], sr)
    return _finish(y, sr), sr, g, g[3::4]
