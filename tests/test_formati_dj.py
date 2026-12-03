"""Griglia e hot cue per Serato in tutti i formati di uscita (WAV, MP3, AIFF, FLAC).

Si esporta un brano con 3 cue, poi si rilegge il file con un lettore scritto qui,
indipendente dal codice che scrive, e si controlla che griglia e cue ci siano,
che i tag normali siano rimasti e che l'audio si apra ancora.
"""
import base64
import os
import shutil
import struct
import subprocess
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg assente")


# ------------------------------------------------------------------ lettore indipendente
def _ss(b):
    return (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]


def read_id3(tag):
    """{id frame: [corpo]} da un tag ID3v2.3/2.4 completo."""
    assert tag[:3] == b"ID3", tag[:10]
    ver, size = tag[3], _ss(tag[6:10])
    body, p, out = tag[10:10 + size], 0, {}
    while p + 10 <= len(body) and body[p:p + 4] != b"\x00\x00\x00\x00":
        fid = body[p:p + 4].decode("latin-1")
        n = _ss(body[p + 4:p + 8]) if ver == 4 else struct.unpack(">I", body[p + 4:p + 8])[0]
        out.setdefault(fid, []).append(body[p + 10:p + 10 + n])
        p += 10 + n
    return out


def geobs(frames):
    """{descrizione: dati} dei frame GEOB."""
    out = {}
    for body in frames.get("GEOB", []):
        i = body.index(b"\x00", 1)
        j = body.index(b"\x00", i + 1)
        k = body.index(b"\x00", j + 1)
        out[body[j + 1:k].decode("latin-1")] = body[k + 1:]
    return out


def decode_beatgrid(d):
    assert d[:2] == b"\x01\x00"
    n = struct.unpack(">I", d[2:6])[0]
    pos, bpm = struct.unpack(">ff", d[6 + 8 * (n - 1):6 + 8 * n])
    return n, pos, bpm


def decode_markers2(d):
    """[(posto, ms, rgb)] dei CUE."""
    assert d[:2] == b"\x01\x01"
    b64 = d[2:].split(b"\x00")[0].replace(b"\n", b"")
    raw = base64.b64decode(b64 + b"=" * (-len(b64) % 4))
    assert raw[:2] == b"\x01\x01"
    r, cues = 2, []
    while r < len(raw):
        j = raw.index(b"\x00", r)
        name = raw[r:j]
        if not name:
            break
        n = struct.unpack(">I", raw[j + 1:j + 5])[0]
        body = raw[j + 5:j + 5 + n]
        if name == b"CUE":
            cues.append((body[1], struct.unpack(">I", body[2:6])[0], body[7:10]))
        r = j + 5 + n
    return cues


def serato_from_file(path):
    """{descrizione: dati} Serato letti dal file, in base al formato."""
    data = open(path, "rb").read()
    ext = os.path.splitext(path)[1].lower()
    if ext == ".mp3":
        return geobs(read_id3(data)), read_id3(data)
    if ext in (".aif", ".aiff"):
        assert data[:4] == b"FORM"
        p = 12
        while p + 8 <= len(data):
            cid, n = data[p:p + 4], struct.unpack(">I", data[p + 4:p + 8])[0]
            if cid in (b"ID3 ", b"id3 "):
                fr = read_id3(data[p + 8:p + 8 + n])
                return geobs(fr), fr
            p += 8 + n + (n & 1)
        raise AssertionError("niente chunk ID3 nell'AIFF")
    if ext == ".wav":
        p = 12
        while p + 8 <= len(data):
            cid, n = data[p:p + 4], struct.unpack("<I", data[p + 4:p + 8])[0]
            if cid in (b"ID3 ", b"id3 "):
                fr = read_id3(data[p + 8:p + 8 + n])
                return geobs(fr), fr
            p += 8 + n + (n & 1)
        raise AssertionError("niente chunk id3 nel WAV")
    if ext == ".flac":
        assert data[:4] == b"fLaC"
        p, comments = 4, {}
        while True:
            hdr = data[p]
            typ, n = hdr & 0x7F, int.from_bytes(data[p + 1:p + 4], "big")
            if typ == 4:                                     # VORBIS_COMMENT
                b = data[p + 4:p + 4 + n]
                vl = struct.unpack("<I", b[:4])[0]
                q = 4 + vl
                cnt = struct.unpack("<I", b[q:q + 4])[0]
                q += 4
                for _ in range(cnt):
                    ln = struct.unpack("<I", b[q:q + 4])[0]
                    k, _, v = b[q + 4:q + 4 + ln].decode("utf-8").partition("=")
                    comments[k.upper()] = v
                    q += 4 + ln
            p += 4 + n
            if hdr & 0x80:
                break
        out = {}
        for key in ("SERATO_BEATGRID", "SERATO_MARKERS_V2"):
            if key in comments:
                raw = base64.b64decode(comments[key])
                mime, _, rest = raw.partition(b"\x00\x00")
                assert mime == b"application/octet-stream"
                desc, _, dat = rest.partition(b"\x00")
                out[desc.decode()] = dat
        return out, comments
    raise AssertionError(ext)


# ------------------------------------------------------------------ prova
def _export(tmp_path, fmt):
    audio, sr, _ = synth.live(bars=16)
    src = tmp_path / "prova.wav"
    write_wav(str(src), audio, sr, bits=16)
    s = Settings()
    s.report = False
    s.out_format = fmt
    t = Track(str(src), s)
    t.analyze()
    dur = len(t.audio) / t.sr
    for n, frac in enumerate((0.31, 0.12, 0.66)):
        t.set_cue(n, frac * dur)
    path, extra = t.export(t.default_output(str(tmp_path)))
    want = sorted((num, int(round(tm * 1000))) for num, tm, _c, _n in t.cues_out(t.plan.out_len))
    return t, path, extra, want


def _check(t, path, extra, want):
    assert not any("non scritti" in str(x) for x in extra), extra
    sera, _tags = serato_from_file(path)
    assert set(sera) == {"Serato BeatGrid", "Serato Markers2"}
    _n, _pos, bpm = decode_beatgrid(sera["Serato BeatGrid"])
    assert abs(bpm - t.plan.bpm_target) < 0.01
    got = sorted((num, ms) for num, ms, _rgb in decode_markers2(sera["Serato Markers2"]))
    assert got == want and len(got) == 3
    # l'audio si apre ancora ed è lungo quanto deve
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert abs(float(r.stdout) - t.plan.out_len / t.sr) < 0.1


def test_wav(tmp_path):
    _check(*_export(tmp_path, "wav"))


@needs_ffmpeg
def test_mp3(tmp_path):
    t, path, extra, want = _export(tmp_path, "mp3")
    _check(t, path, extra, want)
    tags = read_id3(open(path, "rb").read())
    assert tags["TBPM"][0][1:].decode().rstrip("\x00") == f"{t.plan.bpm_target:g}"
    assert "TIT2" in tags


@needs_ffmpeg
def test_mp3_twice_keeps_one_copy(tmp_path):
    """Riscrivendo, i dati Serato vecchi vengono sostituiti, non duplicati."""
    from beatsync import serato_tags
    t, path, extra, want = _export(tmp_path, "mp3")
    items = serato_tags.payloads(t.plan.bpm_target, 0.0, None, [(0, 1.5, 0, "")])
    serato_tags.add_to_mp3(path, items)
    fr = read_id3(open(path, "rb").read())
    assert len(fr["GEOB"]) == 2
    assert [c[:2] for c in decode_markers2(geobs(fr)["Serato Markers2"])] == [(0, 1500)]


@needs_ffmpeg
def test_aiff(tmp_path):
    t, path, extra, want = _export(tmp_path, "aiff")
    _check(t, path, extra, want)
    _sera, tags = serato_from_file(path)
    assert "TBPM" in tags and "TIT2" in tags          # i tag scritti da ffmpeg restano
    # il FORM resta coerente: la lunghezza dichiarata è quella del file
    data = open(path, "rb").read()
    assert struct.unpack(">I", data[4:8])[0] == len(data) - 8


@needs_ffmpeg
def test_flac(tmp_path):
    t, path, extra, want = _export(tmp_path, "flac")
    _check(t, path, extra, want)
    _sera, comments = serato_from_file(path)
    assert comments.get("BPM") == f"{t.plan.bpm_target:g}" or comments.get("TBPM")
