"""Ricava i modelli ONNX dai checkpoint UFFICIALI di Beat This! (JKU Linz) e li verifica.

- confronto ONNX ↔ PyTorch su lunghezze diverse;
- confronto dello spettrogramma numpy di BeatSync ↔ LogMelSpect ufficiale;
- manifest con sha256.
Gira su GitHub Actions (serve internet per torch e per i checkpoint).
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ai_beatsync as AI  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modelli")
os.makedirs(OUT, exist_ok=True)
torch.set_num_threads(4)


class Wrap(torch.nn.Module):
    def __init__(self, m):
        super().__init__()
        self.m = m

    def forward(self, mel):
        r = self.m(mel)
        return r["beat"], r["downbeat"]


manifest = {"fonte": "https://github.com/CPJKU/beat_this (checkpoint ufficiali JKU)", "modelli": {}}

# 1) spettrogramma: numpy di BeatSync contro quello ufficiale
rng = np.random.default_rng(0)
t = np.arange(22050 * 20) / 22050
x = (0.3 * np.sin(2 * np.pi * 110 * t) + 0.1 * rng.standard_normal(len(t))).astype(np.float64)
ref = LogMelSpect()(torch.from_numpy(x).float()).numpy()
mine = AI.log_mel22(x)
n = min(len(ref), len(mine))
err = float(np.max(np.abs(ref[:n] - mine[:n])))
print(f"SPETTROGRAMMA frame ufficiali {len(ref)} numpy {len(mine)} errore massimo {err:.2e}")
manifest["spettrogramma_errore_max"] = err
assert len(ref) == len(mine) and err < 1e-3, "lo spettrogramma numpy non coincide con quello ufficiale"

# 2) modelli
for name in ("small0", "final0"):
    model = load_model(name, "cpu").eval()
    for mod in model.modules():
        if hasattr(mod, "cache_if_possible"):
            mod.cache_if_possible = False
    w = Wrap(model).eval()
    path = os.path.join(OUT, f"beat_this_{name}.onnx")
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
        m = (rng.random((1, length, 128), dtype=np.float32) * 5)
        with torch.inference_mode():
            exp = w(torch.from_numpy(m))
        got = sess.run(None, {"mel": m})
        e = max(float(np.max(np.abs(a - b.numpy()))) for a, b in zip(got, exp))
        errs.append(e)
        print(f"MODELLO {name} frame {length}: errore ONNX/PyTorch {e:.2e}")
        assert e < 1e-3
    data = open(path, "rb").read()
    manifest["modelli"][name] = {"file": os.path.basename(path), "byte": len(data),
                                 "sha256": hashlib.sha256(data).hexdigest(), "errore_max": max(errs)}

json.dump(manifest, open(os.path.join(OUT, "manifest.json"), "w"), indent=1)
print(json.dumps(manifest, indent=1))
