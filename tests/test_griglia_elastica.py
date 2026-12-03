"""Solo griglia elastica: copia identica dell'originale e griglia che segue i «1» (Engine DJ)."""
import os
import sqlite3
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync import engine_dj as E  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402
from test_engine_dj import V2, V3, _library, _read  # noqa: E402

SR = 44100.0


def test_elastic_markers_follow_each_bar():
    downs = [0.5, 2.5, 4.6, 6.8, 9.1]                # battute sempre più lunghe
    m = E.elastic_markers(downs, 12.0, SR, bpb=4)
    assert m[0][0] <= 0 and m[0][1] < 0 and m[0][1] % 4 == 0          # prima dell'inizio
    assert m[-1][0] / SR > 12.0 and m[-1][2] == 0                      # dopo la fine
    inner = m[1:1 + len(downs)]
    assert [round(x[0] / SR, 6) for x in inner] == downs               # un marcatore per «1»
    assert [x[1] for x in inner] == [0, 4, 8, 12, 16]                  # i «1» sui multipli di 4
    for a, b in zip(m, m[1:]):
        assert a[2] == b[1] - a[1] and b[0] > a[0]
    # tempo diverso in ogni battuta: la griglia lo segue
    bpm = [60 * 4 / (b - a) for a, b in zip(downs, downs[1:])]
    assert max(bpm) - min(bpm) > 10


def test_elastic_markers_refuse_bad_input():
    with pytest.raises(ValueError):
        E.elastic_markers([1.0], 10.0, SR)
    with pytest.raises(ValueError):
        E.elastic_markers([1.0, 3.0, 2.0], 10.0, SR)


@pytest.fixture()
def track(tmp_path):
    audio, sr, _ = synth.live(bars=12)
    src = tmp_path / "prova.wav"
    write_wav(str(src), audio, sr, bits=16)
    t = Track(str(src), Settings(elastic=True))
    t.load()
    t.analyze()
    return t


def test_export_is_identical_copy(track, tmp_path):
    out, extra = track.export(str(tmp_path / "prova_griglia.flac"))    # estensione sbagliata
    assert out.endswith("prova_griglia.wav")                           # stesso formato
    assert open(out, "rb").read() == open(track.path, "rb").read()      # bit per bit
    assert track.exported_elastic and track.exported_to == out
    # niente file per gli altri programmi in questa prima tappa
    assert not (tmp_path / "BeatSync_rekordbox.xml").exists()
    assert not (tmp_path / "BeatSync_traktor.nml").exists()
    assert extra == []
    assert os.path.basename(track.default_output()) == "prova_griglia.wav"


def test_export_refuses_original_and_cuts(track):
    with pytest.raises(ValueError):
        track.export(track.path)
    track.cut(1.0, 2.0)
    with pytest.raises(ValueError):
        track.export()


@pytest.mark.parametrize("schema", [V2, V3], ids=["engine2-3", "engine4-5"])
def test_engine_gets_elastic_grid(track, tmp_path, schema):
    (tmp_path / "Music").mkdir()
    out, _ = track.export(str(tmp_path / "Music" / "prova_griglia.wav"))
    lib, table, key, tid = _library(tmp_path, schema, out)
    track.settings.engine_dj = True
    msg = track.engine_update()
    assert msg.startswith("griglia scritta (elastica)"), msg
    blob, (bpm, _an, lock) = _read(lib, table, key, tid)
    d = E.decode_beat_data(blob)
    downs = track.elastic_downbeats()
    assert len(d["adjusted"]) == len(downs) + 2
    got = [x[0] / d["sample_rate"] for x in d["adjusted"][1:-1]]
    assert np.allclose(got, downs)
    assert bpm == round(track.elastic_bpm()) and lock == 1


def test_effects_not_heard_in_elastic(track):
    track.settings.fx_enabled = True
    track.settings.normalize = True
    y, _ = track.playback_parts(False)
    assert np.array_equal(y, track.audio)
