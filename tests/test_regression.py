"""Test automatici di BeatSync su brani sintetici con la verità nota.

python -m pytest tests -q      oppure      python tests/test_regression.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync.analysis import analyze, refine_beats, to_mono  # noqa: E402
from beatsync.warp import build_plan, render  # noqa: E402


def _phase_error_ms(beats, truth):
    """Distanza di ogni battito rilevato dal battito vero più vicino (ms)."""
    idx = np.searchsorted(truth, beats).clip(1, len(truth) - 1)
    d = np.minimum(np.abs(beats - truth[idx - 1]), np.abs(beats - truth[idx]))
    return d * 1000.0


def _output_grid_dev_ms(y, sr, plan, skip=1):
    """Scarto degli attacchi in uscita dalla griglia teorica (ms), solo sugli «1»."""
    T = plan.bar_len
    first = plan.first_downbeat_out / sr
    exp = first + np.arange(int((len(y) / sr - first) / T)) * T
    exp = exp[(exp > 0.05) & (exp < len(y) / sr - 0.3)][skip:]
    meas, ok = refine_beats(to_mono(y), sr, exp.copy(), search=0.03)
    return 1000.0 * (meas[ok] - exp[ok])


def test_live_drums_land_on_grid():
    audio, sr, truth = synth.live()
    an = analyze(audio, sr)
    plan = build_plan(audio, sr, an)
    assert not plan.steady_tempo
    y, engine = render(audio, sr, plan)
    assert engine.startswith("splice")
    dev = _output_grid_dev_ms(y, sr, plan)
    assert len(dev) > 10
    assert np.percentile(np.abs(dev), 95) < 4.0, dev


def test_live_cuts_are_few_and_clean():
    from beatsync import warp
    audio, sr, truth = synth.live(seed=5)
    plan = build_plan(audio, sr, analyze(audio, sr))
    warp.splice(audio, sr, plan)
    st = warp.splice.last_stats
    beats = len(truth)
    assert st["tagli"] < 0.85 * beats, st
    assert st["artefatto_medio_db"] < -9.0, st


def test_steady_syncopated_is_not_cut():
    audio, sr, truth = synth.electronic_syncopated()
    an = analyze(audio, sr)
    # nessun salto di fase: tutti i battiti rilevati sulla stessa fase della verità
    err = _phase_error_ms(an.beats, truth)
    assert np.percentile(err, 95) < 30.0, np.percentile(err, 95)
    plan = build_plan(audio, sr, an)
    assert plan.steady_tempo
    assert abs(plan.bpm_raw_median - 92.03) < 0.15
    assert len(plan.flagged_bars) == 0
    y, engine = render(audio, sr, plan)
    assert "ricampionamento" in engine


def test_tempo_change_gets_two_sections():
    from beatsync.warp import out_beat_times
    audio, sr, truth = synth.tempo_change()
    plan = build_plan(audio, sr, analyze(audio, sr))
    assert plan.sections and [x["bpm"] for x in plan.sections] == [120.0, 100.0]
    y, _ = render(audio, sr, plan)
    tt, dd = out_beat_times(plan)
    meas, ok = refine_beats(to_mono(y), sr, tt[dd].copy(), search=0.03)
    dev = 1000.0 * (meas[ok] - tt[dd][ok])
    assert ok.sum() > 20 and np.percentile(np.abs(dev), 95) < 4.0


def test_breathing_tempo_stays_one_section():
    for seed in (3, 4, 5):
        audio, sr, _ = synth.live(seed=seed, bars=40, drift=3.0)
        plan = build_plan(audio, sr, analyze(audio, sr))
        assert not plan.sections, seed


def test_dj_grid_with_sections(tmp_path):
    from beatsync import djgrid
    audio, sr, _ = synth.tempo_change()
    plan = build_plan(audio, sr, analyze(audio, sr))
    marks = djgrid.tempo_markers(plan, sr)
    assert [m[1] for m in marks] == [120.0, 100.0]
    data = djgrid.serato_beatgrid(marks[0][1], marks[0][0], marks)
    assert data[2:6] == (2).to_bytes(4, "big")


def test_update_version_compare():
    from beatsync.update import is_newer
    assert is_newer("v0.6.1", "0.6.0")
    assert is_newer("v1.0", "0.9.9")
    assert not is_newer("v0.6", "0.6.0")
    assert not is_newer("v0.5.1", "0.6.0")


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except AssertionError as e:
                fails += 1
                print("FAIL", name, str(e)[:200])
    sys.exit(1 if fails else 0)


def test_steady_track_slightly_off_is_resampled_not_spliced():
    """Brano a tempo fisso a 110,35 BPM portato a 110: niente cuciture (prima ne faceva
    una a ogni battuta, che sulle tracce dense si sente come distorsione)."""
    from beatsync import warp
    from beatsync.session import Settings, make_plan
    import synth
    audio, sr, truth = synth.electronic_syncopated(bpm=110.35, bars=16)
    an = analyze(audio, sr)
    plan = make_plan(audio, sr, an, Settings())
    assert plan.steady_tempo and plan.bpm_target == 110
    warp.splice.last_stats = None
    y, used = warp.render(audio, sr, plan)
    assert "ricampionamento" in used and warp.splice.last_stats is None
    assert len(y) == plan.out_len


def test_live_slightly_variable_is_resampled_not_spliced():
    """Brano dal vivo che varia di poco: ricampionamento a velocità variabile, niente tagli,
    «1» in griglia e intonazione che si sposta al massimo di qualche decina di centesimi."""
    from beatsync import warp
    audio, sr, truth = synth.live()
    plan = build_plan(audio, sr, analyze(audio, sr))
    assert not plan.steady_tempo
    y, engine = render(audio, sr, plan)
    assert "velocità variabile" in engine, engine
    dev = _output_grid_dev_ms(y, sr, plan)
    assert np.percentile(np.abs(dev), 95) < 3.0, dev
    d = np.gradient(warp.source_map(plan))[:: sr // 100]
    assert np.max(np.abs(1200 * np.log2(d))) < 60.0


def test_steady_fit_rejects_slow_drift_at_end():
    """Brano a tempo fisso che negli ultimi battiti scivola fino a +50 ms
    (es. Masimba Bele): non è a tempo fisso, altrimenti la fine esce dalla griglia."""
    from beatsync.warp import steady_tempo_fit
    rng = np.random.default_rng(0)
    n, per = 800, 60 / 125
    k = np.arange(n)
    ok = np.ones(n, bool)
    for noise in (0.005, 0.010):
        fixed = per * k + rng.normal(0, noise, n)
        assert steady_tempo_fit(fixed, ok) is not None
        drift = fixed + np.clip((k - 680) / 120, 0, 1) * 0.050
        assert steady_tempo_fit(drift, ok) is None


def test_tempo_between_two_frames():
    """Un battito che cade a metà tra due frame (116 BPM ≈ 44,5 frame) non deve perdere
    contro i due terzi del tempo (77 BPM, su un frame intero): il caso di «Chilly - For
    Your Love», letto a 77 BPM fino alla 0.9.6."""
    from beatsync.analysis import FPS, estimate_tempo
    period = 60.0 * FPS / 116.0
    n = int(period * 400)
    env = np.zeros(n)
    rng = np.random.default_rng(4)
    for k in range(int(n / period) - 1):
        x = k * period
        i = int(x)
        env[i] += 1.0 - (x - i)          # impulso diviso tra i due frame vicini
        env[i + 1] += x - i
        if k % 3 == 0:                   # accento ogni tre battiti (dà forza a 77 BPM)
            env[i] += 0.6
    env += 0.05 * rng.random(n)
    bpm, _period = estimate_tempo(env, low=env)
    assert abs(bpm - 116.0) < 0.6, bpm


def test_intro_with_wrong_tempo_is_rebuilt():
    """Intro con pochi colpi: il tracciamento la prolunga a 517 ms mentre la musica va a
    519,5 ms. Va rifatta con il tempo misurato, partendo dal primo tratto giusto; il resto
    non si tocca."""
    from beatsync.analysis import fix_edge_tempo, FPS
    p = 0.5195
    true = 1.0 + p * np.arange(200)
    env = np.zeros(int((true[-1] + 2) * FPS))
    rng = np.random.default_rng(3)
    for k, t in enumerate(true):
        i = int(round(t * FPS))
        env[i] += 1.0 if k >= 40 else 0.4             # intro più debole
        env[int(round((t + p / 2) * FPS))] += 0.3     # controtempo
    env += 0.05 * rng.random(len(env))
    beats = true.copy()
    beats[:64] = true[64] - 0.517 * (64 - np.arange(64))   # intro a 517 ms, giusta solo in fondo
    fixed, idx = fix_edge_tempo(beats, env)
    assert len(idx) and idx.max() < 64
    assert np.max(np.abs(fixed[:64] - true[:64])) < 0.015
    assert np.array_equal(fixed[64:], beats[64:])


def test_steady_grid_is_not_touched_by_edge_tempo():
    from beatsync.analysis import fix_edge_tempo, FPS
    p = 0.5
    true = 0.5 + p * np.arange(160)
    env = np.zeros(int((true[-1] + 2) * FPS))
    for t in true:
        env[int(round(t * FPS))] += 1.0
    fixed, idx = fix_edge_tempo(true, env)
    assert len(idx) == 0 and np.array_equal(fixed, true)


def test_steady_fit_checks_all_beats():
    """Battiti affidabili quasi tutti nella seconda metà: la retta che va bene lì non deve
    essere presa per buona se nella prima metà si scosta di 100 ms e più."""
    from beatsync.warp import steady_tempo_fit
    k = np.arange(400)
    beats = 1.0 + 0.5195 * k
    beats[:200] += np.linspace(0.18, 0.0, 200)        # prima metà: un tempo un po' diverso
    refined = np.zeros(400, bool)
    refined[220:] = True
    refined[::40] = True
    assert steady_tempo_fit(beats, refined) is None
    straight = 1.0 + 0.5195 * k
    assert steady_tempo_fit(straight, refined) is not None
