"""«1» con l'AI (facoltativo): modello "Beat This!" (JKU Linz, licenza MIT) via ONNX.

Gira tutto sul computer, senza internet e senza PyTorch: lo spettrogramma è calcolato
qui in numpy (identico a LogMelSpect di beat_this: 22050 Hz, n_fft 1024, hop 441,
128 bande mel Slaney 30–11000 Hz, ampiezza / sqrt(n_fft), log1p(1000·x)) e il modello
piccolo ("small0", ricavato dal checkpoint ufficiale durante la compilazione) sta
nella cartella models del programma.

Se il motore onnxruntime o il modello mancano (per esempio Mac più vecchi di macOS 11)
available() risponde False e BeatSync usa solo l'analisi classica.
"""
import os
import threading

import numpy as np
from scipy.ndimage import maximum_filter1d
from scipy.signal import resample_poly

SR_AI, NFFT, HOP, FPS = 22050, 1024, 441, 50


def _hz_to_mel(f):
    f = np.asarray(f, dtype=np.float64)
    return np.where(f >= 1000.0, 15.0 + np.log(np.maximum(f, 1e-9) / 1000.0) * 27.0 / np.log(6.4),
                    3.0 * f / 200.0)


def _mel_to_hz(m):
    m = np.asarray(m, dtype=np.float64)
    return np.where(m >= 15.0, 1000.0 * np.exp((m - 15.0) * np.log(6.4) / 27.0), 200.0 * m / 3.0)


def mel_fb(n_mels=128, fmin=30.0, fmax=11000.0):
    freqs = np.linspace(0, SR_AI // 2, NFFT // 2 + 1)
    pts = _mel_to_hz(np.linspace(_hz_to_mel(fmin), _hz_to_mel(fmax), n_mels + 2))
    diff = np.diff(pts)
    slopes = pts[None, :] - freqs[:, None]
    return np.maximum(0, np.minimum(-slopes[:, :-2] / diff[:-1], slopes[:, 2:] / diff[1:]))


FB = mel_fb()
WIN = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(NFFT) / NFFT)


def to_22050(mono, sr):
    g = np.gcd(int(sr), SR_AI)
    return resample_poly(np.asarray(mono, np.float64), SR_AI // g, int(sr) // g)


def log_mel22(x):
    """x: audio mono a 22050 Hz → (frame, 128) float32."""
    x = np.pad(np.asarray(x, np.float64), (NFFT // 2, NFFT // 2), mode="reflect")
    n = 1 + (len(x) - NFFT) // HOP
    out = np.empty((n, 128), np.float32)
    for a in range(0, n, 4096):                      # a pezzi: poca memoria
        b = min(n, a + 4096)
        idx = np.arange(NFFT)[None, :] + HOP * np.arange(a, b)[:, None]
        spec = np.abs(np.fft.rfft(x[idx] * WIN, axis=1)) / np.sqrt(NFFT)
        out[a:b] = np.log1p(1000.0 * (spec @ FB))
    return out


def log_mel(mono, sr):
    return log_mel22(to_22050(mono, sr))


def predict(sess, mel, chunk=1500, border=6):
    """Logit per frame di battito e «1», a pezzi di 1500 frame come beat_this."""
    T = len(mel)
    starts = np.arange(-border, T - border, chunk - 2 * border)
    if T > chunk - 2 * border:
        starts[-1] = T - (chunk - border)
    name = sess.get_inputs()[0].name
    beat = np.full(T, -1000.0, np.float32)
    down = np.full(T, -1000.0, np.float32)
    filled = np.zeros(T, bool)
    for s in starts:
        c = np.zeros((chunk, 128), np.float32)
        a, b = max(s, 0), min(s + chunk, T)
        c[a - s:b - s] = mel[a:b]
        pb, pd = sess.run(None, {name: c[None]})
        pb, pd = pb[0], pd[0]
        ks = np.arange(border, chunk - border)
        ts = s + ks
        ok = (ts >= 0) & (ts < T)
        ks, ts = ks[ok], ts[ok]
        new = ~filled[ts]                               # keep_first
        beat[ts[new]], down[ts[new]] = pb[ks[new]], pd[ks[new]]
        filled[ts[new]] = True
    return beat, down


def peaks(logits):
    m = maximum_filter1d(logits, 7, mode="constant", cval=-1000)
    fr = np.nonzero((logits == m) & (logits > 0))[0]
    out, p, c = [], None, 0
    for f in fr:
        if p is not None and f - p <= 1:
            c += 1
            p += (f - p) / c
        else:
            if p is not None:
                out.append(p)
            p, c = float(f), 1
    if p is not None:
        out.append(p)
    return np.array(out) / FPS


def ai_beats(sess, mono, sr):
    """(battiti s, «1» s) secondo il modello."""
    b, d = predict(sess, log_mel(mono, sr))
    beats, downs = peaks(b), peaks(d)
    if len(beats):
        downs = np.unique([beats[np.argmin(np.abs(beats - x))] for x in downs])
    return beats, downs


def downbeat_phase(beats, ai_downs, bpb=4, tol=0.07):
    """Fase dell'«1» sui battiti di BeatSync scelta dai «1» dell'AI: (fase, quota di voti).
    La quota dice quanto l'AI è sicura (1.0 = tutti i «1» dell'AI sulla stessa fase)."""
    votes = np.zeros(bpb)
    for d in ai_downs:
        i = int(np.argmin(np.abs(beats - d)))
        if abs(beats[i] - d) <= tol:
            votes[i % bpb] += 1
    if votes.sum() == 0:
        return None, 0.0
    ph = int(np.argmax(votes))
    return ph, float(votes[ph] / votes.sum())


# ------------------------------------------------------------ modello
# il modello grande ("final0") se c'è, altrimenti quello piccolo delle versioni precedenti
MODEL_FILES = ("beat_this_final0.onnx", "beat_this_small0.onnx")
MODEL_FILE = MODEL_FILES[0]
MIN_CONFIDENCE = 0.6              # sotto questa quota di voti l'AI non decide l'«1»
_lock = threading.Lock()
_session = None
_error = None


def model_path():
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
    for name in MODEL_FILES:
        p = os.path.join(folder, name)
        if os.path.isfile(p):
            return p
    return os.path.join(folder, MODEL_FILE)


def model_name():
    """Nome del modello in uso ("final0" = grande, "small0" = piccolo)."""
    return os.path.basename(model_path())[len("beat_this_"):-len(".onnx")]


def available():
    """(True, "") se l'AI si può usare, altrimenti (False, motivo)."""
    if os.environ.get("BEATSYNC_NO_AI", "").strip() not in ("", "0"):
        return False, "disattivata (BEATSYNC_NO_AI)"
    if not os.path.isfile(model_path()):
        return False, "modello non incluso in questa versione"
    try:
        import onnxruntime  # noqa: F401
    except Exception:  # noqa: BLE001
        return False, "non disponibile su questo sistema (serve macOS 11 o più recente)"
    return True, ""


def session():
    global _session, _error
    with _lock:
        if _session is None and _error is None:
            try:
                import onnxruntime as ort
                opts = ort.SessionOptions()
                opts.log_severity_level = 3
                _session = ort.InferenceSession(model_path(), opts,
                                                providers=["CPUExecutionProvider"])
            except Exception as e:  # noqa: BLE001
                _error = str(e)
        if _session is None:
            raise RuntimeError(f"modello AI non caricato: {_error}")
        return _session


def apply_to_analysis(an, mono, sr):
    """Sceglie l'«1» con l'AI sui battiti già trovati dall'analisi classica (che non
    cambiano). Se l'AI è incerta, resta la scelta classica. → messaggio per il registro."""
    ok, why = available()
    if not ok:
        return f"AI non usata: {why}"
    try:
        _beats, downs = ai_beats(session(), mono, sr)
    except Exception as e:  # noqa: BLE001
        return f"AI non usata: errore ({e})"
    ph, conf = downbeat_phase(an.beats, downs, an.bpb)
    an.ai_confidence = conf
    if ph is None or conf < MIN_CONFIDENCE:
        return f"AI incerta sull'«1» ({conf:.0%}): resta la scelta classica"
    changed = ph != an.downbeat_phase
    an.downbeat_phase = ph
    an.downbeat_source = "ai"
    return (f"«1» scelto dall'AI ({conf:.0%} d'accordo)"
            + ("; diverso da quello classico" if changed else "; uguale a quello classico"))


def self_test(out_path):
    """Prova dell'app compilata: carica motore e modello e analizza un brano di prova.
    Scrive il risultato in out_path (l'app con finestra non ha console)."""
    lines = []
    try:
        ok, why = available()
        lines.append(f"disponibile={ok} {why}")
        if ok:
            sr = 44100
            t = np.arange(sr * 20) / sr
            y = np.zeros_like(t)
            for k in range(40):                           # 120 BPM, accento sull'1
                i = int((0.5 + k * 0.5) * sr)
                n = min(len(y) - i, int(0.1 * sr))
                amp = 1.0 if k % 4 == 0 else 0.5
                y[i:i + n] += amp * np.sin(2 * np.pi * 60 * np.arange(n) / sr) * np.exp(-np.arange(n) / (0.03 * sr))
            beats, downs = ai_beats(session(), y, sr)
            lines.append(f"battiti={len(beats)} uno={len(downs)}")
            lines.append("ok" if len(beats) >= 30 else "pochi battiti")
    except Exception as e:  # noqa: BLE001
        lines.append(f"errore {e!r}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
