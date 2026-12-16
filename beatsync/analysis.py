"""Analisi ritmica: onset, tempo, battiti, downbeat.

Solo numpy/scipy, nessuna dipendenza pesante.
"""
from dataclasses import dataclass, field
from math import gcd

import numpy as np
from scipy import ndimage, signal

ANALYSIS_SR = 22050
N_FFT = 1024
HOP = 256
FPS = ANALYSIS_SR / HOP  # ~86 frame al secondo


@dataclass
class Analysis:
    sr: int
    bpb: int
    tempo_estimate: float          # BPM stimato dall'autocorrelazione
    beats: np.ndarray              # tempi dei battiti (s), raffinati
    beats_refined: np.ndarray      # True dove il battito ha un attacco preciso
    downbeat_phase: int            # indice del primo battito che è un "1"
    downbeat_confidence: float
    phase_scores: list = field(default_factory=list)
    downbeat_source: str = "classica"   # "classica" | "ai" (scelta dell'«1»)
    ai_confidence: float = float("nan")  # quota dei «1» dell'AI d'accordo (0..1)
    grid_source: str = "classica"  # chi ha messo i battiti: "classica" | "ai"
    first_bar: int = 0             # battito da cui si contano le battute («Prima battuta qui»):
                                   # quelli prima sono un intro, tenuto ma senza numero

    @property
    def first_down(self):
        """Indice del primo «1» contato: il primo battito dalla prima battuta in poi
        che cade sulla fase dell'«1»."""
        fb = max(0, int(self.first_bar or 0))
        return fb + (self.downbeat_phase - fb) % self.bpb

    @property
    def downbeats(self):
        return self.beats[self.first_down::self.bpb]


# ----------------------------------------------------------------- utilità
def to_mono(x):
    return x.mean(axis=1) if x.ndim == 2 else x


def resample(x, sr, target):
    if sr == target:
        return x.astype(np.float32)
    g = gcd(sr, target)
    return signal.resample_poly(x, target // g, sr // g).astype(np.float32)


def _frames(x, n_fft, hop):
    pad = n_fft // 2
    x = np.ascontiguousarray(np.pad(x, (pad, pad)))
    n = 1 + (len(x) - n_fft) // hop
    return np.lib.stride_tricks.as_strided(
        x, (n, n_fft), (x.strides[0] * hop, x.strides[0]), writeable=False)


def spectrogram(x):
    win = signal.windows.hann(N_FFT, sym=False).astype(np.float32)
    fr = _frames(x, N_FFT, HOP)
    out = np.empty((fr.shape[0], N_FFT // 2 + 1), np.float32)
    for i in range(0, len(fr), 4096):
        out[i:i + 4096] = np.abs(np.fft.rfft(fr[i:i + 4096] * win, axis=1))
    return out


def _normalize(env):
    trend = ndimage.uniform_filter1d(env, size=max(3, int(round(0.5 * FPS))))
    env = np.maximum(env - trend, 0.0)
    return env / (env.std() + 1e-9)


# ----------------------------------------------------------------- onset
def onset_envelopes(mono22):
    """Flusso spettrale complessivo, banda kick (<150 Hz) e spettro log."""
    S = spectrogram(mono22)
    L = np.log1p(100.0 * S)
    d = np.maximum(np.diff(L, axis=0, prepend=L[:1]), 0.0)
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / ANALYSIS_SR)
    full = _normalize(d.sum(axis=1))
    kick = _normalize(d[:, freqs < 150].sum(axis=1))
    return full, kick, L


def low_envelope(logspec):
    """Attacchi sotto i 500 Hz (cassa, rullante, clap): dicono dove sta il battito
    meglio dei piatti, che spesso sono più forti in levare."""
    d = np.maximum(np.diff(logspec, axis=0, prepend=logspec[:1]), 0.0)
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / ANALYSIS_SR)
    return _normalize(d[:, freqs < 500].sum(axis=1))


def fix_half_beat(beats, env, ratio=1.2):
    """Se gli attacchi gravi cadono a metà tra i battiti molto più che sui battiti,
    il tracciamento si è agganciato al levare: si sposta tutto di mezzo battito."""
    b = np.asarray(beats, dtype=float)
    if len(b) < 16:
        return b

    def strength(times):
        f = np.round(np.asarray(times) * FPS).astype(int)
        f = f[(f >= 2) & (f < len(env) - 3)]
        return float(np.mean([env[x - 2:x + 3].max() for x in f])) if len(f) else 0.0

    half = np.diff(b) / 2.0
    mid = b[:-1] + half
    if strength(mid) > ratio * strength(b[:-1]):
        shifted = np.concatenate([mid, [b[-1] + half[-1]]])
        return shifted
    return b


# ----------------------------------------------------------------- tempo
def _autocorr(env):
    e = env - env.mean()
    ac = signal.fftconvolve(e, e[::-1], mode="full")[len(e) - 1:]
    return ac / (ac[0] + 1e-12)


def estimate_tempo(env, min_bpm=70.0, max_bpm=180.0, prior_bpm=120.0, low=None):
    """BPM e periodo (in frame) dall'autocorrelazione degli attacchi.
    low: attacchi gravi (cassa, rullante), per decidere tra il tempo scelto e quello una
    volta e mezza più veloce (es. 116 BPM letti come 77, o una canzone con due tempi)."""
    ac = _autocorr(env)
    lags = np.arange(len(ac), dtype=float)

    def at(l):
        return np.interp(l, lags, ac, right=0.0)

    lo = int(np.floor(60.0 * FPS / max_bpm))
    hi = int(np.ceil(60.0 * FPS / min_bpm))
    # periodi a passi di un quarto di frame, non solo interi: un battito che cade a metà
    # tra due frame (es. 116 BPM = 44,5 frame) altrimenti perde metà del suo picco e può
    # vincere un tempo sbagliato che cade su un frame intero (77 BPM = 2/3 di 116)
    cand = np.arange(max(lo, 2), hi + 0.25, 0.25)
    score = at(cand) + 0.5 * at(2 * cand) + 0.25 * at(4 * cand)
    bpm = 60.0 * FPS / cand
    prior = np.exp(-0.5 * (np.log2(bpm / prior_bpm) / 1.0) ** 2)
    best = float(cand[np.argmax(np.maximum(score, 0) * prior)])
    # due terzi del tempo vero? Se gli attacchi gravi preferiscono il tempo una volta e
    # mezza più veloce e anche lì l'autocorrelazione è buona, si prende quello
    alt = best * 2.0 / 3.0
    if low is not None and alt >= max(lo, 2) - 1e-9:
        acl = _autocorr(low)
        lags_l = np.arange(len(acl), dtype=float)

        def sc(a, c):
            return (np.interp(c, a[0], a[1], right=0.0) + 0.5 * np.interp(2 * c, a[0], a[1], right=0.0)
                    + 0.25 * np.interp(4 * c, a[0], a[1], right=0.0))
        full_ = (lags, ac)
        low_ = (lags_l, acl)
        if sc(low_, alt) > sc(low_, best) and sc(full_, alt) >= 0.6 * sc(full_, best):
            best = alt
    # periodo preciso: interpolazione parabolica sul picco dell'autocorrelazione più
    # vicino al candidato scelto
    k = int(round(best))
    for _ in range(2):
        if 1 <= k < len(ac) - 1 and ac[k + 1] > ac[k] and ac[k + 1] >= ac[k - 1]:
            k += 1
        elif 2 <= k < len(ac) and ac[k - 1] > ac[k]:
            k -= 1
    if 1 <= k < len(ac) - 1:
        a, b, c = ac[k - 1], ac[k], ac[k + 1]
        den = a - 2 * b + c
        off = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
        period = k + float(np.clip(off, -0.5, 0.5))
    else:
        period = best
    return 60.0 * FPS / period, period


# ----------------------------------------------------------------- beat tracking
def track_beats(env, period, tightness=100.0):
    """Programmazione dinamica alla Ellis (2007)."""
    n = len(env)
    w = np.arange(-int(period), int(period) + 1)
    local = np.convolve(env, np.exp(-0.5 * (w * 32.0 / period) ** 2), "same")
    offs = np.arange(-int(round(2 * period)), -int(round(period / 2)) + 1)
    txcost = -tightness * np.log(-offs / period) ** 2
    cum = np.zeros(n)
    back = -np.ones(n, dtype=int)
    for t in range(n):
        idx = t + offs
        ok = idx >= 0
        if not ok.any():
            cum[t] = local[t]
            continue
        cand = cum[idx[ok]] + txcost[ok]
        j = int(np.argmax(cand))
        if cand[j] > 0:
            back[t] = idx[ok][j]
            cum[t] = local[t] + cand[j]
        else:
            cum[t] = local[t]
    tail = max(1, int(round(period)))
    b = n - tail + int(np.argmax(cum[n - tail:]))
    beats = [b]
    while back[b] >= 0:
        b = back[b]
        beats.append(b)
    beats = np.array(beats[::-1])
    # scarta i battiti iniziali nel silenzio
    strength = local[beats]
    thr = 0.1 * np.median(strength)
    first = int(np.argmax(strength > thr))
    return beats[first:]


def refine_beats(mono, sr, beat_times, search=0.035, min_rise_db=6.0):
    """Sposta ogni battito sull'attacco reale più vicino (risoluzione ~1 ms)."""
    hop = max(1, int(round(sr * 0.001)))
    win = max(hop, int(round(sr * 0.004)))
    k = 3                                                 # salita su 3 ms

    def rise_of(y, w):
        e = ndimage.uniform_filter1d(y * y, size=w)[::hop]
        le = 10.0 * np.log10(e + 1e-12)
        r = np.full_like(le, -np.inf)
        r[:-k] = le[k:] - le[:-k]
        return r

    mono = mono.astype(np.float64)
    hi = rise_of(np.diff(mono, prepend=0.0), win)          # attacchi brillanti (rullante, click)
    b, a = signal.butter(2, 200.0 / (sr / 2), "low")
    lo = rise_of(signal.lfilter(b, a, mono), 2 * win)      # cassa
    # la somma favorisce i colpi pieni (cassa/rullante) rispetto al solo hi-hat
    rise = 0.5 * (np.maximum(hi, -60) + np.maximum(lo, -60))
    step = hop / sr
    out = beat_times.copy()
    refined = np.zeros(len(beat_times), dtype=bool)
    sw = int(round(search / step))
    for i, t in enumerate(beat_times):
        c = int(round(t / step))
        a, b = max(0, c - sw), min(len(rise), c + sw + 1)
        if b - a < 3:
            continue
        seg = rise[a:b]
        dt = (np.arange(a, b) - c) * step
        weighted = seg - 6.0 * (dt / search) ** 2          # preferisce il più vicino
        j = int(np.argmax(weighted))
        if seg[j] >= min_rise_db:
            out[i] = (a + j + k / 2.0) * step
            refined[i] = True
    if refined.sum() >= 2 and not refined.all():
        idx = np.arange(len(out))
        ri = idx[refined]
        inside = (~refined) & (idx > ri[0]) & (idx < ri[-1])
        # i battiti senza attacco chiaro vengono interpolati dai vicini
        out[inside] = np.interp(idx[inside], ri, out[refined])
        # ai bordi (intro/finale nel silenzio) si mantiene il passo stimato
        before = idx < ri[0]
        after = idx > ri[-1]
        out[before] = beat_times[before] + (out[ri[0]] - beat_times[ri[0]])
        out[after] = beat_times[after] + (out[ri[-1]] - beat_times[ri[-1]])
    # sicurezza: tempi strettamente crescenti
    if len(out) > 2:
        med = np.median(np.diff(beat_times))
        bad = np.diff(out) < 0.5 * med
        if bad.any():
            for j in np.where(bad)[0] + 1:
                out[j] = beat_times[j]
                refined[j] = False
            out = np.maximum.accumulate(out)
    return out, refined


# ----------------------------------------------------------------- salti di fase
def fix_phase_jumps(beats, env, tol=0.12, min_run=4, min_shift=0.06):
    """Corregge i punti in cui il tracciamento "salta" su un'altra fase.

    Con ritmi sincopati (cassa in 3+3+2, levare forti) il tracciamento può
    agganciarsi per qualche battuta al contrattempo: nei punti di passaggio
    compaiono intervalli del ±25-50% che non esistono nel brano, e lo stretch
    li "correggerebbe" tagliando e ripetendo l'audio. Qui il brano viene diviso
    in tratti regolari; i tratti fuori fase vengono riportati tutti sulla stessa
    fase (quella con gli attacchi più forti) e i buchi tra un tratto e l'altro
    vengono riempiti con battiti equidistanti.

    beats: tempi (s) grezzi; env: inviluppo degli attacchi a FPS frame/s.
    """
    b = np.asarray(beats, dtype=float)
    n = len(b)
    if n < 4 * min_run:
        return b
    d = np.diff(b)
    P = ndimage.median_filter(d, size=min(17, len(d) | 1), mode="nearest")
    ok = np.abs(d / P - 1.0) <= tol
    runs, s = [], 0
    for i in range(n - 1):
        if not ok[i]:
            runs.append((s, i))
            s = i + 1
    runs.append((s, n - 1))
    runs = [r for r in runs if r[1] - r[0] + 1 >= min_run]
    if len(runs) < 2 and (not runs or (runs[0] == (0, n - 1))):
        return b

    def per(r):
        return float(np.median(np.diff(b[r[0]:r[1] + 1])))

    # fase di ogni tratto rispetto al primo, in frazioni di battito
    off = [0.0]
    for ra, rb in zip(runs, runs[1:]):
        pm = 0.5 * (per(ra) + per(rb))
        k = (b[rb[0]] - b[ra[1]]) / pm
        off.append(off[-1] + (k - np.round(k)))
    off = np.array(off)

    def wrap(v):
        return (v + 0.5) % 1.0 - 0.5

    def strength(times):
        f = np.round(np.asarray(times) * FPS).astype(int)
        f = f[(f >= 2) & (f < len(env) - 3)]
        if not len(f):
            return 0.0
        return float(np.mean([env[x - 2:x + 3].max() for x in f]))

    def build(phi):
        shifted = []
        for r, o in zip(runs, off):
            sh = wrap(phi - o)
            if abs(sh) < min_shift:
                sh = 0.0
            shifted.append(b[r[0]:r[1] + 1] + sh * per(r))
        out = [shifted[0]]
        for i in range(1, len(shifted)):
            a, c = shifted[i - 1], shifted[i]
            pm = 0.5 * (per(runs[i - 1]) + per(runs[i]))
            k = int(round((c[0] - a[-1]) / pm))
            if k > 1:                           # battiti equidistanti nel buco
                out.append(np.linspace(a[-1], c[0], k + 1)[1:-1])
            elif k < 1:                         # tratti sovrapposti: si toglie il primo battito
                c = c[1:]
            out.append(c)
        res = np.concatenate(out)
        # prima del primo e dopo l'ultimo tratto: si prosegue con lo stesso passo
        p0, p1 = per(runs[0]), per(runs[-1])
        head = res[0] - p0 * np.arange(1, int((res[0] - b[0]) / p0 + 0.5) + 1)[::-1]
        tail = res[-1] + p1 * np.arange(1, int((b[-1] - res[-1]) / p1 + 0.5) + 1)
        res = np.concatenate([head, res, tail])
        res = res[res >= 0]
        return np.maximum.accumulate(res)

    cands = sorted({round(float(o % 1.0), 3) for o in off})
    best = max(cands, key=lambda phi: strength(build(phi)))
    return build(best)


# ----------------------------------------------------------------- downbeat
def choose_downbeat(beat_frames, kick, logspec, bpb, first_bias=0.3):
    n = len(beat_frames)
    if n < 2 * bpb:
        return 0, 0.0, [0.0] * bpb

    def peak(env, f):
        return env[max(0, f - 2):f + 3].max()

    kick_v = np.array([peak(kick, f) for f in beat_frames])
    # cambio armonico/timbrico: spettro medio prima e dopo ogni battito
    change = np.zeros(n)
    for j in range(1, n - 1):
        a = logspec[beat_frames[j - 1]:beat_frames[j]].mean(axis=0)
        b = logspec[beat_frames[j]:beat_frames[j + 1]].mean(axis=0)
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        change[j] = 1.0 - (a @ b) / (na * nb + 1e-12)

    def phase_means(v):
        m = np.array([v[p::bpb].mean() for p in range(bpb)])
        return (m - m.mean()) / (m.std() + 1e-9)

    scores = phase_means(kick_v) + phase_means(change)
    scores[0] += first_bias
    order = np.argsort(scores)[::-1]
    conf = float(scores[order[0]] - scores[order[1]])
    return int(order[0]), conf, [float(s) for s in scores]


# ----------------------------------------------------------------- pipeline
def analyze(audio, sr, bpb=4, min_bpm=70.0, max_bpm=180.0,
            downbeat_phase=None, first_downbeat=None):
    mono = to_mono(audio)
    mono22 = resample(mono, sr, ANALYSIS_SR)
    full, kick, logspec = onset_envelopes(mono22)
    low = low_envelope(logspec)
    bpm, period = estimate_tempo(full, min_bpm, max_bpm, low=low)
    frames = track_beats(full, period)
    # tempo doppio? (es. hi-hat in ottavi a 92 BPM letti come 184):
    # se un battito sì e uno no è molto più debole, si dimezza
    if len(frames) > 16 and bpm / 2 >= min_bpm:
        def strength(env, fr):
            return np.array([env[max(0, f - 2):f + 3].max() for f in fr])
        s = strength(full, frames)
        even, odd = s[0::2].mean(), s[1::2].mean()
        if max(even, odd) > 1.5 * min(even, odd):
            frames = frames[0::2] if even >= odd else frames[1::2]
            bpm, period = bpm / 2, period * 2
    coarse = fix_phase_jumps(frames * HOP / ANALYSIS_SR, low)
    coarse = fix_half_beat(coarse, low)
    coarse = coarse[coarse < len(mono) / sr - 0.01]
    frames = np.round(coarse * ANALYSIS_SR / HOP).astype(int)
    beats, refined = refine_beats(mono, sr, coarse)
    # intro e finale con il tempo della musica, non quello prolungato dal tracciamento
    env = full / (np.percentile(full, 99) + 1e-9) + low / (np.percentile(low, 99) + 1e-9)
    fixed, idx = fix_edge_tempo(beats, env)
    if len(idx):
        drop = len(beats) - len(fixed)
        refined, frames = refined[drop:].copy(), frames[drop:]
        refined[idx] = False                     # restano sulla retta: i colpi lì sono pochi
        beats = fixed
        frames = np.round(beats * ANALYSIS_SR / HOP).astype(int)
    keep = beats < len(mono) / sr - 0.01
    beats, refined, frames = beats[keep], refined[keep], frames[keep]

    if first_downbeat is not None:
        phase = int(np.argmin(np.abs(beats - first_downbeat))) % bpb
        conf, scores = float("nan"), []
    elif downbeat_phase is not None:
        phase, conf, scores = int(downbeat_phase) % bpb, float("nan"), []
    else:
        phase, conf, scores = choose_downbeat(frames, kick, logspec, bpb)
    return Analysis(sr=sr, bpb=bpb, tempo_estimate=bpm, beats=beats,
                    beats_refined=refined, downbeat_phase=phase,
                    downbeat_confidence=conf, phase_scores=scores)


# ----------------------------------------------------------------- tempo di intro e finale
def music_period(env, t0, t1, period, fps=FPS):
    """Periodo del battito misurato sulla musica tra t0 e t1 (autocorrelazione degli
    attacchi a 1, 2 e 4 battiti, con precisione sotto il frame). → (periodo s, forza 0–1)."""
    a, z = int(t0 * fps), int(t1 * fps)
    e = np.asarray(env[a:z], float)
    if len(e) < 8 * period * fps:
        return None, 0.0
    e = e - e.mean()
    e0 = float(np.dot(e, e)) / len(e)
    if e0 <= 0:
        return None, 0.0
    best = (None, 0.0)
    for mult in (1, 2, 4):
        L = mult * period * fps
        lags = np.arange(int(L * 0.97), int(L * 1.03) + 2)
        lags = lags[lags < len(e) // 2]
        if len(lags) < 3:
            continue
        ac = np.array([np.dot(e[:-l], e[l:]) / (len(e) - l) for l in lags])
        j = int(np.argmax(ac))
        d = 0.0
        if 0 < j < len(ac) - 1:
            den = ac[j - 1] - 2 * ac[j] + ac[j + 1]
            d = 0.5 * (ac[j - 1] - ac[j + 1]) / den if den < 0 else 0.0
        r = float(ac[j] / e0)
        if r > best[1]:
            best = ((lags[j] + d) / fps / mult, r)
    return best


def fix_edge_tempo(beats, env, fps=FPS, sec=32, tol=0.0025, min_strength=0.4):
    """Intro e finale con pochi colpi chiari: lì il tracciamento prolunga la griglia con
    un tempo un po' diverso da quello del brano (es. 517 ms invece di 519,5: in 25 battiti
    la griglia arriva 80 ms in anticipo sui colpi). Si misura il tempo della musica a
    tratti di sec battiti; i tratti iniziali (o finali) in cui la griglia ha un tempo
    diverso da quello misurato vengono rifatti con il tempo misurato, partendo dal primo
    (o ultimo) tratto in cui griglia e musica sono d'accordo.
    → (battiti, indici rifatti)"""
    b = np.asarray(beats, float).copy()
    n = len(b)
    if n < 3 * sec:
        return b, np.zeros(0, int)
    starts = list(range(0, n - sec, sec))
    good = []
    for s in starts:
        p = float(np.median(np.diff(b[s:s + sec + 1])))
        per, r = music_period(env, b[s], b[s + sec], p, fps)
        good.append(per is None or r < min_strength or abs(p / per - 1) <= tol)
    if all(good) or not any(good):
        return b, np.zeros(0, int)
    e = ndimage.gaussian_filter1d(np.asarray(env, float), 1.0)
    tt = np.arange(len(e)) / fps

    def fits(x):                                  # quanto la griglia cade sugli attacchi
        return float(np.interp(x, tt, e, left=0, right=0).sum())

    def steady(x):                                # griglia prolungata: passo quasi costante
        d = np.diff(x)
        return len(d) >= 4 and float(np.mean(np.abs(d / np.median(d) - 1) < 0.005)) >= 0.8

    done = []
    first = good.index(True)                      # intro: dal primo tratto buono all'indietro
    if first > 0:
        f = starts[first]
        per, r = music_period(env, max(0.0, b[0]), b[f], float(np.median(np.diff(b[:f + 1]))), fps)
        idx = np.arange(f)
        if per is not None and r >= min_strength and steady(b[:f + 1]):
            nb = b[f] - per * (f - idx)
            if fits(nb) > 1.05 * fits(b[idx]):
                b[idx] = nb
                done.extend(idx.tolist())
    last = len(good) - 1 - good[::-1].index(True)  # finale: dall'ultimo tratto buono in avanti
    if last < len(good) - 1:
        f = starts[last] + sec
        per, r = music_period(env, b[f], b[-1], float(np.median(np.diff(b[f:]))), fps)
        idx = np.arange(f + 1, n)
        if per is not None and r >= min_strength and steady(b[f:]):
            nb = b[f] + per * (idx - f)
            if fits(nb) > 1.05 * fits(b[idx]):
                b[idx] = nb
                done.extend(idx.tolist())
    keep = b >= 0
    return b[keep], np.array([i for i in done if keep[i]], int) - int((~keep).sum())


# ----------------------------------------------------------------- curva di tempo
def smooth_beats(beats, anchors=None, half=6, iters=3):
    """Battiti su una curva di tempo liscia (griglia "fluida").

    Ogni battito trovato porta con sé un piccolo errore (pochi ms: il colpo del
    batterista non cade mai esattamente sul tempo, e la misura ha la sua risoluzione).
    In una griglia con un marcatore per battito quell'errore diventa uno sbalzo del
    tempo: con 5 ms su un battito da 500 ms il BPM salta dell'1 %, e un programma DJ
    in sync corregge il pitch a ogni battito. Qui ogni battito è rimesso sulla retta
    che passa per i battiti vicini (regressione locale pesata su ±half battiti, robusta:
    un battito sbagliato pesa poco), così restano solo le variazioni vere del tempo,
    quelle che durano qualche battuta.

    anchors: maschera dei battiti messi a mano, che restano esattamente dove sono e
    tirano la curva verso di sé.
    """
    b = np.asarray(beats, dtype=float)
    n = len(b)
    if n < 5:
        return b.copy()
    anc = np.zeros(n, bool) if anchors is None else np.asarray(anchors, bool)[:n]
    k = np.arange(n, dtype=float)
    offs = np.arange(-half, half + 1)
    tri = (1 - (np.abs(offs) / (half + 1)) ** 3) ** 3          # pesi tricubici
    robust = np.ones(n)
    out = b.copy()
    for _ in range(iters):
        for i in range(n):
            j = i + offs
            ok = (j >= 0) & (j < n)
            jj = j[ok]
            w = tri[ok] * robust[jj] * np.where(anc[jj], 1000.0, 1.0)
            sw = w.sum()
            if sw <= 1e-12:                                 # tutti scartati: pesi semplici
                w = tri[ok] * np.where(anc[jj], 1000.0, 1.0)
                sw = w.sum()
            x, y = k[jj] - i, b[jj]
            mx, my = (w * x).sum() / sw, (w * y).sum() / sw
            vx = (w * (x - mx) ** 2).sum()
            slope = (w * (x - mx) * (y - my)).sum() / vx if vx > 0 else 0.0
            out[i] = my - slope * mx                        # valore della retta in x = 0
        r = b - out
        s = 1.4826 * np.median(np.abs(r[~anc])) if (~anc).any() else 0.0
        s = max(s, 0.002)                                   # sotto 2 ms nessuno è "sbagliato"
        u = np.clip(r / (6 * s), -1, 1)
        robust = (1 - u ** 2) ** 2                          # pesi bisquadrati
    out[anc] = b[anc]
    # sempre in ordine e mai più vicini di 50 ms
    for i in range(1, n):
        if out[i] < out[i - 1] + 0.05:
            out[i] = out[i - 1] + 0.05
    return out


def smooth_beats_segments(beats, anchors=(), breaks=(), half=6):
    """smooth_beats a tratti: la curva non passa sopra un'interruzione (un battito da
    cui in poi l'utente ha spostato tutto con Maiusc), così lo scalino voluto resta netto.
    anchors e breaks sono indici di battito."""
    b = np.asarray(beats, dtype=float)
    n = len(b)
    anc = np.zeros(n, bool)
    for i in anchors:
        if 0 <= int(i) < n:
            anc[int(i)] = True
    cuts = sorted({0, n} | {int(i) for i in breaks if 0 < int(i) < n})
    out = b.copy()
    for a, z in zip(cuts[:-1], cuts[1:]):
        out[a:z] = smooth_beats(b[a:z], anc[a:z], half=half)
    for i in range(1, n):                       # in ordine anche tra un tratto e l'altro
        if out[i] < out[i - 1] + 0.05:
            out[i] = out[i - 1] + 0.05
    return out


# ----------------------------------------------------------------- controllo di coerenza
def check_beats(beats, refined, close=0.45, gap=1.6):
    """Controllo di coerenza dei battiti trovati: nessun battito impossibile.

    - due battiti più vicini di close × l'intervallo locale: uno dei due è un doppio, resta
      quello agganciato a un attacco (o, a parità, quello più in tempo con i vicini);
    - un buco più lungo di gap × l'intervallo locale: mancano dei battiti, si aggiungono
      a distanza regolare (non agganciati a un attacco).
    L'intervallo locale è la mediana dei 9 intervalli attorno.
    → (battiti, maschera agganciati, tolti, aggiunti)
    """
    b = np.asarray(beats, float).copy()
    r = np.asarray(refined, bool).copy()
    removed = added = 0
    if len(b) < 8:
        return b, r, 0, 0
    for _ in range(3):
        ibi = np.diff(b)
        loc = ndimage.median_filter(ibi, size=9, mode="nearest")
        bad = np.nonzero(ibi < close * loc)[0]
        if not len(bad):
            break
        drop = set()
        for i in bad:                                   # battiti i e i+1 troppo vicini
            if i in drop or i + 1 in drop:
                continue
            if r[i] != r[i + 1]:
                drop.add(i if not r[i] else i + 1)
                continue
            # quello più vicino alla posizione attesa tra il battito prima e quello dopo
            prev = b[i - 1] if i > 0 else b[i] - loc[i]
            nxt = b[i + 2] if i + 2 < len(b) else b[i + 1] + loc[i]
            mid = (prev + nxt) / 2
            drop.add(i if abs(b[i] - mid) > abs(b[i + 1] - mid) else i + 1)
        keep = np.ones(len(b), bool)
        keep[list(drop)] = False
        removed += len(drop)
        b, r = b[keep], r[keep]
    ibi = np.diff(b)
    loc = ndimage.median_filter(ibi, size=9, mode="nearest")
    nb, nr = [b[0]], [r[0]]
    for i, d in enumerate(ibi):
        if d > gap * loc[i]:
            k = int(round(d / loc[i]))
            for j in range(1, k):
                nb.append(b[i] + d * j / k)
                nr.append(False)
            added += k - 1
        nb.append(b[i + 1])
        nr.append(r[i + 1])
    return np.asarray(nb), np.asarray(nr, bool), removed, added
