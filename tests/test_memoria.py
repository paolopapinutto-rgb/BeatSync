"""Memoria delle analisi: riaprendo un brano non si rianalizza, se il file non è cambiato."""
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync import memoria, session  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402


@pytest.fixture()
def src(tmp_path, monkeypatch):
    monkeypatch.setattr(memoria, "fallback_dir", lambda: str(tmp_path / "cache"))
    monkeypatch.delenv("BEATSYNC_NO_MEMORY", raising=False)
    audio, sr, _ = synth.live(bars=12)
    p = tmp_path / "musica" / "prova.wav"
    p.parent.mkdir()
    write_wav(str(p), audio, sr, bits=16)
    return p


@pytest.fixture()
def count(monkeypatch):
    n = {"analyze": 0}
    real = session.analyze

    def counting(*a, **k):
        n["analyze"] += 1
        return real(*a, **k)
    monkeypatch.setattr(session, "analyze", counting)
    return n


def _overwrite(path, text):
    """Riscrive il file di memoria a mano (su Windows è nascosto: si toglie prima)."""
    if os.path.exists(path):
        os.remove(path)
    path.write_text(text, "utf-8")


def _open(path):
    """Come fa la finestra: prima la memoria, altrimenti l'analisi."""
    t = Track(str(path), Settings())
    if not t.restore():
        t.analyze()
    return t


def test_second_open_does_not_analyze(src, count):
    t1 = _open(src)
    assert count["analyze"] == 1 and not t1.from_memory
    mem = src.parent / memoria.FILE_NAME
    assert mem.exists()
    t2 = _open(src)
    assert count["analyze"] == 1 and t2.from_memory
    assert np.array_equal(t2.analysis.beats, t1.analysis.beats)
    assert np.array_equal(t2.analysis.beats_refined, t1.analysis.beats_refined)
    assert t2.analysis.downbeat_phase == t1.analysis.downbeat_phase
    assert t2.plan.bpm_target == t1.plan.bpm_target
    assert np.array_equal(t2.plan.bar_src_durations, t1.plan.bar_src_durations)
    # stesso file sincronizzato, campione per campione
    assert np.array_equal(t2.render_preview(), t1.render_preview())


def test_whole_folder_reopened(tmp_path, monkeypatch, count):
    monkeypatch.setattr(memoria, "fallback_dir", lambda: str(tmp_path / "cache"))
    d = tmp_path / "cartella"
    d.mkdir()
    for i in range(3):
        audio, sr, _ = synth.live(bars=10, seed=i + 5)
        write_wav(str(d / f"brano{i}.wav"), audio, sr, bits=16)
    for f in sorted(d.glob("*.wav")):
        _open(f)
    assert count["analyze"] == 3
    data = json.loads((d / memoria.FILE_NAME).read_text("utf-8"))
    assert sorted(data["brani"]) == ["brano0.wav", "brano1.wav", "brano2.wav"]
    for f in sorted(d.glob("*.wav")):
        assert _open(f).from_memory
    assert count["analyze"] == 3


def test_changed_file_is_analyzed_again(src, count):
    _open(src)
    st = os.stat(src)
    os.utime(src, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))   # file "toccato"
    t = _open(src)
    assert count["analyze"] == 2 and not t.from_memory
    # contenuto cambiato (dimensione diversa)
    audio, sr, _ = synth.live(bars=14)
    write_wav(str(src), audio, sr, bits=16)
    t = _open(src)
    assert count["analyze"] == 3 and not t.from_memory


def test_other_analysis_version_is_ignored(src, count, monkeypatch):
    _open(src)
    monkeypatch.setattr(memoria, "ANALYSIS_VERSION", memoria.ANALYSIS_VERSION + 1)
    t = _open(src)
    assert count["analyze"] == 2 and not t.from_memory


def test_manual_corrections_restored(src, count):
    t = _open(src)
    t.shift_downbeat(1)
    t.move_beat(5, float(t.analysis.beats[5]) + 0.02)
    t.shift_beats_from(9, 0.01)
    beats, phase = t.analysis.beats.copy(), t.analysis.downbeat_phase
    s = t.settings.copy()
    s.max_stretch = 6.5
    s.out_format = "flac"
    t.apply_settings(s)
    t2 = _open(src)
    assert count["analyze"] == 1 and t2.from_memory
    assert np.allclose(t2.analysis.beats, beats, atol=1e-6)
    assert t2.analysis.downbeat_phase == phase and t2.manual_downbeat
    assert t2.beats_edited and t2._single_edit
    assert t2.settings.max_stretch == 6.5 and t2.settings.out_format == "flac"
    # "Annulla" funziona anche dopo la riapertura
    t2.reset_beats()
    assert np.allclose(t2.analysis.beats, t._beats_auto[0], atol=1e-6)
    t3 = _open(src)
    assert not t3.beats_edited and count["analyze"] == 1


def test_effect_settings_saved_and_loaded(src, count):
    t = _open(src)
    s = t.settings.copy()
    s.fx_enabled, s.fx_width_on, s.fx_warmth_on, s.fx_eq_on = True, False, True, True
    s.fx_eq = (1.5, -2.0, 0.0, 3.0, -6.0)
    s.fx_warmth = 0.7
    assert t.only_fx_changed(s)
    t.set_fx(s)
    t2 = _open(src)
    assert t2.from_memory and count["analyze"] == 1
    for k in ("fx_enabled", "fx_width_on", "fx_warmth_on", "fx_eq_on", "fx_warmth"):
        assert getattr(t2.settings, k) == getattr(s, k), k
    assert t2.settings.fx_eq == (1.5, -2.0, 0.0, 3.0, -6.0)
    assert isinstance(t2.settings.fx_eq, tuple)


def test_corrupted_memory_no_crash(src, count):
    _open(src)
    mem = src.parent / memoria.FILE_NAME
    _overwrite(mem, "{ questo non è json")
    t = _open(src)                                 # nessun errore: si rianalizza
    assert count["analyze"] == 2 and not t.from_memory
    assert json.loads(mem.read_text("utf-8"))["brani"]["prova.wav"]
    # voce con dati sbagliati
    data = json.loads(mem.read_text("utf-8"))
    data["brani"]["prova.wav"]["analisi"]["beats"] = "rotto"
    _overwrite(mem, json.dumps(data))
    t = _open(src)
    assert count["analyze"] == 3 and not t.from_memory


@pytest.mark.skipif(sys.platform.startswith("win") or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="i permessi di sola lettura non valgono per root / Windows")
def test_read_only_folder_uses_fallback(src, count, tmp_path):
    folder = src.parent
    os.chmod(folder, 0o555)
    try:
        t = _open(src)
        assert not (folder / memoria.FILE_NAME).exists()
        loc = t.remember()
        assert loc and loc.startswith(str(tmp_path / "cache"))
        t2 = _open(src)
        assert t2.from_memory and count["analyze"] == 1
    finally:
        os.chmod(folder, 0o755)


def test_fallback_when_folder_write_fails(src, count, tmp_path, monkeypatch):
    """Come una cartella non scrivibile, ma simulata (vale anche per root e Windows)."""
    real = memoria._write

    def fail_in_music(path, data):
        if os.path.dirname(path) == str(src.parent):
            raise PermissionError("sola lettura")
        return real(path, data)
    monkeypatch.setattr(memoria, "_write", fail_in_music)
    t = _open(src)
    assert not (src.parent / memoria.FILE_NAME).exists()
    assert t.remember().startswith(str(tmp_path / "cache"))
    assert _open(src).from_memory and count["analyze"] == 1
    # quando la cartella torna scrivibile la memoria passa lì e quella di ripiego si toglie
    monkeypatch.setattr(memoria, "_write", real)
    loc = _open(src).remember()
    assert loc == str(src.parent / memoria.FILE_NAME)
    assert not os.path.exists(memoria._fallback_file(str(src.parent)))


def test_memory_can_be_disabled(src, count, monkeypatch):
    monkeypatch.setenv("BEATSYNC_NO_MEMORY", "1")
    _open(src)
    _open(src)
    assert count["analyze"] == 2
    assert not (src.parent / memoria.FILE_NAME).exists()


def test_settings_from_dict_tolerant():
    s = Settings.from_dict({"bpb": "3", "fx_eq": [1, 2], "max_stretch": "x", "sconosciuto": 1})
    assert s.bpb == 3 and s.fx_eq == (1.0, 2.0, 0.0, 0.0, 0.0)
    assert s.max_stretch == Settings().max_stretch


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="solo Windows")
def test_memory_file_hidden_on_windows(src, count):
    import ctypes
    t = _open(src)
    mem = str(src.parent / memoria.FILE_NAME)
    assert ctypes.windll.kernel32.GetFileAttributesW(mem) & 0x02
    t.shift_downbeat(1)                     # riscrivere un file nascosto deve funzionare
    assert ctypes.windll.kernel32.GetFileAttributesW(mem) & 0x02
    assert _open(src).analysis.downbeat_phase == t.analysis.downbeat_phase


def test_tempi_delle_fasi(tmp_path):
    """Dopo un'analisi il registro può dire quanto è durata ogni fase."""
    import synth
    from beatsync.session import Settings, Track
    from beatsync.wavtags import write_wav
    audio, sr, _ = synth.live(bars=8)
    p = tmp_path / "t.wav"
    write_wav(str(p), audio, sr, bits=16)
    t = Track(str(p), Settings())
    t.load()
    t.analyze()
    assert {"caricamento", "analisi", "tonalità", "totale"} <= set(t.timings)
    testo = t.timings_text()
    assert testo.startswith("Tempi: ") and "totale" in testo
    t.analyze()                                   # rianalisi: niente caricamento
    assert "caricamento" not in t.timings and "analisi" in t.timings
