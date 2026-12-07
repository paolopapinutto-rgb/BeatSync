"""Griglia di BeatSync nel database di Engine DJ (Denon / Engine Prime) – BETA.

Engine DJ non legge la griglia dai file: la tiene nel suo database SQLite
"Engine Library/Database2/m.db" (una libreria per ogni disco con brani, e quella
principale nella cartella Musica). Qui si sostituisce la griglia di un brano che
Engine DJ ha già importato e analizzato con quella del file sincronizzato.

Formato della griglia (colonna beatData), come in libdjinterop:
  4 byte big-endian = lunghezza dei dati non compressi, poi zlib di:
  sample_rate (double BE), samples (double BE), is_beatgrid_set (uint8),
  griglia "default" e griglia "adjusted": numero di marcatori (int64 BE), poi per
  ogni marcatore: posizione in campioni (double LE), numero del battito (int64 LE),
  battiti fino al marcatore dopo (int32 LE), valore sconosciuto (int32 LE);
  eventuali byte in più alla fine (conservati così come sono).
- Engine DJ 2.x–3.x (schema 2.x): colonna Track.beatData
- Engine DJ 4.x–5.x (schema 3.x): colonna PerformanceData.beatData (trackId)

Protezioni: niente scrittura con Engine DJ aperto; copia di sicurezza del database
prima della prima modifica; solo brani già analizzati da Engine; la griglia
esistente deve essere letta e riscritta identica (formato riconosciuto) prima di
cambiarla; dopo la scrittura si rilegge e si controlla.
"""
import os
import sqlite3
import struct
import subprocess
import sys
import time
import zlib

import numpy as np

SUPPORTED_MAJOR = (2, 3)
_backed_up = set()            # database già copiati in questa sessione


class EngineError(Exception):
    """Errore spiegato all'utente (in italiano)."""


# ------------------------------------------------------------------ blob
def _decode_grid(buf, pos):
    (n,) = struct.unpack_from(">q", buf, pos)
    pos += 8
    if n < 0 or n > 100000 or pos + 24 * n > len(buf):
        raise ValueError("griglia non valida")
    grid = []
    for _ in range(n):
        off, beat, nb, unk = struct.unpack_from("<dqii", buf, pos)
        grid.append((off, beat, nb, unk))
        pos += 24
    return grid, pos


def _encode_grid(grid):
    out = struct.pack(">q", len(grid))
    for off, beat, nb, unk in grid:
        out += struct.pack("<dqii", float(off), int(beat), int(nb), int(unk))
    return out


def decode_beat_data(blob):
    """blob compresso → dict, oppure solleva ValueError se il formato non torna."""
    if not blob or len(blob) < 5:
        raise ValueError("griglia vuota")
    (size,) = struct.unpack(">I", blob[:4])
    raw = zlib.decompress(blob[4:])
    if len(raw) != size or len(raw) < 33:
        raise ValueError("lunghezza non coerente")
    sr, samples = struct.unpack_from(">dd", raw, 0)
    is_set = raw[16]
    default, pos = _decode_grid(raw, 17)
    adjusted, pos = _decode_grid(raw, pos)
    return {"sample_rate": sr, "samples": samples, "is_set": is_set,
            "default": default, "adjusted": adjusted, "extra": raw[pos:], "raw": raw}


def encode_beat_data(d):
    raw = (struct.pack(">dd", d["sample_rate"], d["samples"]) + bytes([d["is_set"] & 0xFF])
           + _encode_grid(d["default"]) + _encode_grid(d["adjusted"]) + d.get("extra", b""))
    return struct.pack(">I", len(raw)) + zlib.compress(raw), raw


# ------------------------------------------------------------------ griglia
def grid_markers(sections, duration_s, sr, bpb=4):
    """Marcatori Engine (posizione in campioni, numero battito, battiti al successivo, 0).

    sections: [(inizio s, bpm)] del file sincronizzato; la prima voce ha come inizio
    il primo «1» (che diventa il battito 0), le altre iniziano su un «1».
    Come fa Engine: il primo marcatore è prima dell'inizio del brano, l'ultimo dopo
    la fine; i «1» cadono sui battiti multipli di bpb."""
    t0, bpm0 = sections[0]
    d0 = 60.0 / bpm0
    k = int(np.ceil((t0 / d0 + 1.0) / bpb)) * bpb           # battiti prima del primo «1»
    marks = [((t0 - k * d0), -k)]
    idx, pos, d = 0, t0, d0
    for start, bpm in sections[1:]:
        idx += int(round((start - pos) / d))
        pos, d = start, 60.0 / bpm
        marks.append((pos, idx))
    end_idx = idx + int(np.ceil((duration_s - pos) / d)) + 1
    marks.append((pos + (end_idx - idx) * d, end_idx))
    out = []
    for i, (t, b) in enumerate(marks):
        nb = marks[i + 1][1] - b if i + 1 < len(marks) else 0
        out.append((t * sr, b, nb, 0))
    return out


def elastic_markers(downbeats, duration_s, sr, bpb=4, beats=None):
    """Griglia elastica (audio originale): un marcatore su ogni «1» del brano, così tra
    due marcatori c'è sempre una battuta intera e la griglia segue il tempo che cambia.
    Con `beats` ([(s, numero del battito)], i «1» sui multipli di bpb) un marcatore su
    ogni battito.

    downbeats: tempi (s) dei «1» nel file originale, in ordine. Come fa Engine: il primo
    marcatore è prima dell'inizio del brano, l'ultimo dopo la fine (si prolungano il
    primo e l'ultimo intervallo)."""
    if beats is not None:
        pts = [(float(t), int(i)) for t, i in beats]
        what = "battiti"
    else:
        pts = [(float(t), i * bpb) for i, t in enumerate(downbeats)]
        what = "battute"
    if len(pts) < 2:
        raise ValueError(f"servono almeno due {what} per la griglia elastica")
    if any(b[0] <= a[0] or b[1] <= a[1] for a, b in zip(pts, pts[1:])):
        raise ValueError("«1» non in ordine: controlla la griglia")
    (t0, i0), (t1, i1) = pts[0], pts[1]
    (ta, ia), (tb, ib) = pts[-2], pts[-1]
    k = int(np.floor(t0 / (t1 - t0))) + 1                   # intervalli prima del primo
    marks = [(t0 - k * (t1 - t0), i0 - k * (i1 - i0))] + pts
    m = max(1, int(np.floor((duration_s - tb) / (tb - ta))) + 1)
    marks.append((tb + m * (tb - ta), ib + m * (ib - ia)))
    out = []
    for i, (t, b) in enumerate(marks):
        nb = marks[i + 1][1] - b if i + 1 < len(marks) else 0
        out.append((t * sr, b, nb, 0))
    return out


def sections_from_plan(plan, sr):
    """[(inizio s, bpm)] del file sincronizzato, dal piano di BeatSync."""
    from .djgrid import grid_info, tempo_markers
    _bpm, _fb, _no, first_down = grid_info(plan, sr)
    marks = tempo_markers(plan, sr)
    secs = [(first_down, float(marks[0][1]))]
    for start, bpm, _ in marks[1:]:
        secs.append((float(start), float(bpm)))
    return secs


# ------------------------------------------------------------------ librerie
def engine_running():
    """True se Engine DJ è aperto (scrivere intanto rovinerebbe il database)."""
    try:
        if sys.platform.startswith("win"):
            r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                               text=True, timeout=10,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return any(x.lower().startswith('"engine dj') or x.lower().startswith('"engine prime')
                       for x in r.stdout.splitlines())
        r = subprocess.run(["pgrep", "-if", "Engine (DJ|Prime)"], capture_output=True, timeout=10)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def candidate_libraries(audio_path, extra=()):
    """Cartelle "Engine Library" dove cercare il brano: quelle scelte dall'utente, quelle
    salendo dalla cartella del file (Engine crea una libreria alla radice di ogni disco)
    e quella nella cartella Musica."""
    out = []

    def add(p):
        p = os.path.normpath(p)
        if p not in out and os.path.isfile(os.path.join(p, "Database2", "m.db")):
            out.append(p)
    for e in extra:
        if e:
            add(e)
    d = os.path.dirname(os.path.abspath(audio_path))
    while True:
        add(os.path.join(d, "Engine Library"))
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    home = os.path.expanduser("~")
    for sub in ("Music", "Musica", os.path.join("OneDrive", "Music"),
                os.path.join("OneDrive", "Musica")):
        add(os.path.join(home, sub, "Engine Library"))
    return out


def _same_file(a, b):
    na = os.path.normcase(os.path.normpath(os.path.abspath(a)))
    nb = os.path.normcase(os.path.normpath(os.path.abspath(b)))
    return na == nb


def _columns(con, table):
    try:
        return {r[1].lower() for r in con.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        return set()


def _layout(con):
    """Dove sta beatData in questa versione di Engine: ('Track', 'id') o ('PerformanceData', 'trackId')."""
    try:
        row = con.execute("SELECT schemaVersionMajor, schemaVersionMinor, schemaVersionPatch "
                          "FROM Information").fetchone()
    except sqlite3.Error:
        raise EngineError("questo non sembra un database di Engine DJ")
    if not row:
        raise EngineError("database di Engine DJ senza versione")
    major = int(row[0])
    if major not in SUPPORTED_MAJOR:
        raise EngineError(f"versione del database di Engine DJ non supportata "
                          f"({row[0]}.{row[1]}.{row[2]})")
    track_cols = _columns(con, "Track")
    if not {"id", "path", "filename"} <= track_cols:
        raise EngineError("tabella dei brani di Engine DJ non riconosciuta")
    pd_type = con.execute("SELECT type FROM sqlite_master WHERE name='PerformanceData'").fetchone()
    if "beatdata" in track_cols:
        return "Track", "id", track_cols, f"{row[0]}.{row[1]}.{row[2]}"
    if pd_type and pd_type[0] == "table" and "beatdata" in _columns(con, "PerformanceData"):
        return "PerformanceData", "trackId", track_cols, f"{row[0]}.{row[1]}.{row[2]}"
    raise EngineError("non trovo dove Engine DJ tiene la griglia in questo database")


def find_track(con, library, audio_path):
    """id del brano nel database (None se Engine DJ non lo conosce)."""
    name = os.path.basename(audio_path)
    rows = con.execute("SELECT id, path FROM Track WHERE filename = ? COLLATE NOCASE",
                       (name,)).fetchall()
    for tid, rel in rows:
        if not rel:
            continue
        rel_os = rel.replace("/", os.sep)
        bases = [library, os.path.join(library, "Database2")]
        cands = [rel_os] if os.path.isabs(rel_os) else [os.path.join(b, rel_os) for b in bases]
        if any(_same_file(c, audio_path) for c in cands):
            return tid
    return None


def backup(db_path):
    """Copia di sicurezza (coerente anche con Engine DJ chiuso a metà) accanto al database."""
    if db_path in _backed_up:
        return None
    dst = db_path + time.strftime(".beatsync_backup_%Y%m%d_%H%M%S")
    src = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        out = sqlite3.connect(dst)
        with out:
            src.backup(out)
        out.close()
    finally:
        src.close()
    _backed_up.add(db_path)
    return dst


def write_grid(audio_path, sections, duration_s, bpm, bpb=4, libraries=(), check_running=True,
               lock_grid=True, downbeats=None, beats=None):
    """Scrive la griglia del file sincronizzato `audio_path` in Engine DJ.
    Con `downbeats` (tempi dei «1» del file originale) scrive invece la griglia elastica.

    Restituisce (libreria, messaggio). Solleva EngineError con la spiegazione se non
    si può fare (Engine aperto, brano non importato o non analizzato, formato
    sconosciuto...)."""
    if check_running and engine_running():
        raise EngineError("Engine DJ è aperto: chiudilo e riprova (scrivere con Engine DJ "
                          "aperto può rovinare la libreria)")
    libs = candidate_libraries(audio_path, libraries)
    if not libs:
        raise EngineError("non trovo nessuna libreria di Engine DJ (cartella «Engine Library»)")
    for lib in libs:
        db_path = os.path.join(lib, "Database2", "m.db")
        con = sqlite3.connect(db_path, timeout=5)
        try:
            table, key, track_cols, version = _layout(con)
            tid = find_track(con, lib, audio_path)
            if tid is None:
                continue
            row = con.execute(f"SELECT beatData FROM {table} WHERE {key} = ?", (tid,)).fetchone()
            blob = row[0] if row else None
            if not blob:
                raise EngineError("Engine DJ non ha ancora analizzato il brano: aprilo in Engine "
                                  "DJ, lascia finire l'analisi, chiudi Engine DJ e riprova")
            try:
                old = decode_beat_data(bytes(blob))
            except (ValueError, zlib.error, struct.error) as e:
                raise EngineError(f"formato della griglia di Engine DJ non riconosciuto ({e})")
            if encode_beat_data(old)[1] != old["raw"]:
                raise EngineError("formato della griglia di Engine DJ non riconosciuto "
                                  "(la rilettura non torna): non tocco niente")
            sr = old["sample_rate"]
            if not sr or sr < 8000:
                raise EngineError("Engine DJ non indica la frequenza del brano")
            if downbeats is not None:
                try:
                    marks = elastic_markers(downbeats, duration_s, sr, bpb, beats=beats)
                except ValueError as e:
                    raise EngineError(str(e))
            else:
                marks = grid_markers(sections, duration_s, sr, bpb)
            new = dict(old, is_set=1, default=marks, adjusted=marks)
            new_blob, new_raw = encode_beat_data(new)
            saved = backup(db_path)
            with con:                                    # una sola transazione
                con.execute(f"UPDATE {table} SET beatData = ? WHERE {key} = ?",
                            (sqlite3.Binary(new_blob), tid))
                if "bpmanalyzed" in track_cols:
                    con.execute("UPDATE Track SET bpmAnalyzed = ? WHERE id = ?", (float(bpm), tid))
                if "bpm" in track_cols:
                    con.execute("UPDATE Track SET bpm = ? WHERE id = ?", (int(round(bpm)), tid))
                if lock_grid and "isbeatgridlocked" in track_cols:
                    con.execute("UPDATE Track SET isBeatGridLocked = 1 WHERE id = ?", (tid,))
            check = con.execute(f"SELECT beatData FROM {table} WHERE {key} = ?", (tid,)).fetchone()
            if decode_beat_data(bytes(check[0]))["raw"] != new_raw:
                raise EngineError("verifica dopo la scrittura non riuscita: ripristina la copia "
                                  f"di sicurezza {saved or ''}")
            msg = (f"griglia scritta in Engine DJ ({version}, {lib})"
                   + (f"; copia di sicurezza: {os.path.basename(saved)}" if saved else ""))
            return lib, msg
        except sqlite3.Error as e:
            raise EngineError(f"database di Engine DJ non accessibile: {e}")
        finally:
            con.close()
    raise EngineError("il brano non è nella libreria di Engine DJ: aggiungilo in Engine DJ, "
                      "lascialo analizzare, chiudi Engine DJ e riprova")
