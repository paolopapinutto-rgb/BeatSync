"""Correzioni manuali della griglia (senza finestra)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402


def _track(tmp_path):
    audio, sr, truth = synth.live(bars=10)
    p = tmp_path / "prova.wav"
    write_wav(str(p), audio, sr, bits=16)
    t = Track(str(p), Settings())
    t.analyze()
    return t


def test_move_and_reset(tmp_path):
    t = _track(tmp_path)
    b0 = t.analysis.beats.copy()
    v = t.edit_version
    t.move_beat(10, b0[10] + 0.03)
    assert abs(t.analysis.beats[10] - (b0[10] + 0.03)) < 1e-9
    assert t.edit_version > v and t.beats_edited
    t.reset_beats()
    assert np.allclose(t.analysis.beats, b0) and not t.beats_edited


def test_move_is_clamped_between_neighbours(tmp_path):
    t = _track(tmp_path)
    b = t.analysis.beats
    t.move_beat(5, b[7])                       # oltre il vicino: si ferma prima
    assert t.analysis.beats[5] < t.analysis.beats[6]


def test_shift_from(tmp_path):
    t = _track(tmp_path)
    b0 = t.analysis.beats.copy()
    t.shift_beats_from(8, 0.02)
    assert np.allclose(t.analysis.beats[:8], b0[:8])
    n = len(t.analysis.beats)
    assert np.allclose(t.analysis.beats[8:n], b0[8:n] + 0.02)
