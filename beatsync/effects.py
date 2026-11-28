"""Effetti "puliti": ampiezza stereo e calore.

Solo filtri lineari a fase zero, senza distorsione, compressione o riverberi
finti, quindi nessun artefatto:
- Ampiezza stereo: elaborazione mid/side. Allarga solo sopra ~150 Hz e lascia
  i bassi invariati (al centro), così il suono resta solido e compatibile in mono.
- Calore: leggero rinforzo dei bassi caldi (~120 Hz) e lieve ammorbidimento
  degli acuti più duri (~8 kHz).
- Protezione: se il risultato supera 0 dB, il volume viene abbassato in modo
  uniforme (niente limiter, niente distorsione).
"""
import numpy as np
from scipy import signal


def _shelf_sos(kind, f0, gain_db, sr, slope=0.7):
    """Filtro a scaffale RBJ (Audio EQ Cookbook) come sezione SOS."""
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * np.pi * f0 / sr
    cosw, sinw = np.cos(w0), np.sin(w0)
    alpha = sinw / 2 * np.sqrt((A + 1 / A) * (1 / slope - 1) + 2)
    sq = 2 * np.sqrt(A) * alpha
    if kind == "low":
        b0 = A * ((A + 1) - (A - 1) * cosw + sq)
        b1 = 2 * A * ((A - 1) - (A + 1) * cosw)
        b2 = A * ((A + 1) - (A - 1) * cosw - sq)
        a0 = (A + 1) + (A - 1) * cosw + sq
        a1 = -2 * ((A - 1) + (A + 1) * cosw)
        a2 = (A + 1) + (A - 1) * cosw - sq
    else:
        b0 = A * ((A + 1) + (A - 1) * cosw + sq)
        b1 = -2 * A * ((A - 1) + (A + 1) * cosw)
        b2 = A * ((A + 1) + (A - 1) * cosw - sq)
        a0 = (A + 1) - (A - 1) * cosw + sq
        a1 = 2 * ((A - 1) - (A + 1) * cosw)
        a2 = (A + 1) - (A - 1) * cosw - sq
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])


def _zero_phase(sos, x):
    # filtfilt raddoppia il guadagno in dB: chi chiama usa metà guadagno
    return signal.sosfiltfilt(sos, x, axis=0, padtype="odd",
                              padlen=min(len(x) - 1, 3 * 2048))


def stereo_width(x, sr, width, bass_hz=150.0):
    """width 1.0 = originale; 1.3 = +30% di ampiezza sopra bass_hz."""
    if x.ndim != 2 or x.shape[1] < 2 or abs(width - 1.0) < 1e-6:
        return x
    L, R = x[:, 0].astype(np.float64), x[:, 1].astype(np.float64)
    mid, side = (L + R) / 2, (L - R) / 2
    sos = signal.butter(2, bass_hz / (sr / 2), "high", output="sos")
    side_hi = _zero_phase(sos, side)
    side_new = side + (width - 1.0) * side_hi       # i bassi del side restano com'erano
    y = x.astype(np.float64).copy()
    y[:, 0], y[:, 1] = mid + side_new, mid - side_new
    return y


def warmth(x, sr, amount):
    """amount 0..1 → bassi fino a +3 dB a 120 Hz, acuti duri fino a −2 dB da 8 kHz."""
    if amount <= 0:
        return x
    y = x.astype(np.float64)
    y = _zero_phase(_shelf_sos("low", 120.0, 3.0 * amount / 2, sr), y)
    y = _zero_phase(_shelf_sos("high", 8000.0, -2.0 * amount / 2, sr), y)
    return y


def apply(x, sr, settings):
    """Applica gli effetti se attivi. Restituisce (audio float32, guadagno applicato dB)."""
    if not getattr(settings, "fx_enabled", False):
        return x, 0.0
    y = stereo_width(x, sr, settings.fx_width)
    y = warmth(y, sr, settings.fx_warmth)
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    ceiling = 10 ** (-0.3 / 20)                     # −0,3 dBFS
    gain_db = 0.0
    if peak > ceiling:
        g = ceiling / peak
        y = y * g
        gain_db = 20 * np.log10(g)
    return y.astype(np.float32), gain_db
