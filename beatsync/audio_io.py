"""Lettura dell'audio (qualsiasi formato tramite ffmpeg, oppure WAV senza ffmpeg)."""
import os
import shutil
import subprocess
import tempfile

import sys

import numpy as np
from scipy.io import wavfile

# su Windows evita che ogni chiamata a ffmpeg apra una finestra nera
NO_WINDOW = {"creationflags": 0x08000000} if sys.platform.startswith("win") else {}


def find_tool(name):
    """Cerca un programma (ffmpeg, rubberband) accanto all'exe o nel PATH."""
    exe = name + (".exe" if sys.platform.startswith("win") else "")
    exe_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else None
    dirs = [getattr(sys, "_MEIPASS", None), exe_dir,
            os.path.join(exe_dir, "bin") if exe_dir else None,
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")]
    if sys.platform == "darwin":
        # un'app aperta dal Finder non vede il PATH di Homebrew
        dirs += ["/opt/homebrew/bin", "/usr/local/bin"]
    for d in dirs:
        if d and os.path.isfile(os.path.join(d, exe)):
            return os.path.join(d, exe)
    return shutil.which(name)


def _to_float(data):
    if data.dtype.kind == "f":
        return data.astype(np.float32)
    if data.dtype == np.uint8:
        return (data.astype(np.float32) - 128.0) / 128.0
    info = np.iinfo(data.dtype)
    return data.astype(np.float32) / float(-info.min)


def load_audio(path):
    """Restituisce (audio float32 con forma (campioni, canali), sample rate)."""
    ffmpeg = find_tool("ffmpeg")
    if ffmpeg:
        fd, tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            subprocess.run(
                [ffmpeg, "-v", "error", "-y", "-i", path, "-vn",
                 "-acodec", "pcm_f32le", tmp],
                check=True, capture_output=True, **NO_WINDOW)
            sr, data = wavfile.read(tmp)
        finally:
            os.remove(tmp)
    else:
        if not path.lower().endswith((".wav", ".wave")):
            raise RuntimeError(
                "ffmpeg non trovato: senza ffmpeg posso leggere solo file WAV. "
                "Installa ffmpeg per MP3, FLAC, AIFF, M4A...")
        sr, data = wavfile.read(path)
    data = _to_float(data)
    if data.ndim == 1:
        data = data[:, None]
    return data, int(sr)


def read_tags(path):
    """Titolo, artista, album... del file originale (vuoto se ffmpeg manca)."""
    ffmpeg = find_tool("ffmpeg")
    if not ffmpeg:
        return {}
    try:
        r = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-f", "ffmetadata", "-"],
                           capture_output=True, **NO_WINDOW)
        txt = r.stdout.decode("utf-8", "replace")
    except OSError:
        return {}
    tags = {}
    for line in txt.splitlines():
        if "=" in line and not line.startswith((";", "[")):
            k, v = line.split("=", 1)
            tags.setdefault(k.strip().lower(), v.strip())
    return tags


def read_cover(path):
    """Copertina del file originale → (mime, bytes) oppure None (anche se ffmpeg manca)."""
    ffmpeg = find_tool("ffmpeg")
    if not ffmpeg:
        return None
    try:
        r = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-an", "-map", "0:v:0?",
                            "-frames:v", "1", "-c:v", "copy", "-f", "image2pipe", "-"],
                           capture_output=True, timeout=30, **NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    data = r.stdout
    if r.returncode != 0 or len(data) < 64:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg", data
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", data
    return None


OUT_FORMATS = {           # estensione, argomenti ffmpeg
    "wav": (".wav", None),
    "aiff": (".aiff", ["-c:a", "pcm_s{bits}be", "-write_id3v2", "1"]),
    "flac": (".flac", ["-c:a", "flac", "-sample_fmt", "{flacfmt}"]),
    "mp3": (".mp3", ["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"]),
}


def convert_with_tags(wav_path, original, out_path, fmt, bpm, bits=24, title=None, key=None,
                      extra_meta=None):
    """Converte il WAV sincronizzato in AIFF/FLAC/MP3 copiando i tag e la copertina
    dell'originale e scrivendo il BPM. extra_meta: altri tag {nome: valore} (es. i
    commenti Serato nel FLAC). Richiede ffmpeg."""
    ffmpeg = find_tool("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Per salvare in AIFF, FLAC o MP3 serve ffmpeg.")
    ext, codec = OUT_FORMATS[fmt]
    b = 16 if bits == 16 else 24
    codec = [c.format(bits=b, flacfmt="s16" if b == 16 else "s32") for c in codec]
    bpm_txt = f"{bpm:g}"
    cmd = [ffmpeg, "-v", "error", "-y", "-i", wav_path, "-i", original,
           "-map", "0:a", "-map", "1:v?", "-map_metadata", "1",
           "-metadata", f"TBPM={bpm_txt}", "-metadata", f"BPM={bpm_txt}"]
    if title:
        cmd += ["-metadata", f"title={title}"]
    if key:                                  # tonalità: TKEY (MP3/AIFF), INITIALKEY (FLAC)
        cmd += ["-metadata", f"TKEY={key}", "-metadata", f"INITIALKEY={key}"]
    for k, v in (extra_meta or {}).items():
        cmd += ["-metadata", f"{k}={v}"]
    cmd += ["-c:v", "copy", "-disposition:v", "attached_pic", *codec, out_path]
    r = subprocess.run(cmd, capture_output=True, **NO_WINDOW)
    if r.returncode != 0:
        # alcune copertine non si possono copiare in tutti i formati: si riprova senza
        cmd2 = [c for c in cmd]
        i = cmd2.index("1:v?")
        del cmd2[i - 1:i + 1]
        j = cmd2.index("-c:v")
        del cmd2[j:j + 4]
        r = subprocess.run(cmd2, capture_output=True, **NO_WINDOW)
        if r.returncode != 0:
            raise RuntimeError("ffmpeg: " + r.stderr.decode("utf-8", "replace").strip()[-300:])
    return out_path


AUDIO_EXT = (".wav", ".wave", ".aif", ".aiff", ".mp3", ".flac", ".m4a",
             ".aac", ".ogg", ".opus", ".wma")
