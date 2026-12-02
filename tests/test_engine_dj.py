"""Engine DJ (beta): griglia scritta nel database, con tutte le protezioni."""
import os
import sqlite3
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from beatsync import engine_dj as E  # noqa: E402

SR = 44100.0

# schema ridotto: solo le colonne che servono, disposte come nelle versioni vere
V2 = """
CREATE TABLE Information (id INTEGER PRIMARY KEY, uuid TEXT, schemaVersionMajor INTEGER,
  schemaVersionMinor INTEGER, schemaVersionPatch INTEGER);
INSERT INTO Information VALUES (1, 'x', 2, 21, 2);
CREATE TABLE Track (id INTEGER PRIMARY KEY AUTOINCREMENT, bpm INTEGER, path TEXT, filename TEXT,
  bpmAnalyzed REAL, isBeatGridLocked BOOLEAN, beatData BLOB, CONSTRAINT C_path UNIQUE (path));
"""
V3 = """
CREATE TABLE Information (id INTEGER PRIMARY KEY, uuid TEXT, schemaVersionMajor INTEGER,
  schemaVersionMinor INTEGER, schemaVersionPatch INTEGER);
INSERT INTO Information VALUES (1, 'x', 3, 0, 2);
CREATE TABLE Track (id INTEGER PRIMARY KEY AUTOINCREMENT, bpm INTEGER, path TEXT, filename TEXT,
  bpmAnalyzed REAL, isBeatGridLocked BOOLEAN, CONSTRAINT C_path UNIQUE (path));
CREATE TABLE PerformanceData (trackId INTEGER PRIMARY KEY, trackData BLOB, beatData BLOB,
  FOREIGN KEY(trackId) REFERENCES Track(id));
CREATE TRIGGER t_ins AFTER INSERT ON Track BEGIN INSERT INTO PerformanceData(trackId) VALUES(NEW.id); END;
"""


def _engine_blob(bpm=123.0, first=0.3, dur=60.0):
    m = E.grid_markers([(first, bpm)], dur, SR)
    return E.encode_beat_data({"sample_rate": SR, "samples": SR * dur, "is_set": 0,
                               "default": m, "adjusted": m, "extra": b"\x00\x01"})[0]


def _library(root, schema, audio, rel=None, blob="engine"):
    lib = root / "Engine Library"
    (lib / "Database2").mkdir(parents=True)
    con = sqlite3.connect(lib / "Database2" / "m.db")
    con.executescript(schema)
    rel = rel or os.path.relpath(audio, lib).replace(os.sep, "/")
    con.execute("INSERT INTO Track (path, filename, bpmAnalyzed) VALUES (?, ?, 123.0)",
                (rel, os.path.basename(audio)))
    tid = con.execute("SELECT id FROM Track").fetchone()[0]
    b = _engine_blob() if blob == "engine" else blob
    table, key = ("Track", "id") if "beatData BLOB, CONSTRAINT" in schema else ("PerformanceData", "trackId")
    con.execute(f"UPDATE {table} SET beatData = ? WHERE {key} = ?", (b, tid))
    con.commit()
    con.close()
    return lib, table, key, tid


def _read(lib, table, key, tid):
    con = sqlite3.connect(lib / "Database2" / "m.db")
    try:
        row = con.execute(f"SELECT beatData FROM {table} WHERE {key} = ?", (tid,)).fetchone()
        t = con.execute("SELECT bpm, bpmAnalyzed, isBeatGridLocked FROM Track WHERE id = ?",
                        (tid,)).fetchone()
        return row[0], t
    finally:
        con.close()


@pytest.fixture()
def audio(tmp_path):
    d = tmp_path / "Music" / "set"
    d.mkdir(parents=True)
    p = d / "Brano_sync.wav"
    p.write_bytes(b"RIFF")
    return p


def test_blob_roundtrip_and_extra_kept():
    blob = _engine_blob()
    d = E.decode_beat_data(blob)
    assert d["sample_rate"] == SR and d["extra"] == b"\x00\x01"
    assert E.encode_beat_data(d)[1] == d["raw"]


def test_markers_single_tempo():
    m = E.grid_markers([(0.5, 125.0)], 200.0, SR)
    beat = 60.0 / 125.0
    assert m[0][1] <= -4 and m[0][1] % 4 == 0 and m[0][0] <= 0      # prima dell'inizio
    assert m[-1][0] / SR > 200.0 and m[-1][2] == 0                   # dopo la fine
    # il battito 0 cade sul primo «1»
    t0 = m[0][0] / SR + (0 - m[0][1]) * beat
    assert abs(t0 - 0.5) < 1e-9
    assert m[0][2] == m[1][1] - m[0][1]


def test_markers_two_tempos():
    m = E.grid_markers([(0.4, 120.0), (32.4, 100.0)], 60.0, SR)
    assert len(m) == 3
    assert m[1][1] == 64 and abs(m[1][0] / SR - 32.4) < 1e-9       # 16 battute a 120
    assert abs(m[2][0] / SR - (32.4 + (m[2][1] - 64) * 0.6)) < 1e-9


@pytest.mark.parametrize("schema", [V2, V3], ids=["engine2-3", "engine4-5"])
def test_write_grid(tmp_path, audio, schema):
    lib, table, key, tid = _library(tmp_path, schema, audio)
    found, msg = E.write_grid(str(audio), [(0.5, 125.0)], 60.0, 125.0, check_running=False)
    assert os.path.samefile(found, lib) and "griglia scritta" in msg
    blob, (bpm, bpm_an, lock) = _read(lib, table, key, tid)
    d = E.decode_beat_data(blob)
    assert d["is_set"] == 1 and d["default"] == d["adjusted"]
    assert d["extra"] == b"\x00\x01" and d["samples"] == SR * 60.0     # dati di Engine conservati
    assert d["adjusted"] == E.grid_markers([(0.5, 125.0)], 60.0, SR)
    assert bpm == 125 and bpm_an == 125.0 and lock == 1
    backups = [f for f in os.listdir(lib / "Database2") if ".beatsync_backup_" in f]
    assert len(backups) == 1
    # la copia di sicurezza ha ancora la griglia di prima
    con = sqlite3.connect(lib / "Database2" / backups[0])
    old = con.execute(f"SELECT beatData FROM {table}").fetchone()[0]
    con.close()
    assert E.decode_beat_data(old)["is_set"] == 0


def test_library_at_drive_root(tmp_path):
    """Come su G:\\ : la libreria è alla radice del disco, il brano in una sottocartella."""
    p = tmp_path / "waves" / "dj" / "Brano_sync.wav"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"RIFF")
    lib, table, key, tid = _library(tmp_path, V3, p)
    found, _ = E.write_grid(str(p), [(0.2, 128.0)], 60.0, 128.0, check_running=False)
    assert os.path.samefile(found, lib)


def test_refuses_when_not_analyzed(tmp_path, audio):
    lib, table, key, tid = _library(tmp_path, V3, audio, blob=None)
    with pytest.raises(E.EngineError, match="analizzato"):
        E.write_grid(str(audio), [(0.5, 125.0)], 60.0, 125.0, check_running=False)


def test_unknown_format_untouched(tmp_path, audio):
    junk = b"\x00\x00\x00\x10" + b"non e zlib"
    lib, table, key, tid = _library(tmp_path, V2, audio, blob=junk)
    with pytest.raises(E.EngineError, match="non riconosciuto"):
        E.write_grid(str(audio), [(0.5, 125.0)], 60.0, 125.0, check_running=False)
    blob, (bpm, bpm_an, lock) = _read(lib, table, key, tid)
    assert bytes(blob) == junk and bpm_an == 123.0 and lock is None
    assert not [f for f in os.listdir(lib / "Database2") if "backup" in f]


def test_track_not_in_library(tmp_path, audio):
    other = audio.with_name("Altro_sync.wav")
    other.write_bytes(b"RIFF")
    _library(tmp_path, V3, audio)
    with pytest.raises(E.EngineError, match="non è nella libreria"):
        E.write_grid(str(other), [(0.5, 125.0)], 60.0, 125.0, check_running=False)


def test_unsupported_schema(tmp_path, audio):
    lib, *_ = _library(tmp_path, V2.replace("(1, 'x', 2, 21, 2)", "(1, 'x', 9, 0, 0)"), audio)
    with pytest.raises(E.EngineError, match="non supportata"):
        E.write_grid(str(audio), [(0.5, 125.0)], 60.0, 125.0, check_running=False)


def test_refuses_when_engine_open(tmp_path, audio, monkeypatch):
    lib, table, key, tid = _library(tmp_path, V3, audio)
    monkeypatch.setattr(E, "engine_running", lambda: True)
    with pytest.raises(E.EngineError, match="aperto"):
        E.write_grid(str(audio), [(0.5, 125.0)], 60.0, 125.0)
    assert E.decode_beat_data(_read(lib, table, key, tid)[0])["is_set"] == 0


def test_no_library_found(audio, monkeypatch):
    monkeypatch.setattr(os.path, "expanduser", lambda p: str(audio.parent))
    with pytest.raises(E.EngineError, match="nessuna libreria"):
        E.write_grid(str(audio), [(0.5, 125.0)], 60.0, 125.0, check_running=False)


def test_export_writes_engine_grid(tmp_path, monkeypatch):
    """Esportazione dalla sessione con «Griglia in Engine DJ»: la griglia è quella del file."""
    import synth
    from beatsync.session import Settings, Track
    from beatsync.wavtags import write_wav
    monkeypatch.setattr(E, "engine_running", lambda: False)
    audio, sr, _ = synth.live(bars=12)
    src = tmp_path / "Music" / "prova.wav"
    src.parent.mkdir()
    write_wav(str(src), audio, sr, bits=16)
    out = tmp_path / "Music" / "prova_sync.wav"
    lib, table, key, tid = _library(tmp_path, V3, out)
    s = Settings()
    s.engine_dj, s.report = True, False
    t = Track(str(src), s)
    path, extra = t.export(str(out))
    assert any("griglia scritta" in x for x in extra), extra
    d = E.decode_beat_data(_read(lib, table, key, tid)[0])
    m = d["adjusted"]
    beat = 60.0 / t.plan.bpm_target
    # il battito 0 della griglia di Engine = primo «1» del file esportato
    first_down = t.plan.first_downbeat_out / sr
    assert abs((m[0][0] / SR + (0 - m[0][1]) * beat) - first_down) < 1e-6
    assert np.isclose((m[-1][0] - m[0][0]) / SR / (m[-1][1] - m[0][1]), beat)


def test_off_by_default_and_export_untouched(tmp_path, monkeypatch):
    """Di base la funzione beta è spenta: l'esportazione non tocca Engine DJ."""
    import synth
    from beatsync.session import Settings, Track
    from beatsync.wavtags import write_wav
    assert Settings().engine_dj is False
    called = []
    monkeypatch.setattr(E, "write_grid", lambda *a, **k: called.append(1))
    audio, sr, _ = synth.live(bars=8)
    src = tmp_path / "prova.wav"
    write_wav(str(src), audio, sr, bits=16)
    s = Settings()
    s.report = False
    t = Track(str(src), s)
    _path, extra = t.export(str(tmp_path / "prova_sync.wav"))
    assert not called and not any("Engine DJ" in x for x in extra)


def test_not_turned_on_again_at_restart(tmp_path, monkeypatch):
    """Accesa e salvata nelle impostazioni generali: alla riapertura è di nuovo spenta."""
    from beatsync import config
    from beatsync.session import Settings
    monkeypatch.setattr(config, "path", lambda: str(tmp_path / "impostazioni.json"))
    s = Settings()
    s.engine_dj = True
    assert config.save_defaults(s)
    assert config.load_defaults(Settings).engine_dj is False
    assert Settings.from_dict(s.to_dict()).engine_dj is False


def test_turning_on_keeps_exported_file(tmp_path):
    """Si accende dopo aver esportato: il brano resta «esportato» per «Aggiorna»."""
    import synth
    from beatsync.session import Settings, Track
    from beatsync.wavtags import write_wav
    audio, sr, _ = synth.live(bars=8)
    src = tmp_path / "prova.wav"
    write_wav(str(src), audio, sr, bits=16)
    s = Settings()
    s.report = False
    t = Track(str(src), s)
    path, _ = t.export(str(tmp_path / "prova_sync.wav"))
    plan = t.plan
    s2 = t.settings.copy()
    s2.engine_dj = True
    assert t.apply_settings(s2) is False
    assert t.exported_to == path and t.plan is plan and t.settings.engine_dj
