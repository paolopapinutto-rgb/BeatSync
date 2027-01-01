"""Hot cue e loop già messi nei programmi DJ, letti all'apertura (0.9.13)."""
import base64
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from beatsync import djgrid, importa_cue as imp, serato_tags, traktor_nml  # noqa: E402
from beatsync.wavtags import write_wav  # noqa: E402

CUE = [(0, 1.5, 0, "Intro", 0.0), (2, 12.25, 3, "", 0.0), (3, 20.0, 5, "Giro", 4.0)]
# nei tag Serato i loop sono numerati a parte: vanno nel primo posto libero
CUE_SERATO = [(0, 1.5, 0, "Intro", 0.0), (1, 20.0, 5, "Giro", 4.0), (2, 12.25, 3, "", 0.0)]


def _brano(tmp_path, nome="brano.wav", **kw):
    p = tmp_path / nome
    if kw.get("serato_cues"):
        kw.update(bpm=120.0, serato_first_beat=0.5)
    write_wav(str(p), np.zeros((44100 * 40, 2), np.float32), 44100, bits=16, **kw)
    return str(p)


def _uguali(letti, attesi=CUE, tol=0.002):
    assert len(letti) == len(attesi), letti
    for c, (num, t, col, nome, lun) in zip(letti, attesi):
        assert c["num"] == num and abs(c["t"] - t) < tol and abs(c["len"] - lun) < tol, c
        assert c["name"] == nome and c["color"] == col


def test_tag_serato_nel_wav(tmp_path):
    p = _brano(tmp_path, serato_cues=CUE)
    cue, fonte = imp.importa(p, [("tag", "")], durata=40)
    assert fonte == "tag"
    _uguali(cue, CUE_SERATO)


def test_tag_serato_in_mp3_e_aiff(tmp_path):
    items = serato_tags.payloads(120.0, 0.5, None, CUE)
    mp3 = tmp_path / "a.mp3"
    mp3.write_bytes(b"\xff\xfb\x90\x00" + b"\x00" * 400)
    serato_tags.add_to_mp3(str(mp3), items)
    _uguali(imp.importa(str(mp3), [("tag", "")])[0], CUE_SERATO)
    aif = tmp_path / "a.aiff"
    comm = struct.pack(">hIh", 2, 0, 16) + b"\x40\x0e\xac\x44" + b"\x00" * 6
    ssnd = b"\x00" * 8
    body = b"AIFF" + b"COMM" + struct.pack(">I", len(comm)) + comm + \
        b"SSND" + struct.pack(">I", len(ssnd)) + ssnd
    aif.write_bytes(b"FORM" + struct.pack(">I", len(body)) + body)
    serato_tags.add_to_aiff(str(aif), items)
    _uguali(imp.importa(str(aif), [("tag", "")])[0], CUE_SERATO)


def test_tag_serato_nel_flac(tmp_path):
    valori = serato_tags.flac_comments(serato_tags.payloads(120.0, 0.5, None, CUE))
    voci = [f"{k}={v}".encode() for k, v in valori.items()]
    vc = struct.pack("<I", 3) + b"enc" + struct.pack("<I", len(voci))
    vc += b"".join(struct.pack("<I", len(v)) + v for v in voci)
    info = b"\x00" * 34
    f = tmp_path / "a.flac"
    f.write_bytes(b"fLaC" + bytes([0]) + len(info).to_bytes(3, "big") + info
                  + bytes([0x84]) + len(vc).to_bytes(3, "big") + vc)
    _uguali(imp.importa(str(f), [("tag", "")])[0], CUE_SERATO)


def test_traktor(tmp_path):
    p = _brano(tmp_path)
    nml = tmp_path / "collection.nml"
    traktor_nml.update_traktor_nml(str(nml), p, "Brano", 40.0, 120.0, 0.5, cues=CUE)
    cue, fonte = imp.importa(p, [("traktor", str(nml))])
    assert fonte == "traktor"
    # Traktor non tiene i colori e chiama i cue «Cue n»: colore del posto, nome vuoto
    _uguali(cue, [(0, 1.5, 0, "Intro", 0.0), (2, 12.25, 2, "", 0.0), (3, 20.0, 3, "Giro", 4.0)])


def test_rekordbox(tmp_path):
    p = _brano(tmp_path)
    xml = tmp_path / "rekordbox.xml"
    djgrid.update_rekordbox_xml(str(xml), p, "Brano", 40.0, 44100, 120.0, 0.5, 1, 0.5, cues=CUE)
    cue, fonte = imp.importa(p, [("rekordbox", str(xml))])
    assert fonte == "rekordbox"           # il memory cue «1» di BeatSync resta fuori
    _uguali(cue)


def test_virtualdj(tmp_path):
    p = _brano(tmp_path)
    db = tmp_path / "database.xml"
    db.write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<VirtualDJ_Database Version="8.1">
 <Song FilePath="{p}" FileSize="1">
  <Scan Version="801" Bpm="0.500000" />
  <Poi Pos="0.3" Type="beatgrid" />
  <Poi Name="Cue 1" Pos="1.5" Num="1" Type="cue" Color="4294901760" />
  <Poi Name="Cue 3" Pos="12.25" Num="3" />
  <Poi Name="Giro" Pos="20.0" Num="4" Type="loop" Size="8" />
 </Song>
</VirtualDJ_Database>''', encoding="utf-8")
    cue, fonte = imp.importa(p, [("virtualdj", str(db))])
    assert fonte == "virtualdj"
    _uguali(cue, [(0, 1.5, 0, "", 0.0), (2, 12.25, 2, "", 0.0), (3, 20.0, 3, "Giro", 4.0)])


def test_ordine_delle_fonti_e_nessuna(tmp_path):
    p = _brano(tmp_path, serato_cues=CUE[:1])
    xml = tmp_path / "rekordbox.xml"
    djgrid.update_rekordbox_xml(str(xml), p, "Brano", 40.0, 44100, 120.0, 0.5, 1, 0.5, cues=CUE)
    assert imp.importa(p, [("rekordbox", str(xml)), ("tag", "")])[1] == "rekordbox"
    assert len(imp.importa(p, [("tag", ""), ("rekordbox", str(xml))])[0]) == 1
    assert imp.importa(p, []) == ([], None)
    altro = _brano(tmp_path, "altro.wav")
    assert imp.importa(altro, [("rekordbox", str(xml)), ("tag", "")]) == ([], None)


def test_posti_liberi_e_fuori_dal_brano():
    cue = imp._sistema([{"num": None, "t": 5.0, "len": 2.0, "name": "", "color": None},
                        {"num": 0, "t": 1.0, "len": 0, "name": "", "color": None},
                        {"num": 0, "t": 2.0, "len": 0, "name": "", "color": None},
                        {"num": 1, "t": 99.0, "len": 0, "name": "", "color": None}], durata=50)
    assert [(c["num"], c["t"]) for c in cue] == [(0, 1.0), (1, 2.0), (2, 5.0)]


def test_brano_importa_e_esporta_i_loop(tmp_path):
    """Nel brano: cue importati una volta sola, salvati in memoria, e nel file esportato
    il loop finisce sullo stesso colpo anche col tempo cambiato."""
    from beatsync.session import Track
    p = _brano(tmp_path, serato_cues=CUE)
    t = Track(p)
    t.load()
    msg = t.importa_cue([("tag", "")])
    assert msg == "Importati da tag nel file: 2 hot cue, 1 loop"
    assert t.importa_cue([("tag", "")]) is None           # ha già i suoi cue
    e = t.memory_entry()
    t2 = Track(p)
    assert [c["len"] for c in t2._cues_from(e)] == [0.0, 4.0, 0.0]
    out = t.cues_out()
    assert out[1][4] > 0 and out[1][3] == "Giro"
    data = djgrid.serato_markers2(out)
    letti = imp._markers2(data)
    assert any(c["len"] > 3.9 for c in letti)
    raw = base64.b64decode(data[2:].split(b"\x00", 1)[0].replace(b"\n", b"") + b"==")
    assert b"LOOP\x00" in raw
