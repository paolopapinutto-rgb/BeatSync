"""Scrittura WAV con metadati di tempo letti dai software audio.

- chunk 'acid' : BPM, metrica e numero di battiti (Ableton, FL Studio, Acid, Cubase...)
- chunk 'cue ' + 'LIST/adtl' : un marker per battuta (Reaper, Audition, Wavelab...)
- chunk 'id3 ' : tag TBPM (Rekordbox, Serato, Traktor, VirtualDJ leggono il BPM)
  e, se richiesto, la griglia "Serato BeatGrid"
"""
import struct

import numpy as np


def _chunk(cid, payload):
    data = cid + struct.pack("<I", len(payload)) + payload
    if len(payload) % 2:
        data += b"\x00"
    return data


def _acid(bpm, n_beats, num=4, den=4):
    flags = 0x04  # "stretch": il file segue il tempo del progetto
    return _chunk(b"acid", struct.pack("<IHHfIHHf", flags, 60, 0x8000, 0.0,
                                       int(n_beats), den, num, float(bpm)))


def _cues(positions, labels):
    cue = struct.pack("<I", len(positions))
    adtl = b"adtl"
    for i, (pos, lab) in enumerate(zip(positions, labels), start=1):
        cue += struct.pack("<II4sIII", i, int(pos), b"data", 0, 0, int(pos))
        txt = lab.encode("ascii") + b"\x00"
        adtl += _chunk(b"labl", struct.pack("<I", i) + txt)
    return _chunk(b"cue ", cue) + _chunk(b"LIST", adtl)


def _apic(cover):
    """Frame ID3v2.3 APIC (copertina): cover = (mime, bytes)."""
    mime, data = cover
    body = b"\x00" + mime.encode("latin-1") + b"\x00" + b"\x03" + b"\x00" + data
    return b"APIC" + struct.pack(">I", len(body)) + b"\x00\x00" + body


def _id3(bpm, title=None, extra=b"", artist=None, album=None, key=None, cover=None):
    def frame(fid, text):
        try:
            body = b"\x00" + text.encode("latin-1")
        except UnicodeEncodeError:              # lettere non latine: UTF-16 con BOM
            body = b"\x01" + text.encode("utf-16") + b"\x00\x00"
        return fid + struct.pack(">I", len(body)) + b"\x00\x00" + body
    frames = frame(b"TBPM", f"{bpm:g}" if bpm != int(bpm) else str(int(bpm)))
    if title:
        frames += frame(b"TIT2", title)
    if artist:
        frames += frame(b"TPE1", artist)
    if album:
        frames += frame(b"TALB", album)
    if key:
        frames += frame(b"TKEY", key)
    if cover:
        frames += _apic(cover)
    frames += extra
    size = len(frames)
    ss = bytes([(size >> 21) & 0x7F, (size >> 14) & 0x7F, (size >> 7) & 0x7F, size & 0x7F])
    return _chunk(b"id3 ", b"ID3\x03\x00\x00" + ss + frames)


def write_wav(path, audio, sr, bits=24, bpm=None, bpb=4, bar_samples=None,
              title=None, serato_first_beat=None, artist=None, album=None,
              serato_markers=None, serato_cues=None, key=None, cover=None):
    """serato_first_beat: posizione (s) del primo battito; se data, scrive anche la
    griglia per Serato DJ (tempo fisso = bpm)."""
    audio = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    if audio.ndim == 1:
        audio = audio[:, None]
    n, ch = audio.shape
    if bits == 32:
        fmt_tag, data = 3, audio.astype("<f4").tobytes()
    elif bits == 16:
        fmt_tag = 1
        data = np.round(audio * 32767.0).astype("<i2").tobytes()
    elif bits == 24:
        fmt_tag = 1
        i = np.round(audio * 8388607.0).astype("<i4").reshape(-1)
        b = i.view(np.uint8).reshape(-1, 4)[:, :3]
        data = b.tobytes()
    else:
        raise ValueError("bits deve essere 16, 24 o 32")
    block = ch * bits // 8
    fmt = struct.pack("<HHIIHH", fmt_tag, ch, sr, sr * block, block, bits)
    body = b"WAVE" + _chunk(b"fmt ", fmt)
    if fmt_tag == 3:
        body += _chunk(b"fact", struct.pack("<I", n))
    if bpm:
        beat = 60.0 / bpm * sr
        body += _acid(bpm, round(n / beat), num=bpb, den=4)
    if bar_samples is not None and len(bar_samples):
        labels = [f"Bar {i + 1}" for i in range(len(bar_samples))]
        body += _cues(bar_samples, labels)
    if bpm:
        extra = b""
        if serato_first_beat is not None:
            from .djgrid import geob_frame, serato_beatgrid
            extra = geob_frame("Serato BeatGrid", serato_beatgrid(
                float(bpm), float(serato_first_beat), serato_markers))
            if serato_cues:
                from .djgrid import serato_markers2
                extra += geob_frame("Serato Markers2", serato_markers2(serato_cues))
        body += _id3(round(bpm, 2), title, extra, artist, album, key, cover)
    body += _chunk(b"data", data)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(body)) + body)


def add_click(audio, sr, bpm, first_sample, bpb=4, gain=0.5):
    """Sovrappone un metronomo (accento sull'1) per verificare a orecchio."""
    out = audio.copy()
    beat = 60.0 / bpm * sr
    t = np.arange(int(0.015 * sr)) / sr
    env = np.exp(-t * 300)
    hi = np.sin(2 * np.pi * 2000 * t) * env
    lo = np.sin(2 * np.pi * 1200 * t) * env
    k = -int(np.floor(first_sample / beat))
    while True:
        pos = int(round(first_sample + k * beat))
        if pos >= len(out):
            break
        if pos >= 0:
            c = hi if k % bpb == 0 else lo
            m = min(len(c), len(out) - pos)
            out[pos:pos + m] += gain * c[:m, None]
        k += 1
    return out
