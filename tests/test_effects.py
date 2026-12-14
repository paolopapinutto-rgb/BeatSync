"""Effetti: equalizzatore a 5 bande, interruttori dei singoli effetti, nessun clipping."""
import os
import sys
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from beatsync import effects  # noqa: E402
from beatsync.effects import EQ_BANDS  # noqa: E402
from beatsync.session import Settings  # noqa: E402

SR = 44100


def _sine(f, sec=1.5, amp=0.25, stereo=True):
    t = np.arange(int(sec * SR)) / SR
    x = (amp * np.sin(2 * np.pi * f * t)).astype(np.float32)
    return np.stack([x, x * 0.8], axis=1) if stereo else x


def _level_db(x, f):
    """Livello (dB) della sinusoide a frequenza f, misurato con la FFT al centro del file."""
    m = x if x.ndim == 1 else x[:, 0]
    n = len(m)
    seg = m[n // 4: 3 * n // 4].astype(np.float64)
    win = np.hanning(len(seg))
    spec = np.abs(np.fft.rfft(seg * win))
    k = int(round(f * len(seg) / SR))
    return 20 * np.log10(spec[max(0, k - 2):k + 3].max() + 1e-12)


def _fx(**kw):
    s = Settings()
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def test_flat_eq_is_identity():
    x = _sine(1000)
    assert effects.equalizer(x, SR, (0, 0, 0, 0, 0)) is x
    y, g = effects.apply(x, SR, _fx(fx_enabled=True, fx_width_on=False, fx_warmth_on=False,
                                    fx_eq_on=True, fx_eq=(0, 0, 0, 0, 0)))
    assert g == 0.0 and np.array_equal(y, x)


@pytest.mark.parametrize("band", range(5))
@pytest.mark.parametrize("gain", [6.0, -6.0, 3.0])
def test_band_gain_measured(band, gain):
    f0 = EQ_BANDS[band][0]
    # per i filtri a scaffale si misura dentro la zona piatta, lontano dal ginocchio
    f = {0: 40.0, 4: 15000.0}.get(band, f0)
    x = _sine(f, amp=0.1)
    gains = [0.0] * 5
    gains[band] = gain
    y = effects.equalizer(x, SR, gains)
    got = _level_db(y, f) - _level_db(x, f)
    assert abs(got - gain) <= 1.0, f"banda {f0} Hz: atteso {gain} dB, misurato {got:.2f} dB"


def test_other_bands_untouched():
    """+6 dB a 1 kHz non deve toccare 80 Hz né 10 kHz più di 1 dB."""
    for f in (60.0, 12000.0):
        x = _sine(f, amp=0.1)
        y = effects.equalizer(x, SR, (0, 0, 6, 0, 0))
        assert abs(_level_db(y, f) - _level_db(x, f)) < 1.0


def test_eq_clamped_to_6db():
    x = _sine(1000, amp=0.05)
    y = effects.equalizer(x, SR, (0, 0, 20, 0, 0))
    assert _level_db(y, 1000) - _level_db(x, 1000) <= 6.5


@pytest.mark.parametrize("stereo", [True, False])
def test_no_clipping(stereo):
    x = _sine(80, amp=0.98, stereo=stereo)
    s = _fx(fx_enabled=True, fx_eq_on=True, fx_eq=(6, 6, 6, 6, 6), fx_warmth=1.0, fx_width=1.6)
    y, g = effects.apply(x, SR, s)
    assert y.dtype == np.float32 and y.shape == x.shape
    assert np.max(np.abs(y)) <= 10 ** (-0.3 / 20) + 1e-6
    assert g < 0
    assert np.all(np.isfinite(y))


def test_each_switch_controls_only_its_effect():
    rng = np.random.default_rng(0)
    x = (rng.standard_normal((SR, 2)) * 0.05).astype(np.float32)
    base = dict(fx_enabled=True, fx_width=1.5, fx_warmth=0.8, fx_eq=(4, 0, -3, 0, 2))
    on = dict(fx_width_on=True, fx_warmth_on=True, fx_eq_on=True)
    assert effects.active_effects(_fx(**base, **on)) == ["stereo", "calore", "eq"]
    ref = x.astype(np.float64)
    expected = {
        "fx_width_on": lambda: effects.warmth(effects.equalizer(ref, SR, base["fx_eq"]), SR, 0.8),
        "fx_warmth_on": lambda: effects.stereo_width(effects.equalizer(ref, SR, base["fx_eq"]),
                                                     SR, 1.5),
        "fx_eq_on": lambda: effects.warmth(effects.stereo_width(ref, SR, 1.5), SR, 0.8),
    }
    for off, exp in expected.items():
        s = _fx(**base, **dict(on, **{off: False}))
        y, g = effects.apply(x, SR, s)
        assert g == 0.0
        assert np.allclose(y, exp().astype(np.float32), atol=1e-6), off
    # interruttore generale spento: nulla cambia, anche con tutto abilitato
    y, g = effects.apply(x, SR, _fx(**dict(base, fx_enabled=False), **on))
    assert y is x and g == 0.0


def test_width_does_nothing_on_mono():
    x = _sine(1000, stereo=False)
    y, _ = effects.apply(x, SR, _fx(fx_enabled=True, fx_width_on=True, fx_warmth_on=False,
                                    fx_width=1.6))
    assert np.allclose(y, x, atol=1e-6)


def test_eq_mono_and_stereo_same_curve():
    xm = _sine(250, stereo=False, amp=0.1)
    xs = _sine(250, stereo=True, amp=0.1)
    g = (0, 5, 0, 0, 0)
    dm = _level_db(effects.equalizer(xm, SR, g), 250) - _level_db(xm, 250)
    ds = _level_db(effects.equalizer(xs, SR, g), 250) - _level_db(xs, 250)
    assert abs(dm - ds) < 0.05


def test_cli_eq_parse():
    from beatsync.cli import _parse_eq
    assert _parse_eq("") == (0.0,) * 5
    assert _parse_eq("1,-2") == (1.0, -2.0, 0.0, 0.0, 0.0)
    assert _parse_eq("1;2;3;4;5;6") == (1.0, 2.0, 3.0, 4.0, 5.0)


def test_old_settings_object_still_works():
    """Un oggetto impostazioni senza i nuovi campi (come nella 0.6) applica stereo + calore."""
    old = SimpleNamespace(fx_enabled=True, fx_width=1.3, fx_warmth=0.4)
    assert effects.active_effects(old) == ["stereo", "calore"]


# ------------------------------------------------------------ compressore e volume finale
def _drums(sec=8.0, stereo=True, seed=3):
    """Colpi forti e parte di fondo più bassa: il caso in cui il compressore lavora."""
    rng = np.random.default_rng(seed)
    n = int(sec * SR)
    t = np.arange(n) / SR
    y = 0.12 * np.sin(2 * np.pi * 220 * t) + 0.02 * rng.standard_normal(n)
    for k in range(int(sec * 2)):
        p = int(k * SR / 2)
        m = min(n - p, int(0.08 * SR))
        y[p:p + m] += 0.85 * np.exp(-np.arange(m) / (0.02 * SR)) * np.sin(2 * np.pi * 60 * np.arange(m) / SR)
    y = y.astype(np.float32)
    return np.stack([y, y * 0.9], axis=1) if stereo else y


def _crest_db(x):
    m = x if x.ndim == 1 else x.mean(axis=1)
    return 20 * np.log10(np.max(np.abs(m)) / np.sqrt(np.mean(m.astype(np.float64) ** 2)))


@pytest.mark.parametrize("stereo", [True, False])
def test_compressor_gentle(stereo):
    x = _drums(stereo=stereo)
    y = effects.compressor(x, SR, 0.5)
    assert y.shape == x.shape and np.all(np.isfinite(y))
    assert np.isclose(np.max(np.abs(y)), np.max(np.abs(x)), rtol=1e-6)    # picco invariato
    d = _crest_db(x) - _crest_db(y)
    assert 0.5 < d <= effects.COMP_MAX_GR_DB + 0.5, d                     # leggero, ma lavora
    # più quantità = più compressione, sempre entro il massimo
    assert _crest_db(effects.compressor(x, SR, 1.0)) <= _crest_db(y) + 1e-6


def test_compressor_off_and_quiet_signal():
    x = _drums()
    assert effects.compressor(x, SR, 0.0) is x
    s = _fx(fx_enabled=True, fx_width_on=False, fx_warmth_on=False, fx_comp_on=False, fx_comp=0.8)
    y, g = effects.apply(x, SR, s)
    assert y is x and g == 0.0
    # sinusoide costante: niente sopra la soglia relativa → quasi identica
    sine = _sine(440, amp=0.5)
    out = effects.compressor(sine, SR, 0.3)
    assert np.allclose(out, sine, atol=1e-3)


def test_compressor_fast_on_long_track():
    import time
    x = np.tile(_drums(sec=10.0), (24, 1))           # 4 minuti stereo
    t0 = time.time()
    effects.compressor(x, SR, 0.4)
    assert time.time() - t0 < 12.0       # margine per i runner lenti (Mac Intel)


@pytest.mark.parametrize("amp", [0.1, 0.5, 0.99])
def test_normalize_to_minus_0_3(amp):
    x = _sine(1000, amp=amp)
    y, g = effects.apply(x, SR, _fx(fx_enabled=False, normalize=True, norm_mode="peak"))
    peak_db = 20 * np.log10(np.max(np.abs(y)))
    assert abs(peak_db - (-0.3)) < 0.01
    assert abs(g - (-0.3 - 20 * np.log10(amp))) < 0.01
    # solo volume: la forma d'onda è la stessa
    assert np.allclose(y / np.max(np.abs(y)), x / np.max(np.abs(x)), atol=1e-5)


def test_normalize_after_effects_and_report_order():
    x = _drums()
    s = _fx(fx_enabled=True, fx_width_on=True, fx_warmth_on=True, fx_comp_on=True, fx_comp=0.4,
            normalize=True, norm_mode="peak")
    assert effects.active_effects(s) == ["stereo", "calore", "comp"]
    y, _ = effects.apply(x, SR, s)
    assert abs(20 * np.log10(np.max(np.abs(y))) + 0.3) < 0.01


@pytest.mark.parametrize("sr", [44100, 48000, 96000])
def test_loudness_ebu_reference(sr):
    """EBU Tech 3341, caso 1: sinusoide a 1 kHz a −23 dBFS sui due canali = −23 LUFS."""
    t = np.arange(sr * 20) / sr
    a = 10 ** (-23 / 20)
    x = np.stack([a * np.sin(2 * np.pi * 1000 * t)] * 2, axis=1)
    assert abs(effects.loudness_lufs(x, sr) + 23.0) < 0.1
    # la soglia relativa ignora le pause: con 20 s di silenzio in più non cambia
    xs = np.concatenate([x, np.zeros_like(x)])
    assert abs(effects.loudness_lufs(xs, sr) + 23.0) < 0.1
    assert effects.loudness_lufs(np.zeros((sr * 2, 2)), sr) == float("-inf")


def test_lufs_target_default_minus_14():
    x = _drums(sec=6.0) * 0.3
    s = _fx(fx_enabled=False, normalize=True)
    assert s.norm_mode == "lufs" and s.lufs_target == -14.0
    info = {}
    y, g = effects.apply(x, SR, s, info=info)
    peak_db = 20 * np.log10(np.max(np.abs(y)))
    assert peak_db <= -0.3 + 1e-3
    if info["fermato_dal_picco"]:
        assert abs(peak_db + 0.3) < 0.01 and info["lufs_dopo"] < -14.0
    else:
        assert abs(effects.loudness_lufs(y, SR) + 14.0) < 0.1
    assert np.allclose(y / np.max(np.abs(y)), x / np.max(np.abs(x)), atol=1e-5)  # solo volume


def test_lufs_turns_loud_track_down_and_quiet_up_to_peak():
    x = _sine(1000, sec=5.0, amp=0.9)                  # sinusoide forte: ~ −3 LUFS
    y, g = effects.apply(x, SR, _fx(normalize=True, lufs_target=-14.0))
    assert g < -8 and abs(effects.loudness_lufs(y, SR) + 14.0) < 0.1
    q = _drums(sec=6.0) * 0.02                          # batteria piano e molto dinamica
    info = {}
    y, g = effects.apply(q, SR, _fx(normalize=True, lufs_target=-8.0), info=info)
    assert info["fermato_dal_picco"] and abs(20 * np.log10(np.max(np.abs(y))) + 0.3) < 0.01


def test_everything_off_is_identical():
    x = _drums()
    y, g = effects.apply(x, SR, Settings())
    assert y is x and g == 0.0
