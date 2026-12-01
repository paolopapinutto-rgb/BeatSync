"""Tonalità del brano: Camelot, rilevamento su brani sintetici, tag ed export."""
import os
import sys
import xml.etree.ElementTree as ET

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import synth  # noqa: E402
from beatsync import key  # noqa: E402
from beatsync.session import Settings, Track  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402

SR = synth.SR
MAJ = [0, 2, 4, 5, 7, 9, 11]
MIN = [0, 2, 3, 5, 7, 8, 10]


def _midi(m, tune=0.0):
    return 440 * 2 ** ((m - 69 + tune) / 12)


def song(root, minor, prog, bpm=124, bars=12, seed=0, tune=0.0):
    """Accordi (pad), basso e batteria in una tonalità nota."""
    rng = np.random.default_rng(seed)
    sc = MIN if minor else MAJ
    bar = 240 / bpm
    y = np.zeros(int(bars * bar * SR) + SR)
    for b in range(bars):
        deg = prog[b % len(prog)]
        chord = [sc[(deg + i) % 7] + 12 * ((deg + i) // 7) for i in (0, 2, 4)]
        fr = [_midi(48 + root + c, tune) for c in chord] + [_midi(60 + root + chord[0], tune)]
        synth._put(y, synth._pad(fr, bar, SR), b * bar, SR)
        synth._put(y, synth._bass(_midi(36 + root + chord[0], tune), bar / 2, SR), b * bar, SR)
        for q in range(4):
            synth._put(y, synth._kick(SR, rng), b * bar + q * bar / 4, SR)
            synth._put(y, synth._hat(SR, rng), b * bar + q * bar / 4 + bar / 8, SR)
    return y / np.abs(y).max()


def test_camelot_wheel():
    assert key.camelot(0) == "8B" and key.camelot(12 + 9) == "8A"      # Do magg., La min.
    assert key.camelot(7) == "9B" and key.camelot(5) == "7B"
    assert key.camelot(12 + 0) == "5A" and key.camelot(12 + 4) == "9A"  # Do min., Mi min.
    assert sorted(key.camelot(k) for k in key.KEY_IDS) == sorted(
        f"{n}{l}" for n in range(1, 13) for l in "AB")
    for k in key.KEY_IDS:
        assert key.key_from_name(key.key_name(k)) == k
        assert key.key_from_name(key.camelot(k)) == k
    assert key.key_label(21) == "8A · La minore (Am)"


@pytest.mark.parametrize("root,minor,prog", [
    (0, False, [0, 4, 5, 3]),        # Do maggiore: I V vi IV
    (7, False, [0, 3, 4, 0]),        # Sol maggiore: I IV V I
    (9, True, [0, 3, 4, 0]),         # La minore: i iv v i
    (6, True, [0, 3, 4, 0]),         # Fa# minore
    (2, True, [0, 5, 6, 0]),         # Re minore: i VI VII i
])
def test_detects_key(root, minor, prog):
    want = root + (12 if minor else 0)
    k, conf = key.detect_key(song(root, minor, prog, seed=root), SR)
    print(key.key_label(want), "->", key.key_label(k), round(conf, 2))
    assert key.camelot(k)[:-1] == key.camelot(want)[:-1]       # numero Camelot giusto


def test_tuning_does_not_matter():
    """Brano accordato 30 centesimi sotto (es. vinile un po' lento): stessa tonalità."""
    k0, _ = key.detect_key(song(9, True, [0, 3, 4, 0]), SR)
    k1, _ = key.detect_key(song(9, True, [0, 3, 4, 0], tune=-0.3), SR)
    assert k0 == k1


def test_silence_has_no_key():
    assert key.detect_key(np.zeros(SR * 5), SR) == (None, 0.0)


def test_track_key_tags_memory(tmp_path):
    y = song(9, True, [0, 3, 4, 0], bars=16)
    audio = np.stack([y, y], axis=1).astype(np.float32) * 0.8
    p = tmp_path / "brano.wav"
    write_wav(str(p), audio, SR, bits=16)
    t = Track(str(p), Settings())
    t.analyze()
    assert t.key_auto is not None and key.camelot(t.key)[:-1] == "8"
    t.set_key_manual(12 + 4)                                   # Mi minore, 9A
    assert t.key == 16 and "a mano" in t.key_text()
    out, extra = t.export(str(tmp_path / "out.wav"))
    raw = open(out, "rb").read()
    assert b"TKEY" in raw and b"Em" in raw[raw.index(b"TKEY"):raw.index(b"TKEY") + 20]
    xml = [e for e in extra if e.endswith("BeatSync_rekordbox.xml")][0]
    assert ET.parse(xml).getroot().find("COLLECTION/TRACK").get("Tonality") == "Em"
    t2 = Track(str(p), Settings())
    assert t2.restore() and t2.key == 16 and t2.key_auto == t.key_auto
    t2.set_key_manual(None)
    assert t2.key == t.key_auto
