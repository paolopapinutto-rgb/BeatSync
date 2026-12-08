"""Ricava il modello ONNX dal checkpoint UFFICIALE di Beat This! (JKU Linz, licenza MIT).

Gira durante la compilazione su GitHub (serve internet per PyTorch e per il checkpoint).
Controlli, altrimenti si ferma:
- lo spettrogramma di BeatSync (numpy) coincide con quello ufficiale;
- il modello ONNX dà gli stessi valori di quello PyTorch.
Scrive beatsync/models/beat_this_<nome>.onnx e .json (nome: final0, il modello grande,
oppure quello in BEAT_THIS_MODEL).
"""
import hashlib
import json
import os
import sys

import numpy as np
import onnx
import onnxruntime as ort
import torch
from beat_this.inference import load_model
from beat_this.preprocessing import LogMelSpect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from beatsync import ai  # noqa: E402

NAME = os.environ.get("BEAT_THIS_MODEL", "final0")
OUT = os.path.join(ROOT, "beatsync", "models")
os.makedirs(OUT, exist_ok=True)
torch.set_num_threads(4)

rng = np.random.default_rng(0)
t = np.arange(22050 * 20) / 22050
x = 0.3 * np.sin(2 * np.pi * 110 * t) + 0.1 * rng.standard_normal(len(t))
ref = LogMelSpect()(torch.from_numpy(x).float()).numpy()
mine = ai.log_mel22(x)
spec_err = float(np.max(np.abs(ref - mine))) if ref.shape == mine.shape else float("inf")
print(f"spettrogramma: {ref.shape} / {mine.shape}, errore massimo {spec_err:.2e}")
assert spec_err < 1e-3, "lo spettrogramma di BeatSync non coincide con quello ufficiale"


class Wrap(torch.nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, mel):
        r = self.m(mel)
        return r["beat"], r["downbeat"]


model = load_model(NAME, "cpu").eval()
for mod in model.modules():
    if hasattr(mod, "cache_if_possible"):
        mod.cache_if_possible = False
w = Wrap(model).eval()
path = os.path.join(OUT, f"beat_this_{NAME}.onnx")
with torch.inference_mode():
    torch.onnx.export(w, torch.zeros(1, 1500, 128), path, input_names=["mel"],
                      output_names=["beat", "downbeat"],
                      dynamic_axes={"mel": {1: "frames"}, "beat": {1: "frames"},
                                    "downbeat": {1: "frames"}},
                      opset_version=17, dynamo=False)
onnx.checker.check_model(path)
sess = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
errs = []
for length in (100, 777, 1500):
    m = rng.random((1, length, 128), dtype=np.float32) * 5
    with torch.inference_mode():
        exp = w(torch.from_numpy(m))
    got = sess.run(None, {"mel": m})
    errs.append(max(float(np.max(np.abs(a - b.numpy()))) for a, b in zip(got, exp)))
print("errori ONNX/PyTorch:", errs)
assert max(errs) < 1e-3
data = open(path, "rb").read()
info = {"modello": NAME, "fonte": "https://github.com/CPJKU/beat_this (checkpoint ufficiale, MIT)",
        "byte": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "errore_onnx": max(errs), "errore_spettrogramma": spec_err}
json.dump(info, open(os.path.join(OUT, f"beat_this_{NAME}.json"), "w"), indent=1)
print(json.dumps(info, indent=1))
