"""Griglia e hot cue per Traktor Pro: file «BeatSync_traktor.nml».

Traktor tiene griglia e cue nella sua collezione (collection.nml) e non li legge dai
tag degli altri programmi. Può però importare una collezione esterna: tasto destro su
«Track Collection» → «Import another Collection» → BeatSync_traktor.nml. I brani che
contiene prendono BPM, griglia e hot cue di BeatSync; gli altri brani non cambiano.

Il file sta nella cartella degli export e raccoglie tutti i brani esportati lì (come
BeatSync_rekordbox.xml). Traktor ha un solo BPM per brano: nei brani con più tempi
si scrive il tempo principale e la griglia parte dal primo «1».

Griglia elastica (Traktor Pro 4, «griglie flessibili»): un marcatore di griglia su ogni
«1», ognuno con il tempo della sua battuta in un elemento <GRID BPM="…"/> dentro il
CUE_V2 di tipo 4, e la collezione in formato VERSION="20" (quello di Traktor 4).
"""
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

from . import __version__

GRID, CUE, LOOP = "4", "0", "5"   # tipi di CUE_V2 in Traktor: 4 griglia, 0 cue, 5 loop


def _mac_root_volume():
    """Nome del disco di avvio sul Mac (Traktor lo usa come VOLUME)."""
    try:
        out = subprocess.run(["diskutil", "info", "/"], capture_output=True, text=True,
                             timeout=5).stdout
        for line in out.splitlines():
            if line.strip().startswith("Volume Name:"):
                return line.split(":", 1)[1].strip() or "Macintosh HD"
    except Exception:  # noqa: BLE001
        pass
    return "Macintosh HD"


def nml_location(path, platform=None):
    """(VOLUME, DIR, FILE) come li scrive Traktor: «C:» e «/:Users/:Paolo/:Music/:»
    su Windows; sul Mac il nome del disco e il percorso sotto di esso."""
    platform = platform or sys.platform
    if re.match(r"^[A-Za-z]:[\\/]", path):                     # Windows
        vol, rest = path[:2].upper(), path[2:]
    elif platform == "darwin" and path.startswith("/Volumes/"):
        parts = path.split("/")
        vol, rest = parts[2], "/" + "/".join(parts[3:])
    elif platform == "darwin":
        vol, rest = _mac_root_volume(), path
    else:                                                     # Linux: non usato da Traktor
        vol, rest = "", path
    parts = [x for x in re.split(r"[\\/]", rest) if x]
    folders, name = parts[:-1], parts[-1] if parts else ""
    return vol, "/:" + "".join(f + "/:" for f in folders), name


def _new_root():
    root = ET.Element("NML", VERSION="19")
    ET.SubElement(root, "HEAD", COMPANY="www.native-instruments.com", PROGRAM="Traktor")
    ET.SubElement(root, "MUSICFOLDERS")
    ET.SubElement(root, "COLLECTION", ENTRIES="0")
    ET.SubElement(root, "SETS", ENTRIES="0")
    pl = ET.SubElement(root, "PLAYLISTS")
    node = ET.SubElement(pl, "NODE", TYPE="FOLDER", NAME="$ROOT")
    ET.SubElement(node, "SUBNODES", COUNT="0")
    return root


def elastic_grid(downbeats, bpb=4, beats=None):
    """[(inizio s, BPM fino al marcatore dopo)] per le griglie flessibili di Traktor 4:
    un marcatore per «1» (o, con `beats` = [(s, numero del battito)], per battito);
    l'ultimo prende il tempo di quello prima. Il primo marcatore è sempre un «1»: Traktor
    conta le battute da lì (i battiti della levata li ricava da solo, all'indietro)."""
    if beats is not None:
        pts = [(float(t), int(i)) for t, i in beats if int(i) >= 0]
    else:
        pts = [(float(t), i * bpb) for i, t in enumerate(downbeats)]
    if len(pts) < 2 or any(b[0] <= a[0] or b[1] <= a[1] for a, b in zip(pts, pts[1:])):
        raise ValueError("servono almeno due battute in ordine per la griglia elastica")
    out = [(a, 60.0 * (j - i) / (b - a)) for (a, i), (b, j) in zip(pts, pts[1:])]
    out.append((pts[-1][0], out[-1][1]))
    return out


def update_traktor_nml(nml_path, file_path, title, duration_s, bpm, first_down, cues=None,
                       grid=None):
    """Aggiunge (o aggiorna) il brano nel file .nml indicato e ne restituisce il percorso.
    first_down: primo «1» (s) da cui parte la griglia; cues: [(posto 0–7, s, colore, nome)];
    grid: [(inizio s, bpm)] per la griglia elastica di Traktor 4 (allora first_down non serve)."""
    root = None
    if os.path.exists(nml_path):
        try:
            root = ET.parse(nml_path).getroot()
        except ET.ParseError:
            root = None
    if root is None or root.tag != "NML" or root.find("COLLECTION") is None:
        root = _new_root()
    coll = root.find("COLLECTION")
    vol, d, f = nml_location(os.path.abspath(file_path) if not re.match(r"^[A-Za-z]:[\\/]", file_path)
                             else file_path)
    entry = None
    for e in coll.findall("ENTRY"):
        loc = e.find("LOCATION")
        if loc is not None and (loc.get("VOLUME"), loc.get("DIR"), loc.get("FILE")) == (vol, d, f):
            entry = e
            break
    if entry is None:
        entry = ET.SubElement(coll, "ENTRY")
    for child in list(entry):
        entry.remove(child)
    now = time.localtime()
    entry.attrib.clear()
    entry.attrib.update({"MODIFIED_DATE": f"{now.tm_year}/{now.tm_mon}/{now.tm_mday}",
                         "MODIFIED_TIME": str(now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec),
                         "TITLE": title})
    ET.SubElement(entry, "LOCATION", DIR=d, FILE=f, VOLUME=vol, VOLUMEID=vol)
    ET.SubElement(entry, "INFO", COMMENT=f"BeatSync {__version__}",
                  PLAYTIME=str(int(round(duration_s))), PLAYTIME_FLOAT=f"{duration_s:.6f}")
    ET.SubElement(entry, "TEMPO", BPM=f"{bpm:.6f}", BPM_QUALITY="100.000000")
    if grid:
        root.set("VERSION", "20")                      # griglie flessibili: Traktor 4
        for i, (t, b) in enumerate(grid):
            m = ET.SubElement(entry, "CUE_V2", NAME="Beat Marker" if i == 0 else f"Grid {i + 1}",
                              DISPL_ORDER="0", TYPE=GRID, START=f"{t * 1000.0:.6f}",
                              LEN="0.000000", REPEATS="-1", HOTCUE="-1")
            ET.SubElement(m, "GRID", BPM=f"{b:.6f}")
    else:
        ET.SubElement(entry, "CUE_V2", NAME="Beat Marker", DISPL_ORDER="0", TYPE=GRID,
                      START=f"{first_down * 1000.0:.6f}", LEN="0.000000", REPEATS="-1",
                      HOTCUE="-1")
    for c in sorted(cues or [], key=lambda c: c[0]):
        num, t, _color, name = c[:4]
        lun = float(c[4]) if len(c) > 4 and c[4] else 0.0
        if 0 <= int(num) <= 7:
            ET.SubElement(entry, "CUE_V2",
                          NAME=name or (f"Loop {int(num) + 1}" if lun > 0 else f"Cue {int(num) + 1}"),
                          DISPL_ORDER="0", TYPE=LOOP if lun > 0 else CUE,
                          START=f"{float(t) * 1000.0:.6f}", LEN=f"{lun * 1000.0:.6f}",
                          REPEATS="-1", HOTCUE=str(int(num)))
    coll.set("ENTRIES", str(len(coll.findall("ENTRY"))))
    ET.indent(root, space="  ")
    tmp = nml_path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(b'<?xml version="1.0" encoding="UTF-8" standalone="no" ?>\n')
        fh.write(ET.tostring(root, encoding="utf-8"))
    os.replace(tmp, nml_path)
    return nml_path


def export_nml_elastic(downbeats, bpb, bpm, file_path, title, duration_s, cues=None,
                       folder=None, beats=None):
    """Griglia elastica: scrive/aggiorna BeatSync_traktor.nml per la copia dell'originale."""
    folder = folder or os.path.dirname(os.path.abspath(file_path))
    return update_traktor_nml(os.path.join(folder, "BeatSync_traktor.nml"), file_path, title,
                              duration_s, float(bpm), None, cues,
                              grid=elastic_grid(downbeats, bpb, beats=beats))


def export_nml(plan, sr, file_path, title, n_samples, cues=None, folder=None):
    """Scrive/aggiorna BeatSync_traktor.nml nella cartella del file."""
    from .djgrid import grid_info
    bpm, _first_beat, _beat_no, first_down = grid_info(plan, sr)
    folder = folder or os.path.dirname(os.path.abspath(file_path))
    return update_traktor_nml(os.path.join(folder, "BeatSync_traktor.nml"), file_path, title,
                              n_samples / sr, float(plan.bpm_target or bpm), first_down, cues)
