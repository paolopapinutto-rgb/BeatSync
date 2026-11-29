"""Seleziona e taglia, come in un editor audio (senza finestra)."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync import memoria  # noqa: E402
from beatsync.session import CUT_FADE, Settings, Track, cut_audio  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402


@pytest.fixture()
def src(tmp_path, monkeypatch):
    monkeypatch.setattr(memoria, "fallback_dir", lambda: str(tmp_path / "cache"))
    monkeypatch.delenv("BEATSYNC_NO_MEMORY", raising=False)
    audio, sr, _ = synth.live(bars=12)
    p = tmp_path / "prova.wav"
    # 3 s di "rumore" prima del brano: è quello da tagliare
    rng = np.random.default_rng(1)
    junk = (rng.standard_normal((3 * sr, audio.shape[1])) * 0.05).astype(np.float32)
    write_wav(str(p), np.concatenate([junk, audio]), sr, bits=16)
    return p


def test_cut_audio_lengths_and_no_click():
    sr = 44100
    y = np.ones((sr * 4, 2), np.float32) * 0.5
    f = int(CUT_FADE * sr)
    # inizio: sparisce il tratto, entra in dissolvenza
    out = cut_audio(y, sr, 0.0, 1.0)
    assert len(out) == 3 * sr and out[0, 0] == 0.0 and abs(out[f, 0] - 0.5) < 1e-6
    # fine: dissolvenza in uscita
    out = cut_audio(y, sr, 3.0, 4.0)
    assert len(out) == 3 * sr and out[-1, 0] == 0.0
    # in mezzo: dissolvenza incrociata, nessun salto
    out = cut_audio(y, sr, 1.0, 2.0)
    assert len(out) == 3 * sr - f
    assert np.max(np.abs(np.diff(out[:, 0]))) < 0.01
    # mono
    assert cut_audio(y[:, 0], sr, 1.0, 2.0).ndim == 1


def test_cut_start_reanalyzes_and_undo(src):
    t = Track(str(src), Settings())
    t.analyze()
    d0 = t.duration
    db0 = t.analysis.downbeats.copy()
    assert t.cut(-0.2, 3.0)                    # da prima dell'inizio: si taglia da 0
    assert t.cuts == [(0.0, 3.0)]
    assert abs(t.duration - (d0 - 3.0)) < 1e-3
    assert t.analyzed and t.analysis.beats[-1] < t.duration
    # la griglia è la stessa di prima, spostata indietro di 3 s
    db = t.analysis.downbeats
    assert np.min(np.abs(db0[db0 > 3.5][:, None] - 3.0 - db[None, :]), axis=1).max() < 0.03
    assert ("Tagli", "1 (3,0 s tolti)") in t.summary_lines()
    assert t.cut(10.0, 11.0)
    assert len(t.cuts) == 2
    assert t.undo_cut()
    assert t.cuts == [(0.0, 3.0)] and abs(t.duration - (d0 - 3.0)) < 1e-3
    assert t.undo_cut(all_cuts=True)
    assert t.cuts == [] and abs(t.duration - d0) < 1e-6
    assert not t.undo_cut()


def test_cut_refuses_nonsense(src):
    t = Track(str(src), Settings())
    t.analyze()
    assert not t.cut(5.0, 5.001)               # troppo corto
    assert not t.cut(-1, t.duration + 1)       # tutto il brano
    assert t.cuts == []


def test_cuts_are_remembered(src):
    t = Track(str(src), Settings())
    t.analyze()
    t.cut(0.0, 3.0)
    beats = t.analysis.beats.copy()
    t2 = Track(str(src), Settings())
    assert t2.restore()
    assert t2.cuts == [(0.0, 3.0)]
    assert abs(t2.duration - t.duration) < 1e-6
    assert np.allclose(t2.analysis.beats, beats)


def test_cuts_survive_program_update(src, monkeypatch):
    t = Track(str(src), Settings())
    t.analyze()
    t.cut(0.0, 3.0)
    monkeypatch.setattr(memoria, "analysis_tag", lambda: "versione-nuova")
    t2 = Track(str(src), Settings())
    assert not t2.restore()                    # l'analisi va rifatta…
    assert t2.cuts == [(0.0, 3.0)]             # …ma sul brano già tagliato
    assert abs(t2.duration - t.duration) < 1e-6


def test_export_after_cut(src, tmp_path):
    t = Track(str(src), Settings())
    t.analyze()
    t.cut(0.0, 3.0)
    out, _ = t.export(str(tmp_path / "out.wav"))
    from beatsync.audio_io import load_audio
    y, sr = load_audio(out)
    assert abs(len(y) / sr - t.plan.out_len / t.sr) < 0.05
