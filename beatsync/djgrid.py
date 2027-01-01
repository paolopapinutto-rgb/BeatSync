"""Griglia dei battiti per i software DJ.

Il file sincronizzato ha un tempo fisso, quindi la sua griglia si descrive con
due numeri: il BPM e la posizione del primo battito. Qui la scriviamo:

- nel tag "Serato BeatGrid" dentro il WAV (Serato DJ la legge all'apertura);
- in un file rekordbox.xml (Rekordbox: Preferenze > Avanzate > rekordbox xml),
  con la griglia e un memory cue sul primo «1».
"""
import base64
import os
import struct
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote

import numpy as np


def grid_info(plan, sr):
    """(bpm, primo battito in secondi, numero del battito nella battuta, primo «1» in s)."""
    bpm = float(plan.bpm_target)
    beat = plan.bar_len / plan.bpb
    first_down = plan.first_downbeat_out / sr
    k = int(np.floor(first_down / beat + 1e-9))
    first_beat = max(0.0, first_down - k * beat)
    beat_no = (-k) % plan.bpb + 1
    return bpm, first_beat, beat_no, first_down


def tempo_markers(plan, sr):
    """[(inizio s, bpm, numero del battito nella battuta)]: uno per sezione di tempo."""
    from .warp import out_bar_starts
    bpm, first_beat, beat_no, first_down = grid_info(plan, sr)
    if not getattr(plan, "sections", None):
        return [(first_beat, bpm, beat_no)]
    bars = out_bar_starts(plan)
    k0 = int(np.argmin(np.abs(bars - first_down)))
    marks = [(first_beat, float(plan.sections[0]["bpm"]), beat_no)]
    for sec in plan.sections[1:]:
        k = k0 + sec["bar"]
        if k < len(bars):
            marks.append((float(bars[k]), float(sec["bpm"]), 1))
    return marks


# ------------------------------------------------------------------ cue
# 8 hot cue, un colore per posto (come nei controller): nome, RGB
CUE_COLORS = [("rosso", (0xCC, 0x00, 0x00)), ("arancione", (0xCC, 0x88, 0x00)),
              ("giallo", (0xCC, 0xCC, 0x00)), ("verde", (0x00, 0xCC, 0x00)),
              ("azzurro", (0x00, 0xCC, 0xCC)), ("blu", (0x00, 0x00, 0xCC)),
              ("viola", (0x88, 0x00, 0xCC)), ("rosa", (0xCC, 0x00, 0xCC))]
MAX_CUES = 8


def cue_rgb(color):
    return CUE_COLORS[int(color) % len(CUE_COLORS)][1]


def cue_hex(color):
    return "#%02x%02x%02x" % cue_rgb(color)


# ------------------------------------------------------------------ Serato
def serato_markers2(cues):
    """Contenuto del frame GEOB "Serato Markers2" con i hot cue.

    cues: [(posto 0..7, tempo s, colore 0..7, nome[, durata s])]; con durata > 0 è un
    loop (voce LOOP, numerata a parte come in Serato). Formato (come Mixxx): 0x01 0x01,
    poi in base64 (righe da 72 caratteri) la versione 0x01 0x01 e le voci
    «NOME\0» + lunghezza (uint32 BE) + dati, chiuse da 0x00; zeri fino a 470 byte."""
    def entry(name, data):
        return name.encode("ascii") + b"\x00" + struct.pack(">I", len(data)) + data
    raw = b"\x01\x01"
    raw += entry("COLOR", b"\x00" + bytes((0xFF, 0xFF, 0xFF)))
    n_loop = 0
    for c in sorted(cues, key=lambda c: c[0]):
        num, t, color, name = c[:4]
        lun = float(c[4]) if len(c) > 4 and c[4] else 0.0
        ms = max(0, int(round(float(t) * 1000.0)))
        if lun > 0:
            fine = ms + max(1, int(round(lun * 1000.0)))
            data = (b"\x00" + bytes([n_loop & 0xFF]) + struct.pack(">II", ms, fine)
                    + b"\xff\xff\xff\xff" + b"\x00" + bytes(cue_rgb(color)) + b"\x00\x00"
                    + (name or "").encode("utf-8") + b"\x00")
            raw += entry("LOOP", data)
            n_loop += 1
            continue
        data = (b"\x00" + bytes([int(num) & 0xFF]) + struct.pack(">I", ms) + b"\x00"
                + bytes(cue_rgb(color)) + b"\x00\x00" + (name or "").encode("utf-8") + b"\x00")
        raw += entry("CUE", data)
    raw += entry("BPMLOCK", b"\x00")
    raw += b"\x00"
    raw += b"\x00" * (-len(raw) % 3)        # multiplo di 3: base64 senza «=», nessuna ambiguità
    b64 = base64.b64encode(raw)
    b64 = b"\n".join(b64[i:i + 72] for i in range(0, len(b64), 72))
    out = b"\x01\x01" + b64
    if len(out) < 470:
        out += b"\x00" * (470 - len(out))
    return out


def serato_beatgrid(bpm, first_beat, markers=None):
    """Contenuto del frame GEOB "Serato BeatGrid". Con un solo tempo: un marcatore
    finale (posizione del primo battito, BPM). Con più sezioni: un marcatore per
    sezione con il numero di battiti fino al successivo, e l'ultimo con il BPM."""
    marks = markers or [(first_beat, bpm, 1)]
    body = b""
    for i, (pos, b, _) in enumerate(marks):
        if i + 1 < len(marks):
            beats = int(round((marks[i + 1][0] - pos) * b / 60.0))
            body += struct.pack(">fI", pos, beats)
        else:
            body += struct.pack(">ff", pos, b)
    return b"\x01\x00" + struct.pack(">I", len(marks)) + body + b"\x00"


def geob_frame(description, data):
    """Frame ID3v2.3 GEOB con MIME application/octet-stream."""
    body = (b"\x00" + b"application/octet-stream\x00" + b"\x00"
            + description.encode("latin-1") + b"\x00" + data)
    return b"GEOB" + struct.pack(">I", len(body)) + b"\x00\x00" + body


# ------------------------------------------------------------------ Rekordbox
def _location(path):
    p = os.path.abspath(path).replace("\\", "/")
    if not p.startswith("/"):
        p = "/" + p                      # C:/... -> /C:/...
    return "file://localhost" + quote(p, safe="/:")


def _kind(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    return {"mp3": "MP3 File", "flac": "FLAC File", "aif": "AIFF File",
            "aiff": "AIFF File"}.get(ext, "WAV File")


def update_rekordbox_xml(xml_path, wav_path, title, duration_s, sr, bpm, first_beat,
                         beat_no, first_down, bpb=4, playlist="BeatSync", markers=None,
                         cues=None, key=None):
    """Aggiunge (o aggiorna) il brano nel file rekordbox.xml indicato."""
    if os.path.exists(xml_path):
        try:
            root = ET.parse(xml_path).getroot()
        except ET.ParseError:
            root = None
    else:
        root = None
    if root is None or root.tag != "DJ_PLAYLISTS":
        root = ET.Element("DJ_PLAYLISTS", Version="1.0.0")
        ET.SubElement(root, "PRODUCT", Name="BeatSync", Version="0.6", Company="")
        ET.SubElement(root, "COLLECTION", Entries="0")
        pl = ET.SubElement(root, "PLAYLISTS")
        node = ET.SubElement(pl, "NODE", Type="0", Name="ROOT", Count="1")
        ET.SubElement(node, "NODE", Name=playlist, Type="1", KeyType="0", Entries="0")
    coll = root.find("COLLECTION")
    loc = _location(wav_path)

    track = None
    for t in coll.findall("TRACK"):
        if unquote(t.get("Location", "")) == unquote(loc):
            track = t
            break
    if track is None:
        ids = [int(t.get("TrackID", "0")) for t in coll.findall("TRACK")]
        track = ET.SubElement(coll, "TRACK", TrackID=str(max(ids, default=0) + 1))
    for child in list(track):
        track.remove(child)
    track.attrib.update({
        "Name": title, "Kind": _kind(wav_path), "TotalTime": str(int(round(duration_s))),
        "SampleRate": str(sr), "AverageBpm": f"{bpm:.2f}", "Location": loc,
    })
    if key:
        track.set("Tonality", key)
    elif "Tonality" in track.attrib:
        del track.attrib["Tonality"]
    for pos, b, bn in (markers or [(first_beat, bpm, beat_no)]):
        ET.SubElement(track, "TEMPO", Inizio=f"{pos:.3f}", Bpm=f"{b:.2f}",
                      Metro=f"{bpb}/4", Battito=str(bn))
    ET.SubElement(track, "POSITION_MARK", Name="1", Type="0", Start=f"{first_down:.3f}", Num="-1")
    for c in sorted(cues or [], key=lambda c: c[0]):
        num, t, color, name = c[:4]
        lun = float(c[4]) if len(c) > 4 and c[4] else 0.0
        r, g, b = cue_rgb(color)
        extra = {"End": f"{float(t) + lun:.3f}"} if lun > 0 else {}
        ET.SubElement(track, "POSITION_MARK", Name=name or "", Type="4" if lun > 0 else "0",
                      Start=f"{float(t):.3f}", **extra, Num=str(int(num)),
                      Red=str(r), Green=str(g), Blue=str(b))
    coll.set("Entries", str(len(coll.findall("TRACK"))))

    # playlist "BeatSync" con tutti i brani della raccolta
    node = None
    for n in root.iter("NODE"):
        if n.get("Type") == "1" and n.get("Name") == playlist:
            node = n
            break
    if node is not None:
        for child in list(node):
            node.remove(child)
        for t in coll.findall("TRACK"):
            ET.SubElement(node, "TRACK", Key=t.get("TrackID"))
        node.set("Entries", str(len(coll.findall("TRACK"))))

    ET.indent(root, space="  ")
    tmp = xml_path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
        f.write(ET.tostring(root, encoding="utf-8"))
    os.replace(tmp, xml_path)
    return xml_path


def elastic_tempo_markers(downbeats, bpb=4, beats=None):
    """Griglia elastica per rekordbox: [(inizio s, BPM, numero del battito)], un TEMPO su
    ogni «1» col BPM della sua battuta; prima del primo «1» i battiti della levata.
    Con `beats` ([(s, numero del battito)], «1» sui multipli di bpb) un TEMPO per battito."""
    if beats is not None:
        pts = [(float(t), int(i)) for t, i in beats]
        if len(pts) < 2 or any(b[0] <= a[0] or b[1] <= a[1] for a, b in zip(pts, pts[1:])):
            raise ValueError("servono almeno due battiti in ordine per la griglia elastica")
        out = [(a, 60.0 * (j - i) / (b - a), i % bpb + 1) for (a, i), (b, j) in zip(pts, pts[1:])]
        out.append((pts[-1][0], out[-1][1], pts[-1][1] % bpb + 1))
        return out
    d = [float(x) for x in downbeats]
    if len(d) < 2 or any(b <= a for a, b in zip(d, d[1:])):
        raise ValueError("servono almeno due battute in ordine per la griglia elastica")
    bpms = [60.0 * bpb / (b - a) for a, b in zip(d, d[1:])]
    bpms.append(bpms[-1])
    out = [(t, b, 1) for t, b in zip(d, bpms)]
    beat = (d[1] - d[0]) / bpb
    k = int(np.floor(d[0] / beat + 1e-9))
    if k > 0:                                   # levata: si parte dal primo battito del file
        out.insert(0, (d[0] - k * beat, bpms[0], (-k) % bpb + 1))
    return out


def export_grid_elastic(downbeats, bpb, bpm, sr, file_path, title, duration_s, folder=None,
                        cues=None, key=None, beats=None):
    """Griglia elastica: scrive/aggiorna BeatSync_rekordbox.xml per la copia dell'originale."""
    folder = folder or os.path.dirname(os.path.abspath(file_path))
    xml_path = os.path.join(folder, "BeatSync_rekordbox.xml")
    marks = elastic_tempo_markers(downbeats, bpb, beats=beats)
    first_down = float(downbeats[0])
    return update_rekordbox_xml(xml_path, file_path, title, duration_s, sr, bpm, marks[0][0],
                                marks[0][2], first_down, bpb=bpb, markers=marks, cues=cues,
                                key=key)


def export_grid(plan, sr, wav_path, title, n_samples, folder=None, cues=None, key=None):
    """Scrive/aggiorna rekordbox.xml nella cartella del file e restituisce il percorso."""
    bpm, first_beat, beat_no, first_down = grid_info(plan, sr)
    folder = folder or os.path.dirname(os.path.abspath(wav_path))
    xml_path = os.path.join(folder, "BeatSync_rekordbox.xml")
    return update_rekordbox_xml(xml_path, wav_path, title, n_samples / sr, sr, bpm,
                                first_beat, beat_no, first_down, bpb=plan.bpb,
                                markers=tempo_markers(plan, sr), cues=cues, key=key)
