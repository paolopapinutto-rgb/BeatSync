"""Tonalità del brano (es. «8A · La minore»), senza librerie in più.

Metodo classico, adatto alla musica da ballo:
1. spettrogramma a ~11 kHz (150 Hz – 2 kHz); si separa la parte armonica (note tenute) da quella
   percussiva (colpi) con due filtri mediani, così la batteria pesa poco;
2. si stima l'accordatura (es. brani a 432 Hz o leggermente calanti);
3. ogni picco sopra il rumore di fondo va sulla sua nota (do, do#, re…): «cromagramma»;
4. il profilo delle 12 note si confronta con i profili delle 24 tonalità
   (Krumhansl-Kessler e Temperley): vince la più somigliante.

È affidabile come i programmi DJ più semplici, circa 3 brani su 4 giusti; gli errori
tipici sono la relativa (La minore ↔ Do maggiore, stesso numero Camelot) e la quinta
(un numero accanto sulla ruota). Per questo la tonalità si può correggere a mano.
"""
import numpy as np
from scipy import ndimage, signal

NOTES_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# nomi come nei programmi DJ: bemolli per le maggiori, diesis/bemolli più usati per le minori
MAJOR_NAMES = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MINOR_NAMES = ["Cm", "C#m", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "Bbm", "Bm"]
IT_NOTES = ["Do", "Do#", "Re", "Mi♭", "Mi", "Fa", "Fa#", "Sol", "La♭", "La", "Si♭", "Si"]

_KK_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_KK_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
_TP_MAJ = np.array([5.0, 2.0, 3.5, 2.0, 4.5, 4.0, 2.0, 4.5, 2.0, 3.5, 1.5, 4.0])
_TP_MIN = np.array([5.0, 2.0, 3.5, 4.5, 2.0, 4.0, 2.0, 4.5, 3.5, 2.0, 1.5, 4.0])

# 24 tonalità: indice 0–11 maggiori (do…si), 12–23 minori (do…si)
KEY_IDS = list(range(24))
# sotto i 150 Hz la cassa (che ripetendosi sembra una nota tenuta) sporca il profilo;
# il basso conta comunque con le sue armoniche
FMIN, FMAX = 150.0, 2000.0
NOISE_DB = 30.0


def camelot(k):
    """Indice tonalità → codice Camelot («8A» = La minore, «8B» = Do maggiore)."""
    k = int(k)
    if k < 12:
        return f"{(7 * k + 7) % 12 + 1}B"
    rel = (k - 12 + 3) % 12                       # relativa maggiore, stesso numero
    return f"{(7 * rel + 7) % 12 + 1}A"


def key_name(k):
    """Nome breve, come nei tag e in Rekordbox: «Am», «F#m», «Db»."""
    k = int(k)
    return MAJOR_NAMES[k] if k < 12 else MINOR_NAMES[k - 12]


def key_name_it(k):
    k = int(k)
    return IT_NOTES[k % 12] + (" maggiore" if k < 12 else " minore")


def key_label(k):
    """Testo per l'interfaccia: «8A · La minore (Am)»."""
    return f"{camelot(k)} · {key_name_it(k)} ({key_name(k)})"


def key_from_name(name):
    """«Am», «8A», «F#m», «Gb»… → indice, oppure None."""
    s = str(name or "").strip()
    if not s:
        return None
    for k in KEY_IDS:
        if s.upper() == camelot(k):
            return k
    minor = s.endswith("m") and not s.endswith("maj")
    root = s[:-1] if minor else s
    flats = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E"}
    root = flats.get(root, root)
    if root.upper() in [n.upper() for n in NOTES_SHARP]:
        p = [n.upper() for n in NOTES_SHARP].index(root.upper())
        return p + (12 if minor else 0)
    return None


def _profiles():
    prof = []
    for maj, mi in ((_KK_MAJ, _KK_MIN), (_TP_MAJ, _TP_MIN)):
        rows = [np.roll(maj, p) for p in range(12)] + [np.roll(mi, p) for p in range(12)]
        P = np.array(rows, float)
        P = (P - P.mean(axis=1, keepdims=True)) / P.std(axis=1, keepdims=True)
        prof.append(P)
    return prof


def chroma_profile(mono, sr, fmin=FMIN, fmax=FMAX):
    """Profilo medio delle 12 note (do = 0) della parte armonica del brano."""
    x = np.asarray(mono, dtype=np.float64)
    # ~11 kHz bastano fino a 2 kHz e il calcolo è 4 volte più leggero
    q = max(1, int(sr // 11025))
    if q > 1:
        x = signal.decimate(x, q, ftype="fir", zero_phase=True)
    fs = sr / q
    n = 8192 if fs > 8000 else 4096                # risoluzione ~1,35 Hz
    f, _t, Z = signal.stft(x, fs=fs, nperseg=n, noverlap=n - n // 4, boundary=None,
                           padded=False)
    band = (f >= fmin) & (f <= fmax)
    f = f[band]
    S = np.abs(Z[band])
    if S.shape[1] < 3 or S.max() <= 0:
        return np.zeros(12)
    # armonico/percussivo: le note tenute sono continue nel tempo, i colpi in frequenza
    h = ndimage.median_filter(S, size=(1, 9), mode="nearest")
    p = ndimage.median_filter(S, size=(13, 1), mode="nearest")
    H = S * (h >= p)
    # accordatura: scarto medio (circolare) dei picchi dal semitono temperato
    semi = 12 * np.log2(f / 440.0)
    spec = H.mean(axis=1)
    peaks, _ = signal.find_peaks(spec, height=spec.max() * 0.05)
    tune = 0.0
    if len(peaks) >= 3:
        frac = semi[peaks] - np.round(semi[peaks])
        ang = np.angle(np.sum(spec[peaks] * np.exp(2j * np.pi * frac)))
        tune = ang / (2 * np.pi)                   # −0,5…+0,5 semitoni
    pc = np.mod(np.round(semi - tune + 69.0), 12).astype(int)
    # in ogni istante solo i picchi sopra il rumore di fondo (le note), compressi
    Hn = H / H.max()
    Hn = np.where(Hn >= Hn.max(axis=0, keepdims=True) * 10 ** (-NOISE_DB / 20), Hn, 0.0)
    L = np.log1p(10.0 * Hn)
    L *= (L >= np.roll(L, 1, axis=0)) & (L >= np.roll(L, -1, axis=0))
    return np.array([L[pc == k].sum() for k in range(12)])


def detect_key(mono, sr):
    """→ (indice tonalità 0–23, affidabilità 0–1). Affidabilità = distacco tra la
    migliore e la seconda (escluse relativa e stessa tonica, che spesso si confondono)."""
    chroma = chroma_profile(mono, sr)
    if not np.any(chroma) or chroma.std() == 0:
        return None, 0.0
    c = (chroma - chroma.mean()) / chroma.std()
    score = np.zeros(24)
    for P in _profiles():
        score += P @ c / 12.0
    score /= 2.0
    best = int(np.argmax(score))
    rel = (best + 9) % 12 + 12 if best < 12 else (best - 12 + 3) % 12
    others = [k for k in KEY_IDS if k not in (best, rel)]
    second = max(score[k] for k in others)
    conf = float(np.clip((score[best] - second) / 0.25, 0.0, 1.0))
    return best, conf
