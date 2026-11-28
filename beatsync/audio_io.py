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


AUDIO_EXT = (".wav", ".wave", ".aif", ".aiff", ".mp3", ".flac", ".m4a",
             ".aac", ".ogg", ".opus", ".wma")
