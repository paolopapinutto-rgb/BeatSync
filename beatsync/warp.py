"""Mappa temporale (sorgente -> griglia fissa) e motori di time-stretch."""
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage, signal
from scipy.io import wavfile

from .audio_io import NO_WINDOW, find_tool


@dataclass
class WarpPlan:
    sr: int
    bpb: int
    mode: str
    bpm_raw_median: float
    bpm_raw_mean: float
    bpm_target: float
    bar_len: float                 # durata battuta di destinazione (s)
    src_anchor: np.ndarray         # campioni sorgente
    tgt_anchor: np.ndarray         # campioni in uscita (già con l'offset)
    out_len: int                   # lunghezza file in uscita (campioni)
    first_downbeat_out: int        # campione del primo "1" nel file in uscita
    intro: str                     # "pad" o "cut"
    bar_src_durations: np.ndarray  # secondi
    bar_stretch_pct: np.ndarray    # % per battuta (positivo = allungata)
    max_beat_stretch_pct: float
    flagged_bars: list = field(default_factory=list)
    drift_pct: float = 0.0
    warnings: list = field(default_factory=list)
    src_beats: np.ndarray = None       # campioni dei battiti rilevati (per il motore a tagli)
    steady_tempo: bool = False         # brano già a tempo fisso: battiti messi sulla retta
    base_plan: object = None           # se c'è un cambio di tempo globale: la griglia naturale
    tempo_ratio: float = 1.0           # durata uscita / durata con la griglia naturale
    keep_pitch: bool = True            # cambio di tempo: True = intonazione invariata
    sections: list = None              # più tempi: [{"bar", "bpm", "bar_len"}], None = uno solo
    bar_starts_out: np.ndarray = None  # inizio (s) di ogni battuta nel file in uscita


def _section_bar_starts(sec_list, starts_down, offset, T, Tk, out_end):
    """Inizi delle battute in uscita quando ci sono più tempi (None con un solo tempo)."""
    if sec_list is None:
        return None
    nb = int(round(offset / T))
    pre = [offset - k * T for k in range(nb, 0, -1)]
    b = list(pre) + list(starts_down + offset)
    while b[-1] + Tk[-1] < out_end + Tk[-1]:
        b.append(b[-1] + Tk[-1])
    return np.array(b)


def _bar_len_at(self, k):
    """Durata (s) della battuta k del file in uscita."""
    if not self.sections:
        return self.bar_len
    b = out_bar_starts(self)
    if 0 <= k < len(b) - 1:
        return float(b[k + 1] - b[k])
    return self.sections[-1]["bar_len"] if k >= 0 else self.sections[0]["bar_len"]


def _intro_is_silent(audio, sr, end_s, thresh_db=-50.0):
    n = int(end_s * sr)
    if n <= 0:
        return True
    seg = audio[:n]
    rms = np.sqrt(np.mean(seg ** 2) + 1e-20)
    return 20 * np.log10(rms) < thresh_db


def steady_tempo_fit(beats, refined, max_sigma_ms=15.0, min_inside=0.85,
                     drift_window=32, max_drift_ms=20.0):
    """Se il brano è già a tempo fisso (elettronica, brani suonati col click)
    restituisce la retta (periodo, inizio) che passa per i battiti, altrimenti None.

    I piccoli scarti tra battiti rilevati e griglia, in questi brani, sono solo
    errori di misura: correggerli significherebbe tagliare l'audio a ogni battito.

    Una deriva lenta in un tratto (es. verso la fine il tempo scivola di 30–50 ms)
    non è un errore di misura: lo scarto mediano su drift_window battiti consecutivi
    non deve superare max_drift_ms, altrimenti il brano non è a tempo fisso.
    """
    b = np.asarray(beats, dtype=float)
    k = np.arange(len(b))
    use = np.asarray(refined, dtype=bool)
    if use.sum() < 16:
        return None
    kk, t = k[use], b[use]
    a, c = np.polyfit(kk, t, 1)
    for _ in range(5):
        r = t - (a * kk + c)
        s = 1.4826 * np.median(np.abs(r))
        w = np.abs(r) < max(3 * s, 0.010)
        if w.sum() < 16:
            return None
        a, c = np.polyfit(kk[w], t[w], 1)
    r = t - (a * kk + c)
    sigma = 1.4826 * np.median(np.abs(r)) * 1000.0
    inside = np.mean(np.abs(r) < 0.025)
    if sigma > max_sigma_ms or inside < min_inside:
        return None
    # deriva a tratti: sui battiti affidabili (anche quelli scartati sopra come fuori
    # retta), solo finestre intere, così i bordi non falsano la mediana
    if len(r) >= drift_window:
        win = np.lib.stride_tricks.sliding_window_view(r, drift_window)
        if np.max(np.abs(np.median(win, axis=1))) * 1000.0 > max_drift_ms:
            return None
    # la stessa prova su tutti i battiti: se quelli affidabili sono pochi e tutti in un
    # tratto, la retta può andare bene lì e scostarsi di molto altrove
    r_all = b - (a * k + c)
    if len(r_all) >= drift_window:
        win = np.lib.stride_tricks.sliding_window_view(r_all, drift_window)
        if np.max(np.abs(np.median(win, axis=1))) * 1000.0 > max_drift_ms:
            return None
    return float(a), float(c)


def find_sections(bar_durs, bpb, min_bars=8, min_change=0.06, penalty=0.01):
    """Divide il brano in sezioni a tempo costante (cambi di tempo voluti).

    Segmentazione ottima del logaritmo del BPM di ogni battuta (programmazione
    dinamica, errore quadratico + penalità per sezione). Restituisce gli indici di
    battuta in cui comincia ogni sezione (il primo è sempre 0).
    """
    n = len(bar_durs)
    if n < 2 * min_bars:
        return [0]
    y = np.log(60.0 * bpb / np.asarray(bar_durs, float))
    med = ndimage.median_filter(y, size=5, mode="nearest")
    y = med + np.clip(y - med, -0.08, 0.08)         # battute sbagliate pesano poco
    c1 = np.concatenate([[0.0], np.cumsum(y)])
    c2 = np.concatenate([[0.0], np.cumsum(y * y)])

    def cost(i, j):                                  # errore della sezione [i, j)
        m = j - i
        sm = c1[j] - c1[i]
        return (c2[j] - c2[i]) - sm * sm / m

    best = np.full(n + 1, np.inf)
    back = np.zeros(n + 1, int)
    best[0] = 0.0
    for j in range(min_bars, n + 1):
        for i in range(0, j - min_bars + 1):
            if best[i] == np.inf or (i != 0 and i < min_bars):
                continue
            v = best[i] + cost(i, j) + penalty
            if v < best[j]:
                best[j], back[j] = v, i
    cuts, j = [], n
    while j > 0:
        cuts.append(back[j])
        j = back[j]
    starts = sorted(cuts)
    # unisce sezioni vicine con tempi quasi uguali
    merged = [starts[0]]
    for a, b in zip(starts, starts[1:] + [n]):
        if a == merged[-1]:
            continue
        prev_start = merged[-1]
        prev_end = a
        m1 = np.median(y[prev_start:prev_end])
        m2 = np.median(y[a:b])
        if abs(np.exp(m2 - m1) - 1.0) >= min_change:
            merged.append(a)
    return merged


def out_bar_starts(plan):
    """Inizio (s) di ogni battuta del file in uscita, dalla prima all'ultima."""
    if plan.bar_starts_out is not None:
        return np.asarray(plan.bar_starts_out, float)
    first = plan.first_downbeat_out / plan.sr
    k0 = -int(np.floor(first / plan.bar_len + 1e-9))
    n = int(np.ceil(plan.out_len / plan.sr / plan.bar_len)) + 1
    return first + np.arange(k0, k0 + n) * plan.bar_len


def out_beat_times(plan):
    """(tempi dei battiti nel file in uscita, True dove è un «1»)."""
    bars = out_bar_starts(plan)
    end = plan.out_len / plan.sr
    tt, dd = [], []
    for k in range(len(bars)):
        L = (bars[k + 1] - bars[k]) if k + 1 < len(bars) else plan.bar_len_at(k)
        for j in range(plan.bpb):
            t = bars[k] + j * L / plan.bpb
            if -1e-6 <= t < end:
                tt.append(max(0.0, t))
                dd.append(j == 0)
    return np.array(tt), np.array(dd, bool)


def build_plan(audio, sr, an, mode="bar", bpm=None, round_to=1.0,
               target="median", max_stretch=4.0, intro="auto", drift_warn=6.0,
               steady="auto", sections="auto"):
    bpb = an.bpb
    beats = an.beats
    steady_fit = None
    if steady in ("auto", True):
        refined = getattr(an, "beats_refined", np.ones(len(beats), bool))
        steady_fit = steady_tempo_fit(beats, refined)
        if steady_fit is not None:
            # tempo fisso: i battiti vengono messi esattamente sulla retta
            per, t0 = steady_fit
            beats = t0 + per * np.arange(len(beats))
    down = beats[an.first_down::bpb]
    if len(down) < 3:
        raise RuntimeError("Troppo poche battute rilevate per creare la griglia.")
    bar_durs = np.diff(down)
    bpm_med = 60.0 * bpb / np.median(bar_durs)
    bpm_mean = 60.0 * bpb / np.mean(bar_durs)
    raw = bpm_med if target == "median" else bpm_mean
    if bpm:
        bpm_t = float(bpm)
    elif round_to and round_to > 0:
        bpm_t = round(round(raw / round_to) * round_to, 4)
    else:
        bpm_t = raw
    T = 60.0 * bpb / bpm_t
    warnings = []

    # ---- più tempi nel brano (solo se il BPM non è forzato e il tempo non è fisso)
    sec_list = None
    Tk = np.full(len(bar_durs), T)                    # durata di destinazione di ogni battuta
    if sections in ("auto", True) and not bpm and steady_fit is None:
        starts = find_sections(bar_durs, bpb)
        if len(starts) > 1:
            sec_list = []
            for a, b in zip(starts, starts[1:] + [len(bar_durs)]):
                d = bar_durs[a:b]
                r = 60.0 * bpb / (np.median(d) if target == "median" else np.mean(d))
                bt = round(round(r / round_to) * round_to, 4) if round_to and round_to > 0 else r
                Tk[a:b] = 60.0 * bpb / bt
                sec_list.append({"bar": int(a), "bpm": float(bt), "bar_len": float(60.0 * bpb / bt)})
            T, bpm_t = sec_list[0]["bar_len"], sec_list[0]["bpm"]
            warnings.append("Più tempi nel brano: " + " → ".join(
                f"{x['bpm']:g} BPM (battuta {x['bar'] + 1})" for x in sec_list) +
                ". Ogni sezione viene messa a tempo fisso per conto suo.")
    starts_down = np.concatenate([[0.0], np.cumsum(Tk)])  # inizio di ogni «1» in uscita

    # ---- ancore: (tempo sorgente s, tempo griglia s) con il primo "1" a 0
    p = an.first_down
    if mode == "beat":
        rel = np.arange(len(beats)) - p
        src = beats.astype(float)
        k = np.floor_divide(rel, bpb)
        j = rel - k * bpb
        kk = np.clip(k, 0, len(Tk) - 1)
        base = np.where(k < 0, k * Tk[0], np.where(k < len(starts_down),
                                                  starts_down[np.clip(k, 0, len(starts_down) - 1)],
                                                  starts_down[-1] + (k - len(Tk)) * Tk[-1]))
        tgt = base + j * Tk[kk] / bpb
    else:
        src = down.astype(float)
        tgt = starts_down.copy()

    # estensione prima del primo e dopo l'ultimo ancoraggio
    total = len(audio) / sr
    r0 = (tgt[1] - tgt[0]) / (src[1] - src[0])
    r1 = (tgt[-1] - tgt[-2]) / (src[-1] - src[-2])
    head_s, head_t, tail_s, tail_t = [], [], [], []
    if src[0] > 1e-4:
        head_s, head_t = [0.0], [tgt[0] - src[0] * r0]
    else:
        src[0] = 0.0
    if total - src[-1] > 1e-4:
        tail_s, tail_t = [total], [tgt[-1] + (total - src[-1]) * r1]
    src = np.concatenate([head_s, src, tail_s])
    tgt = np.concatenate([head_t, tgt, tail_t])

    # ---- intro: tagliare o completare la battuta con silenzio
    first_src = down[0]
    if intro == "auto":
        # taglia se prima del primo "1" c'è solo silenzio, oppure un frammento più corto
        # di un quarto di battito (es. 15 ms di pre-attacco): completarlo con una
        # battuta intera aggiungerebbe quasi 2 secondi di silenzio all'inizio
        short = first_src < 0.25 * T / bpb
        intro = "cut" if (short or _intro_is_silent(audio, sr, first_src)) else "pad"
    if intro == "cut":
        offset = 0.0
        out_start = 0.0           # tutto ciò che è prima del primo "1" viene tolto
    else:
        lead = -tgt[0]
        nbars = int(np.ceil(lead / T - 1e-6)) if lead > 1e-6 else 0
        offset = nbars * T
        out_start = 0.0
    tgt = tgt + offset
    out_end = tgt[-1]
    out_len = int(round((out_end - out_start) * sr))

    # ---- statistiche
    stretch = (Tk / bar_durs - 1.0) * 100.0
    if mode == "beat":
        bd = np.diff(beats)
        beat_stretch = (np.median(Tk) / bpb / bd - 1.0) * 100.0
        max_beat = float(np.max(np.abs(beat_stretch)))
    else:
        max_beat = float(np.max(np.abs(stretch)))
    flagged = [int(i) for i in np.where(np.abs(stretch) > max_stretch)[0]]
    if flagged:
        warnings.append(
            f"{len(flagged)} battute oltre il limite di ±{max_stretch:.1f}%: "
            "probabile errore di rilevamento o cambio di tempo voluto. "
            "Controlla il grafico/report.")
    if np.any(np.abs(stretch) > 25):
        warnings.append("Alcune battute richiedono stretch >25%: forse il BPM "
                        "è stato rilevato doppio/metà. Prova --min-bpm/--max-bpm o --bpm.")
    # deriva del tempo: regressione lineare del BPM per battuta
    bar_bpm = 60.0 * bpb / bar_durs
    x = down[:-1]
    if len(x) >= 4:
        a, b = np.polyfit(x, bar_bpm, 1)
        start_bpm, end_bpm = b + a * x[0], b + a * x[-1]
        drift = (end_bpm - start_bpm) / bpm_t * 100.0
    else:
        drift = 0.0
    if abs(drift) > drift_warn and sec_list is None:
        warnings.append(
            f"Il tempo deriva del {drift:+.1f}% dall'inizio alla fine: con un solo "
            "BPM l'inizio e la fine verranno stirati molto. Valuta di dividere il brano.")

    return WarpPlan(
        sr=sr, bpb=bpb, mode=mode, bpm_raw_median=bpm_med, bpm_raw_mean=bpm_mean,
        bpm_target=bpm_t, bar_len=T,
        src_anchor=np.round(src * sr).astype(np.int64),
        tgt_anchor=np.round(tgt * sr).astype(np.int64),
        out_len=out_len, first_downbeat_out=int(round(offset * sr)), intro=intro,
        bar_src_durations=bar_durs, bar_stretch_pct=stretch,
        max_beat_stretch_pct=max_beat, flagged_bars=flagged, drift_pct=drift,
        warnings=warnings, src_beats=np.round(beats * sr).astype(np.int64),
        steady_tempo=steady_fit is not None, sections=sec_list,
        bar_starts_out=_section_bar_starts(sec_list, starts_down, offset, T, Tk, out_end))


# ======================================================================= WSOLA
def wsola(audio, sr, plan, frame_ms=23.0, tol_frac=0.25, pull=3.0):
    """WSOLA con rapporto variabile guidato dalla mappa delle ancore.

    Per rapporti vicini a 1 copia quasi sempre segmenti continui dell'originale,
    quindi gli attacchi della batteria restano puliti.
    """
    N = int(2 ** round(np.log2(frame_ms / 1000.0 * sr)))
    Hs = N // 2
    tol = int(N * tol_frac)
    win = signal.windows.hann(N, sym=False).astype(np.float32)
    ch = audio.shape[1]
    pad = N + tol + 8
    x = np.zeros((len(audio) + 2 * pad, ch), np.float32)
    x[pad:pad + len(audio)] = audio
    mono = x.mean(axis=1)
    csum = np.concatenate([[0.0], np.cumsum(mono.astype(np.float64) ** 2)])

    src_a = plan.src_anchor.astype(float)
    tgt_a = plan.tgt_anchor.astype(float)

    def src_of(t):
        # estrapolazione lineare fuori dalle ancore
        if t <= tgt_a[0]:
            r = (src_a[1] - src_a[0]) / (tgt_a[1] - tgt_a[0])
            return src_a[0] + (t - tgt_a[0]) * r
        if t >= tgt_a[-1]:
            r = (src_a[-1] - src_a[-2]) / (tgt_a[-1] - tgt_a[-2])
            return src_a[-1] + (t - tgt_a[-1]) * r
        return np.interp(t, tgt_a, src_a)

    L = plan.out_len
    out = np.zeros((L + 4 * N, ch), np.float32)
    wsum = np.zeros(L + 4 * N, np.float32)
    lo_valid, hi_valid = 0, len(x) - N - 1
    prev = None
    for k in range(-1, L // Hs + 2):
        t_out = k * Hs                       # inizio frame in uscita
        desired = int(round(src_of(t_out + N / 2) - N / 2)) + pad
        desired = min(max(desired, lo_valid + tol), hi_valid - tol)
        if prev is None:
            start = desired
        else:
            nat = prev + Hs
            nat = min(max(nat, lo_valid), hi_valid)
            if abs(nat - desired) <= 1:
                start = nat
            else:
                tmpl = mono[nat:nat + N]
                seg = mono[desired - tol:desired + tol + N]
                xc = signal.fftconvolve(seg, tmpl[::-1], mode="valid")
                s0 = desired - tol
                e = csum[s0 + N:s0 + N + len(xc)] - csum[s0:s0 + len(xc)]
                xc = xc / (np.sqrt(e * np.dot(tmpl, tmpl)) + 1e-9)
                # penalità per la distanza dalla posizione ideale: evita che
                # l'uscita "trascini" in ritardo/anticipo rispetto alla griglia
                off = (np.arange(len(xc)) - tol) / tol
                start = s0 + int(np.argmax(xc - pull * off ** 2))
        o = t_out + N
        out[o:o + N] += x[start:start + N] * win[:, None]
        wsum[o:o + N] += win
        prev = start
    out = out[N:N + L]
    wsum = wsum[N:N + L]
    out /= np.maximum(wsum, 1e-3)[:, None]
    return out


# ============================================================ motore "trasparente"
def _onset_mask(mono, sr, rise_db=6.0):
    """Vero dove nei 3 ms successivi l'energia sale di almeno rise_db (un attacco).
    Risoluzione 1 ms; serve a non tagliare né ripetere un colpo."""
    hop = max(1, int(round(sr * 0.001)))
    w = max(hop, int(round(sr * 0.003)))
    hp = np.diff(mono, prepend=mono[:1])
    e = ndimage.uniform_filter1d(hp * hp, size=w)[::hop]
    e2 = ndimage.uniform_filter1d(mono * mono, size=4 * w)[::hop]
    le = 10 * np.log10(e + 1e-12)
    le2 = 10 * np.log10(e2 + 1e-12)
    k = 3
    r = np.zeros(len(le))
    r[:-k] = np.maximum(le[k:] - le[:-k], le2[k:] - le2[:-k])
    loud = le2 > 10 * np.log10(np.mean(mono ** 2) + 1e-12) - 30   # ignora il silenzio
    return (r >= rise_db) & loud, hop


def splice(audio, sr, plan, xfade_ms=10.0, flex_ms=6.0, min_ms=3.0, off_penalty=1.0,
           defer_ms=12.0, max_artifact_db=-12.0, anchor_ms=4.0):
    """Stretch "a tagli": copia l'audio originale campione per campione e corregge
    il tempo con un piccolo taglio (o ripetizione) posto nella coda del suono prima
    del colpo successivo, con crossfade nel punto in cui l'onda combacia.

    - si interviene solo quando lo scarto dalla griglia supera min_ms: gli scarti
      più piccoli sono errori di misura, e inseguirli vorrebbe dire tagliare a ogni
      battito;
    - la lunghezza del taglio può discostarsi di ±flex_ms da quella ideale, per
      trovare il punto in cui le due forme d'onda combaciano davvero (bassi e pad
      compresi); il resto viene recuperato al taglio successivo;
    - il tratto saltato o ripetuto non deve contenere attacchi (niente colpi
      doppi o mancanti);
    - se il punto migliore si sentirebbe (oltre max_artifact_db) e lo scarto è
      ancora sotto defer_ms, il taglio viene rimandato al battito dopo.
    """
    x = np.asarray(audio, dtype=np.float32)
    n_src, ch = x.shape
    mono = x.mean(axis=1).astype(np.float64)
    F = max(16, int(xfade_ms / 1000 * sr))
    E = max(1, int(flex_ms / 1000 * sr))
    thr = max(1, int(min_ms / 1000 * sr))
    hard = max(thr + 1, int(defer_ms / 1000 * sr))
    q_ok = 10 ** (max_artifact_db / 10)
    src_a = plan.src_anchor.astype(float)
    tgt_a = plan.tgt_anchor.astype(float)
    onset, ohop = _onset_mask(mono, sr)

    def shift_at(p):                      # spostamento desiderato (uscita - sorgente)
        return float(np.interp(p, src_a, tgt_a)) - p

    beats = plan.src_beats if plan.src_beats is not None else plan.src_anchor
    beats = np.asarray(beats, dtype=np.int64)
    beats = beats[(beats > 0) & (beats < n_src)]
    first = int(beats[0]) if len(beats) else 0
    S = int(round(shift_at(first)))       # l'intro viene solo spostata, non stirata

    def movsum(v):                        # somma mobile su F campioni
        c = np.concatenate(([0.0], np.cumsum(v)))
        return c[F:] - c[:-F]

    rms_all = np.sqrt(np.mean(mono ** 2)) + 1e-9
    fade_out = np.cos(np.linspace(0, np.pi / 2, F)) ** 2
    fade_in = 1.0 - fade_out
    step = max(1, int(round(sr / 22050)) * 2)      # ricerca grossolana, poi fine
    splices = []                          # (p, lag): in p si salta a p+lag
    quality = []
    cur = 0 if S >= 0 else -S             # posizione sorgente da cui si legge
    anchors = set(int(a) for a in plan.src_anchor)
    anc_tol = max(1, int(anchor_ms / 1000 * sr))

    def search(b0, b1, need, cur, Ej, fine):
        """Miglior punto di taglio tra b0 e b1 per correggere `need` campioni.
        Restituisce (p, lag, qualità, cade_su_un_attacco) oppure None."""
        I = b1 - b0
        span = abs(need) + Ej + F
        lo = max(b0 + int(0.30 * I), cur + span + 1)
        hi = b1 - int(0.04 * I) - span - 1
        if hi - lo < F:
            return None
        # posizioni in cui il tratto saltato/ripetuto conterrebbe un attacco
        oi0, oi1 = (lo - span) // ohop, (hi + span) // ohop + 2
        om = onset[max(0, oi0):max(0, oi1)].astype(float)
        if len(om):
            om = ndimage.maximum_filter1d(om, size=2 * (span // ohop) + 3)
        lag0 = -need                                  # need>0: allungare → ripetere (lag<0)
        prod_base = mono[lo:hi + F]
        e1 = movsum(prod_base ** 2)[: hi - lo]
        idx = np.arange(hi - lo)
        oidx = np.clip((lo + idx) // ohop - max(0, oi0), 0, max(0, len(om) - 1))
        bad = om[oidx] > 0 if len(om) else np.zeros(hi - lo, bool)

        def score_lag(lag):
            a0, a1 = lo + lag, hi + F + lag
            if a0 < 0 or a1 > n_src or (lag < 0 and lo + lag < cur):
                return None
            other = mono[a0:a1]
            dot = movsum(prod_base * other)[: hi - lo]
            e2 = movsum(other ** 2)[: hi - lo]
            # energia dell'errore introdotto dal crossfade (differenza tra le due
            # forme d'onda), relativa al volume medio del brano: più è bassa, meno si sente
            diff = np.maximum(e1 + e2 - 2 * dot, 0) / (F * rms_all ** 2)
            sc = -diff - off_penalty * q_ok * abs(lag - lag0) / max(1, E) - 10.0 * bad
            k = int(np.argmax(sc))
            return sc[k], lo + k, lag, diff[k], bool(bad[k])

        st = 1 if fine else step
        best = None
        for off in range(-Ej, Ej + 1, st):
            r = score_lag(lag0 + off)
            if r and (best is None or r[0] > best[0]):
                best = r
        if best is not None and st > 1:                   # rifinitura al campione
            c = best[2]
            for lag in range(c - st + 1, c + st):
                if lag != c and abs(lag - lag0) <= Ej:
                    r = score_lag(lag)
                    if r and r[0] > best[0]:
                        best = r
        if best is None or best[2] == 0:
            return None
        return best[1], best[2], best[3], best[4]

    for j in range(len(beats) - 1):
        b0, b1 = int(beats[j]), int(beats[j + 1])
        need = int(round(shift_at(b1))) - S          # quanto manca al prossimo colpo
        at_anchor = b1 in anchors                    # prima di un «1» (modalità battuta)
        if abs(need) < thr:
            continue
        r = search(b0, b1, need, cur, E, False)
        ok = r is not None and r[2] <= q_ok and not r[3]
        if r is not None and (ok or (abs(need) >= hard and not at_anchor)):
            p, lag, q, _ = r
            splices.append((p, lag))
            quality.append(q)
            S -= lag
            cur = p + lag + F
            need += lag
        if at_anchor and abs(need) >= anc_tol:
            # sugli «1» la precisione conta di più: un secondo taglio piccolo, entro
            # ±1 ms circa da quello ideale, per arrivare puntuali
            r = search(b0, b1, need, cur, max(2, E // 6), True)
            if r is not None:
                p, lag, q, _ = r
                splices.append((p, lag))
                quality.append(q)
                S -= lag
                cur = p + lag + F

    # ---- assemblaggio
    out = np.zeros((plan.out_len, ch), np.float32)
    S0 = int(round(shift_at(first)))
    o = max(0, S0)                        # posizione in uscita
    pos = max(0, -S0)                     # posizione in sorgente
    for p, lag in splices:
        if p <= pos:
            continue
        seg = x[pos:p]
        m = min(len(seg), plan.out_len - o)
        out[o:o + m] = seg[:m]
        o += m
        if o >= plan.out_len:
            break
        a = x[p:p + F]
        b = x[p + lag:p + lag + F]
        L = min(len(a), len(b), plan.out_len - o)
        out[o:o + L] = a[:L] * fade_out[:L, None] + b[:L] * fade_in[:L, None]
        o += L
        pos = p + lag + F
    if o < plan.out_len and pos < n_src:
        seg = x[pos:]
        m = min(len(seg), plan.out_len - o)
        out[o:o + m] = seg[:m]
    splice.last_stats = {"tagli": len(splices),
                         "artefatto_medio_db": float(10 * np.log10(np.mean(quality) + 1e-12)) if quality else -120.0,
                         "artefatto_max_db": float(10 * np.log10(np.max(quality) + 1e-12)) if quality else -120.0,
                         "campioni_modificati_pct": 100.0 * len(splices) * F / max(1, plan.out_len)}
    return out


# ================================================================== Rubber Band
def rubberband_available():
    return find_tool("rubberband") is not None


def rubberband(audio, sr, plan):
    """Usa la CLI di Rubber Band (qualità migliore) con la stessa mappa."""
    exe = find_tool("rubberband")
    help_txt = subprocess.run([exe, "--help"], capture_output=True, text=True, **NO_WINDOW)
    help_txt = help_txt.stdout + help_txt.stderr
    engine = ["--fine"] if "--fine" in help_txt else ["-c", "6"]

    src_a, tgt_a = plan.src_anchor, plan.tgt_anchor
    # la parte di uscita che corrisponde a sorgente >= 0
    t0 = int(np.interp(0, src_a, tgt_a))
    seg_start_src = 0
    if t0 < 0:                       # intro tagliata: si parte dal sorgente che va a 0
        seg_start_src = int(round(np.interp(0, tgt_a, src_a)))
        t0 = 0
    seg = audio[seg_start_src:]
    keep = (src_a >= seg_start_src) & (tgt_a >= t0)
    s_rel = src_a[keep] - seg_start_src
    t_rel = tgt_a[keep] - t0
    total_tgt = plan.out_len - t0

    tmpdir = tempfile.mkdtemp()
    try:
        fin = os.path.join(tmpdir, "in.wav")
        fout = os.path.join(tmpdir, "out.wav")
        fmap = os.path.join(tmpdir, "map.txt")
        wavfile.write(fin, sr, seg.astype(np.float32))
        with open(fmap, "w") as f:
            for s, t in zip(s_rel, t_rel):
                if 0 < s < len(seg):
                    f.write(f"{int(s)} {int(t)}\n")
        cmd = [exe, "-q", *engine, "--timemap", fmap,
               "-D", f"{total_tgt / sr:.6f}", fin, fout]
        subprocess.run(cmd, check=True, capture_output=True, **NO_WINDOW)
        _, y = wavfile.read(fout)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if y.ndim == 1:
        y = y[:, None]
    y = y.astype(np.float32)
    out = np.zeros((plan.out_len, audio.shape[1]), np.float32)
    n = min(len(y), plan.out_len - t0)
    out[t0:t0 + n] = y[:n]
    return out


def resolve_engine(engine):
    """auto = trasparente (qualità identica all'originale, il più veloce)."""
    if engine == "rubberband":
        return "rubberband" if rubberband_available() else "splice"
    if engine == "wsola":
        return "wsola"
    return "splice"


def render(audio, sr, plan, engine="auto"):
    """Restituisce (audio, motore usato), con micro dissolvenza se l'intro è tagliata."""
    y, used = _render(audio, sr, plan, engine)
    if plan.intro == "cut" and len(y):
        n = min(len(y), int(0.003 * sr))           # 3 ms: evita il "clic" iniziale
        y[:n] *= np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
    return y, used


# ============================================================ ricampionamento
VARISPEED_MAX = 0.003      # ±0,3% = ±5 centesimi di semitono: non si sente
# brani già a tempo fisso: fino a ±1% (±17 centesimi, in pratica 5–7 per i brani
# arrotondati al BPM intero) si ricampiona invece di cucire. Le cuciture a ogni battuta
# su un brano denso si sentono come una leggera distorsione; il ricampionamento no.
STEADY_RESAMPLE_MAX = 0.01


def linear_ratio(plan):
    """Rapporto uscita/sorgente se la mappa è una retta (tempo già fisso), altrimenti None."""
    if not getattr(plan, "steady_tempo", False):
        return None
    s, t = plan.src_anchor.astype(float), plan.tgt_anchor.astype(float)
    if len(s) < 2 or s[-1] <= s[0]:
        return None
    return (t[-1] - t[0]) / (s[-1] - s[0])


def varispeed(audio, sr, plan):
    """Per i brani già a tempo fisso: un unico ricampionamento di tutto il brano.
    Nessun taglio, nessun crossfade; l'intonazione cambia di pochi centesimi al massimo."""
    from fractions import Fraction
    r = linear_ratio(plan)
    s, t = plan.src_anchor.astype(float), plan.tgt_anchor.astype(float)
    off = int(round(t[0] - r * s[0]))
    fr = Fraction(r).limit_denominator(6000)
    x = np.asarray(audio, dtype=np.float32)
    if fr.numerator == fr.denominator:
        y = x
    else:
        y = signal.resample_poly(x, fr.numerator, fr.denominator, axis=0,
                                 window=("kaiser", 10.0)).astype(np.float32)
    out = np.zeros((plan.out_len, x.shape[1]), np.float32)
    if off >= 0:
        n = max(0, min(len(y), plan.out_len - off))
        out[off:off + n] = y[:n]
    else:
        n = max(0, min(len(y) + off, plan.out_len))
        out[:n] = y[-off:-off + n]
    return out


# brani a tempo variabile: ricampionamento a velocità variabile (niente tagli) se la
# velocità locale resta entro ±3% (al massimo mezzo semitono, di solito pochi centesimi)
VARIABLE_RESAMPLE_MAX = 0.03
_SINC_TAPS = 64                 # punti del filtro di interpolazione (32 per lato)
_SINC_PHASES = 8192             # fasi pre-calcolate (errore di fase sotto −85 dB)
_sinc_table = {}


def _sinc_bank(cutoff):
    key = round(cutoff, 4)
    if key not in _sinc_table:
        K = _SINC_TAPS // 2
        frac = np.arange(_SINC_PHASES + 1)[:, None] / _SINC_PHASES
        k = np.arange(-K + 1, K + 1)[None, :] - frac          # distanza dal punto
        win = np.kaiser(2 * K + 1, 9.0)
        wx = np.interp(k, np.arange(-K, K + 1), win)
        h = cutoff * np.sinc(cutoff * k) * wx
        h /= h.sum(axis=1, keepdims=True)                     # guadagno unitario in continua
        _sinc_table[key] = h.astype(np.float32)
    return _sinc_table[key]


VARIABLE_SMOOTH = 0.1          # morbidezza della curva di velocità (spline, in secondi)
VARIABLE_OUTLIER_S = 0.003     # oltre 3 ms dalla curva un «1» isolato pesa sempre meno


def source_map(plan):
    """Posizione nella sorgente (in campioni, frazionaria) di ogni campione d'uscita.

    Curva morbida che passa per gli «1» del piano. È "robusta": un «1» isolato fuori
    posto (tipicamente un fill di batteria che anticipa, rilevato in anticipo di 20–30 ms)
    non viene inseguito, perché farebbe ondeggiare l'intonazione per due battute;
    i cambi di tempo veri, che durano più battute, vengono seguiti."""
    from scipy.interpolate import make_smoothing_spline
    sr = float(plan.sr)
    s = plan.src_anchor.astype(float) / sr
    t = plan.tgt_anchor.astype(float) / sr
    keep = np.concatenate(([True], (np.diff(t) > 0) & (np.diff(s) > 0)))
    s, t = s[keep], t[keep]
    if len(t) >= 5:
        w = np.ones_like(t)
        for _ in range(6):                       # pesi di Huber: via gli «1» isolati fuori posto
            f = make_smoothing_spline(t, s, w=w, lam=VARIABLE_SMOOTH)
            r = np.abs(f(t) - s)
            w = np.minimum(1.0, VARIABLE_OUTLIER_S / np.maximum(r, 1e-9)) ** 2
    else:
        from scipy.interpolate import PchipInterpolator
        f = PchipInterpolator(t, s)
    n = np.arange(plan.out_len, dtype=float) / sr
    pos = np.empty_like(n)
    inside = (n >= t[0]) & (n <= t[-1])
    pos[inside] = f(n[inside])
    # prima del primo «1» e dopo l'ultimo: stessa velocità del tratto vicino
    d = f.derivative()
    r0, r1 = float(d(t[0])), float(d(t[-1]))
    pre, post = n < t[0], n > t[-1]
    pos[pre] = f(t[0]) + (n[pre] - t[0]) * r0
    pos[post] = f(t[-1]) + (n[post] - t[-1]) * r1
    return pos * sr


def variable_ratio_range(plan, pos=None):
    """Scarto massimo di velocità (frazione) del ricampionamento variabile."""
    if pos is None:
        pos = source_map(plan)
    h = max(1, plan.sr // 100)
    d = np.diff(pos[::h]) / h
    return float(np.max(np.abs(d - 1.0))) if len(d) else 0.0


def varispeed_variable(audio, sr, plan, chunk=1 << 16, pos=None):
    """Ricampionamento a velocità variabile: come un giradischi il cui pitch si regola
    da solo battuta per battuta. Nessun taglio né crossfade; gli «1» cadono esattamente
    in griglia; l'intonazione segue la velocità (pochi centesimi di semitono)."""
    x = np.asarray(audio, dtype=np.float32)
    n_src, ch = x.shape
    if pos is None:
        pos = source_map(plan)
    d = np.gradient(pos)
    cutoff = 0.97 / max(1.0, float(np.max(d)))            # anti-aliasing se si accelera
    bank = _sinc_bank(cutoff)
    K = _SINC_TAPS // 2
    pad = K + 2
    xp = np.zeros((n_src + 2 * pad, ch), np.float32)
    xp[pad:pad + n_src] = x
    offs = np.arange(-K + 1, K + 1)
    out = np.zeros((plan.out_len, ch), np.float32)
    for a in range(0, plan.out_len, chunk):
        p = pos[a:a + chunk]
        ok = (p > -K) & (p < n_src + K)
        if not ok.any():
            continue
        i0 = np.floor(p[ok]).astype(np.int64)
        fr = p[ok] - i0
        ph = fr * _SINC_PHASES
        pi = ph.astype(np.int64)
        w = (ph - pi).astype(np.float32)[:, None]
        h = bank[pi] * (1 - w) + bank[pi + 1] * w          # (n, taps)
        idx = np.clip(i0[:, None] + offs[None, :] + pad, 0, len(xp) - 1)
        seg = np.zeros((len(p), ch), np.float32)
        for c in range(ch):
            seg[ok, c] = np.einsum("ij,ij->i", h, xp[idx, c])
        out[a:a + len(p)] = seg
    return out


def with_tempo_change(plan, bpm, keep_pitch=True):
    """Piano con un BPM finale diverso da quello naturale del brano.

    La griglia viene prima sistemata al BPM naturale (pochi tagli o nessuno), poi
    tutto il brano cambia velocità in modo uniforme: come un giradischi
    (keep_pitch=False, l'intonazione sale o scende) oppure mantenendo l'intonazione.
    """
    import dataclasses
    if not bpm or abs(plan.bpm_target / float(bpm) - 1.0) <= VARISPEED_MAX:
        return plan
    r = plan.bpm_target / float(bpm)
    pct = (float(bpm) / plan.bpm_target - 1.0) * 100.0
    how = "intonazione invariata" if keep_pitch else "come un giradischi, cambia anche l'intonazione"
    return dataclasses.replace(
        plan, bpm_target=float(bpm), bar_len=plan.bar_len * r,
        tgt_anchor=np.round(plan.tgt_anchor * r).astype(np.int64),
        out_len=int(round(plan.out_len * r)),
        first_downbeat_out=int(round(plan.first_downbeat_out * r)),
        sections=(None if not plan.sections else
                  [dict(x, bpm=x["bpm"] / r, bar_len=x["bar_len"] * r) for x in plan.sections]),
        bar_starts_out=(None if plan.bar_starts_out is None else plan.bar_starts_out * r),
        warnings=plan.warnings + [f"Cambio di tempo da {plan.bpm_target:g} a {float(bpm):g} BPM "
                                  f"({pct:+.1f}%, {how})."],
        base_plan=plan, tempo_ratio=r, keep_pitch=bool(keep_pitch))


def change_tempo(y, sr, ratio, keep_pitch, out_len):
    """Allunga (ratio>1) o accorcia tutto l'audio in modo uniforme."""
    from fractions import Fraction
    from types import SimpleNamespace
    n = len(y)
    if keep_pitch:
        fake = SimpleNamespace(src_anchor=np.array([0, n], np.int64),
                               tgt_anchor=np.array([0, out_len], np.int64), out_len=out_len)
        if rubberband_available():
            try:
                return rubberband(y, sr, fake), "Rubber Band"
            except Exception:  # noqa: BLE001
                pass
        return wsola(y, sr, fake), "WSOLA"
    fr = Fraction(ratio).limit_denominator(2000)
    z = signal.resample_poly(y, fr.numerator, fr.denominator, axis=0,
                             window=("kaiser", 10.0)).astype(np.float32)
    out = np.zeros((out_len, y.shape[1]), np.float32)
    m = min(out_len, len(z))
    out[:m] = z[:m]
    return out, "giradischi"


def _render(audio, sr, plan, engine="auto"):
    if getattr(plan, "base_plan", None) is not None:
        y, used = _render_plain(audio, sr, plan.base_plan, engine)
        y, how = change_tempo(y, sr, plan.tempo_ratio, plan.keep_pitch, plan.out_len)
        return y, f"{used} + cambio di tempo ({how})"
    return _render_plain(audio, sr, plan, engine)


def _render_plain(audio, sr, plan, engine="auto"):
    """Restituisce (audio, motore usato). Se Rubber Band fallisce usa il trasparente."""
    if engine in ("auto", "splice", None):
        r = linear_ratio(plan)
        if r is not None and abs(r - 1.0) <= STEADY_RESAMPLE_MAX:
            return varispeed(audio, sr, plan), "splice (ricampionamento: brano già a tempo fisso)"
        if r is None and len(plan.src_anchor) >= 2:
            # tempo variabile ma di poco: ricampionamento a velocità variabile, niente tagli
            pos = source_map(plan)
            if variable_ratio_range(plan, pos) <= VARIABLE_RESAMPLE_MAX:
                return (varispeed_variable(audio, sr, plan, pos=pos),
                        "splice (ricampionamento a velocità variabile)")
    if resolve_engine(engine) == "rubberband":
        try:
            return rubberband(audio, sr, plan), "rubberband"
        except Exception as e:  # noqa: BLE001
            detail = ""
            if isinstance(e, subprocess.CalledProcessError) and e.stderr:
                detail = e.stderr.decode("utf-8", "replace").strip().splitlines()[-1:]
                detail = (": " + detail[0]) if detail else ""
            return splice(audio, sr, plan), f"splice (Rubber Band non riuscito{detail})"
    if resolve_engine(engine) == "wsola":
        return wsola(audio, sr, plan), "wsola"
    return splice(audio, sr, plan), "splice"


WarpPlan.bar_len_at = _bar_len_at
