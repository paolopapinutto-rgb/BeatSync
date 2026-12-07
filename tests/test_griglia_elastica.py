"""Solo griglia elastica: copia identica dell'originale e griglia che segue i «1» (Engine DJ)."""
import os
import sqlite3
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import xml.etree.ElementTree as ET  # noqa: E402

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
    # Serato non ancora: rekordbox e Traktor sì
    assert extra == [str(tmp_path / "BeatSync_rekordbox.xml"), str(tmp_path / "BeatSync_traktor.nml")]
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


def test_traktor_flexible_grid(track, tmp_path):
    """Traktor Pro 4: un marcatore di griglia per «1» con il BPM della sua battuta, hot cue
    ai tempi dell'originale, collezione VERSION="20"."""
    dur = len(track.audio) / track.sr
    track.set_cue(0, 0.3 * dur)
    track.set_cue(2, 0.6 * dur)
    out, extra = track.export(str(tmp_path / "prova_griglia.wav"))
    nml = tmp_path / "BeatSync_traktor.nml"
    root = ET.parse(nml).getroot()
    assert root.get("VERSION") == "20"
    e = root.find("COLLECTION").find("ENTRY")
    assert e.find("LOCATION").get("FILE") == "prova_griglia.wav"
    grid = [c for c in e.findall("CUE_V2") if c.get("TYPE") == "4"]
    downs = track.elastic_downbeats()
    assert len(grid) == len(downs)
    assert all(c.get("HOTCUE") == "-1" and c.find("GRID") is not None for c in grid)
    starts = [float(c.get("START")) / 1000 for c in grid]
    assert np.allclose(starts, downs, atol=1e-5)
    bpms = [float(c.find("GRID").get("BPM")) for c in grid]
    want = [240.0 / (b - a) for a, b in zip(downs, downs[1:])]
    assert np.allclose(bpms[:-1], want, atol=1e-4) and bpms[-1] == bpms[-2]
    assert abs(float(e.find("TEMPO").get("BPM")) - track.elastic_bpm()) < 1e-3
    hot = sorted((int(c.get("HOTCUE")), float(c.get("START")) / 1000)
                 for c in e.findall("CUE_V2") if c.get("TYPE") == "0")
    assert [h[0] for h in hot] == [0, 2]
    assert np.allclose([h[1] for h in hot], [track.cue(0)["t"], track.cue(2)["t"]], atol=1e-5)


def test_traktor_off_when_dj_grid_off(track, tmp_path):
    track.settings.dj_grid = False
    _out, extra = track.export(str(tmp_path / "prova_griglia.wav"))
    assert extra == [] and not (tmp_path / "BeatSync_traktor.nml").exists()
    assert not (tmp_path / "BeatSync_rekordbox.xml").exists()


def test_rekordbox_tempo_on_each_bar(track, tmp_path):
    """rekordbox: un TEMPO su ogni «1» col BPM della sua battuta (Battito 1), hot cue ai
    tempi dell'originale, file indicato con il percorso della copia."""
    dur = len(track.audio) / track.sr
    track.set_cue(1, 0.4 * dur)
    out, _ = track.export(str(tmp_path / "prova_griglia.wav"))
    root = ET.parse(tmp_path / "BeatSync_rekordbox.xml").getroot()
    t = root.find("COLLECTION").find("TRACK")
    assert t.get("Location").endswith("/prova_griglia.wav")
    tempos = t.findall("TEMPO")
    downs = track.elastic_downbeats()
    on_one = [x for x in tempos if x.get("Battito") == "1"]
    assert len(on_one) == len(downs)
    assert np.allclose([float(x.get("Inizio")) for x in on_one], downs, atol=1e-3)
    want = [240.0 / (b - a) for a, b in zip(downs, downs[1:])]
    assert np.allclose([float(x.get("Bpm")) for x in on_one][:-1], want, atol=0.006)
    assert len(tempos) - len(on_one) <= 1                 # al più la levata
    assert float(tempos[0].get("Inizio")) >= 0
    hot = [p for p in t.findall("POSITION_MARK") if p.get("Num") == "1"]
    assert len(hot) == 1 and abs(float(hot[0].get("Start")) - track.cue(1)["t"]) < 1e-3


def test_rekordbox_pickup_before_first_one():
    from beatsync.djgrid import elastic_tempo_markers
    m = elastic_tempo_markers([1.5, 3.5, 5.6], bpb=4)     # battito = 0,5 s: 3 battiti prima
    assert m[0][2] == 2 and abs(m[0][0] - 0.0) < 1e-9 and m[1] == (1.5, 120.0, 1)


# ------------------------------------------------------------ un marcatore per battito
def test_engine_markers_every_beat():
    beats = [(0.3 + 0.5 * j + 0.01 * (j % 3), j - 2) for j in range(14)]   # levata di 2
    downs = [t for t, i in beats if i % 4 == 0 and i >= 0]
    m = E.elastic_markers(downs, 8.0, SR, bpb=4, beats=beats)
    assert len(m) == len(beats) + 2
    assert m[0][0] <= 0 and m[-1][0] / SR > 8.0
    inner = m[1:-1]
    assert [round(x[0] / SR, 6) for x in inner] == [round(t, 6) for t, _ in beats]
    assert [x[1] for x in inner] == [i for _, i in beats]                  # «1» sui multipli di 4
    assert all(x[2] == 1 for x in inner[:-1])


def test_traktor_and_rekordbox_every_beat():
    from beatsync.djgrid import elastic_tempo_markers
    from beatsync.traktor_nml import elastic_grid
    beats = [(1.0 + 0.5 * j, j - 1) for j in range(9)]                     # levata di 1
    g = elastic_grid(None, 4, beats=beats)
    assert g[0][0] == 1.5                                                  # parte dal primo «1»
    assert len(g) == 8 and all(abs(b - 120.0) < 1e-9 for _t, b in g)
    r = elastic_tempo_markers(None, 4, beats=beats)
    assert len(r) == 9 and r[0][2] == 4 and r[1][2] == 1 and r[2][2] == 2  # levata = battito 4
    assert all(abs(b - 120.0) < 1e-9 for _t, b, _n in r)


def test_export_every_beat(track, tmp_path):
    (tmp_path / "Music").mkdir()
    track.settings.elastic_beats = True
    out, extra = track.export(str(tmp_path / "Music" / "prova_griglia.wav"))
    times, down, _ = track.grid_original()
    first_one = list(down).index(True)
    nml = ET.parse(tmp_path / "Music" / "BeatSync_traktor.nml").getroot()
    grid = [c for c in nml.find("COLLECTION").find("ENTRY").findall("CUE_V2")
            if c.get("TYPE") == "4"]
    assert len(grid) == len(times) - first_one                            # ogni battito dal «1»
    xml = ET.parse(tmp_path / "Music" / "BeatSync_rekordbox.xml").getroot()
    tempos = xml.find("COLLECTION").find("TRACK").findall("TEMPO")
    assert len(tempos) == len(times)
    assert np.allclose([float(x.get("Inizio")) for x in tempos], times, atol=1e-3)
    assert [x.get("Battito") for x in tempos][first_one] == "1"
    lib, table, key, tid = _library(tmp_path, V3, out)
    track.settings.engine_dj = True
    assert track.engine_update().startswith("griglia scritta (elastica)")
    blob, _ = _read(lib, table, key, tid)
    assert len(E.decode_beat_data(blob)["adjusted"]) == len(times) + 2
    # cambiare i marcatori dopo l'export non chiede di riesportare
    new = track.settings.copy()
    new.elastic_beats = False
    track.apply_settings(new)
    assert track.exported_to == out
    assert track.engine_update().startswith("griglia scritta (elastica)")
    blob, _ = _read(lib, table, key, tid)
    assert len(E.decode_beat_data(blob)["adjusted"]) == len(track.elastic_downbeats()) + 2
