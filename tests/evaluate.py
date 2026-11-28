"""Verifica: confronta rilevamento con la verità e misura quanto l'uscita è a griglia.

python tests/evaluate.py brano.wav [opzioni di beatsync...]
(il brano deve avere accanto il .json creato da make_test_track.py)
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from beatsync.analysis import analyze, refine_beats, to_mono  # noqa: E402
from beatsync.audio_io import load_audio  # noqa: E402
from beatsync.cli import build_parser, process  # noqa: E402


def stats(ms):
    ms = np.abs(np.asarray(ms))
    return f"media {ms.mean():5.2f} ms | 95% {np.percentile(ms, 95):5.2f} ms | max {ms.max():5.2f} ms"


def main():
    src = sys.argv[1]
    truth = json.load(open(os.path.splitext(src)[0] + ".json"))
    out = os.path.splitext(src)[0] + "_eval.wav"
    args = build_parser().parse_args([src, "-o", out, "--no-report", *sys.argv[2:]])
    rep = process(src, out, args, log=lambda *a: None)

    audio, sr = load_audio(src)
    an = analyze(audio, sr)
    # 1) rilevamento: ogni colpo vero kick/snare vicino a un battito rilevato?
    hits = np.array([h["t"] for h in truth["colpi"] if h["tipo"] in ("kick", "snare")])
    err = [1000 * np.min(np.abs(an.beats - h)) for h in hits]
    print(f"Rilevamento battiti vs verità     : {stats(err)}")
    true_down = np.array([h["t"] for h in truth["colpi"] if h["tipo"] == "kick"])[::2]
    d_ok = np.mean([np.min(np.abs(an.downbeats - t)) < 0.03 for t in true_down])
    print(f"Downbeat corretti                  : {100 * d_ok:.0f}%")

    # 2) originale contro la migliore griglia fissa possibile
    k = np.arange(len(hits))
    a, b = np.polyfit(k, hits, 1)
    print(f"Originale vs griglia fissa        : {stats(1000 * (hits - (a * k + b)))}")

    # 3) uscita: attacchi misurati vs griglia teorica
    y, _ = load_audio(out)
    T = 60.0 / rep["bpm_finale"]
    first = rep["primo_downbeat_uscita_s"]
    exp = first + np.arange(len(an.beats) - an.downbeat_phase) * T
    exp = exp[exp < len(y) / sr - 0.1]
    meas, ok = refine_beats(to_mono(y), sr, exp.copy(), search=0.03)
    dev = 1000 * (meas[ok] - exp[ok])
    is_down = (np.arange(len(exp)) % 4 == 0)[ok]
    print(f"Uscita: downbeat vs griglia        : {stats(dev[is_down])}")
    print(f"Uscita: tutti i battiti vs griglia : {stats(dev)}")
    print(f"BPM finale {rep['bpm_finale']}  stretch {rep['stretch_battute_pct']}")
    os.remove(out)


if __name__ == "__main__":
    main()
