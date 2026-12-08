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


def test_shift_and_move_return_the_shift_really_done(tmp_path):
    t = _track(tmp_path)
    b0 = t.analysis.beats.copy()
    assert abs(t.shift_beats_from(8, 0.02) - 0.02) < 1e-9
    assert abs(t.move_beat(4, b0[4] - 0.01) + 0.01) < 1e-9
    assert t.move_beat(-1, 1.0) == 0.0 and t.shift_beats_from(10 ** 6, 0.1) == 0.0


def test_shift_blocked_by_previous_beat_returns_zero(tmp_path):
    """Il caso di «Ball and Chain»: il battito prima è già a 50 ms, lo spostamento
    indietro non si fa, e il valore restituito lo dice (prima il registro scriveva
    lo spostamento chiesto, −47 ms, anche se la linea restava ferma)."""
    from beatsync.session import MIN_BEAT_GAP
    t = _track(tmp_path)
    t.move_beat(3, t.analysis.beats[4] - MIN_BEAT_GAP)     # n. 4 a 50 ms dal n. 5
    b = t.analysis.beats.copy()
    assert abs(t.shift_beats_from(4, -0.047)) < 1e-9
    assert np.allclose(t.analysis.beats, b)
    # in parte: chiesti −80 ms con il battito prima a 100 ms → fatti −50
    t.reset_beats()
    t.move_beat(3, t.analysis.beats[4] - 0.10)
    done = t.shift_beats_from(4, -0.08)
    assert abs(done + 0.05) < 1e-9


def test_log_message_tells_what_was_really_done(tmp_path):
    import pytest
    pytest.importorskip("tkinter")
    from beatsync import gui, i18n
    from beatsync.session import MIN_BEAT_GAP
    t = _track(tmp_path)
    m = gui.App._move_message
    w = "Battiti dal n. 5 in poi"
    assert m(t, 4, w, "spostati", "fermati", -0.047, -0.047) == f"{w} spostati di -47 ms"
    t.move_beat(3, t.analysis.beats[4] - MIN_BEAT_GAP)
    msg = m(t, 4, w, "spostati", "fermati", -0.047, 0.0)
    assert msg == (f"{w} non spostati: il battito n. 4 è a 50 ms "
                   "(servono almeno 50 ms tra due battiti)")
    part = m(t, 4, w, "spostati", "fermati", -0.08, -0.03)
    assert part.startswith(f"{w} spostati di -30 ms invece di -80 (fermati a 50 ms dal battito n. 4)")
    # in inglese le nuove righe si traducono
    old = i18n.LANG
    try:
        i18n.LANG = "en"
        assert i18n.T(msg).startswith("Beats from no. 5 on not moved: beat no. 4 is 50 ms away")
        assert i18n.T(part).startswith("Beats from no. 5 on moved by -30 ms instead of -80")
    finally:
        i18n.LANG = old
