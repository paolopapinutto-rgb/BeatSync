import numpy as np

from beatsync.waveform import Peaks



def test_bands_show_the_attack_in_each_band():
    """Cassa (bassi), rullante (medi) e charleston (acuti) in tempi diversi: ogni banda
    si accende dove c'è il suo strumento."""
    sr = 44100
    t = np.arange(int(sr * 0.25)) / sr
    y = np.zeros(sr * 3, np.float32)
    y[sr // 2:sr // 2 + len(t)] += np.sin(2 * np.pi * 60 * t) * np.exp(-t * 20)
    rng = np.random.default_rng(0)
    from scipy import signal
    hat = signal.lfilter(*signal.butter(4, 6000 / (sr / 2), "high"), rng.standard_normal(len(t)))
    y[2 * sr:2 * sr + len(t)] += (hat * np.exp(-t * 40)).astype(np.float32)
    pk = Peaks(y, sr)
    low, mid, high = pk.bands(0, 3, 300)
    i_kick, i_hat = 50, 200                      # 0,5 s e 2,0 s
    assert low[i_kick:i_kick + 5].max() > 0.5 and high[i_kick:i_kick + 5].max() < 0.2
    assert high[i_hat:i_hat + 5].max() > 0.5 and low[i_hat:i_hat + 5].max() < 0.2
    assert low.shape == mid.shape == high.shape == (300,)
