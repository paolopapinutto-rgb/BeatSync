"""Ascolto: salto immediato (seek) senza fermare la scheda audio (sounddevice finto)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from beatsync.player import Player  # noqa: E402


class _Stop(Exception):
    pass


class _FakeStream:
    def __init__(self, samplerate, channels, dtype, callback, latency):
        self.cb, self.channels, self.kw_latency = callback, channels, latency
        self.active, self.time, self.latency = False, 0.0, 0.0
        self.started = 0

    def start(self):
        self.active = True
        self.started += 1

    def abort(self):
        self.active = False

    def close(self):
        pass

    def block(self, frames=256):
        out = np.zeros((frames, self.channels), np.float32)
        ti = type("TI", (), {"outputBufferDacTime": self.time})
        try:
            self.cb(out, frames, ti, None)
        except _Stop:
            self.active = False
        return out


class _FakeSD:
    CallbackStop = _Stop

    def __init__(self):
        self.streams = []

    def OutputStream(self, **kw):
        s = _FakeStream(**kw)
        self.streams.append(s)
        return s


def _player():
    p = Player.__new__(Player)
    Player.__init__(p)
    p._sd = _FakeSD()
    p.backend = "sounddevice"
    return p


def test_seek_jumps_without_restarting():
    sr = 1000
    audio = (np.arange(10 * sr) / sr).astype(np.float32)[:, None] / 20  # valore = tempo/20
    p = _player()
    y = Player.prepare(audio)
    p.play(y, sr, 2.0, prepared=True)
    st = p._sd.streams[0]
    out = st.block()
    assert out[0, 0] == 0.0                          # entra con la dissolvenza di 10 ms
    assert abs(out[10, 0] * 20 - 2.010) < 1e-3
    assert p.seek(7.5)
    assert abs(p.position() - 7.5) < 1e-3          # subito, prima del blocco dopo
    out = st.block()
    assert abs(out[0, 0] * 20 - 2.256) < 1e-3       # dissolvenza incrociata dal punto di prima…
    assert abs(out[10, 0] * 20 - 7.510) < 1e-3      # …a quello nuovo, in 10 ms
    assert len(p._sd.streams) == 1 and st.started == 1   # stessa scheda, mai fermata
    p.stop()
    assert not p.seek(1.0)                          # da fermo non salta


def test_prepare_clips_and_adds_channel():
    y = Player.prepare(np.array([0.5, 2.0, -3.0]))
    assert y.shape == (3, 1) and y.dtype == np.float32
    assert y.max() == 1.0 and y.min() == -1.0


def test_click_mixed_live_and_volume_changes_at_once():
    sr = 1000
    audio = np.full((5 * sr, 1), 0.1, np.float32)
    click = np.zeros(5 * sr, np.float32)
    click[::500] = 1.0                               # un clic ogni mezzo secondo
    p = _player()
    p.play(audio, sr, 0.0, prepared=True, click=click, click_gain=0.0)
    st = p._sd.streams[0]
    out = st.block(500)
    assert np.allclose(out[10:, 0], 0.1)             # metronomo spento (dopo la dissolvenza)
    assert p.set_click_gain(0.5)                     # dal vivo, senza ripartire
    out = st.block(500)
    assert abs(out[0, 0] - 0.6) < 1e-6 and abs(out[1, 0] - 0.1) < 1e-6
    p.set_click_gain(2.0)
    out = st.block(500)
    assert out[0, 0] == 1.0                          # mai oltre il massimo
    assert len(p._sd.streams) == 1 and st.started == 1


def test_scambio_ab_senza_interruzioni(monkeypatch):
    """A/B: il lettore passa all'altro audio nello stesso blocco, con una dissolvenza,
    senza chiudere l'uscita audio e dal punto chiesto."""
    import types
    import numpy as np

    class Flusso:
        def __init__(self, samplerate, channels, dtype, callback, latency):
            self.cb, self.active, self.time, self.latency = callback, True, 0.0, 0.01

        def start(self):
            pass

        def abort(self):
            self.active = False

        def close(self):
            pass
    sd = types.SimpleNamespace(OutputStream=Flusso, CallbackStop=Exception,
                               query_devices=lambda: None)
    monkeypatch.setitem(sys.modules, "sounddevice", sd)
    from beatsync.player import Player
    p = Player()
    assert p.backend == "sounddevice"
    sr = 44100
    a = np.full((sr * 5, 2), 0.5, np.float32)
    b = np.full((sr * 5, 2), -0.5, np.float32)
    p.play(a, sr, 1.0, prepared=True)
    flusso = p._stream
    out = np.zeros((512, 2), np.float32)
    ti = types.SimpleNamespace(outputBufferDacTime=0.0)
    flusso.cb(out, 512, ti, None)
    assert out[0, 0] == 0.0 and out[-1, 0] == 0.5   # entra con la dissolvenza
    flusso.cb(out, 512, ti, None)
    assert out[0, 0] == 0.5
    assert p.switch(b, sr, 2.0, prepared=True)
    assert abs(p.position() - 2.0) < 1e-9
    flusso.cb(out, 512, ti, None)
    assert p._stream is flusso                      # l'uscita audio non si è chiusa
    assert out[0, 0] == 0.5 and out[-1, 0] == -0.5   # dissolvenza dal vecchio al nuovo
    assert np.all(np.diff(out[:Player.XFADE, 0]) <= 1e-6)
    assert p._idx == sr * 2 + 512
    assert p.seek(3.0)                                  # salto: dissolvenza sullo stesso audio
    flusso.cb(out, 512, ti, None)
    assert p._idx == sr * 3 + 512 and out[-1, 0] == -0.5
    # audio con un altro numero di canali: niente scambio (si riparte)
    assert not p.switch(np.zeros((sr, 1), np.float32), sr, 1.0, prepared=True)


def test_buffer_della_scheda_non_minimo():
    """Il buffer della scheda audio non è il minimo («low»): con il minimo, quando il
    programma calcola in sottofondo, l'avvio gracchia."""
    p = _player()
    p.play(np.zeros((2000, 1), np.float32), 1000, 0.0, prepared=True)
    assert p._sd.streams[0].kw_latency >= 0.1


def test_altra_versione_dopo_l_avvio(monkeypatch):
    """L'altra versione per l'A/B si prepara solo dopo che l'ascolto è partito bene."""
    import time
    from beatsync import ascolto as mod
    monkeypatch.setattr(mod.Ascolto, "ATTESA_ALTRA", 0.3)
    a = mod.Ascolto.__new__(mod.Ascolto)
    quando = []
    a.track, a.synced = types_track(), False
    a._audio, a._click = {}, {}
    a._prepara = lambda *x: quando.append(time.monotonic())
    lavori = []
    a._in_corsia = lambda testo, fn, done: lavori.append(fn)
    monkeypatch.setattr(mod, "chiave_audio", lambda t, s: "a")
    monkeypatch.setattr(mod, "chiave_click", lambda t, s: "c")
    t0 = time.monotonic()
    a.prepara_altra()
    lavori[0]()
    assert quando[0] - t0 >= 0.28


def types_track():
    import types
    st = types.SimpleNamespace(elastic=False)
    return types.SimpleNamespace(analyzed=True, settings=st)
