"""Prova del motore ONNX su questo sistema: versione, sistema minimo, tempi e risultati
sui brani di prova (battiti e «1» veri noti)."""
import glob
import os
import platform
import subprocess
import sys
import time

import numpy as np
import onnxruntime as ort

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
import ai_beatsync as AI  # noqa: E402
import synth_down as SD  # noqa: E402
from beatsync import analysis as A  # noqa: E402


def score(est, ref, tol=0.07):
    if len(est) == 0 or len(ref) == 0:
        return 0.0, float("nan")
    used = np.zeros(len(est), bool)
    errs = []
    for r in ref:
        i = int(np.argmin(np.abs(est - r)))
        if abs(est[i] - r) <= tol and not used[i]:
            used[i] = True
            errs.append(abs(est[i] - r))
    return 2 * len(errs) / (len(est) + len(ref)), (1000 * float(np.mean(errs)) if errs else float("nan"))


print(f"SISTEMA {platform.platform()} {platform.machine()} python {platform.python_version()}")
print(f"ONNXRUNTIME {ort.__version__}")
if sys.platform == "darwin":
    capi = glob.glob(os.path.join(os.path.dirname(ort.__file__), "capi", "*.so"))
    for so in capi:
        out = subprocess.run(["otool", "-l", so], capture_output=True, text=True).stdout
        mins = [ln.split()[1] for ln in out.splitlines() if ln.strip().startswith("minos")]
        print(f"MACOS MINIMO {os.path.basename(so)}: {mins}")

for name in ("small0", "final0"):
    path = os.path.join(HERE, "modelli", f"beat_this_{name}.onnx")
    if not os.path.exists(path):
        print(f"MANCA il modello {name}")
        continue
    t0 = time.time()
    sess = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    print(f"\n### MODELLO {name} ({os.path.getsize(path) / 1e6:.0f} MB, caricato in {time.time() - t0:.1f} s)")
    for label, fn in SD.CASES:
        audio, sr, beats, downs = fn()
        mono = A.to_mono(audio)
        t0 = time.time()
        an = A.analyze(audio, sr)
        t_cl = time.time() - t0
        t0 = time.time()
        ab, ad = AI.ai_beats(sess, mono, sr)
        t_ai = time.time() - t0
        ph, conf = AI.downbeat_phase(an.beats, ad)
        hyb = an.beats[ph::4] if ph is not None else an.downbeats
        fb, eb = score(an.beats, beats)
        fdc, _ = score(an.downbeats, downs)
        fda, _ = score(ad, downs)
        fdh, _ = score(hyb, downs)
        dur = len(audio) / sr
        print(f"RISULTATO {name} | {label:28s} | {dur:3.0f} s | classica {t_cl:4.1f} s, AI {t_ai:4.1f} s "
              f"({t_ai / dur * 240:5.1f} s per 4 min) | battiti F={fb:.2f} {eb:.1f} ms | "
              f"«1» classica {fdc:.2f}, AI {fda:.2f}, ibrido {fdh:.2f} (sicurezza {conf:.2f})")
