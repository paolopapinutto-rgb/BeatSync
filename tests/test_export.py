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


@pytest.mark.skipif(find_tool("ffmpeg") is None, reason="serve ffmpeg")
def test_cover_copied_into_wav(track, tmp_path):
    """La copertina dell'originale (qui un MP3 con immagine) arriva anche nel WAV esportato."""
    import subprocess
    from beatsync.audio_io import read_cover
    ff = find_tool("ffmpeg")
    img = tmp_path / "copertina.jpg"
    subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=orange:s=64x64",
                    "-frames:v", "1", str(img)], check=True)
    src = tmp_path / "con_copertina.mp3"
    subprocess.run([ff, "-v", "error", "-y", "-i", track.path, "-i", str(img), "-map", "0:a",
                    "-map", "1:v", "-c:a", "libmp3lame", "-b:a", "192k", "-c:v", "copy",
                    "-id3v2_version", "3", "-disposition:v", "attached_pic", str(src)], check=True)
    cov = read_cover(str(src))
    assert cov and cov[0] == "image/jpeg"
    s = Settings()
    s.report = False
    t = Track(str(src), s)
    out, _ = t.export(str(tmp_path / "uscita.wav"))
    raw = open(out, "rb").read()
    assert b"APIC" in raw and cov[1] in raw
    assert read_cover(out) == cov                       # anche ffmpeg la rilegge
    assert read_cover(track.path) is None               # brano senza copertina: niente


@pytest.mark.skipif(find_tool("ffmpeg") is None, reason="serve ffmpeg")
@pytest.mark.parametrize("kind", ["info", "id3"])
@pytest.mark.parametrize("fmt", ["wav", "mp3"])
def test_tags_from_wav_source(track, tmp_path, kind, fmt):
    """Titolo, artista e album di un WAV (tag INFO o ID3) arrivano nel file esportato."""
    import subprocess
    from beatsync.audio_io import read_tags
    src = tmp_path / f"con_tag_{kind}.wav"
    extra = ["-write_id3v2", "1"] if kind == "id3" else []
    subprocess.run([find_tool("ffmpeg"), "-v", "error", "-y", "-i", track.path, "-c", "copy", *extra,
                    "-metadata", "title=Titolo prova", "-metadata", "artist=Artista prova",
                    "-metadata", "album=Album prova", str(src)], check=True)
    s = Settings()
    s.out_format = fmt
    s.report = False
    t = Track(str(src), s)
    out, _ = t.export(str(tmp_path / f"uscita_{kind}.{fmt}"))
    tags = read_tags(out)
    assert tags.get("title") == "Titolo prova"
    assert tags.get("artist") == "Artista prova"
    assert tags.get("album") == "Album prova"
