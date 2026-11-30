"""«1» con l'AI: il motore e il modello funzionano su questo sistema (se presenti)."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from beatsync import ai  # noqa: E402

OK, WHY = ai.available()
needs_ai = pytest.mark.skipif(not OK, reason=f"AI non disponibile: {WHY}")


def test_available_reports_reason(monkeypatch):
    monkeypatch.setenv("BEATSYNC_NO_AI", "1")
    ok, why = ai.available()
    assert not ok and why


def test_missing_model_is_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(ai, "model_path", lambda: str(tmp_path / "manca.onnx"))
    ok, why = ai.available()
    assert not ok and "modello" in why


@needs_ai
def test_model_finds_beats_and_downbeats():
    import synth
    audio, sr, truth = synth.live(bars=16)
    beats, downs = ai.ai_beats(ai.session(), audio.mean(axis=1), sr)
    truth = np.asarray(truth)
    hit = np.mean([np.min(np.abs(beats - t)) < 0.07 for t in truth])
    assert hit > 0.9
    assert len(downs) >= 10
