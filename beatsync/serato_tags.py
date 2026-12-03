"""Griglia e hot cue per Serato DJ anche in MP3, AIFF e FLAC.

Il WAV li riceve già da write_wav (chunk «id3 »). Per gli altri formati ffmpeg
scrive l'audio e i tag normali; qui si aggiungono poi i dati Serato:

- MP3 e AIFF: frame ID3 «GEOB» con descrizione «Serato BeatGrid» e «Serato Markers2»
  (lo stesso contenuto del WAV), nel tag ID3 in testa all'MP3 o nel chunk «ID3 »
  dell'AIFF;
- FLAC: commenti SERATO_BEATGRID e SERATO_MARKERS_V2, in base64 con davanti
  «application/octet-stream\\0\\0<descrizione>\\0» (come li scrive Serato).

Le funzioni sostituiscono eventuali dati Serato già presenti e non toccano il resto
(audio, altri tag, copertina). Il file viene riscritto in modo atomico.
"""
import base64
import os
import struct

from .djgrid import serato_beatgrid, serato_markers2

DESCRIPTIONS = ("Serato BeatGrid", "Serato Markers2")
FLAC_KEYS = {"Serato BeatGrid": "SERATO_BEATGRID", "Serato Markers2": "SERATO_MARKERS_V2"}
MIME = b"application/octet-stream"


class TagError(Exception):
    """Il tag del file non si può modificare in sicurezza (il file resta com'era)."""


def payloads(bpm, first_beat, markers=None, cues=None):
    """[(descrizione, dati)] Serato per la griglia e, se ci sono, i hot cue."""
    out = [("Serato BeatGrid", serato_beatgrid(float(bpm), float(first_beat), markers))]
    if cues:
        out.append(("Serato Markers2", serato_markers2(cues)))
    return out


# ------------------------------------------------------------------ ID3
def _syncsafe(n):
    return bytes([(n >> 21) & 0x7F, (n >> 14) & 0x7F, (n >> 7) & 0x7F, n & 0x7F])


def _unsyncsafe(b):
    return (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]


def _geob(desc, data, version):
    body = b"\x00" + MIME + b"\x00" + b"\x00" + desc.encode("latin-1") + b"\x00" + data
    size = _syncsafe(len(body)) if version == 4 else struct.pack(">I", len(body))
    return b"GEOB" + size + b"\x00\x00" + body


def _geob_desc(body):
    """Descrizione di un frame GEOB (None se non si legge)."""
    try:
        if body[0] not in (0, 3):           # Latin-1 o UTF-8: testo chiuso da un solo zero
            return None
        i = body.index(b"\x00", 1)          # MIME
        j = body.index(b"\x00", i + 1)      # nome file
        k = body.index(b"\x00", j + 1)      # descrizione
        return body[j + 1:k].decode("latin-1")
    except (ValueError, IndexError):
        return None


def id3_tag_length(data):
    """Lunghezza del tag ID3v2 in testa a data (0 se non c'è)."""
    if len(data) < 10 or data[:3] != b"ID3":
        return 0
    n = 10 + _unsyncsafe(data[6:10])
    if data[5] & 0x10:                      # footer (ID3v2.4)
        n += 10
    return n


def id3_with_serato(tag, items):
    """Tag ID3v2.3/2.4 completo (intestazione compresa, o b"" se assente) con i frame
    GEOB Serato sostituiti da items. Restituisce il tag nuovo."""
    if not tag:
        version, flags, frames = 3, 0, b""
    else:
        version, flags = tag[3], tag[5]
        if tag[:3] != b"ID3" or version not in (3, 4):
            raise TagError(f"tag ID3 versione 2.{tag[3]} non gestita")
        if flags & 0x80:
            raise TagError("tag ID3 con unsynchronisation non gestito")
        size = _unsyncsafe(tag[6:10])
        body = tag[10:10 + size]
        p = 0
        if flags & 0x40:                    # intestazione estesa: si salta
            ext = _unsyncsafe(body[0:4]) if version == 4 else struct.unpack(">I", body[0:4])[0] + 4
            p = ext
        frames = b""
        while p + 10 <= len(body):
            fid = body[p:p + 4]
            if fid == b"\x00\x00\x00\x00" or not fid.isalnum():
                break                       # padding
            n = _unsyncsafe(body[p + 4:p + 8]) if version == 4 else \
                struct.unpack(">I", body[p + 4:p + 8])[0]
            whole = body[p:p + 10 + n]
            if len(whole) < 10 + n:
                raise TagError("tag ID3 troncato")
            if not (fid == b"GEOB" and _geob_desc(body[p + 10:p + 10 + n]) in DESCRIPTIONS):
                frames += whole
            p += 10 + n
        flags &= ~0x50                      # niente intestazione estesa né footer
    frames += b"".join(_geob(d, x, version) for d, x in items)
    return b"ID3" + bytes([version, 0, flags]) + _syncsafe(len(frames)) + frames


def _replace_file(path, data):
    tmp = path + ".serato.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def add_to_mp3(path, items):
    """Griglia e cue Serato nel tag ID3 in testa all'MP3."""
    with open(path, "rb") as f:
        data = f.read()
    n = id3_tag_length(data)
    _replace_file(path, id3_with_serato(data[:n], items) + data[n:])


# ------------------------------------------------------------------ AIFF
def add_to_aiff(path, items):
    """Griglia e cue Serato nel chunk «ID3 » dell'AIFF (creato se manca)."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"FORM" or data[8:12] not in (b"AIFF", b"AIFC"):
        raise TagError("non è un file AIFF")
    out, p, tag = [], 12, None
    while p + 8 <= len(data):
        cid = data[p:p + 4]
        n = struct.unpack(">I", data[p + 4:p + 8])[0]
        chunk = data[p + 8:p + 8 + n]
        if cid in (b"ID3 ", b"id3 ") and tag is None:
            tag = chunk[:id3_tag_length(chunk)]
        else:
            out.append((cid, chunk))
        p += 8 + n + (n & 1)
    new_tag = id3_with_serato(tag or b"", items)
    out.append((b"ID3 ", new_tag))
    body = b"".join(cid + struct.pack(">I", len(c)) + c + (b"\x00" if len(c) & 1 else b"")
                    for cid, c in out)
    _replace_file(path, b"FORM" + struct.pack(">I", 4 + len(body)) + data[8:12] + body)


# ------------------------------------------------------------------ FLAC
def flac_comments(items):
    """{campo: valore} da passare a ffmpeg come -metadata per il FLAC."""
    return {FLAC_KEYS[d]: base64.b64encode(MIME + b"\x00\x00" + d.encode("latin-1") + b"\x00" + x)
            .decode("ascii") for d, x in items}
