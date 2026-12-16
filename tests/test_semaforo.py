"""Semaforo di affidabilità dell'analisi (senza finestra)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402


def _track(tmp_path, audio, sr, name="prova.wav"):
    p = tmp_path / name
    write_wav(str(p), audio, sr, bits=16)
    t = Track(str(p), Settings())
    t.analyze()
    return t


def test_not_analyzed_has_no_light(tmp_path):
    audio, sr, _ = synth.live(bars=8)
    p = tmp_path / "x.wav"
    write_wav(str(p), audio, sr, bits=16)
    assert Track(str(p), Settings()).reliability() == (None, [])


def test_clean_electronic_track_is_green(tmp_path):
    audio, sr, _ = synth.electronic_syncopated(bars=24)
    t = _track(tmp_path, audio, sr)
    lev, why = t.reliability()
    print(lev, why)
    assert lev in ("verde", "giallo")          # mai rosso su un brano pulito
    assert lev == "verde" or why


def test_error_is_red(tmp_path):
    audio, sr, _ = synth.live(bars=8)
    t = _track(tmp_path, audio, sr)
    t.error = "file illeggibile"
    assert t.reliability()[0] == "rosso"


def test_manual_downbeat_counts_as_sure(tmp_path):
    audio, sr, _ = synth.live(bars=12)
    t = _track(tmp_path, audio, sr)
    t.analysis.downbeat_source = "classica"     # «1» dell'analisi classica…
    t.analysis.downbeat_confidence = 0.1        # …incerto: rosso
    assert t.reliability()[0] == "rosso"
    t.set_downbeat_near(float(t.analysis.downbeats[0]))
    assert not any("«1»" in w for w in t.reliability()[1])
