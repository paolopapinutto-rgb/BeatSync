"""Griglia dei battiti per i software DJ.

Il file sincronizzato ha un tempo fisso, quindi la sua griglia si descrive con
due numeri: il BPM e la posizione del primo battito. Qui la scriviamo:

- nel tag "Serato BeatGrid" dentro il WAV (Serato DJ la legge all'apertura);
- in un file rekordbox.xml (Rekordbox: Preferenze > Avanzate > rekordbox xml),
  con la griglia e un memory cue sul primo «1».
"""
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


# ------------------------------------------------------------------ Serato
def serato_beatgrid(bpm, first_beat):
    """Contenuto del frame GEOB "Serato BeatGrid": un solo marcatore finale
    (posizione del primo battito, BPM), cioè tempo fisso per tutto il brano."""
    data = b"\x01\x00" + struct.pack(">I", 1) + struct.pack(">ff", first_beat, bpm) + b"\x00"
    return data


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
                         beat_no, first_down, bpb=4, playlist="BeatSync"):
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
    ET.SubElement(track, "TEMPO", Inizio=f"{first_beat:.3f}", Bpm=f"{bpm:.2f}",
                  Metro=f"{bpb}/4", Battito=str(beat_no))
    ET.SubElement(track, "POSITION_MARK", Name="1", Type="0", Start=f"{first_down:.3f}", Num="-1")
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


def export_grid(plan, sr, wav_path, title, n_samples, folder=None):
    """Scrive/aggiorna rekordbox.xml nella cartella del file e restituisce il percorso."""
    bpm, first_beat, beat_no, first_down = grid_info(plan, sr)
    folder = folder or os.path.dirname(os.path.abspath(wav_path))
    xml_path = os.path.join(folder, "BeatSync_rekordbox.xml")
    return update_rekordbox_xml(xml_path, wav_path, title, n_samples / sr, sr, bpm,
                                first_beat, beat_no, first_down, bpb=plan.bpb)
