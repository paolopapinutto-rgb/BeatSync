"""Brani di prova con l'«1» riconoscibile (prototipo, fuori dal progetto).
Ogni funzione restituisce (audio, sr, battiti veri, «1» veri)."""
import sys

import numpy as np

import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests"))
from synth import SR, _bass, _finish, _hat, _kick, _pad, _put, _snare  # noqa: E402

CHORDS = [(220.0, 277.18, 329.63), (196.0, 246.94, 293.66),
          (174.61, 220.0, 261.63), (164.81, 207.65, 246.94)]
ROOTS = [55.0, 49.0, 43.65, 41.2]


def _crash(sr, rng):
    t = np.arange(int(1.2 * sr)) / sr
    n = np.diff(rng.standard_normal(len(t)), prepend=0)
    return n * np.exp(-t * 3.5) * 0.35


def _grid(bpm, n, lead, drift=0.0, rng=None):
    if drift and rng is not None:
        curve = bpm + drift * np.sin(np.linspace(0, 2 * np.pi, n)) + np.cumsum(rng.normal(0, 0.1, n))
    else:
        curve = np.full(n, bpm)
    d = 60.0 / curve
    return lead + np.concatenate([[0], np.cumsum(d)[:-1]]), d


def house(bpm=124.0, bars=24, lead=0.4, seed=11, sr=SR):
    """Cassa su tutti e 4 (la cassa da sola non dice dov'è l'«1»): l'«1» lo dicono il
    basso e gli accordi che cambiano a ogni battuta e il piatto ogni 4 battute."""
    rng = np.random.default_rng(seed)
    n = bars * 4
    g, d = _grid(bpm, n, lead)
    y = np.zeros(int((g[-1] + 2.5) * sr))
    K, C = _kick(sr, rng), _crash(sr, rng)
    for b in range(n):
        _put(y, K, g[b], sr, 0.9)
        _put(y, _hat(sr, rng), g[b] + d[b] / 2, sr, 0.8)
        if b % 4 == 0:
            bar = b // 4
            _put(y, _bass(ROOTS[bar % 4], 4 * d[b], sr), g[b], sr, 1.0)
            _put(y, _pad(CHORDS[bar % 4], 4 * d[b], sr), g[b], sr, 1.6)
            if bar % 4 == 0:
                _put(y, C, g[b], sr, 1.0)
    return _finish(y, sr), sr, g, g[::4]


def rock_live(bpm=100.0, bars=24, lead=0.3, seed=12, sr=SR):
    """Dal vivo, tempo che respira: cassa sull'1 (e sul "e" del 3), rullante sul 2 e 4."""
    rng = np.random.default_rng(seed)
    n = bars * 4
    g, d = _grid(bpm, n, lead, drift=2.0, rng=rng)
    y = np.zeros(int((g[-1] + 2.5) * sr))
    K, S, C = _kick(sr, rng), _snare(sr, rng), _crash(sr, rng)
    for b in range(n):
        t = g[b] + rng.normal(0, 0.005)
        pos = b % 4
        if pos == 0:
            _put(y, K, t, sr)
            _put(y, _bass(ROOTS[(b // 4) % 4], 4 * d[b], sr), t, sr)
            if (b // 4) % 4 == 0:
                _put(y, C, t, sr, 0.9)
        elif pos == 2:
            _put(y, K, t + d[b] / 2, sr, 0.8)
        if pos in (1, 3):
            _put(y, S, t, sr, 1.0)
        for h in range(2):
            _put(y, _hat(sr, rng), g[b] + h * d[b] / 2, sr, 0.8 if h == 0 else 0.5)
    return _finish(y, sr), sr, g, g[::4]


def pickup(bpm=110.0, bars=20, lead=0.3, seed=13, sr=SR):
    """Inizia con un levare di 3 battiti (accordo e rullante) prima del primo «1»."""
    rng = np.random.default_rng(seed)
    n = bars * 4 + 3
    g, d = _grid(bpm, n, lead)
    y = np.zeros(int((g[-1] + 2.5) * sr))
    K, S, C = _kick(sr, rng), _snare(sr, rng), _crash(sr, rng)
    for b in range(3):
        _put(y, S, g[b], sr, 0.5 + 0.2 * b)
    for b in range(3, n):
        pos = (b - 3) % 4
        _put(y, K if pos in (0, 2) else S, g[b], sr)
        _put(y, _hat(sr, rng), g[b] + d[b] / 2, sr, 0.7)
        if pos == 0:
            bar = (b - 3) // 4
            _put(y, _bass(ROOTS[bar % 4], 4 * d[b], sr), g[b], sr)
            _put(y, _pad(CHORDS[bar % 4], 4 * d[b], sr), g[b], sr, 1.4)
            if bar % 4 == 0:
                _put(y, C, g[b], sr)
    return _finish(y, sr), sr, g, g[3::4]


def syncopated(bpm=92.03, bars=24, lead=0.5, seed=14, sr=SR):
    """Cassa sincopata 3+3+2 (come Masimbabele), clap sul 2 e 4; l'«1» lo dicono accordi,
    basso e piatto."""
    rng = np.random.default_rng(seed)
    n = bars * 4
    g, d = _grid(bpm, n, lead)
    y = np.zeros(int((g[-1] + 2.5) * sr))
    K, S, C = _kick(sr, rng), _snare(sr, rng), _crash(sr, rng)
    six = d[0] / 4
    for bar in range(bars):
        t0 = g[bar * 4]
        for k in (0, 3, 6, 8, 11, 14):
            _put(y, K, t0 + k * six, sr, 0.9)
        for k in (1, 3):
            _put(y, S, g[bar * 4 + k], sr, 0.9)
        for k in range(4):
            _put(y, _hat(sr, rng, decay=30), g[bar * 4 + k] + 2 * six, sr, 0.6)
        _put(y, _pad(CHORDS[bar % 4], 4 * d[0], sr), t0, sr, 1.6)
        _put(y, _bass(ROOTS[bar % 4], 4 * d[0], sr), t0, sr)
        if bar % 4 == 0:
            _put(y, C, t0, sr)
    return _finish(y, sr), sr, g, g[::4]


CASES = [("house, cassa su tutti e 4", house), ("rock dal vivo", rock_live),
         ("levare di 3 battiti", pickup), ("sincopato 3+3+2", syncopated)]
