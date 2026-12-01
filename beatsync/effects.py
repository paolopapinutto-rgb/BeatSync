"""Effetti "puliti": ampiezza stereo, calore ed equalizzazione.

Solo filtri lineari a fase zero, senza distorsione, compressione o riverberi
finti, quindi nessun artefatto:
- Ampiezza stereo: elaborazione mid/side. Allarga solo sopra ~150 Hz e lascia
  i bassi invariati (al centro), così il suono resta solido e compatibile in mono.
- Calore: leggero rinforzo dei bassi caldi (~120 Hz) e lieve ammorbidimento
  degli acuti più duri (~8 kHz).
- Equalizzazione: 5 bande (80 Hz, 250 Hz, 1 kHz, 3,5 kHz, 10 kHz), ±6 dB.
- Ogni effetto si attiva e disattiva per conto suo; "Effetti attivi" li accende
  e spegne tutti insieme.
- Compressore: leggero (2:1, ginocchio morbido, al massimo 6 dB di riduzione,
  attacco e rilascio morbidi), poi il picco torna dov'era: il brano non cambia
  volume, solo i colpi più forti si avvicinano al resto.
- Protezione: se il risultato supera −0,3 dB, il volume viene abbassato in modo
  uniforme (niente limiter, niente distorsione).
- Volume finale (casella a parte, vale anche con gli effetti spenti), alzando o
  abbassando tutto il brano in modo uniforme, senza limiter:
  * in LUFS (es. −14): il volume percepito misurato come nella norma ITU-R BS.1770
    / EBU R128, così tutti i brani suonano forti allo stesso modo; il picco resta
    comunque sotto −0,3 dBFS (se il brano è molto dinamico si ferma un po' sotto);
  * oppure solo il picco a −0,3 dBFS, come nelle versioni precedenti.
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


def _peak_sos(f0, gain_db, sr, q=1.0):
    """Filtro a campana RBJ come sezione SOS."""
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * np.pi * f0 / sr
    alpha = np.sin(w0) / (2 * q)
    cosw = np.cos(w0)
    b0, b1, b2 = 1 + alpha * A, -2 * cosw, 1 - alpha * A
    a0, a1, a2 = 1 + alpha / A, -2 * cosw, 1 - alpha / A
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])


EQ_BANDS = [            # (frequenza Hz, tipo, etichetta)
    (80.0, "low", "Bassi 80 Hz"),
    (250.0, "peak", "Medio-bassi 250 Hz"),
    (1000.0, "peak", "Medi 1 kHz"),
    (3500.0, "peak", "Medio-alti 3,5 kHz"),
    (10000.0, "high", "Alti 10 kHz"),
]
EQ_MAX_DB = 6.0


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


def equalizer(x, sr, gains_db):
    """gains_db: 5 valori in dB (uno per banda di EQ_BANDS), da −6 a +6."""
    g = [float(np.clip(v, -EQ_MAX_DB, EQ_MAX_DB)) for v in (list(gains_db) + [0.0] * 5)[:5]]
    if all(abs(v) < 0.05 for v in g):
        return x
    y = x.astype(np.float64)
    for (f0, kind, _), gain in zip(EQ_BANDS, g):
        if abs(gain) < 0.05 or f0 >= 0.45 * sr:
            continue
        sos = _peak_sos(f0, gain / 2, sr) if kind == "peak" else _shelf_sos(kind, f0, gain / 2, sr)
        y = _zero_phase(sos, y)
    return y


CEILING_DB = -0.3
COMP_MAX_GR_DB = 6.0
DEFAULT_LUFS = -14.0


def _k_weighting(sr):
    """Filtro K di BS.1770 (scaffale acuti + passa-alto) per qualsiasi frequenza di
    campionamento, con le formule di libebur128. → due sezioni SOS."""
    f0, g, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    k = np.tan(np.pi * f0 / sr)
    vh = 10 ** (g / 20)
    vb = vh ** 0.4996667741545416
    a0 = 1 + k / q + k * k
    s1 = [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0,
          1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    f0, q = 38.13547087602444, 0.5003270373238773
    k = np.tan(np.pi * f0 / sr)
    a0 = 1 + k / q + k * k
    s2 = [1.0, -2.0, 1.0, 1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    return np.array([s1, s2])


def loudness_lufs(x, sr):
    """Volume integrato in LUFS (ITU-R BS.1770-4: filtro K, blocchi di 400 ms ogni
    100 ms, soglia assoluta −70 LUFS e relativa −10 LU). −inf se è silenzio."""
    y = np.asarray(x, dtype=np.float64)
    if y.ndim == 1:
        y = y[:, None]
    n = len(y)
    blk, hop = int(round(0.4 * sr)), int(round(0.1 * sr))
    if n < blk:
        return float("-inf")
    z = signal.sosfilt(_k_weighting(sr), y, axis=0) ** 2
    c = np.concatenate([np.zeros((1, z.shape[1])), np.cumsum(z, axis=0)])
    starts = np.arange(0, n - blk + 1, hop)
    ms = ((c[starts + blk] - c[starts]) / blk).sum(axis=1)      # canali con peso 1
    with np.errstate(divide="ignore"):
        lb = -0.691 + 10 * np.log10(ms)
    keep = lb > -70.0
    if not keep.any():
        return float("-inf")
    rel = -0.691 + 10 * np.log10(ms[keep].mean()) - 10.0
    keep &= lb > rel
    return float(-0.691 + 10 * np.log10(ms[keep].mean()))


def compressor(x, sr, amount, block_ms=5.0, attack_ms=10.0, release_ms=150.0):
    """Compressore leggero e "trasparente". amount 0..1 sceglie la soglia (da 2 a 14 dB
    sotto il picco del brano); rapporto 2:1, ginocchio di 6 dB, riduzione massima 6 dB.
    Il guadagno si calcola a blocchi di 5 ms (canali collegati, così l'immagine
    stereo non si sposta), si ammorbidisce con attacco e rilascio, anticipato di un
    tempo di attacco (si lavora sul file intero, quindi si può guardare avanti) e
    interpolato campione per campione. Alla fine il picco torna quello di prima."""
    if amount <= 0 or len(x) == 0:
        return x
    n = len(x)
    hop = max(1, int(sr * block_ms / 1000))
    nb = int(np.ceil(n / hop))
    # picco per blocco senza copie inutili (canali collegati)
    a = np.zeros(nb * hop, np.float32)
    if x.ndim == 1:
        a[:n] = np.abs(x)
    else:
        a[:n] = np.abs(x[:, 0])
        for c in range(1, x.shape[1]):
            np.maximum(a[:n], np.abs(x[:, c]), out=a[:n])
    blk = a.reshape(nb, hop).max(axis=1).astype(np.float64)
    peak = float(blk.max())
    if peak <= 0:
        return x
    lvl = 20 * np.log10(blk + 1e-9)
    thr = 20 * np.log10(peak) - (2.0 + 12.0 * float(np.clip(amount, 0, 1)))
    knee, ratio = 6.0, 2.0
    over = lvl - thr
    gr = np.where(over <= -knee / 2, 0.0,
                  np.where(over >= knee / 2, over * (1 - 1 / ratio),
                           (1 - 1 / ratio) * (over + knee / 2) ** 2 / (2 * knee)))
    gr = np.minimum(gr, COMP_MAX_GR_DB)
    # attacco/rilascio sui blocchi (pochi valori: un ciclo è veloce)
    ka = np.exp(-block_ms / attack_ms)
    kr = np.exp(-block_ms / release_ms)
    sm = np.empty_like(gr)
    g = float(gr[0])                  # parte già al livello giusto (niente "buco" iniziale)
    for i, v in enumerate(gr):
        g = ka * g + (1 - ka) * v if v > g else kr * g + (1 - kr) * v
        sm[i] = g
    look = max(1, int(round(attack_ms / block_ms)))
    sm = np.concatenate([sm[look:], np.repeat(sm[-1:], look)])     # anticipo
    # guadagno lineare per blocco, interpolato a rampa dentro ogni blocco (float32, senza
    # cicli né interp su milioni di campioni: veloce anche sui computer lenti)
    g_blk = 10 ** (-sm / 20)
    g_blk = np.concatenate([g_blk[:1], (g_blk[:-1] + g_blk[1:]) / 2]).astype(np.float32)
    g_next = np.append(g_blk[1:], g_blk[-1])
    ramp = (np.arange(hop, dtype=np.float32) / hop)[None, :]
    gain = (g_blk[:, None] + (g_next - g_blk)[:, None] * ramp).ravel()[:n]
    y = x.astype(np.float32) * (gain if x.ndim == 1 else gain[:, None])
    new_peak = max(float(y.max()), -float(y.min()))
    if new_peak > 0:
        y *= np.float32(peak / new_peak)
    return y


def active_effects(settings):
    """Nomi degli effetti che verranno applicati (vuoto = nessuno)."""
    if not getattr(settings, "fx_enabled", False):
        return []
    out = []
    if getattr(settings, "fx_width_on", True) and abs(settings.fx_width - 1.0) > 1e-6:
        out.append("stereo")
    if getattr(settings, "fx_warmth_on", True) and settings.fx_warmth > 0:
        out.append("calore")
    if getattr(settings, "fx_eq_on", False) and any(abs(v) >= 0.05 for v in getattr(settings, "fx_eq", [])):
        out.append("eq")
    if getattr(settings, "fx_comp_on", False) and getattr(settings, "fx_comp", 0) > 0:
        out.append("comp")
    return out


def apply(x, sr, settings, info=None):
    """Applica gli effetti attivi e, se scelto, il volume finale (LUFS o picco).
    Restituisce (audio float32, guadagno di volume applicato in dB). Se info è un
    dizionario, ci scrive le misure del volume (LUFS prima e dopo, obiettivo)."""
    act = active_effects(settings)
    norm = bool(getattr(settings, "normalize", False))
    if not act and not norm:
        return x, 0.0
    y = x
    if "eq" in act:
        y = equalizer(y, sr, settings.fx_eq)
    if "stereo" in act:
        y = stereo_width(y, sr, settings.fx_width)
    if "calore" in act:
        y = warmth(y, sr, settings.fx_warmth)
    if "comp" in act:
        y = compressor(y, sr, settings.fx_comp)
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    ceiling = 10 ** (CEILING_DB / 20)               # −0,3 dBFS
    gain_db = 0.0
    if peak <= 0:
        return np.asarray(y, dtype=np.float32), 0.0
    max_db = 20 * np.log10(ceiling / peak)          # oltre, il picco supererebbe −0,3 dB
    if norm and getattr(settings, "norm_mode", "lufs") == "lufs":
        target = float(getattr(settings, "lufs_target", DEFAULT_LUFS))
        before = loudness_lufs(y, sr)
        if np.isfinite(before):
            gain_db = min(target - before, max_db)
        else:
            gain_db = min(0.0, max_db)
        if info is not None:
            info.update(lufs_prima=round(before, 1) if np.isfinite(before) else None,
                        lufs_obiettivo=target,
                        lufs_dopo=round(before + gain_db, 1) if np.isfinite(before) else None,
                        fermato_dal_picco=bool(np.isfinite(before) and target - before > max_db))
    elif norm:
        gain_db = max_db                            # picco a −0,3 dB
    elif peak > ceiling:
        gain_db = max_db                            # protezione
    if abs(gain_db) > 1e-9:
        y = y * (10 ** (gain_db / 20))
    return np.asarray(y, dtype=np.float32), gain_db
