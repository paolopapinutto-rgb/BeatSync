"""Logica dell'applicazione, indipendente dall'interfaccia grafica.

Un `Track` contiene il brano, la sua analisi, le impostazioni e le correzioni
manuali. L'interfaccia chiama solo questi metodi.
"""
import copy
import os
import shutil
import time
from dataclasses import dataclass, asdict, fields

import numpy as np

from . import djgrid, serato_tags, traktor_nml, effects, memoria
from . import key as keymod
from .analysis import Analysis, analyze, smooth_beats_segments
from .audio_io import OUT_FORMATS, convert_with_tags, load_audio, read_cover, read_tags
from .report import make_report, save_plot, save_report
from .warp import (VARISPEED_MAX, build_plan, out_bar_starts, out_beat_times, render,
                   resolve_engine, with_tempo_change)
from .wavtags import write_wav

DEFAULT_MIN_BPM = 70.0
DEFAULT_MAX_BPM = 180.0


@dataclass
class Settings:
    mode: str = "bar"            # "bar" | "beat"
    bpb: int = 4
    bpm: float = 0.0             # 0 = automatico
    round_to: float = 1.0        # 0 = nessun arrotondamento
    target: str = "median"       # "median" | "mean"
    max_stretch: float = 4.0
    intro: str = "auto"          # "auto" | "pad" | "cut"
    engine: str = "auto"         # "auto" | "wsola" | "rubberband"
    bits: int = 24
    markers: bool = True
    click_copy: bool = False
    report: bool = True
    dj_grid: bool = True         # griglia e cue per Serato (nel file, tutti i formati) e Rekordbox (xml)
    engine_dj: bool = False      # BETA: griglia scritta nel database di Engine DJ (spenta)
    keep_pitch: bool = True      # BPM forzato lontano dal naturale: intonazione invariata
    out_format: str = "wav"      # "wav" | "aiff" | "flac" | "mp3"
    sections: bool = True        # rileva i cambi di tempo voluti (più sezioni)
    ai_downbeat: bool = False    # l'«1» lo sceglie l'AI (facoltativo, spento di default)
    ai_beats: bool = True        # griglia dell'AI (se c'è il modello); spento: analisi classica
    min_bpm: float = DEFAULT_MIN_BPM
    max_bpm: float = DEFAULT_MAX_BPM
    fx_enabled: bool = False     # interruttore generale degli effetti
    fx_width_on: bool = True     # ampiezza stereo attiva
    fx_width: float = 1.3        # 1.0 = originale
    fx_warmth_on: bool = True    # calore attivo
    fx_warmth: float = 0.4       # 0..1
    fx_eq_on: bool = False       # equalizzazione attiva
    fx_eq: tuple = (0.0, 0.0, 0.0, 0.0, 0.0)   # dB per banda (80, 250, 1k, 3,5k, 10k Hz)
    fx_comp_on: bool = False     # compressore leggero attivo
    fx_comp: float = 0.3         # 0..1 quantità di compressione
    normalize: bool = False      # volume finale (anche senza effetti)
    norm_mode: str = "lufs"      # "lufs" = volume percepito uguale, "peak" = picco a −0,3 dB
    lufs_target: float = -14.0   # obiettivo in LUFS (il picco resta sotto −0,3 dB)
    elastic: bool = False        # solo griglia elastica: audio originale, griglia sui battiti
    elastic_beats: bool = False  # griglia elastica: un marcatore per battito (no: per battuta)

    def copy(self):
        return copy.deepcopy(self)

    def to_dict(self):
        d = asdict(self)
        d["fx_eq"] = [float(v) for v in self.fx_eq]
        return d

    @classmethod
    def from_dict(cls, d, base=None):
        """Impostazioni salvate → Settings; i campi mancanti o strani restano quelli di base."""
        s = (base or cls()).copy()
        for f in fields(cls):
            # la funzione beta di Engine DJ non si riaccende da sola alla riapertura:
            # ogni volta va accesa a mano (con l'avviso)
            if f.name not in d or f.name == "engine_dj":
                continue
            old, v = getattr(s, f.name), d[f.name]
            try:
                if f.name == "fx_eq":
                    v = tuple(float(x) for x in (list(v) + [0.0] * 5)[:5])
                elif isinstance(old, bool):
                    v = bool(v)
                elif isinstance(old, int):
                    v = int(v)
                elif isinstance(old, float):
                    v = float(v)
                elif isinstance(old, str):
                    v = str(v)
            except (TypeError, ValueError):
                continue
            setattr(s, f.name, v)
        return s


# campi che richiedono una nuova analisi quando cambiano
ANALYSIS_FIELDS = ("bpb", "min_bpm", "max_bpm", "ai_downbeat", "ai_beats")
FX_FIELDS = ("fx_enabled", "fx_width_on", "fx_width", "fx_warmth_on", "fx_warmth",
             "fx_eq_on", "fx_eq", "fx_comp_on", "fx_comp", "normalize", "norm_mode", "lufs_target")


def click_track(n, sr, times, accents, gain=0.45):
    """Metronomo mono lungo n campioni con un clic per ogni tempo (s)."""
    out = np.zeros(n, np.float32)
    t = np.arange(int(0.015 * sr)) / sr
    env = np.exp(-t * 300)
    hi = (np.sin(2 * np.pi * 2000 * t) * env).astype(np.float32)
    lo = (np.sin(2 * np.pi * 1200 * t) * env * 0.8).astype(np.float32)
    for tm, acc in zip(times, accents):
        p = int(round(tm * sr))
        if 0 <= p < n:
            c = hi if acc else lo
            m = min(len(c), n - p)
            out[p:p + m] += gain * c[:m]
    return out


CUT_FADE = 0.008     # dissolvenza (s) dove si uniscono i due pezzi di un taglio


def cut_audio(y, sr, a, b):
    """Toglie da y il tratto tra a e b (secondi), come un editor audio. Dove i due
    pezzi si uniscono c'è una dissolvenza incrociata brevissima (niente clic);
    all'inizio o alla fine del brano basta una dissolvenza in entrata o in uscita."""
    n = len(y)
    i = int(np.clip(round(a * sr), 0, n))
    j = int(np.clip(round(b * sr), i, n))
    head, tail = y[:i], y[j:]
    f = max(1, int(CUT_FADE * sr))
    if len(head) == 0 or len(tail) == 0:
        out = (tail if len(head) == 0 else head).copy()
        m = min(f, len(out))
        if m:
            r = np.linspace(0.0, 1.0, m, dtype=np.float32)
            r = r if len(head) == 0 else r[::-1]
            seg = slice(0, m) if len(head) == 0 else slice(len(out) - m, len(out))
            out[seg] *= r[:, None] if out.ndim == 2 else r
        return out
    m = min(f, len(head), len(tail))
    x = np.linspace(0.0, 1.0, m, dtype=np.float32) * (np.pi / 2)
    fo, fi = np.cos(x), np.sin(x)          # a potenza costante
    if y.ndim == 2:
        fo, fi = fo[:, None], fi[:, None]
    mix = (head[i - m:i] * fo + tail[:m] * fi).astype(y.dtype)
    return np.concatenate([head[:i - m], mix, tail[m:]])


def apply_cuts(y, sr, cuts):
    for a, b in cuts:
        y = cut_audio(y, sr, a, b)
    return y


MIN_BEAT_GAP = 0.05   # s: due battiti spostati a mano non si avvicinano più di così


def make_plan(audio, sr, analysis, s, steady="auto"):
    """Griglia del brano. Se il BPM forzato è lontano da quello naturale, la griglia
    si sistema al BPM naturale e poi tutto il brano cambia velocità in modo uniforme
    (meno tagli, suono più pulito)."""
    kw = dict(mode=s.mode, round_to=s.round_to, target=s.target,
              max_stretch=s.max_stretch, intro=s.intro, steady=steady,
              sections="auto" if getattr(s, "sections", True) else False)
    nat = build_plan(audio, sr, analysis, bpm=None, **kw)
    if s.bpm and abs(nat.bpm_target / s.bpm - 1.0) > VARISPEED_MAX:
        return with_tempo_change(nat, s.bpm, getattr(s, "keep_pitch", True))
    if s.bpm:
        return build_plan(audio, sr, analysis, bpm=s.bpm, **kw)
    return nat


class Track:
    def __init__(self, path, settings=None):
        self.path = path
        self.name = os.path.basename(path)
        self.settings = settings.copy() if settings else Settings()
        self.audio = None
        self.sr = None
        self.analysis = None
        self.plan = None
        self.preview = None          # audio sincronizzato (anteprima)
        self.preview_engine = None
        self.preview_key = None      # impostazioni usate per l'anteprima
        self.error = None
        self.exported_to = None
        self.exported_elastic = False  # l'ultimo export era la copia con griglia elastica
        self.manual_downbeat = False
        self.edit_version = 0          # cresce a ogni correzione manuale dei battiti
        self._beats_auto = None        # battiti dell'analisi, per annullare le correzioni
        self._single_edit = False      # almeno un battito spostato da solo
        self._anchors = set()          # battiti messi a mano: la curva liscia ci passa sopra
        self._breaks = set()           # battiti da cui in poi tutto è stato spostato (Maiusc)
        self._smooth_cache = None      # (chiave, battiti lisci) della griglia elastica
        self.from_memory = False       # analisi ripresa dal file di memoria
        self.ai_message = None         # cosa ha fatto l'AI all'ultima analisi
        self.timings = {}              # durata delle fasi dell'ultima analisi (s), per il registro
        self.cuts = []                 # tagli a mano: (inizio, fine) in s, uno dopo l'altro
        self._audio_full = None        # brano com'è nel file, senza tagli
        self.cues = []                 # hot cue: {"num", "t" (s, brano originale), "color",
        #                                 "len" (s, 0 = cue, >0 = loop), "name"}
        self.cue_message = None        # da dove sono arrivati i cue importati (registro)
        self.key_auto = None           # tonalità trovata (0–11 maggiori, 12–23 minori)
        self.key_conf = 0.0            # affidabilità della tonalità trovata (0–1)
        self.key_manual = None         # tonalità scelta a mano (vince su quella trovata)
        self._cue_history = []         # cue prima di ogni taglio (per annullare)

    # ------------------------------------------------------------ stato
    @property
    def loaded(self):
        return self.audio is not None

    @property
    def analyzed(self):
        return self.analysis is not None

    @property
    def duration(self):
        return len(self.audio) / self.sr if self.loaded else 0.0

    def status_icon(self):
        if self.error:
            return "✗"
        if self.exported_to:
            return "✓"
        if self.plan is not None:
            return "⚠" if self.plan.warnings else "●"
        if self.loaded:
            return "…"
        return "○"

    def reliability(self):
        """Semaforo dell'analisi → (livello, motivi). Livello: "verde" (tutto a posto),
        "giallo" (da controllare), "rosso" (quasi certamente da correggere) o None se
        il brano non è ancora analizzato. Le correzioni a mano contano come sicure."""
        if self.error:
            return "rosso", ["errore: " + str(self.error)]
        if self.plan is None or self.analysis is None:
            return None, []
        an, p = self.analysis, self.plan
        red, yellow = [], []
        st = np.abs(np.asarray(p.bar_stretch_pct, float))
        n = max(1, len(st))
        if len(st) and st.max() > 25:
            red.append("battute stirate oltre il 25%: forse BPM doppio o dimezzato")
        nf = len(p.flagged_bars)
        if nf and not self.beats_edited:
            (red if nf / n > 0.05 else yellow).append(
                f"{nf} battute oltre il limite di stretch")
        if not (self.manual_downbeat or self.beats_edited):
            if getattr(an, "downbeat_source", "classica") == "ai":
                c = float(an.ai_confidence)
                if c < 0.85:
                    yellow.append(f"«1» dell'AI non del tutto sicuro ({c:.0%})")
            else:
                c = float(an.downbeat_confidence)
                if np.isnan(c) or c <= 0.4:
                    red.append("posizione dell'«1» incerta")
                elif c <= 1.0:
                    yellow.append("posizione dell'«1» abbastanza sicura, meglio controllare")
        if getattr(an, "ai_disagree", False) and not self.beats_edited:
            yellow.append("l'AI non è d'accordo con i battiti")
        if getattr(an, "ai_downbeat_disagree", False) and not self.manual_downbeat:
            yellow.append("l'AI propone un altro «1»: controlla")
        refined = np.asarray(getattr(an, "beats_refined", []), bool)
        if (len(refined) >= 16 and refined.mean() < 0.6 and not self.beats_edited
                and getattr(an, "grid_source", "classica") != "ai"):   # l'AI li trova anche così
            yellow.append("molti battiti senza un attacco netto")
        if abs(p.drift_pct) > 6 and not p.sections:
            yellow.append(f"il tempo deriva del {p.drift_pct:+.1f}%")
        if red:
            return "rosso", red + yellow
        if yellow:
            return "giallo", yellow
        return "verde", []

    # ------------------------------------------------------------ passi
    def load(self):
        if not self.loaded:
            t0 = time.perf_counter()
            self._audio_full, self.sr = load_audio(self.path)
            self.audio = apply_cuts(self._audio_full, self.sr, self.cuts)
            self._t_load = time.perf_counter() - t0      # va nei tempi dell'analisi che segue

    # ------------------------------------------------------------ tagli
    @property
    def cut_seconds(self):
        return float(sum(b - a for a, b in self.cuts))

    def cut(self, a, b):
        """Taglia il tratto tra a e b (s, nel brano com'è adesso) e rianalizza.
        Le correzioni a mano della griglia ripartono da zero."""
        self.load()
        dur = self.duration
        a, b = sorted((float(a), float(b)))
        a = 0.0 if a < 0.005 else min(a, dur)
        b = dur if b > dur - 0.005 else max(b, 0.0)
        if b - a < 0.01 or (a <= 0.0 and b >= dur) or dur - (b - a) < 2.0:
            return False
        self.cuts.append((round(a, 6), round(b, 6)))
        self._cue_history.append(copy.deepcopy(self.cues))
        kept = []
        for c in self.cues:                 # dentro il taglio spariscono, dopo si spostano
            if c["t"] < a:
                kept.append(c)
            elif c["t"] >= b:
                kept.append(dict(c, t=c["t"] - (b - a)))
        self.cues = kept
        self.audio = cut_audio(self.audio, self.sr, a, b)
        self.analyze()
        return True

    def undo_cut(self, all_cuts=False):
        """Annulla l'ultimo taglio (o tutti) e rianalizza."""
        if not self.cuts:
            return False
        self.load()
        n_undo = len(self.cuts) if all_cuts else 1
        self.cuts = [] if all_cuts else self.cuts[:-1]
        if len(self._cue_history) >= n_undo:
            self.cues = self._cue_history[-n_undo]
            del self._cue_history[-n_undo:]
        else:
            self._cue_history = []
        self.audio = apply_cuts(self._audio_full, self.sr, self.cuts)
        self.analyze()
        return True

    def analyze(self):
        self.load()
        s = self.settings
        t_start = time.perf_counter()
        tm = {}
        if getattr(self, "_t_load", None) is not None:
            tm["caricamento"], self._t_load = self._t_load, None
        want_beats, want_down = getattr(s, "ai_beats", True), getattr(s, "ai_downbeat", False)
        self.ai_message = None
        job = None
        if want_beats or want_down:
            from . import ai
            from .analysis import to_mono
            if ai.available()[0]:
                t0 = time.perf_counter()
                if ai._session is None:
                    try:                                  # il modello si carica una volta sola
                        ai.session()
                    except Exception:  # noqa: BLE001  l'errore lo racconta improve_analysis
                        pass
                    tm["caricamento modello AI"] = time.perf_counter() - t0
                # l'AI lavora in parallelo all'analisi classica e alla tonalità
                job = ai.InParallelo(to_mono(self.audio), self.sr)
            elif want_down:
                self.ai_message = ai.improve_analysis(None, None, self.sr, beats=False,
                                                      downbeat=True)
            # senza modello e solo battiti: analisi classica, in silenzio
        t0 = time.perf_counter()
        self.analysis = analyze(self.audio, self.sr, bpb=s.bpb,
                                min_bpm=s.min_bpm, max_bpm=s.max_bpm)
        t1 = time.perf_counter()
        tm["analisi"] = t1 - t0
        self.detect_key()
        tm["tonalità"] = time.perf_counter() - t1
        self.manual_downbeat = False
        self._beats_auto = None
        self._single_edit = False
        self._anchors, self._breaks = set(), set()
        notes = [self._check_beats()]
        if job is not None:
            from . import ai
            from .analysis import to_mono
            serve = True
            if not want_beats:
                # solo «1» con l'AI e analisi classica già sicura (semaforo verde): l'AI
                # potrebbe solo confermare, la si ferma e si risparmia il suo tempo
                self.replan()
                if self.reliability()[0] == "verde":
                    job.cancel()
                    serve = False
                    self.ai_message = "AI non necessaria: analisi classica sicura"
            if serve:
                t0 = time.perf_counter()
                try:
                    res = job.wait()
                    self.ai_message = ai.improve_analysis(self.analysis, to_mono(self.audio),
                                                          self.sr, beats=want_beats,
                                                          downbeat=want_down, precomputed=res)
                except Exception as e:  # noqa: BLE001
                    self.ai_message = f"AI non usata: errore ({e})"
                tm["battiti AI"] = job.seconds
                tm["attesa AI"] = time.perf_counter() - t0
                notes.append(self._check_beats())
        notes = [n for n in notes if n]
        if notes:
            note = notes[-1]
            self.ai_message = f"{self.ai_message} · {note}" if self.ai_message else note
        self.edit_version += 1
        self.error = None
        self.from_memory = False
        t1 = time.perf_counter()
        self.replan()
        tm["griglia"] = time.perf_counter() - t1
        t1 = time.perf_counter()
        self.remember()
        tm["memoria"] = time.perf_counter() - t1
        tm["totale"] = time.perf_counter() - t_start + tm.get("caricamento", 0.0)
        self.timings = tm

    def _check_beats(self):
        """Controllo di coerenza: niente battiti doppi né buchi. → nota o None."""
        from .analysis import check_beats
        an = self.analysis
        first = float(an.beats[an.first_down]) if len(an.beats) > an.first_down else None
        nb, nr, removed, added = check_beats(an.beats, an.beats_refined)
        if not (removed or added):
            return None
        an.beats, an.beats_refined = nb, nr
        if first is not None:                       # l'«1» resta sullo stesso battito
            an.downbeat_phase = int(np.argmin(np.abs(nb - first))) % an.bpb
        return f"Controllo battiti: {removed} doppi tolti, {added} mancanti aggiunti"

    def timings_text(self):
        """«Tempi: caricamento 2,1 s · analisi 3,4 s · AI 41,0 s · … · totale 47,9 s»,
        o "" se l'ultima analisi non è stata fatta adesso (ripresa dalla memoria)."""
        tm = getattr(self, "timings", None) or {}
        if "analisi" not in tm:
            return ""
        parti = [f"{k} {v:.1f} s".replace(".", ",") for k, v in tm.items()
                 if v >= 0.05 and k not in ("totale", "attesa AI")]
        if "battiti AI" in tm:
            parti.append(f"attesa AI {tm.get('attesa AI', 0.0):.1f} s".replace(".", ","))
        parti.append(f"totale {tm.get('totale', sum(tm.values())):.1f} s".replace(".", ","))
        return "Tempi: " + " · ".join(parti)

    # ------------------------------------------------------------ memoria
    def memory_entry(self):
        an = self.analysis
        e = {"impostazioni": self.settings.to_dict(),
             "tagli": [[float(a), float(b)] for a, b in self.cuts],
             "cue": [{"num": int(c["num"]), "t": float(c["t"]), "color": int(c["color"]),
                      **({"len": float(c["len"])} if c.get("len") else {}),
                      **({"name": str(c["name"])} if c.get("name") else {})}
                     for c in self.cues],
             "tonalita": {"trovata": self.key_auto, "affidabilita": float(self.key_conf),
                          "a_mano": self.key_manual}}
        if an is not None:
            e["analisi"] = {
                "sr": int(an.sr), "bpb": int(an.bpb),
                "tempo_estimate": float(an.tempo_estimate),
                "beats": memoria.arr(an.beats), "beats_refined": memoria.bools(an.beats_refined),
                "downbeat_phase": int(an.downbeat_phase),
                "prima_battuta": int(an.first_bar or 0),
                "downbeat_confidence": float(an.downbeat_confidence),
                "phase_scores": [float(v) for v in an.phase_scores],
                "downbeat_source": an.downbeat_source,
                "grid_source": getattr(an, "grid_source", "classica"),
                "ai_confidence": float(an.ai_confidence),
            }
            e["correzioni"] = {
                "downbeat_a_mano": bool(self.manual_downbeat),
                "battiti_singoli": bool(self._single_edit),
                "battiti_originali": (None if self._beats_auto is None else
                                      [memoria.arr(self._beats_auto[0]),
                                       memoria.bools(self._beats_auto[1])]),
                "battiti_fissati": sorted(int(i) for i in self._anchors),
                "spostati_da": sorted(int(i) for i in self._breaks),
            }
        return e

    def remember(self):
        """Salva analisi, correzioni e impostazioni nel file di memoria della cartella."""
        if not self.analyzed:
            return None
        try:
            return memoria.save(self.path, self.memory_entry())
        except Exception:  # noqa: BLE001  la memoria non deve mai fermare il lavoro
            return None

    def restore(self):
        """Riprende l'analisi dal file di memoria, se il brano non è cambiato.
        Restituisce True se non serve rianalizzare."""
        e = memoria.load(self.path)
        if not e or "analisi" not in e:
            self._restore_cuts()
            return False
        try:
            a = e["analisi"]
            settings = Settings.from_dict(e.get("impostazioni", {}), self.settings)
            beats = np.asarray(a["beats"], dtype=np.float64)
            refined = np.asarray(a["beats_refined"], dtype=bool)
            if len(beats) < 2 or len(refined) != len(beats) or int(a["bpb"]) != settings.bpb:
                return False
            an = Analysis(sr=int(a["sr"]), bpb=int(a["bpb"]),
                          tempo_estimate=float(a["tempo_estimate"]),
                          beats=beats, beats_refined=refined,
                          downbeat_phase=int(a["downbeat_phase"]) % int(a["bpb"]),
                          downbeat_confidence=float(a["downbeat_confidence"]),
                          phase_scores=list(a.get("phase_scores", [])),
                          downbeat_source=str(a.get("downbeat_source", "classica")),
                          grid_source=str(a.get("grid_source", "classica")),
                          ai_confidence=float(a.get("ai_confidence", float("nan"))),
                          first_bar=int(a.get("prima_battuta", 0)))
            cuts = [(float(x), float(y)) for x, y in e.get("tagli", [])]
            cues = self._cues_from(e)
            c = e.get("correzioni", {})
            orig = c.get("battiti_originali")
            beats_auto = None
            if orig:
                beats_auto = (np.asarray(orig[0], dtype=np.float64),
                              np.asarray(orig[1], dtype=bool))
                if len(beats_auto[0]) != len(beats_auto[1]):
                    beats_auto = None
            self.load()
            if cuts != self.cuts:          # i tagli salvati: l'analisi è sul brano tagliato
                self.cuts = cuts
                self.audio = apply_cuts(self._audio_full, self.sr, cuts)
            old = (self.settings, self.analysis, self._beats_auto, self._single_edit,
                   self.manual_downbeat)
            self.settings, self.analysis = settings, an
            self.cues = cues
            self._key_from(e)
            self._beats_auto = beats_auto
            self._single_edit = bool(c.get("battiti_singoli", False)) and beats_auto is not None
            self._anchors = {int(i) for i in c.get("battiti_fissati", [])} if beats_auto is not None else set()
            self._breaks = {int(i) for i in c.get("spostati_da", [])} if beats_auto is not None else set()
            self.manual_downbeat = bool(c.get("downbeat_a_mano", False))
            try:
                self.replan()
            except Exception:  # noqa: BLE001
                (self.settings, self.analysis, self._beats_auto, self._single_edit,
                 self.manual_downbeat) = old
                self.plan = None
                return False
        except (KeyError, TypeError, ValueError, IndexError):
            return False
        self.edit_version += 1
        self.error = None
        self.from_memory = True
        return True

    def _restore_cuts(self):
        """Senza un'analisi valida in memoria (es. dopo un aggiornamento) si riprendono
        almeno i tagli, così l'analisi nuova si fa sul brano già tagliato."""
        try:
            e = memoria.load(self.path, any_version=True)
            cuts = [(float(x), float(y)) for x, y in (e or {}).get("tagli", [])]
            self.cues = self._cues_from(e or {})
            k = (e or {}).get("tonalita", {}).get("a_mano")
            self.key_manual = int(k) % 24 if k is not None else None
        except Exception:  # noqa: BLE001
            return
        if cuts and cuts != self.cuts:
            self.load()
            self.cuts = cuts
            self.audio = apply_cuts(self._audio_full, self.sr, cuts)

    # ------------------------------------------------------------ tonalità
    def detect_key(self):
        """Trova la tonalità del brano (qualche secondo). Non tocca quella scelta a mano."""
        from .analysis import to_mono
        try:
            self.key_auto, self.key_conf = keymod.detect_key(to_mono(self.audio), self.sr)
        except Exception:  # noqa: BLE001  la tonalità non deve mai fermare l'analisi
            self.key_auto, self.key_conf = None, 0.0

    def _key_from(self, e):
        k = e.get("tonalita") or {}
        auto, man = k.get("trovata"), k.get("a_mano")
        if auto is None and self.loaded:
            self.detect_key()                  # memoria di una versione senza tonalità
        else:
            self.key_auto = int(auto) % 24 if auto is not None else None
            self.key_conf = float(k.get("affidabilita", 0.0))
        self.key_manual = int(man) % 24 if man is not None else None

    @property
    def key(self):
        return self.key_manual if self.key_manual is not None else self.key_auto

    def set_key_manual(self, k):
        """Tonalità a mano (0–23), oppure None per tornare a quella trovata."""
        self.key_manual = None if k is None else int(k) % 24
        self.exported_to = None
        self.remember()

    def key_text(self):
        k = self.key
        if k is None:
            return "–"
        return keymod.key_label(k) + (" · a mano" if self.key_manual is not None else "")

    # ------------------------------------------------------------ cue
    @staticmethod
    def _cues_from(e):
        out = {}
        for c in e.get("cue", []) or []:
            try:
                num = int(c["num"])
                if 0 <= num < djgrid.MAX_CUES:
                    out[num] = {"num": num, "t": float(c["t"]),
                                "color": int(c.get("color", num)) % len(djgrid.CUE_COLORS),
                                "len": max(0.0, float(c.get("len", 0.0) or 0.0)),
                                "name": str(c.get("name", "") or "")}
            except (KeyError, TypeError, ValueError):
                continue
        return [out[k] for k in sorted(out)]

    def _snap(self, t):
        """Tempo (s, brano originale) portato sul battito più vicino.

        Con la griglia pronta si aggancia alla linea della griglia del file sincronizzato
        (quella che finisce nel file e nei software DJ) e si riporta sul brano originale:
        i battiti rilevati possono essere qualche ms fuori dalla griglia (tempo fisso
        regolarizzato, battiti dentro la battuta), e il cue cadrebbe tra due linee."""
        p = self.plan if self.analyzed else None
        if p is not None:
            try:
                times = self.grid_synced()[0]
            except Exception:
                times = []
            if len(times):
                ts = np.interp(t * self.sr, p.src_anchor, p.tgt_anchor) / self.sr
                g = float(times[int(np.argmin(np.abs(times - ts)))])
                return float(max(0.0, np.interp(g * self.sr, p.tgt_anchor, p.src_anchor) / self.sr))
        if self.analyzed and len(self.analysis.beats):
            b = self.analysis.beats
            return float(b[int(np.argmin(np.abs(b - t)))])
        return float(max(0.0, t))

    def next_free_cue(self):
        used = {c["num"] for c in self.cues}
        return next((n for n in range(djgrid.MAX_CUES) if n not in used), None)

    def cue(self, num):
        return next((c for c in self.cues if c["num"] == num), None)

    def set_cue(self, num, t, color=None, snap=True):
        """Mette (o sposta) il hot cue num al tempo t (s, brano originale), sul battito
        più vicino. Il colore resta quello di prima; per un cue nuovo è quello del posto."""
        num = int(num)
        if not 0 <= num < djgrid.MAX_CUES:
            return None
        old = self.cue(num)
        if color is None:
            color = old["color"] if old else num
        c = {"num": num, "t": self._snap(t) if snap else float(max(0.0, t)),
             "color": int(color) % len(djgrid.CUE_COLORS),
             "len": old.get("len", 0.0) if old else 0.0,       # un loop spostato resta loop
             "name": old.get("name", "") if old else ""}
        self.cues = sorted([x for x in self.cues if x["num"] != num] + [c],
                           key=lambda x: x["num"])
        self.exported_to = None
        self.remember()
        return c

    def set_cue_color(self, num, color):
        c = self.cue(num)
        if c is not None:
            c["color"] = int(color) % len(djgrid.CUE_COLORS)
            self.exported_to = None
            self.remember()

    def remove_cue(self, num):
        n = len(self.cues)
        self.cues = [c for c in self.cues if c["num"] != num]
        if len(self.cues) != n:
            self.exported_to = None
            self.remember()

    def clear_cues(self):
        if self.cues:
            self.cues = []
            self.exported_to = None
            self.remember()

    def cue_time(self, c, synced):
        """Tempo del cue nella vista: originale o file sincronizzato."""
        if not synced or self.plan is None:
            return float(c["t"])
        p = self.plan
        return float(np.interp(c["t"] * self.sr, p.src_anchor, p.tgt_anchor) / self.sr)

    def loop_end(self, c, synced):
        """Fine del loop c nella vista (o None se c è un hot cue)."""
        lun = float(c.get("len") or 0.0)
        if lun <= 0:
            return None
        return self.cue_time(dict(c, t=float(c["t"]) + lun), synced)

    def cues_out(self, n_samples=None):
        """[(posto, tempo s nel file sincronizzato, colore, nome, durata s)] per Serato,
        rekordbox e Traktor: i loop (durata > 0) finiscono sullo stesso colpo anche se il
        tempo del brano è cambiato."""
        end = (n_samples / self.sr) if n_samples else None
        out = []
        for c in self.cues:
            t = max(0.0, self.cue_time(c, True))
            if end is not None and t >= end:
                continue
            fine = self.loop_end(c, True)
            lun = 0.0
            if fine is not None:
                fine = min(fine, end) if end is not None else fine
                lun = max(0.0, fine - t)
            out.append((c["num"], t, c["color"], c.get("name", "") or "", lun))
        return out

    def importa_cue(self, fonti):
        """Hot cue e loop già messi in un programma DJ (fonti: [(fonte, percorso)], vedi
        importa_cue). Solo se il brano non ne ha. → messaggio per il registro o None."""
        from . import importa_cue as imp
        if self.cues or not fonti:
            return None
        durata = len(self.audio) / self.sr if self.audio is not None else None
        cue, fonte = imp.importa(self.path, fonti, durata)
        if not cue:
            return None
        self.cues = [{"num": int(c["num"]), "t": float(c["t"]),
                      "color": int(c["color"]) % len(djgrid.CUE_COLORS),
                      "len": float(c["len"]), "name": c["name"]} for c in cue]
        self.exported_to = None
        self.remember()
        n_loop = sum(1 for c in cue if c["len"] > 0)
        self.cue_message = (f"Importati da {imp.NOMI[fonte]}: {len(cue) - n_loop} hot cue"
                            + (f", {n_loop} loop" if n_loop else ""))
        return self.cue_message

    def replan(self):
        """Ricalcola la griglia (veloce, senza rianalizzare)."""
        if not self.analyzed:
            return
        s = self.settings
        # battiti spostati uno a uno: si rispettano, senza rimetterli su una retta
        steady = False if self._single_edit else "auto"
        self.plan = make_plan(self.audio, self.sr, self.analysis, s, steady=steady)
        self.exported_to = None

    def only_fx_changed(self, new):
        a, b = asdict(self.settings), asdict(new)
        changed = [k for k in a if a[k] != b[k]]
        return bool(changed) and all(k in FX_FIELDS for k in changed)

    def apply_settings(self, new):
        """Aggiorna le impostazioni; restituisce True se serve rianalizzare."""
        need = any(getattr(new, f) != getattr(self.settings, f) for f in ANALYSIS_FIELDS)
        a, b = asdict(self.settings), asdict(new)
        changed = [k for k in a if a[k] != b[k]]
        only_engine = bool(changed) and set(changed) <= {"engine_dj", "elastic_beats"}
        self.settings = new.copy()
        if only_engine:
            # accendere/spegnere Engine DJ, o scegliere i marcatori della griglia elastica,
            # non cambia il file esportato (si può cambiare dopo e premere «Aggiorna»)
            self.remember()
            return False
        if self.analyzed and not need:
            self.replan()
            self.remember()
        return need and self.loaded

    def set_fx(self, new):
        """Cambiano solo gli effetti: niente nuova griglia, si salvano e basta."""
        self.settings = new.copy()
        self.exported_to = None
        self.remember()

    # ------------------------------------------------------------ correzioni
    def set_downbeat_near(self, t):
        """Il battito più vicino al tempo t (s, nel brano originale) diventa un "1"."""
        if not self.analyzed:
            return
        an = self.analysis
        i = int(np.argmin(np.abs(an.beats - t)))
        an.downbeat_phase = i % an.bpb
        if an.first_bar and i < an.first_bar:          # un «1» nell'intro: si conta da lì
            an.first_bar = i
        self.manual_downbeat = True
        self.replan()
        self.remember()

    # ------------------------------------------------------------ battiti a mano
    @property
    def beats_edited(self):
        return self._beats_auto is not None

    def _start_edit(self):
        an = self.analysis
        if self._beats_auto is None:
            self._beats_auto = (an.beats.copy(), an.beats_refined.copy())
        an.beats = an.beats.copy()
        an.beats_refined = an.beats_refined.copy()

    def move_beat(self, i, t_new):
        """Sposta il battito i al tempo t_new (s, brano originale). Il battito diventa
        affidabile: la griglia e lo stretch lo seguono. Non si avvicina a meno di
        MIN_BEAT_GAP s ai vicini: restituisce lo spostamento fatto davvero (s)."""
        if not self.analyzed or not (0 <= i < len(self.analysis.beats)):
            return 0.0
        self._start_edit()
        b = self.analysis.beats
        old = float(b[i])
        lo = b[i - 1] + MIN_BEAT_GAP if i > 0 else 0.0
        hi = b[i + 1] - MIN_BEAT_GAP if i + 1 < len(b) else self.duration
        b[i] = float(np.clip(t_new, lo, max(lo, hi)))
        self.analysis.beats_refined[i] = True
        self._single_edit = True
        self._anchors.add(i)
        self.edit_version += 1
        self.replan()
        self.remember()
        return float(b[i]) - old

    def shift_beats_from(self, i, delta):
        """Sposta di delta secondi il battito i e tutti quelli dopo. Indietro si ferma
        a MIN_BEAT_GAP s dal battito prima: restituisce lo spostamento fatto davvero (s)."""
        if not self.analyzed or not (0 <= i < len(self.analysis.beats)):
            return 0.0
        self._start_edit()
        b = self.analysis.beats
        lo = (b[i - 1] + MIN_BEAT_GAP - b[i]) if i > 0 else -b[i]
        delta = max(float(delta), lo)
        b[i:] += delta
        self._anchors.add(i)
        self._breaks.add(i)
        keep = b < self.duration - 0.01
        if not keep.all():
            self.analysis.beats = b[keep]
            self.analysis.beats_refined = self.analysis.beats_refined[keep]
        self.edit_version += 1
        self.replan()
        self.remember()
        return delta

    def reset_beats(self):
        if self._beats_auto is None:
            return
        self.analysis.beats, self.analysis.beats_refined = self._beats_auto
        self._beats_auto = None
        self._single_edit = False
        self._anchors, self._breaks = set(), set()
        self.edit_version += 1
        self.replan()
        self.remember()

    def set_first_bar_near(self, t):
        """«Prima battuta qui»: il battito più vicino al tempo t (s, brano originale)
        diventa il «1» della battuta 1. Quello che c'è prima resta nel brano come intro
        (l'impostazione «Intro» decide se tenerlo o tagliarlo) e non conta come battute."""
        if not self.analyzed:
            return
        an = self.analysis
        i = int(np.argmin(np.abs(an.beats - t)))
        an.first_bar = i
        an.downbeat_phase = i % an.bpb
        self.manual_downbeat = True
        self.replan()
        self.remember()

    def clear_first_bar(self):
        """Le battute si contano di nuovo dall'inizio del brano (il «1» resta dov'è)."""
        if not self.analyzed or not self.analysis.first_bar:
            return
        self.analysis.first_bar = 0
        self.replan()
        self.remember()

    def shift_downbeat(self, n):
        if not self.analyzed:
            return
        an = self.analysis
        an.downbeat_phase = (an.downbeat_phase + n) % an.bpb
        self.manual_downbeat = True
        self.replan()
        self.remember()

    def scale_tempo(self, factor):
        """Corregge un BPM letto doppio (factor=0.5) o dimezzato (factor=2)."""
        if not self.analyzed:
            return
        t = self.analysis.tempo_estimate * factor
        self.settings.min_bpm = round(t * 0.8, 1)
        self.settings.max_bpm = round(t * 1.25, 1)
        self.analyze()

    def reset_tempo_range(self):
        self.settings.min_bpm = DEFAULT_MIN_BPM
        self.settings.max_bpm = DEFAULT_MAX_BPM
        if self.loaded:
            self.analyze()

    # ------------------------------------------------------------ anteprima
    def _key(self):
        an = self.analysis
        s = asdict(self.settings)
        for f in ("bits", "markers", "click_copy", "report", "engine", "dj_grid",
                  "out_format", "engine_dj") + FX_FIELDS:  # non cambiano la griglia
            s.pop(f)
        return (tuple(sorted(s.items())), an.downbeat_phase, an.first_bar, len(an.beats),
                id(an), self.edit_version)

    def preview_fresh(self, fast=True):
        """fast=True: va bene qualsiasi motore (anteprima). False: serve il motore scelto."""
        if self.preview is None or self.preview_key != self._key():
            return False
        if fast:
            return True
        want = resolve_engine(self.settings.engine)
        return (self.preview_engine or "").split(" ")[0] == want or \
            (self.preview_engine or "").startswith("wsola (")

    def render_preview(self, fast=False):
        """fast=True evita Rubber Band (lento) per l'anteprima; fast=False usa il motore scelto."""
        if not self.analyzed:
            self.analyze()
        if not self.preview_fresh(fast):
            engine = self.settings.engine
            if fast and resolve_engine(engine) == "rubberband":
                engine = "auto"            # anteprima col motore trasparente (secondi)
            self.preview, self.preview_engine = render(
                self.audio, self.sr, self.plan, engine=engine)
            self.preview_key = self._key()
        return self.preview

    # ------------------------------------------------------------ griglie
    def smooth_beats(self):
        """Battiti dell'originale su una curva di tempo liscia (griglia fluida, come nei
        programmi DJ con la griglia variabile): toglie i piccoli errori di ogni battito,
        che in una griglia elastica diventano sbalzi del tempo. I battiti messi a mano
        restano dove sono."""
        an = self.analysis
        key = (id(an), self.edit_version, len(an.beats), float(an.beats[0]) if len(an.beats) else 0.0,
               float(an.beats[-1]) if len(an.beats) else 0.0)
        if self._smooth_cache is None or self._smooth_cache[0] != key:
            self._smooth_cache = (key, smooth_beats_segments(an.beats, self._anchors, self._breaks))
        return self._smooth_cache[1]

    def grid_beats(self):
        """Battiti della griglia sul brano originale: lisci con «Solo griglia elastica»
        (l'audio non cambia, la griglia deve seguire il tempo senza scalini), altrimenti
        quelli trovati, su cui si taglia e si allinea l'audio."""
        if getattr(self.settings, "elastic", False):
            return self.smooth_beats()
        return self.analysis.beats

    def grid_original(self):
        """(tempi battiti, è_downbeat, numero battuta) sul brano originale."""
        an = self.analysis
        beats = self.grid_beats()
        idx = np.arange(len(beats)) - an.first_down
        is_down = (idx % an.bpb == 0) & (idx >= 0)      # prima della prima battuta: intro
        bar_no = np.floor_divide(idx, an.bpb) + 1
        return beats, is_down, bar_no

    def grid_synced(self):
        """Griglia del file sincronizzato (fissa, o fissa per sezione con più tempi)."""
        p = self.plan
        times, down = out_beat_times(p)
        first = p.first_downbeat_out / self.sr
        n_before = int(np.sum(down & (times < first - 1e-6)))
        bar_no = np.cumsum(down) - n_before
        return times, down, bar_no

    def bar_time_original(self, bar_index):
        return float(self.analysis.downbeats[bar_index])

    def bar_time_synced(self, bar_index):
        p = self.plan
        if p.sections:
            b = out_bar_starts(p)
            first = p.first_downbeat_out / self.sr
            k0 = int(np.argmin(np.abs(b - first)))
            k = k0 + bar_index
            if 0 <= k < len(b):
                return float(b[k])
        return p.first_downbeat_out / self.sr + bar_index * p.bar_len

    # ------------------------------------------------------------ ascolto
    def playback_audio(self, synced, metronome):
        """Audio (float32, canali) da riprodurre, con metronomo opzionale."""
        if synced:
            y = self.render_preview(fast=True)
            times, down, _ = self.grid_synced()
        else:
            y = self.audio
            times, down, _ = self.grid_original() if self.analyzed else ([], [], [])
        if not self.settings.elastic:
            y, _ = effects.apply(y, self.sr, self.settings)
        if metronome and len(times):
            y = y + click_track(len(y), self.sr, times, down)[:, None]
        return y

    def playback_parts(self, synced):
        """(audio con effetti, metronomo mono a volume 1 o None) per l'ascolto: il
        metronomo resta separato, così il lettore lo mixa dal vivo col volume scelto."""
        if synced:
            y = self.render_preview(fast=True)
            times, down, _ = self.grid_synced()
        else:
            y = self.audio
            times, down, _ = self.grid_original() if self.analyzed else ([], [], [])
        if not self.settings.elastic:
            y, _ = effects.apply(y, self.sr, self.settings)
        click = click_track(len(y), self.sr, times, down, gain=1.0) if len(times) else None
        return y, click

    # ------------------------------------------------------------ export
    def default_output(self, folder=None):
        stem, orig_ext = os.path.splitext(self.name)
        if self.settings.elastic:              # copia dell'originale, stesso formato
            return os.path.join(folder or os.path.dirname(self.path) or ".",
                                stem + "_griglia" + orig_ext)
        ext = OUT_FORMATS.get(self.settings.out_format, OUT_FORMATS["wav"])[0]
        return os.path.join(folder or os.path.dirname(self.path) or ".", stem + "_sync" + ext)

    # ------------------------------------------------------------ griglia elastica
    def elastic_downbeats(self):
        """Tempi (s) dei «1» sul brano originale: la griglia elastica li segue uno a uno."""
        times, down, _ = self.grid_original()
        return [float(x) for x in np.asarray(times)[np.asarray(down, dtype=bool)]]

    def elastic_beats(self):
        """Con «ogni battito»: [(s, numero del battito)] di tutti i battiti dell'originale,
        con i «1» sui multipli dei battiti per battuta (la levata ha numeri negativi);
        altrimenti None (un marcatore per battuta)."""
        if not self.settings.elastic_beats:
            return None
        times, down, _ = self.grid_original()
        down = np.asarray(down, dtype=bool)
        if not down.any():
            return None
        k0 = int(np.argmax(down))
        return [(float(t), j - k0) for j, t in enumerate(times)]

    def elastic_bpm(self):
        """BPM indicativo del brano (mediana delle battute), per il campo BPM dei programmi DJ."""
        d = np.diff(self.elastic_downbeats())
        d = d[d > 0]
        return float(60.0 * self.settings.bpb / np.median(d)) if len(d) else 0.0

    def export_elastic(self, path_out=None):
        """Solo griglia elastica: copia identica (bit per bit) del file originale, poi la
        griglia che segue i battiti nei programmi DJ scelti. L'originale non si tocca."""
        if self.cuts:
            raise ValueError("il brano ha dei tagli: annullali («Annulla tutti» nella scheda "
                             "Correzioni), la griglia elastica usa il file intero")
        orig_ext = os.path.splitext(self.path)[1]
        path_out = path_out or self.default_output()
        if os.path.splitext(path_out)[1].lower() != orig_ext.lower():
            path_out = os.path.splitext(path_out)[0] + orig_ext
        if os.path.exists(path_out) and os.path.samefile(path_out, self.path):
            raise ValueError("scegli un nome diverso dall'originale: l'originale non si tocca")
        if len(self.elastic_downbeats()) < 2:
            raise ValueError("servono almeno due battute per la griglia elastica")
        shutil.copyfile(self.path, path_out)
        extra = []
        self.exported_to = path_out
        self.exported_elastic = True
        if self.settings.dj_grid:
            # hot cue: nel file originale i tempi sono già quelli giusti
            cues = [(c["num"], float(c["t"]), c["color"], c.get("name", "") or "",
                     float(c.get("len") or 0.0)) for c in self.cues]
            stem = os.path.splitext(self.name)[0]
            key_tag = keymod.key_name(self.key) if self.key is not None else None
            try:
                extra.append(djgrid.export_grid_elastic(
                    self.elastic_downbeats(), self.settings.bpb, self.elastic_bpm(), self.sr,
                    path_out, stem, len(self.audio) / self.sr, cues=cues, key=key_tag,
                    beats=self.elastic_beats()))
            except (OSError, ValueError) as e:
                extra.append(f"(rekordbox.xml non scritto: {e})")
            try:
                extra.append(traktor_nml.export_nml_elastic(
                    self.elastic_downbeats(), self.settings.bpb, self.elastic_bpm(), path_out,
                    os.path.splitext(self.name)[0], len(self.audio) / self.sr, cues=cues,
                    beats=self.elastic_beats()))
            except (OSError, ValueError) as e:
                extra.append(f"(file per Traktor non scritto: {e})")
        if self.settings.engine_dj:
            extra.append("(Engine DJ: " + self.engine_update(path_out) + ")")
        return path_out, extra

    def export(self, path_out=None):
        if self.settings.elastic:
            return self.export_elastic(path_out)
        t0 = time.time()
        y = self.render_preview(fast=False)
        vol = {}
        y, fx_gain = effects.apply(y, self.sr, self.settings, info=vol)
        path_out = path_out or self.default_output()
        s, p = self.settings, self.plan
        bars = (out_bar_starts(p) * self.sr).round().astype(np.int64)
        bars = bars[(bars >= 0) & (bars < p.out_len)]
        stem = os.path.splitext(self.name)[0]
        grid = djgrid.grid_info(p, self.sr)
        tags = read_tags(self.path)
        title = tags.get("title") or stem
        ext = os.path.splitext(path_out)[1].lower()
        fmt = {".aif": "aiff", ".aiff": "aiff", ".flac": "flac", ".mp3": "mp3"}.get(ext, "wav")
        wav_target = path_out if fmt == "wav" else path_out + ".tmp.wav"
        key_tag = keymod.key_name(self.key) if self.key is not None else None
        write_wav(wav_target, y, self.sr, bits=s.bits, bpm=p.bpm_target, bpb=s.bpb,
                  bar_samples=bars if s.markers else None, title=title,
                  serato_first_beat=grid[1] if (s.dj_grid and fmt == "wav") else None,
                  serato_markers=djgrid.tempo_markers(p, self.sr),
                  serato_cues=self.cues_out(len(y)) if s.dj_grid else None,
                  artist=tags.get("artist"), album=tags.get("album"), key=key_tag,
                  cover=read_cover(self.path) if fmt == "wav" else None)
        extra = []
        if fmt != "wav":
            # griglia e cue per Serato anche fuori dal WAV: nei commenti del FLAC (li scrive
            # ffmpeg), nel tag ID3 di MP3 e AIFF (aggiunti dopo la conversione)
            items = serato_tags.payloads(p.bpm_target, grid[1], djgrid.tempo_markers(p, self.sr),
                                         self.cues_out(len(y))) if s.dj_grid else []
            meta = serato_tags.flac_comments(items) if (items and fmt == "flac") else None
            try:
                convert_with_tags(wav_target, self.path, path_out, fmt, p.bpm_target,
                                  bits=s.bits, title=title, key=key_tag, extra_meta=meta)
            finally:
                try:
                    os.remove(wav_target)
                except OSError:
                    pass
            if items and fmt in ("mp3", "aiff"):
                try:
                    if fmt == "mp3":
                        serato_tags.add_to_mp3(path_out, items)
                    elif fmt == "aiff":
                        serato_tags.add_to_aiff(path_out, items)
                except (OSError, serato_tags.TagError) as e:
                    extra.append(f"(griglia e cue per Serato non scritti nel file: {e})")
        base = os.path.splitext(path_out)[0]
        if s.click_copy:
            times, down, _ = self.grid_synced()
            clk = y + click_track(len(y), self.sr, times, down)[:, None]
            write_wav(base + "_click.wav", clk, self.sr, bits=16, bpm=p.bpm_target,
                      bpb=s.bpb)
            extra.append(base + "_click.wav")
        if s.dj_grid:
            try:
                extra.append(djgrid.export_grid(p, self.sr, path_out, stem, len(y),
                                                cues=self.cues_out(len(y)), key=key_tag))
            except OSError as e:
                extra.append(f"(rekordbox.xml non scritto: {e})")
            try:
                extra.append(traktor_nml.export_nml(p, self.sr, path_out, stem, len(y),
                                                    cues=self.cues_out(len(y))))
            except (OSError, ValueError) as e:
                extra.append(f"(file per Traktor non scritto: {e})")
        if s.engine_dj:
            extra.append("(Engine DJ: " + self.engine_update(path_out) + ")")
        rep = make_report(self.path, path_out, self.analysis, p,
                          self.preview_engine, time.time() - t0)
        rep["downbeat_corretto_a_mano"] = self.manual_downbeat
        if self.key is not None:
            rep["tonalita"] = {"camelot": keymod.camelot(self.key), "nome": keymod.key_name(self.key),
                               "a_mano": self.key_manual is not None,
                               "affidabilita": round(float(self.key_conf), 2)}
        if self.cuts:
            rep["tagli_s"] = [[round(a, 3), round(b, 3)] for a, b in self.cuts]
        act = effects.active_effects(s)
        rep["effetti"] = ({"ampiezza_stereo_pct": round(s.fx_width * 100) if "stereo" in act else None,
                           "calore_pct": round(s.fx_warmth * 100) if "calore" in act else None,
                           "equalizzazione_db": ({lab: g for (_, _, lab), g in zip(effects.EQ_BANDS, s.fx_eq)}
                                                 if "eq" in act else None),
                           "compressore_pct": round(s.fx_comp * 100) if "comp" in act else None,
                           "volume_finale_a_meno_0_3_db": bool(s.normalize and s.norm_mode == "peak"),
                           "volume_finale_lufs": (vol or None) if s.normalize and s.norm_mode == "lufs" else None,
                           "volume_cambiato_db": round(fx_gain, 2)}
                          if (act or s.normalize) else "disattivati")
        if s.report:
            save_report(rep, base + "_report.json")
            save_plot(p, base + "_battute.png", stem)
            extra += [base + "_report.json", base + "_battute.png"]
        self.exported_to = path_out
        self.exported_elastic = False
        return path_out, extra

    def engine_update(self, path_out=None):
        """BETA: scrive la griglia del file esportato nel database di Engine DJ.
        Restituisce un messaggio (non solleva mai: l'esportazione resta valida)."""
        from . import engine_dj
        path_out = path_out or self.exported_to
        if not path_out or not os.path.exists(path_out) or self.plan is None:
            return "esporta prima il brano"
        p = self.plan
        if self.exported_elastic:
            try:
                _lib, msg = engine_dj.write_grid(
                    path_out, None, len(self.audio) / self.sr, self.elastic_bpm(),
                    bpb=self.settings.bpb, downbeats=self.elastic_downbeats(),
                    beats=self.elastic_beats())
                return msg.replace("griglia scritta", "griglia scritta (elastica)", 1)
            except engine_dj.EngineError as e:
                return str(e)
            except Exception as e:  # noqa: BLE001
                return f"errore inatteso, Engine DJ non modificato ({e})"
        try:
            _lib, msg = engine_dj.write_grid(
                path_out, engine_dj.sections_from_plan(p, self.sr), p.out_len / self.sr,
                float(p.bpm_target), bpb=self.settings.bpb)
            return msg
        except engine_dj.EngineError as e:
            return str(e)
        except Exception as e:  # noqa: BLE001
            return f"errore inatteso, Engine DJ non modificato ({e})"

    # ------------------------------------------------------------ testo info
    def summary_lines(self):
        # l'analisi gira in un altro thread: tra l'analisi e la griglia il piano può mancare
        if not self.analyzed or self.plan is None:
            return []
        an, p = self.analysis, self.plan
        conf = an.downbeat_confidence
        if self.manual_downbeat:
            conf_txt = "impostato a mano"
        elif getattr(an, "downbeat_source", "classica") == "ai":
            conf_txt = f"scelto dall'AI ({an.ai_confidence:.0%})"
        elif np.isnan(conf):
            conf_txt = "–"
        else:
            conf_txt = "alta" if conf > 1.0 else ("media" if conf > 0.4 else "bassa – controlla")
        rows = [
            ("BPM mediana", f"{p.bpm_raw_median:.2f}"),
            ("BPM media", f"{p.bpm_raw_mean:.2f}"),
            ("BPM finale", f"{p.bpm_target:g}"),
            ("Battute", f"{len(p.bar_src_durations)}"),
            ("Stretch", f"{p.bar_stretch_pct.min():+.2f}% … {p.bar_stretch_pct.max():+.2f}%"),
            ("Deriva tempo", f"{p.drift_pct:+.1f}%"),
            ("Tempo originale", "già fisso (solo adattato al BPM)" if p.steady_tempo else
             ("più sezioni: " + " → ".join(f"{x['bpm']:g}" for x in p.sections))
             if p.sections else "variabile"),
            ("Tonalità", keymod.camelot(self.key) + " " + keymod.key_name(self.key)
             + (" (a mano)" if self.key_manual is not None else "")
             if self.key is not None else "–"),
            ("Primo «1»", f"{an.downbeats[0]:.3f} s"),
            ("Affidabilità «1»", conf_txt),
            ("Battute oltre limite", f"{len(p.flagged_bars)}"),
        ]
        lev, why = self.reliability()
        if lev:
            rows.append(("Semaforo", {"verde": "verde", "giallo": "giallo – controlla",
                                      "rosso": "rosso – da correggere"}[lev]))
        if self.cuts:
            n = len(self.cuts)
            rows.append(("Tagli", f"{n} ({self.cut_seconds:.1f} s tolti)".replace(".", ",")))
        return rows
