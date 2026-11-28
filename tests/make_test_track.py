"""Genera un brano di batteria "suonato a mano" (tempo che oscilla + imprecisioni).

python tests/make_test_track.py uscita.wav [--seed 1] [--bpm 124] [--bars 32]
Salva anche uscita.json con i tempi veri dei colpi.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from beatsync.wavtags import write_wav  # noqa: E402

SR = 44100


def kick(sr):
    t = np.arange(int(0.35 * sr)) / sr
    f = 50 + 90 * np.exp(-t * 35)
    ph = 2 * np.pi * np.cumsum(f) / sr
    click = np.exp(-t * 900) * 0.5
    return (np.sin(ph) * np.exp(-t * 9) + click) * 0.9


def snare(sr, rng):
    t = np.arange(int(0.25 * sr)) / sr
    noise = rng.standard_normal(len(t))
    noise = np.diff(noise, prepend=0) * 0.5
    return (noise * np.exp(-t * 22) * 0.5 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.5)


def hat(sr, rng):
    t = np.arange(int(0.06 * sr)) / sr
    n = np.diff(np.diff(rng.standard_normal(len(t)), prepend=0), prepend=0)
    return n * np.exp(-t * 90) * 0.12


def bass_note(freq, dur, sr):
    t = np.arange(int(dur * sr)) / sr
    saw = 2 * ((freq * t) % 1.0) - 1
    env = np.minimum(1, t / 0.01) * np.exp(-t * 1.5)
    from scipy.signal import lfilter
    y = lfilter([0.08], [1, -0.92], saw)
    return y * env * 0.6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--bpm", type=float, default=124.0)
    ap.add_argument("--bars", type=int, default=32)
    ap.add_argument("--drift", type=float, default=1.8, help="oscillazione BPM ±")
    ap.add_argument("--jitter-ms", type=float, default=6.0)
    ap.add_argument("--lead", type=float, default=0.35, help="silenzio iniziale (s)")
    ap.add_argument("--pickup", action="store_true", help="un colpo di rullante prima dell'1")
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)

    # tempo che respira: oscillazione lenta + passeggiata casuale
    nbeats = a.bars * 4
    walk = np.cumsum(rng.normal(0, 0.15, nbeats))
    walk -= np.linspace(walk[0], walk[-1], nbeats)
    bpm_curve = a.bpm + a.drift * np.sin(np.linspace(0, 2.3 * np.pi, nbeats)) + walk
    beat_dur = 60.0 / bpm_curve
    start = a.lead + (60.0 / a.bpm if a.pickup else 0.0)
    grid = start + np.concatenate([[0], np.cumsum(beat_dur)[:-1]])
    total = grid[-1] + beat_dur[-1] + 1.0
    y = np.zeros(int(total * SR) + SR)

    K, S = kick(SR), snare(SR, rng)
    hits = []

    def put(sample, t, gain=1.0, kind=""):
        i = int(round(t * SR))
        y[i:i + len(sample)] += sample[:len(y) - i] * gain
        hits.append({"t": float(t), "tipo": kind})

    roots = [55.0, 55.0, 65.41, 49.0]  # cambia nota ogni battuta
    for b in range(nbeats):
        jit = rng.normal(0, a.jitter_ms / 1000.0)
        t = grid[b] + jit
        pos = b % 4
        if pos in (0, 2):
            put(K, t, 1.0, "kick")
        else:
            put(S, t, 0.9, "snare")
        # hi-hat in ottavi
        for h in range(2):
            th = grid[b] + h * beat_dur[b] / 2 + rng.normal(0, 0.004)
            put(hat(SR, rng), th, 1.0 if h == 0 else 0.7, "hat")
        if pos == 0:
            bar = b // 4
            dur = sum(beat_dur[b:b + 4])
            note = bass_note(roots[bar % 4], dur, SR)
            i = int(round(t * SR))
            y[i:i + len(note)] += note[:len(y) - i]
            if bar % 8 == 0:  # crash
                c = rng.standard_normal(int(1.2 * SR))
                c = np.diff(c, prepend=0) * np.exp(-np.arange(len(c)) / SR * 3) * 0.12
                y[i:i + len(c)] += c[:len(y) - i]
    if a.pickup:
        put(S, a.lead, 0.7, "pickup")
    y = y[:int(total * SR)]
    y /= np.abs(y).max() * 1.12
    st = np.stack([y, y * 0.98], axis=1)
    write_wav(a.out, st, SR, bits=16)
    truth = {"sr": SR, "bpm_nominale": a.bpm,
             "downbeat_griglia": grid[::4].tolist(),
             "battiti_griglia": grid.tolist(), "colpi": hits}
    with open(os.path.splitext(a.out)[0] + ".json", "w") as f:
        json.dump(truth, f)
    print(f"{a.out}: {total:.1f}s, BPM {bpm_curve.min():.1f}-{bpm_curve.max():.1f}")


if __name__ == "__main__":
    main()
