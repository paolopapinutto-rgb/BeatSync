"""File per Traktor: BPM, griglia e hot cue dei brani esportati in BeatSync_traktor.nml."""
import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.traktor_nml import nml_location  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402


def test_location_windows_and_mac():
    assert nml_location(r"C:\Users\Paolo\Music\Brano 1_sync.wav") == \
        ("C:", "/:Users/:Paolo/:Music/:", "Brano 1_sync.wav")
    assert nml_location("/Volumes/USB/DJ/x.mp3", "darwin") == ("USB", "/:DJ/:", "x.mp3")


def _track(tmp_path, name, cue_fracs):
    audio, sr, _ = synth.live(bars=12)
    src = tmp_path / f"{name}.wav"
    write_wav(str(src), audio, sr, bits=16)
    s = Settings()
    s.report = False
    t = Track(str(src), s)
    t.analyze()
    dur = len(t.audio) / t.sr
    for n, fr in enumerate(cue_fracs):
        t.set_cue(n, fr * dur)
    return t


def test_export_writes_nml_with_grid_and_cues(tmp_path):
    out = tmp_path / "export"
    out.mkdir()
    t1 = _track(tmp_path, "uno", (0.3, 0.1, 0.6))
    p1, extra = t1.export(t1.default_output(str(out)))
    nml = str(out / "BeatSync_traktor.nml")
    assert nml in extra
    t2 = _track(tmp_path, "due", (0.5,))
    t2.export(t2.default_output(str(out)))
    t1.export(p1)                                   # di nuovo: aggiorna, non duplica

    root = ET.parse(nml).getroot()
    assert root.tag == "NML" and root.find("HEAD").get("PROGRAM") == "Traktor"
    entries = root.find("COLLECTION").findall("ENTRY")
    assert root.find("COLLECTION").get("ENTRIES") == "2" and len(entries) == 2
    e1 = [e for e in entries if e.find("LOCATION").get("FILE") == os.path.basename(p1)][0]
    assert abs(float(e1.find("TEMPO").get("BPM")) - t1.plan.bpm_target) < 1e-3
    cues = e1.findall("CUE_V2")
    grid = [c for c in cues if c.get("TYPE") == "4"]
    hot = sorted((int(c.get("HOTCUE")), float(c.get("START"))) for c in cues if c.get("TYPE") == "0")
    assert len(grid) == 1 and grid[0].get("HOTCUE") == "-1"
    from beatsync.djgrid import grid_info
    first_down = grid_info(t1.plan, t1.sr)[3]
    assert abs(float(grid[0].get("START")) - first_down * 1000) < 0.01
    want = sorted((n, tm * 1000) for n, tm, _c, _nm, _l in t1.cues_out(t1.plan.out_len))
    assert [h[0] for h in hot] == [0, 1, 2]
    assert all(abs(a[1] - b[1]) < 0.01 for a, b in zip(hot, want))
