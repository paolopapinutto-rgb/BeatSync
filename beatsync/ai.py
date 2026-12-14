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
import sys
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


class Interrotta(Exception):
    """L'AI è stata fermata perché il suo lavoro non serviva più."""


def predict(sess, mel, chunk=1500, border=6, stop=None):
    """Logit per frame di battito e «1», a pezzi di 1500 frame come beat_this.
    stop: threading.Event; se viene acceso il calcolo si ferma tra un pezzo e l'altro."""
    T = len(mel)
    starts = np.arange(-border, T - border, chunk - 2 * border)
    if T > chunk - 2 * border:
        starts[-1] = T - (chunk - border)
    name = sess.get_inputs()[0].name
    beat = np.full(T, -1000.0, np.float32)
    down = np.full(T, -1000.0, np.float32)
    filled = np.zeros(T, bool)
    for s in starts:
        if stop is not None and stop.is_set():
            raise Interrotta()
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


def ai_beats(sess, mono, sr, stop=None):
    """(battiti s, «1» s) secondo il modello."""
    b, d = predict(sess, log_mel(mono, sr), stop=stop)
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
# «1» classico sicuro (affidabilità «alta», sopra 1.0) e l'AI ne propone un altro: per
# cambiarlo l'AI deve essere d'accordo con sé stessa almeno all'80% (0.9.6: a Pulstar e
# Chilly l'AI al 62% cambiava un «1» classico giusto)
CLASSIC_SURE = 1.0
MIN_CONFIDENCE_AGAINST_SURE = 0.8
_lock = threading.Lock()
_session = None
_error = None


def _model_folders():
    """Cartella models accanto al codice e, nel programma compilato, quella della base
    (con un aggiornamento leggero il codice gira dalla cartella app, senza modelli)."""
    out = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        out.append(os.path.join(meipass, "beatsync", "models"))
    return out


def model_path():
    folders = _model_folders()
    for folder in folders:
        for name in MODEL_FILES:
            p = os.path.join(folder, name)
            if os.path.isfile(p):
                return p
    return os.path.join(folders[0], MODEL_FILE)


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


AI_REGULAR = 0.08      # un tratto dell'AI si accetta solo con battiti entro ±8% dalla media


def grid_irregularity(beats, bpb=4, limit=0.04):
    """Quanto variano le battute (gruppi di bpb battiti) rispetto alla mediana.
    → (scarto massimo 0–1, numero di battute oltre limit)."""
    b = np.asarray(beats, float)
    bpb = max(1, int(bpb or 4))
    if len(b) < 2 * bpb + 1:
        return 0.0, 0
    bars = b[bpb::bpb] - b[:-bpb:bpb][:len(b[bpb::bpb])]
    med = float(np.median(bars))
    if med <= 0:
        return 0.0, 0
    dev = np.abs(bars / med - 1)
    return float(dev.max()), int((dev > limit).sum())


def fix_beats(beats, ai_b, min_run=4, chunk=32, tol=0.045):
    """Corregge i battiti dell'analisi classica con quelli dell'AI dove non sono d'accordo.

    L'analisi classica è precisa sul colpo (si aggancia all'attacco) e non salta battiti,
    ma a volte si mette fuori tempo per un tratto (intro poco ritmati, battiti in
    controtempo). L'AI capisce dove sono i battiti anche lì, ma è meno precisa (frame da
    20 ms, un po' in ritardo sull'attacco) e a volte ne aggiunge o ne salta uno.
    Quindi: dove le due sono d'accordo restano i battiti classici; un tratto di almeno
    min_run battiti classici lontani dall'AI viene sostituito dai battiti dell'AI di quel
    tratto, solo se lì l'AI è regolare (stesso numero di battiti, distanze entro ±8%) e più
    regolare dei battiti classici dello stesso tratto.
    → (battiti, maschera dei battiti presi dall'AI, numero di tratti corretti)
    """
    c = np.asarray(beats, float)
    a = np.asarray(ai_b, float)
    n = len(c)
    from_ai = np.zeros(n, bool)
    if n < 16 or len(a) < 16:
        return c.copy(), from_ai, 0
    near = a[np.clip(np.searchsorted(a, c), 1, len(a) - 1) - 1]
    near2 = a[np.clip(np.searchsorted(a, c), 0, len(a) - 1)]
    d = np.where(np.abs(near - c) < np.abs(near2 - c), near - c, near2 - c)
    close = np.abs(d) < 0.06
    if close.sum() < 8:
        return c.copy(), from_ai, 0
    lag = float(np.median(d[close]))             # l'AI arriva qualche ms dopo l'attacco
    a = a - lag
    ok = np.abs(d - lag) < tol
    # tratti di battiti classici lontani dall'AI (un battito d'accordo in mezzo non li spezza)
    runs, i = [], 0
    while i < n:
        if ok[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and (not ok[j + 1] or (j + 2 < n and not ok[j + 2])):
            j += 1
        if j - i + 1 >= min_run:
            runs.append((i, j))
        i = j + 1
    repl = {}                                    # primo indice del tratto → (ultimo, battiti AI)
    for i0, i1 in runs:
        for k0 in range(i0, i1 + 1, chunk):
            k1 = min(i1, k0 + chunk - 1)
            lo = c[k0 - 1] if k0 > 0 else c[k0] - (c[1] - c[0])
            hi = c[k1 + 1] if k1 + 1 < n else c[k1] + (c[-1] - c[-2])
            ibi = float(np.median(np.diff(c[max(0, k0 - 8):min(n, k1 + 9)])))
            seg = a[(a > lo + 0.4 * ibi) & (a < hi - 0.4 * ibi)]
            if abs(len(seg) - (k1 - k0 + 1)) > 1 or len(seg) < 2:
                continue
            r = np.diff(np.concatenate([[lo], seg, [hi]])) / ibi
            if r.min() < 1 - AI_REGULAR or r.max() > 1 + AI_REGULAR:
                continue                         # lì l'AI non è regolare: meglio non toccare
            rc = np.diff(np.concatenate([[lo], c[k0:k1 + 1], [hi]])) / ibi
            if np.abs(rc - 1).max() <= np.abs(r - 1).max():
                continue                         # i battiti classici sono già regolari quanto l'AI
            repl[k0] = (k1, seg)
    nb, nm, k = [], [], 0
    while k < n:
        if k in repl:
            k1, seg = repl[k]
            nb.extend(seg.tolist())
            nm.extend([True] * len(seg))
            k = k1 + 1
        else:
            nb.append(float(c[k]))
            nm.append(False)
            k += 1
    return np.asarray(nb, float), np.asarray(nm, bool), len(repl)


class InParallelo:
    """L'AI che calcola i battiti in un thread suo, mentre il resto dell'analisi va avanti
    (onnxruntime lascia lavorare gli altri thread). Si può fermare se non serve più."""

    def __init__(self, mono, sr):
        self.stop = threading.Event()
        self.result = None
        self.error = None
        self.seconds = 0.0
        self._t = threading.Thread(target=self._run, args=(mono, sr), daemon=True,
                                   name="BeatSync-AI")
        self._t.start()

    def _run(self, mono, sr):
        import time
        t0 = time.perf_counter()
        try:
            self.result = ai_beats(session(), mono, sr, stop=self.stop)
        except Exception as e:  # noqa: BLE001
            self.error = e
        self.seconds = time.perf_counter() - t0

    def wait(self):
        """(battiti, «1») dell'AI; solleva l'errore se il calcolo non è riuscito."""
        self._t.join()
        if self.error is not None:
            raise self.error
        return self.result

    def cancel(self):
        self.stop.set()


def agreement(beats, ai_b, tol=0.06):
    """Quota di battiti classici con un battito dell'AI vicino (dopo il ritardo tipico
    dell'AI) e BPM letto dall'AI. → (quota 0–1, BPM dell'AI o None)."""
    c = np.asarray(beats, float)
    a = np.asarray(ai_b, float)
    if len(c) < 8 or len(a) < 8:
        return 1.0, None
    j = np.clip(np.searchsorted(a, c), 1, len(a) - 1)
    d = np.where(np.abs(a[j - 1] - c) < np.abs(a[j] - c), a[j - 1] - c, a[j] - c)
    close = np.abs(d) < tol
    lag = float(np.median(d[close])) if close.sum() >= 8 else 0.0
    frac = float(np.mean(np.abs(d - lag) < tol))
    ibi = np.diff(a)
    ibi = ibi[(ibi > 0.2) & (ibi < 1.5)]
    return frac, (60.0 / float(np.median(ibi)) if len(ibi) else None)


def improve_analysis(an, mono, sr, beats=True, downbeat=False, precomputed=None):
    """Usa l'AI sull'analisi classica: corregge i tratti di battiti fuori tempo (beats) e
    sceglie l'«1» (downbeat). Il modello gira una volta sola. → messaggio per il registro.
    precomputed: (battiti, «1») dell'AI già calcolati (es. da InParallelo)."""
    if not (beats or downbeat):
        return None
    if precomputed is not None:
        ai_b, downs = precomputed
    else:
        ok, why = available()
        if not ok:
            return f"AI non usata: {why}"
        try:
            ai_b, downs = ai_beats(session(), mono, sr)
        except Exception as e:  # noqa: BLE001
            return f"AI non usata: errore ({e})"
    msgs = []
    if beats:
        from .analysis import refine_beats
        nb, from_ai, fixed = fix_beats(an.beats, ai_b)
        if fixed:
            # la correzione si tiene solo se la griglia non peggiora
            bpb = getattr(an, "bpb", 4)
            prima = grid_irregularity(an.beats, bpb)
            dopo = grid_irregularity(nb, bpb)
            if dopo[1] > prima[1] or dopo[0] > prima[0] + 0.02:
                msgs.append(f"L'AI proponeva di correggere {fixed} tratt{'o' if fixed == 1 else 'i'}, "
                            "ma la griglia peggiorava: tenuti i battiti classici")
                fixed = 0
        if fixed:
            # i battiti presi dall'AI si agganciano all'attacco del colpo, come gli altri
            rb, rr = refine_beats(mono, sr, nb[from_ai])
            nb[from_ai] = rb
            refined = np.zeros(len(nb), bool)
            old = {round(float(x), 6): bool(f) for x, f in zip(an.beats, an.beats_refined)}
            for k, x in enumerate(nb):
                refined[k] = old.get(round(float(x), 6), False)
            refined[from_ai] = rr
            order = np.argsort(nb)
            nb, refined = nb[order], refined[order]
            keep = np.concatenate([[True], np.diff(nb) > 0.05])
            an.beats, an.beats_refined = nb[keep], refined[keep]
            an.downbeat_phase %= an.bpb
            msgs.append(f"Battiti corretti dall'AI in {fixed} tratt{'o' if fixed == 1 else 'i'} "
                        f"({int(from_ai.sum())} battiti)")
        elif not msgs:
            frac, ai_bpm = agreement(an.beats, ai_b)
            if frac >= 0.8:
                msgs.append("Battiti confermati dall'AI")
            else:
                an.ai_disagree = True
                msgs.append(f"L'AI non è d'accordo con questi battiti (solo {frac:.0%} vicini"
                            + (f", l'AI legge circa {ai_bpm:.0f} BPM" if ai_bpm else "")
                            + "): controlla la griglia")
    if downbeat:
        msgs.append(_choose_downbeat(an, downs))
    return " · ".join(msgs)


def _choose_downbeat(an, downs):
    return decide_downbeat(an, downs)


def decide_downbeat(an, downs):
    """L'«1» tra analisi classica e AI. → messaggio per il registro.
    - d'accordo: niente cambia;
    - l'AI incerta (sotto il 60%): resta il classico;
    - non d'accordo e «1» classico sicuro: l'AI decide solo dall'80% in su, altrimenti
      resta il classico e il brano va controllato (semaforo giallo);
    - «1» classico incerto: decide l'AI."""
    ph, conf = downbeat_phase(an.beats, downs, an.bpb)
    an.ai_confidence = conf
    an.ai_downbeat_disagree = False
    if ph is None or conf < MIN_CONFIDENCE:
        return f"AI incerta sull'«1» ({conf:.0%}): resta la scelta classica"
    if ph == an.downbeat_phase:
        an.downbeat_source = "ai"
        return f"«1» confermato dall'AI ({conf:.0%} d'accordo)"
    try:
        classic = float(an.downbeat_confidence)
    except (TypeError, ValueError):
        classic = float("nan")
    sicuro = classic == classic and classic > CLASSIC_SURE
    if sicuro and conf < MIN_CONFIDENCE_AGAINST_SURE:
        an.ai_downbeat_disagree = True
        return (f"L'AI propone un altro «1» ({conf:.0%} d'accordo): resta quello classico, "
                "controlla")
    an.downbeat_phase = ph
    an.downbeat_source = "ai"
    return f"«1» scelto dall'AI ({conf:.0%} d'accordo); diverso da quello classico"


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
    return decide_downbeat(an, downs)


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
