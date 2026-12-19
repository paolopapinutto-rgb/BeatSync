"""«1» con l'AI: il motore e il modello funzionano su questo sistema (se presenti)."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from beatsync import ai  # noqa: E402

OK, WHY = ai.available()
needs_ai = pytest.mark.skipif(not OK, reason=f"AI non disponibile: {WHY}")


def test_available_reports_reason(monkeypatch):
    monkeypatch.setenv("BEATSYNC_NO_AI", "1")
    ok, why = ai.available()
    assert not ok and why


def test_missing_model_is_reported(monkeypatch, tmp_path):
    monkeypatch.setattr(ai, "model_path", lambda: str(tmp_path / "manca.onnx"))
    ok, why = ai.available()
    assert not ok and "modello" in why


@needs_ai
def test_model_finds_beats_and_downbeats():
    import synth
    audio, sr, truth = synth.live(bars=16)
    beats, downs = ai.ai_beats(ai.session(), audio.mean(axis=1), sr)
    truth = np.asarray(truth)
    hit = np.mean([np.min(np.abs(beats - t)) < 0.07 for t in truth])
    assert hit > 0.9
    assert len(downs) >= 10


# ------------------------------------------------------------ nell'analisi del brano
def _track(tmp_path, ai_on, fn="pickup"):
    import synth
    from beatsync.session import Settings, Track
    from beatsync.wavtags import write_wav
    audio, sr, beats, downs = synth.pickup() if fn == "pickup" else (*synth.live(bars=12), None)
    p = tmp_path / f"{fn}.wav"
    write_wav(str(p), audio, sr, bits=16)
    s = Settings()
    s.ai_downbeat = ai_on
    return Track(str(p), s), downs


def test_off_by_default_and_unchanged(tmp_path):
    from beatsync.session import Settings
    assert Settings().ai_downbeat is False
    assert Settings().ai_beats is True                  # i battiti li controlla l'AI (se c'è)
    t, _ = _track(tmp_path, False)
    t.settings.ai_beats = False
    t.analyze()
    assert t.analysis.downbeat_source == "classica" and t.ai_message is None


# ------------------------------------------------------------ battiti corretti dall'AI
def test_fix_beats_replaces_only_a_wrong_section():
    true = 0.5 + 0.6 * np.arange(120)
    classic = true.copy()
    classic[20:40] += 0.09                              # un tratto fuori tempo di 90 ms
    ai_b = true + 0.02                                  # l'AI: giusta ma 20 ms in ritardo
    nb, from_ai, fixed = ai.fix_beats(classic, ai_b)
    assert fixed == 1 and from_ai.sum() == 20 and len(nb) == 120
    assert np.max(np.abs(nb - true)) < 0.005            # tratto corretto, ritardo dell'AI tolto
    assert np.array_equal(nb[~from_ai], classic[~from_ai])      # il resto non si tocca


def test_fix_beats_ignores_irregular_ai():
    true = 0.5 + 0.6 * np.arange(120)
    classic = true.copy()
    classic[20:40] += 0.09
    ai_b = np.sort(np.concatenate([true, true[20:40] + 0.3]))   # lì l'AI raddoppia
    nb, from_ai, fixed = ai.fix_beats(classic, ai_b)
    assert fixed == 0 and np.array_equal(nb, classic)


def test_fix_beats_keeps_classic_on_drifting_tempo():
    """Brano suonato che accelera e rallenta un po': i battiti classici lo seguono, l'AI
    (più rigida, o con salti) non deve sostituirli."""
    ibi = 0.52 * (1 + 0.02 * np.sin(np.arange(160) / 9))     # tempo che oscilla del ±2%
    classic = 0.5 + np.concatenate([[0], np.cumsum(ibi)])
    steady = classic[0] + np.median(ibi) * np.arange(len(classic))   # AI a tempo fisso
    nb, from_ai, fixed = ai.fix_beats(classic, steady)
    assert fixed == 0 and np.array_equal(nb, classic)
    jumpy = classic.copy()                                   # AI con salti fino al 20%
    jumpy[40:72] += 0.1 * np.sin(np.arange(32))
    nb, from_ai, fixed = ai.fix_beats(classic, jumpy)
    assert fixed == 0 and np.array_equal(nb, classic)


def test_grid_irregularity():
    b = 0.5 + 0.5 * np.arange(65)
    assert ai.grid_irregularity(b, 4) == (0.0, 0)
    b2 = b.copy()
    b2[20:] += 0.1                                           # una battuta più lunga del 5%
    dev, n = ai.grid_irregularity(b2, 4)
    assert n == 1 and 0.04 < dev < 0.06


def test_ai_grid_replaces_offbeat_classic_grid():
    """0.9.7: la griglia la mette l'AI. Analisi classica sui levare (come l'intro di
    «Spank»), AI sul battito: i battiti diventano quelli dell'AI agganciati ai colpi e
    l'«1» è quello votato dall'AI."""
    from types import SimpleNamespace
    sr = 22050
    p = 0.5
    true = 1.0 + p * np.arange(64)
    y = np.zeros(int((true[-1] + 1) * sr), np.float32)
    t = np.arange(int(0.05 * sr)) / sr
    hit = (np.sin(2 * np.pi * 80 * t) * np.exp(-t * 60)).astype(np.float32)
    for x in true:
        i = int(x * sr)
        y[i:i + len(hit)] += hit
    an = SimpleNamespace(beats=true + p / 2, beats_refined=np.ones(64, bool), bpb=4,
                         downbeat_phase=1, downbeat_source="classica", first_bar=0,
                         ai_confidence=float("nan"), phase_scores=[1, 2, 3, 4])
    an.first_down = 1
    ai_b = true + 0.015                             # l'AI a passi di 20 ms: un po' in ritardo
    downs = ai_b[2::4]
    msg = ai.improve_analysis(an, y, sr, beats=True, precomputed=(ai_b, downs))
    assert "Griglia dell'AI" in msg and an.grid_source == "ai"
    assert np.max(np.abs(an.beats - true)) < 0.008      # agganciati all'attacco vero
    assert an.downbeat_phase == 2 and an.downbeat_source == "ai"


def test_fix_beats_agreeing_changes_nothing():
    true = 0.5 + 0.6 * np.arange(80)
    nb, from_ai, fixed = ai.fix_beats(true, true + 0.015)
    assert fixed == 0 and np.array_equal(nb, true)


@needs_ai
def test_ai_beats_message_in_analysis(tmp_path):
    t, _ = _track(tmp_path, False, fn="live")
    t.analyze()
    assert t.ai_message and "Griglia dell'AI" in t.ai_message
    assert t.analysis.grid_source == "ai"


@needs_ai
def test_ai_fixes_pickup_downbeat(tmp_path):
    t_off, downs = _track(tmp_path, False)
    t_off.settings.ai_beats = False                 # solo analisi classica
    t_off.analyze()
    t_on, _ = _track(tmp_path / ".." / tmp_path.name, True)
    t_on.analyze()
    first_true = downs[0]
    # l'analisi classica mette l'«1» fuori posto, l'AI lo trova
    assert abs(t_off.analysis.downbeats[0] - first_true) > 0.1
    assert t_on.analysis.downbeat_source == "ai"
    d = t_on.analysis.downbeats
    assert min(abs(d - first_true)) < 0.03
    assert np.isclose((d[1] - d[0]), 4 * 60 / 110, rtol=0.05)
    # la griglia è dell'AI, sugli stessi colpi dell'analisi classica
    assert t_on.analysis.grid_source == "ai"
    near = [np.min(np.abs(t_on.analysis.beats - x)) for x in t_off.analysis.beats[4:-4]]
    assert np.median(near) < 0.01
    assert any("AI" in v for _, v in t_on.summary_lines())


@needs_ai
def test_ai_source_kept_in_memory(tmp_path, monkeypatch):
    from beatsync import memoria
    from beatsync.session import Track
    monkeypatch.setattr(memoria, "fallback_dir", lambda: str(tmp_path / "cache"))
    t, _ = _track(tmp_path, True)
    t.analyze()
    t2 = Track(t.path, t.settings)
    assert t2.restore()
    assert t2.analysis.downbeat_source == "ai"
    assert t2.analysis.downbeat_phase == t.analysis.downbeat_phase


def test_unavailable_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("BEATSYNC_NO_AI", "1")
    t, _ = _track(tmp_path, True)
    t.analyze()
    assert t.analysis.downbeat_source == "classica"
    assert "non usata" in t.ai_message


def test_uncertain_ai_keeps_classic(tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "available", lambda: (True, ""))
    monkeypatch.setattr(ai, "session", lambda: None)
    t, _ = _track(tmp_path, False)
    t.analyze()
    classic = t.analysis.downbeat_phase
    beats = t.analysis.beats
    # «1» dell'AI sparsi su tutte le fasi: incerta
    monkeypatch.setattr(ai, "ai_beats", lambda s, m, sr: (beats, beats[::3]))
    msg = ai.apply_to_analysis(t.analysis, None, 44100)
    assert "incerta" in msg and t.analysis.downbeat_phase == classic
    assert t.analysis.downbeat_source == "classica"


def test_toggle_needs_new_analysis(tmp_path):
    t, _ = _track(tmp_path, False, fn="live")
    t.analyze()
    s = t.settings.copy()
    s.ai_downbeat = True
    assert t.apply_settings(s) is True


def test_cli_flag(tmp_path, monkeypatch):
    from beatsync import cli
    import synth
    from beatsync.wavtags import write_wav
    audio, sr, _ = synth.live(bars=8)
    src = tmp_path / "c.wav"
    write_wav(str(src), audio, sr, bits=16)
    args = cli.build_parser().parse_args([str(src), "-o", str(tmp_path / "c_sync.wav"), "--ai",
                                          "--no-report"])
    assert args.ai
    logs = []
    cli.process(str(src), str(tmp_path / "c_sync.wav"), args, log=logs.append)
    assert any("AI" in x for x in logs)
    assert (tmp_path / "c_sync.wav").exists()


def test_self_test_writes_result(tmp_path):
    out = tmp_path / "verifica.txt"
    ai.self_test(str(out))
    txt = out.read_text("utf-8")
    assert "disponibile=" in txt
    if OK:
        assert "ok" in txt.splitlines()[-1]


def test_accordo_con_l_ai():
    """«Confermati» solo se l'AI è davvero d'accordo; a 2/3 del tempo non lo è."""
    from beatsync import ai
    vero = np.arange(0, 120, 60 / 116.0)
    assert ai.agreement(vero, vero + 0.012)[0] > 0.95
    lento = np.arange(0, 120, 60 / 77.3)
    frac, bpm = ai.agreement(lento, vero + 0.012)
    assert frac < 0.8 and abs(bpm - 116) < 1


def test_ai_in_parallelo_si_ferma(monkeypatch):
    """L'AI in un thread suo: dà il risultato, oppure si ferma quando non serve."""
    import threading
    import time
    from beatsync import ai
    monkeypatch.setattr(ai, "session", lambda: object())

    def lento(sess, mono, sr, stop=None):
        for _ in range(200):
            if stop is not None and stop.is_set():
                raise ai.Interrotta()
            time.sleep(0.01)
        return np.array([1.0]), np.array([1.0])
    monkeypatch.setattr(ai, "ai_beats", lento)
    j = ai.InParallelo(np.zeros(10), 44100)
    j.cancel()
    t0 = time.time()
    with pytest.raises(ai.Interrotta):
        j.wait()
    assert time.time() - t0 < 1.0
    j = ai.InParallelo(np.zeros(10), 44100)
    b, d = j.wait()
    assert b[0] == 1.0 and j.seconds > 1.0
    assert not any(t.name == "BeatSync-AI" for t in threading.enumerate())


def _brano_finto(tmp_path, fn):
    sys.path.insert(0, os.path.dirname(__file__))
    import synth
    from beatsync.wavtags import write_wav
    audio, sr, truth = fn()
    p = tmp_path / "b.wav"
    write_wav(str(p), audio, sr, bits=16)
    return str(p), truth


def test_ai_saltata_se_l_analisi_e_sicura(tmp_path, monkeypatch):
    """Semaforo verde dall'analisi classica: l'AI si ferma e non si aspetta."""
    import time
    import synth
    from beatsync.session import Settings, Track
    monkeypatch.setattr(ai, "available", lambda: (True, ""))
    monkeypatch.setattr(ai, "_session", object())

    def lentissima(sess, mono, sr, stop=None):
        for _ in range(3000):
            if stop is not None and stop.is_set():
                raise ai.Interrotta()
            time.sleep(0.01)
        raise AssertionError("l'AI non è stata fermata")
    monkeypatch.setattr(ai, "ai_beats", lentissima)
    path, _ = _brano_finto(tmp_path, lambda: synth.electronic_syncopated(bars=16))
    t = Track(path, Settings(ai_beats=False, ai_downbeat=True))   # solo «1» con l'AI
    t.load()
    t0 = time.time()
    t.analyze()
    if t.reliability()[0] == "verde":
        assert t.ai_message.startswith("AI non necessaria") and time.time() - t0 < 25
        assert "battiti AI" not in t.timings
    else:                                    # non sicura: l'AI si aspetta (qui va in errore)
        assert "AI" in (t.ai_message or "")


def test_ai_aspettata_se_l_analisi_e_dubbia(tmp_path, monkeypatch):
    """Semaforo non verde: si aspetta l'AI e se ne usano i battiti (qui uguali)."""
    import synth
    from beatsync import session
    from beatsync.session import Settings, Track
    monkeypatch.setattr(ai, "available", lambda: (True, ""))
    monkeypatch.setattr(ai, "_session", object())
    path, truth = _brano_finto(tmp_path, lambda: synth.live(bars=12))
    monkeypatch.setattr(Track, "reliability", lambda self: ("giallo", ["prova"]))
    visti = {}

    def finta(sess, mono, sr, stop=None):
        visti["ok"] = True
        return np.asarray(truth["beats"] if isinstance(truth, dict) else truth, float), np.array([])
    monkeypatch.setattr(ai, "ai_beats", finta)
    t = Track(path, Settings())
    t.load()
    t.analyze()
    assert visti.get("ok") and "battiti AI" in t.timings and "attesa AI" in t.timings_text()
    assert "AI" in t.ai_message and not t.ai_message.startswith("AI non necessaria")


def test_l_ai_non_cambia_un_uno_classico_sicuro():
    """«1» classico sicuro e AI incerta (62%): resta il classico e si segnala; l'AI
    decide se è sicura (≥80%) o se il classico è incerto. (Pulstar e Chilly, 0.9.6)"""
    from types import SimpleNamespace
    beats = np.arange(64) * 0.5

    def an(conf_classico):
        return SimpleNamespace(beats=beats, bpb=4, downbeat_phase=0,
                               downbeat_confidence=conf_classico, downbeat_source="classic")

    def downs(quota):              # «1» dell'AI: quota sulla fase 1, il resto sulla fase 0
        n = 16
        k = int(round(quota * n))
        return np.array([beats[4 * i + 1] for i in range(k)] +
                        [beats[4 * i] for i in range(k, n)])
    a = an(2.3)
    msg = ai.decide_downbeat(a, downs(0.62))
    assert a.downbeat_phase == 0 and a.ai_downbeat_disagree and "resta quello classico" in msg
    a = an(2.3)
    msg = ai.decide_downbeat(a, downs(0.85))
    assert a.downbeat_phase == 1 and a.downbeat_source == "ai" and "diverso" in msg
    a = an(0.3)                                       # classico incerto: decide l'AI
    ai.decide_downbeat(a, downs(0.62))
    assert a.downbeat_phase == 1
    a = an(2.3)                                       # d'accordo
    msg = ai.decide_downbeat(a, downs(0.0))
    assert a.downbeat_phase == 0 and "confermato" in msg and not a.ai_downbeat_disagree


def test_regularize_fixes_wrong_count_and_roll():
    """Griglia dell'AI con un battito in più su 13 (passo 483 invece di 519) e un rullo
    di tamburi letto a 414 ms: quei tratti tornano regolari, il resto non si tocca."""
    p = 0.519
    good = 1.0 + p * np.arange(120)
    b = list(good[:40])
    b += list(good[40] + (good[53] - good[40]) * np.arange(14) / 14)   # 14 battiti dove ce ne stanno 13
    b += list(good[53:80])
    b += list(good[80] + 0.414 * np.arange(1, 5))                     # rullo: 4 battiti a 414 ms
    b += list(good[84:])
    b = np.array(sorted(b))
    nb, nr, n = ai.regularize(b, np.ones(len(b), bool))
    assert n == 2
    assert len(nb) == len(good)
    assert np.max(np.abs(nb - good)) < 0.03
    same, _, n0 = ai.regularize(good, np.ones(len(good), bool))
    assert n0 == 0 and np.array_equal(same, good)


def test_ai_double_beats_removed_before_snapping():
    """«Special Agent Man»: in un tratto l'AI mette un battito in più 80 ms prima di ogni
    battito. Si tolgono i doppi seguendo la griglia di prima, non si inventano tempi nuovi."""
    p = 0.6
    true = 1.0 + p * np.arange(100)
    doppi = true[40:60] - 0.08
    b = np.sort(np.concatenate([true, doppi]))
    nb, _, tolti = ai.drop_doubles(b, np.zeros(len(b), bool))
    assert tolti == 20
    assert np.max(np.abs(nb - true)) < 1e-9


def test_secondo_aggancio_trova_i_colpi_lontani_dall_ai():
    """Battiti messi a metà tra i vicini (l'AI era a più di 35 ms dal colpo): il secondo
    aggancio li porta sul colpo; quelli già agganciati non si muovono."""
    sr = 22050
    colpi = 0.5 + np.arange(40) * 0.6 + np.random.default_rng(3).normal(0, 0.007, 40)
    y = np.zeros(int(26 * sr))
    for c in colpi:
        i = int(c * sr)
        y[i:i + 400] += np.exp(-np.arange(400) / 80.0) * np.sin(np.arange(400) * 0.3)
    agg = np.ones(40, bool)
    agg[5:9] = agg[20:22] = False
    beats = colpi.copy()
    idx = np.arange(40)
    beats[~agg] = np.interp(idx[~agg], idx[agg], colpi[agg])   # a metà tra i vicini
    assert np.max(np.abs(beats - colpi)[~agg]) > 0.008
    nb, nr = ai.second_snap(y, sr, beats, agg)
    assert nr.all()
    assert np.max(np.abs(nb - colpi)) < 0.004
    assert np.allclose(nb[agg], beats[agg], atol=0.004)
