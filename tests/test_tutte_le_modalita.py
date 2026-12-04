"""Collaudo prima della release: si esporta lo stesso brano in tutte le modalità e si
controlla che ogni file promesso esista e si apra, senza messaggi di errore.

- tempo fisso: 4 formati × per battuta/per battito, con tutte le opzioni accese
  (marker, copia con metronomo, report, griglia per i software DJ, effetti, volume finale,
  Engine DJ in una libreria finta);
- varianti delle impostazioni (intro, riferimento, arrotondamento, BPM forzato con e senza
  intonazione, 16 bit, volume a picco, senza sezioni, motore WSOLA);
- brano con un cambio di tempo voluto;
- solo griglia elastica: file sorgente in 4 formati, copia identica, rekordbox, Traktor,
  Engine DJ.
"""
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync import engine_dj as E  # noqa: E402
from beatsync.audio_io import load_audio  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402
from test_engine_dj import V3, _library, _read  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg assente")

TUTTO_ACCESO = dict(markers=True, click_copy=True, report=True, dj_grid=True, fx_enabled=True,
                    fx_eq_on=True, fx_eq=(1.0, 0.0, -1.0, 0.5, 1.0), fx_comp_on=True,
                    normalize=True)


def _source(folder, audio, sr, fmt="wav", name="brano"):
    """Scrive il brano di prova nel formato chiesto (MP3/AIFF/FLAC passano da ffmpeg)."""
    folder.mkdir(parents=True, exist_ok=True)
    wav = folder / f"{name}.wav"
    write_wav(str(wav), audio, sr, bits=16, title="Brano di prova")
    if fmt == "wav":
        return wav
    out = folder / f"{name}.{fmt}"
    codec = {"mp3": ["-c:a", "libmp3lame", "-b:a", "192k"], "aiff": [], "flac": []}[fmt]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), *codec, str(out)], check=True)
    wav.unlink()
    return out


def _track(path, **settings):
    t = Track(str(path), Settings(**settings))
    t.load()
    t.analyze()
    dur = len(t.audio) / t.sr
    t.set_cue(0, 0.25 * dur)
    t.set_cue(3, 0.5 * dur)
    return t


def _check_audio(path, seconds=None):
    y, sr = load_audio(str(path))
    assert y.ndim == 2 and len(y) > sr, path
    assert np.all(np.isfinite(y)) and np.max(np.abs(y)) <= 1.0001, path
    assert np.sqrt(np.mean(y ** 2)) > 1e-3, f"{path}: silenzio"
    if seconds is not None:
        assert abs(len(y) / sr - seconds) < 0.15, (path, len(y) / sr, seconds)


def _check_extra(extra):
    """Ogni voce in più dev'essere un file creato: niente «(… non scritto …)»."""
    for x in extra:
        assert not str(x).startswith("("), x
        assert os.path.isfile(x), x


def _check_dj_files(folder, out):
    xml = ET.parse(folder / "BeatSync_rekordbox.xml").getroot()
    locs = [t.get("Location") for t in xml.find("COLLECTION").findall("TRACK")]
    assert any(loc.endswith("/" + os.path.basename(out).replace(" ", "%20")) for loc in locs)
    nml = ET.parse(folder / "BeatSync_traktor.nml").getroot()
    files = [e.find("LOCATION").get("FILE") for e in nml.find("COLLECTION").findall("ENTRY")]
    assert os.path.basename(out) in files
    return xml, nml


# ------------------------------------------------------------------ tempo fisso
@pytest.fixture(scope="module")
def live(tmp_path_factory):
    audio, sr, _ = synth.live(bars=14)
    return audio, sr, tmp_path_factory.mktemp("sorgente")


@pytest.mark.parametrize("mode", ["bar", "beat"])
@pytest.mark.parametrize("fmt", ["wav", "aiff", "flac", "mp3"])
def test_sync_all_formats_everything_on(live, tmp_path, fmt, mode):
    audio, sr, _ = live
    src = _source(tmp_path / "src", audio, sr)
    t = _track(src, mode=mode, out_format=fmt, **TUTTO_ACCESO)
    out_dir = tmp_path / "Music"
    out_dir.mkdir()
    out = out_dir / os.path.basename(t.default_output())
    assert out.suffix in {"wav": {".wav"}, "aiff": {".aif", ".aiff"}, "flac": {".flac"},
                          "mp3": {".mp3"}}[fmt]
    path, extra = t.export(str(out))
    assert path == str(out) and not t.exported_elastic
    _check_audio(out, t.plan.out_len / t.sr)
    _check_extra(extra)
    names = {os.path.basename(x) for x in extra}
    stem = out.stem
    assert {f"{stem}_click.wav", f"{stem}_report.json", f"{stem}_battute.png",
            "BeatSync_rekordbox.xml", "BeatSync_traktor.nml"} <= names
    _check_audio(out_dir / f"{stem}_click.wav")
    rep = json.load(open(out_dir / f"{stem}_report.json", encoding="utf-8"))
    assert rep["effetti"] != "disattivati"
    _check_dj_files(out_dir, out)
    # Engine DJ (libreria finta accanto alla cartella)
    lib, table, key, tid = _library(tmp_path, V3, str(out))
    t.settings.engine_dj = True
    msg = t.engine_update()
    assert msg.startswith("griglia scritta"), msg
    blob, (bpm, _a, _lock) = _read(lib, table, key, tid)
    assert E.decode_beat_data(blob)["adjusted"] and bpm == round(t.plan.bpm_target)


VARIANTI = [
    dict(intro="pad"), dict(intro="cut"), dict(target="mean"), dict(round_to=0.0),
    dict(bpm=128.0, keep_pitch=True), dict(bpm=118.0, keep_pitch=False), dict(bits=16),
    dict(normalize=True, norm_mode="peak"), dict(sections=False), dict(engine="wsola"),
    dict(markers=False, report=False, dj_grid=False, click_copy=False),
]


@pytest.mark.parametrize("var", VARIANTI, ids=lambda v: ",".join(f"{k}={v[k]}" for k in v))
def test_sync_setting_variants(live, tmp_path, var):
    audio, sr, _ = live
    src = _source(tmp_path / "src", audio, sr)
    t = _track(src, **var)
    path, extra = t.export(str(tmp_path / "out_sync.wav"))
    _check_audio(path, t.plan.out_len / t.sr)
    _check_extra(extra)
    if var.get("bpm"):
        assert abs(t.plan.bpm_target - var["bpm"]) < 0.01
    if var.get("dj_grid") is False:
        assert not (tmp_path / "BeatSync_rekordbox.xml").exists()


def test_tempo_change_sync_and_elastic(tmp_path):
    audio, sr, _ = synth.tempo_change(bars1=8, bars2=8)
    src = _source(tmp_path / "src", audio, sr)
    t = _track(src, sections=True)
    (tmp_path / "Music").mkdir()
    path, extra = t.export(str(tmp_path / "Music" / "cambio_sync.wav"))
    _check_audio(path, t.plan.out_len / t.sr)
    _check_extra(extra)
    xml, _nml = _check_dj_files(tmp_path / "Music", path)
    tempos = xml.find("COLLECTION").findall("TRACK")[-1].findall("TEMPO")
    assert len({round(float(x.get("Bpm"))) for x in tempos}) >= 2          # due tempi
    # stessa cosa con la griglia elastica: la griglia segue il cambio
    t.settings.elastic = True
    t.apply_settings(t.settings.copy())
    path, extra = t.export(str(tmp_path / "Music" / "cambio_griglia.wav"))
    _check_extra(extra)
    xml, nml = _check_dj_files(tmp_path / "Music", path)
    e = [x for x in nml.find("COLLECTION").findall("ENTRY")
         if x.find("LOCATION").get("FILE") == "cambio_griglia.wav"][0]
    bpms = [float(c.find("GRID").get("BPM")) for c in e.findall("CUE_V2") if c.get("TYPE") == "4"]
    assert max(bpms) - min(bpms) > 12                                     # ~120 → ~100


# ------------------------------------------------------------------ griglia elastica
@pytest.mark.parametrize("fmt", ["wav", "aiff", "flac", "mp3"])
def test_elastic_every_source_format(live, tmp_path, fmt):
    audio, sr, _ = live
    src = _source(tmp_path / "src", audio, sr, fmt=fmt)
    t = _track(src, elastic=True, **TUTTO_ACCESO)
    music = tmp_path / "Music"
    music.mkdir()
    path, extra = t.export(str(music / os.path.basename(t.default_output())))
    assert t.exported_elastic and path.endswith("_griglia" + src.suffix)
    assert open(path, "rb").read() == open(src, "rb").read()               # identico
    _check_extra(extra)
    assert {os.path.basename(x) for x in extra} == {"BeatSync_rekordbox.xml",
                                                   "BeatSync_traktor.nml"}
    assert not list(music.glob("*_click.wav")) and not list(music.glob("*_report.json"))
    xml, nml = _check_dj_files(music, path)
    downs = t.elastic_downbeats()
    tr = xml.find("COLLECTION").find("TRACK")
    assert len([x for x in tr.findall("TEMPO") if x.get("Battito") == "1"]) == len(downs)
    assert len([c for c in nml.find("COLLECTION").find("ENTRY").findall("CUE_V2")
                if c.get("TYPE") == "4"]) == len(downs)
    lib, table, key, tid = _library(tmp_path, V3, path)
    t.settings.engine_dj = True
    msg = t.engine_update()
    assert msg.startswith("griglia scritta (elastica)"), msg
    blob, _ = _read(lib, table, key, tid)
    assert len(E.decode_beat_data(blob)["adjusted"]) == len(downs) + 2
