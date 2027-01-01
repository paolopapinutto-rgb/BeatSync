"""Hot cue a mano: posti, colori, tagli, memoria ed export (senza finestra)."""
import base64
import os
import struct
import sys
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync import djgrid  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402


def _track(tmp_path, bars=12):
    audio, sr, _ = synth.live(bars=bars)
    p = tmp_path / "prova.wav"
    write_wav(str(p), audio, sr, bits=16)
    t = Track(str(p), Settings())
    t.analyze()
    return t


def _decode_markers2(data):
    """Inverso di serato_markers2 → [(posto, ms, rgb)]."""
    assert data[:2] == b"\x01\x01"
    b64 = data[2:].split(b"\x00")[0].replace(b"\n", b"")
    raw = base64.b64decode(b64 + b"=" * (-len(b64) % 4))
    assert raw[:2] == b"\x01\x01"
    pos, out = 2, []
    while raw[pos] != 0:
        end = raw.index(b"\x00", pos)
        name = raw[pos:end].decode()
        (n,) = struct.unpack(">I", raw[end + 1:end + 5])
        d = raw[end + 5:end + 5 + n]
        if name == "CUE":
            out.append((d[1], struct.unpack(">I", d[2:6])[0], tuple(d[7:10])))
        pos = end + 5 + n
    return out


def test_markers2_roundtrip():
    data = djgrid.serato_markers2([(2, 12.3456, 3, ""), (0, 1.0, 0, "")])
    assert len(data) >= 470
    assert _decode_markers2(data) == [(0, 1000, (0xCC, 0, 0)), (2, 12346, (0, 0xCC, 0))]


def _assert_on_grid(t, c):
    """Il cue cade esattamente su una linea della griglia del file sincronizzato."""
    times = t.grid_synced()[0]
    ts = t.cue_time(c, True)
    assert np.min(np.abs(times - ts)) < 1e-4


def test_set_move_color_remove(tmp_path):
    t = _track(tmp_path)
    b = t.analysis.beats
    c = t.set_cue(0, b[4] + 0.04)                 # finisce sul battito più vicino
    assert abs(c["t"] - b[4]) < 0.025 and c["color"] == 0
    _assert_on_grid(t, c)
    assert t.next_free_cue() == 1
    t.set_cue(3, b[9])
    assert t.cue(3)["color"] == 3
    t.set_cue_color(3, 6)
    t.set_cue(3, b[12])                           # spostato: il colore resta
    assert t.cue(3)["color"] == 6 and abs(t.cue(3)["t"] - b[12]) < 0.025
    _assert_on_grid(t, t.cue(3))
    t.remove_cue(0)
    assert [c["num"] for c in t.cues] == [3] and t.next_free_cue() == 0
    t.clear_cues()
    assert t.cues == []


def test_cues_follow_cuts_and_undo(tmp_path):
    t = _track(tmp_path)
    b = t.analysis.beats
    t.set_cue(0, b[2])
    t.set_cue(1, b[10])
    t.set_cue(2, b[20])
    before = [dict(c) for c in t.cues]
    a, z = float(b[8] - 0.01), float(b[12] + 0.01)  # il cue 1 è dentro il taglio
    assert t.cut(a, z)
    nums = {c["num"]: c["t"] for c in t.cues}
    assert set(nums) == {0, 2}
    assert abs(nums[2] - (before[2]["t"] - (z - a))) < 1e-6
    t.undo_cut()
    assert t.cues == before


def test_cues_remembered(tmp_path):
    t = _track(tmp_path)
    t.set_cue(5, t.analysis.beats[6])
    t.set_cue_color(5, 1)
    t2 = Track(t.path, Settings())
    assert t2.restore()
    assert t2.cues == t.cues


def test_export_writes_cues(tmp_path):
    t = _track(tmp_path)
    b = t.analysis.beats
    t.set_cue(0, b[4])
    t.set_cue(7, b[16])
    t.set_cue_color(7, 4)
    out, extra = t.export(str(tmp_path / "out.wav"))
    raw = open(out, "rb").read()
    i = raw.index(b"Serato Markers2\x00")
    cues = _decode_markers2(raw[i + len(b"Serato Markers2\x00"):])
    want = t.cues_out()
    assert [c[0] for c in cues] == [0, 7]
    assert cues[1][2] == djgrid.cue_rgb(4)
    for (num, ms, _), (n2, t2, _c, _n, _l) in zip(cues, want):
        assert num == n2 and abs(ms / 1000 - t2) < 0.002
    # nel file sincronizzato i cue cadono sulla griglia
    times, _down, _ = t.grid_synced()
    for _n, tt, _c, _x, _l in want:
        assert np.min(np.abs(times - tt)) < 0.01
    xml = [e for e in extra if e.endswith("BeatSync_rekordbox.xml")][0]
    marks = ET.parse(xml).getroot().find("COLLECTION/TRACK").findall("POSITION_MARK")
    hot = {m.get("Num"): m for m in marks if m.get("Num") != "-1"}
    assert set(hot) == {"0", "7"}
    r, g, bb = djgrid.cue_rgb(4)
    assert (hot["7"].get("Red"), hot["7"].get("Green"), hot["7"].get("Blue")) == (str(r), str(g), str(bb))
    assert abs(float(hot["0"].get("Start")) - want[0][1]) < 0.002


def test_cue_on_grid_line_with_steady_tempo(tmp_path):
    """Brano a tempo fisso con battiti rilevati un po' imprecisi: il cue va sulla
    linea della griglia, non sul battito rilevato (che cadrebbe tra due linee)."""
    t = _track(tmp_path, bars=24)
    rng = np.random.default_rng(3)
    an = t.analysis
    per = float(np.median(np.diff(an.beats)))
    an.beats = an.beats[0] + per * np.arange(len(an.beats)) + rng.normal(0, 0.006, len(an.beats))
    an.beats_refined = np.ones(len(an.beats), bool)
    t.replan()
    assert t.plan.steady_tempo
    for i in (5, 17, 40, len(an.beats) - 6):
        _assert_on_grid(t, t.set_cue(0, an.beats[i] + 0.03))


def test_playback_parts_click_is_separate(tmp_path):
    """Per l'ascolto il metronomo resta separato dall'audio, lungo uguale."""
    t = _track(tmp_path)
    for synced in (False, True):
        y, click = t.playback_parts(synced)
        assert click is not None and len(click) == len(y) and click.ndim == 1
        assert np.max(np.abs(click)) > 0.5
