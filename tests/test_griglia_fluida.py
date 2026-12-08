"""Griglia fluida: con «Solo griglia elastica» i battiti seguono una curva di tempo
liscia, senza gli sbalzi dei piccoli errori di ogni battito."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from beatsync.analysis import smooth_beats, smooth_beats_segments  # noqa: E402


def test_single_wrong_beat_goes_back_on_the_curve():
    b = 0.3 + 0.5 * np.arange(64)
    b[20] -= 0.05                                   # un battito 50 ms in anticipo
    s = smooth_beats(b)
    assert abs(s[20] - (0.3 + 0.5 * 20)) < 0.003
    assert np.max(np.abs(np.diff(s) / 0.5 - 1)) < 0.01      # niente sbalzi oltre l'1 %


def test_jitter_removed_slow_tempo_change_kept():
    rng = np.random.default_rng(1)
    k = np.arange(200)
    per = 0.5 * (1 + 0.04 * k / 200)                # rallenta del 4 % piano piano
    true = np.concatenate([[0.0], np.cumsum(per[:-1])])
    b = true + rng.normal(0, 0.006, len(k))         # ±6 ms di errore per battito
    s = smooth_beats(b)
    assert np.median(np.abs(s - true)) < 0.003      # più vicino al tempo vero dei battiti trovati
    ibi_s = np.diff(s)
    assert np.percentile(np.abs(ibi_s / np.diff(true) - 1), 95) < 0.01
    assert ibi_s[-20:].mean() > ibi_s[:20].mean() * 1.03    # il rallentamento resta


def test_anchors_stay_put_and_breaks_keep_the_step():
    b = 0.5 * np.arange(40)
    b[10] += 0.02                                   # messo a mano
    s = smooth_beats_segments(b, anchors=[10])
    assert s[10] == b[10]
    c = b.copy()
    c[25:] -= 0.03                                  # da 25 in poi spostati con Maiusc
    s = smooth_beats_segments(c, anchors=[25], breaks=[25])
    assert s[25] == c[25] and abs(s[24] - c[24]) < 0.002


def _track(tmp_path):
    import synth
    from beatsync.session import Settings, Track
    from beatsync.wavtags import write_wav
    audio, sr, _ = synth.live(bars=16)
    p = tmp_path / "prova.wav"
    write_wav(str(p), audio, sr, bits=16)
    t = Track(str(p), Settings())
    t.analyze()
    return t


def test_elastic_grid_uses_smooth_beats_and_hand_edits(tmp_path, monkeypatch):
    monkeypatch.setenv("BEATSYNC_NO_MEMORY", "")
    t = _track(tmp_path)
    raw = t.analysis.beats.copy()
    assert np.array_equal(t.grid_original()[0], raw)        # senza griglia elastica: quelli trovati
    t.settings.elastic = True
    g = t.grid_original()[0]
    assert not np.array_equal(g, raw) and np.max(np.abs(g - raw)) < 0.06
    assert np.std(np.diff(g)) < np.std(np.diff(raw))
    # battito spostato a mano: resta esattamente lì anche sulla griglia liscia
    t.move_beat(12, g[12] + 0.015)
    assert abs(t.grid_beats()[12] - (g[12] + 0.015)) < 1e-9
    # da qui in poi con Maiusc: il battito è dove lo si lascia
    target = float(t.grid_beats()[30]) - 0.02
    t.shift_beats_from(30, target - float(t.analysis.beats[30]))
    assert abs(t.grid_beats()[30] - target) < 1e-9
    # le correzioni restano dopo aver riaperto il brano
    from beatsync.session import Settings, Track
    t.remember()
    u = Track(t.path, Settings())
    assert u.restore()
    assert u._anchors == t._anchors and u._breaks == t._breaks
    u.settings.elastic = True
    assert np.allclose(u.grid_beats(), t.grid_beats())
    t.reset_beats()
    assert not t._anchors and not t._breaks


def test_check_beats_removes_doubles_and_fills_gaps():
    from beatsync.analysis import check_beats
    true = 0.5 + 0.6 * np.arange(60)
    b = np.sort(np.concatenate([np.delete(true, [30, 31]), [true[10] + 0.05]]))
    r = np.ones(len(b), bool)
    r[np.argmin(np.abs(b - (true[10] + 0.05)))] = False      # il doppio non ha un attacco
    nb, nr, removed, added = check_beats(b, r)
    assert removed == 1 and added == 2 and len(nb) == 60
    assert np.max(np.abs(nb - true)) < 1e-6
    ok = 0.5 + 0.6 * np.arange(40)
    nb, nr, removed, added = check_beats(ok, np.ones(40, bool))
    assert removed == added == 0 and np.array_equal(nb, ok)
