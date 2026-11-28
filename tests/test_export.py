"""Esportazione: formati, tag, griglia DJ e cambio di tempo (con un brano sintetico)."""
import os
import shutil
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync.audio_io import find_tool, load_audio  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402


@pytest.fixture()
def track(tmp_path):
    audio, sr, _ = synth.live(bars=12)
    src = tmp_path / "prova.wav"
    write_wav(str(src), audio, sr, bits=16)
    return Track(str(src), Settings())


def test_export_wav_with_dj_grid(track, tmp_path):
    out, extra = track.export(str(tmp_path / "prova_sync.wav"))
    data = open(out, "rb").read()
    assert b"Serato BeatGrid" in data and b"TBPM" in data
    xml = tmp_path / "BeatSync_rekordbox.xml"
    assert xml.exists() and b'Bpm="124.00"' in xml.read_bytes()


@pytest.mark.skipif(find_tool("ffmpeg") is None, reason="serve ffmpeg")
@pytest.mark.parametrize("ext", [".mp3", ".flac", ".aiff"])
def test_export_other_formats(track, tmp_path, ext):
    out, _ = track.export(str(tmp_path / ("prova_sync" + ext)))
    assert os.path.getsize(out) > 10000
    y, sr = load_audio(out)
    assert abs(len(y) / sr - track.plan.out_len / track.sr) < 0.2
    assert not os.path.exists(out + ".tmp.wav")


def test_tempo_change_keeps_grid(track, tmp_path):
    track.analyze()
    s = track.settings.copy()
    s.bpm = 130.0
    track.apply_settings(s)
    assert track.plan.base_plan is not None and track.plan.bpm_target == 130.0
    out, _ = track.export(str(tmp_path / "prova_130.wav"))
    y, sr = load_audio(out)
    expected = track.plan.base_plan.out_len * (track.plan.base_plan.bpm_target / 130.0)
    assert abs(len(y) - expected) < sr * 0.05
