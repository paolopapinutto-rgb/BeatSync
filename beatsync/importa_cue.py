"""Hot cue e loop già messi in un programma DJ, letti all'apertura del brano (0.9.13).

Ogni programma li tiene in un posto diverso:
  traktor    la collezione di Traktor (collection.nml), trovata in Documenti\\Native
             Instruments\\Traktor x.y.z (la più recente) o scelta nelle impostazioni
  virtualdj  il database di VirtualDJ (database.xml) in Documenti\\VirtualDJ e quello
             sul disco del brano (X:\\VirtualDJ\\database.xml per i brani su X:)
  rekordbox  l'XML esportato da rekordbox (File → Esporta la collezione in formato xml):
             il suo database interno non si legge
  tag        i tag Serato dentro il file (Serato Markers2: li scrivono anche VirtualDJ,
             Engine e BeatSync), in WAV, MP3, AIFF e FLAC

Le fonti si provano nell'ordine scelto nelle impostazioni: vince la prima che ha cue o
loop per il brano (i cue di programmi diversi non si mescolano).

Un cue è {"num" 0–7, "t" s, "color" 0–7, "name", "len" s (0 = hot cue, >0 = loop)}:
come in Traktor e rekordbox un loop occupa un posto dei hot cue.
"""
import base64
import glob
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlparse

from .djgrid import CUE_COLORS, MAX_CUES

FONTI = ("traktor", "virtualdj", "rekordbox", "tag")
NOMI = {"traktor": "Traktor", "virtualdj": "VirtualDJ", "rekordbox": "rekordbox",
        "tag": "tag nel file"}


# ------------------------------------------------------------------ utilità
def colore_vicino(rgb):
    """Il colore dei hot cue di BeatSync (0–7) più vicino a (r, g, b)."""
    if rgb is None:
        return None
    r, g, b = rgb
    return min(range(len(CUE_COLORS)), key=lambda i: sum(
        (x - y) ** 2 for x, y in zip(CUE_COLORS[i][1], (r, g, b))))


def _norm(path):
    """Percorso confrontabile: separatori uniformi, maiuscole ignorate."""
    p = os.path.normpath(str(path)).replace("\\", "/")
    return p.lower() if (sys.platform.startswith("win") or re.match(r"^[A-Za-z]:/", p)) else p


def _sistema(cues, durata=None):
    """Posti 0–7 unici: prima i hot cue con il loro numero, poi gli altri (loop salvati,
    cue senza numero) nei posti liberi. Tolti quelli fuori dal brano."""
    fuori = lambda c: c["t"] < 0 or (durata is not None and c["t"] >= durata)  # noqa: E731
    presi, out, resto = set(), [], []
    for c in cues:
        if fuori(c):
            continue
        n = c.get("num")
        if n is not None and 0 <= n < MAX_CUES and n not in presi:
            presi.add(n)
            out.append(c)
        else:
            resto.append(c)
    for c in sorted(resto, key=lambda c: c["t"]):
        liberi = [n for n in range(MAX_CUES) if n not in presi]
        if not liberi:
            break
        c = dict(c, num=liberi[0])
        presi.add(liberi[0])
        out.append(c)
    for c in out:
        if c.get("color") is None:
            c["color"] = c["num"]
        c["len"] = max(0.0, float(c.get("len") or 0.0))
        c["name"] = c.get("name") or ""
    return sorted(out, key=lambda c: c["num"])


# ------------------------------------------------------------------ Traktor
def traktor_predefinita():
    """collection.nml della versione di Traktor usata più di recente, o None."""
    base = os.path.join(os.path.expanduser("~"), "Documents", "Native Instruments")
    trovati = glob.glob(os.path.join(base, "Traktor*", "collection.nml"))
    return max(trovati, key=os.path.getmtime) if trovati else None


def da_traktor(nml, brano):
    from .traktor_nml import nml_location
    vol, d, f = nml_location(os.path.abspath(brano) if not re.match(r"^[A-Za-z]:[\\/]", brano)
                             else brano)
    chiave = (d.lower(), f.lower())
    for _ev, e in ET.iterparse(nml, events=("end",)):
        if e.tag != "ENTRY":
            continue
        loc = e.find("LOCATION")
        if loc is None or (loc.get("DIR", "").lower(), loc.get("FILE", "").lower()) != chiave:
            e.clear()
            continue
        if vol and loc.get("VOLUME") and loc.get("VOLUME").upper() != vol.upper() \
                and re.match(r"^[A-Za-z]:$", vol):
            e.clear()
            continue
        out = []
        for c in e.findall("CUE_V2"):
            tipo = c.get("TYPE", "0")
            if tipo not in ("0", "5"):           # 0 cue, 5 loop (4 griglia, 1–3 fade/load)
                continue
            try:
                hot = int(c.get("HOTCUE", "-1"))
                t = float(c.get("START", "0")) / 1000.0
                lun = float(c.get("LEN", "0")) / 1000.0 if tipo == "5" else 0.0
            except ValueError:
                continue
            if hot < 0 and tipo == "0":
                continue                        # cue senza posto (punti di carico)
            out.append({"num": hot if hot >= 0 else None, "t": t, "len": lun,
                        "name": "" if re.match(r"^(Cue|Loop|n\.n\.)\s*\d*$", c.get("NAME", ""))
                        else c.get("NAME", ""), "color": None})
        return out
    return []


# ------------------------------------------------------------------ VirtualDJ
def virtualdj_predefinito():
    for p in (os.path.join(os.path.expanduser("~"), "Documents", "VirtualDJ", "database.xml"),
              os.path.join(os.path.expanduser("~"), "Library", "Application Support",
                           "VirtualDJ", "database.xml")):
        if os.path.isfile(p):
            return p
    return None


def virtualdj_del_disco(brano):
    """Il database di VirtualDJ del disco del brano (X:\\VirtualDJ\\database.xml)."""
    m = re.match(r"^([A-Za-z]:)[\\/]", str(brano))
    if m:
        p = os.path.join(m.group(1) + os.sep, "VirtualDJ", "database.xml")
        return p if os.path.isfile(p) else None
    m = re.match(r"^(/Volumes/[^/]+)/", str(brano))
    if m:
        p = os.path.join(m.group(1), "VirtualDJ", "database.xml")
        return p if os.path.isfile(p) else None
    return None


def da_virtualdj(db, brano):
    chiave = _norm(brano)
    for _ev, s in ET.iterparse(db, events=("end",)):
        if s.tag != "Song":
            continue
        if _norm(s.get("FilePath", "")) != chiave:
            s.clear()
            continue
        battito = None                          # s tra due battiti (Scan Bpm)
        sc = s.find("Scan")
        if sc is not None:
            try:
                battito = float(sc.get("Bpm")) or None
            except (TypeError, ValueError):
                battito = None
        out = []
        for p in s.findall("Poi"):
            tipo = (p.get("Type") or "cue").lower()
            if tipo not in ("cue", "loop"):
                continue
            try:
                t = float(p.get("Pos", "0"))
                num = int(p.get("Num", "0")) - 1   # VirtualDJ conta da 1
            except ValueError:
                continue
            lun = 0.0
            if tipo == "loop":
                try:
                    size = float(p.get("Size", "0"))
                except ValueError:
                    size = 0.0
                lun = size * battito if battito else 0.0   # Size in battiti
                if lun <= 0:
                    continue
            col = None
            if p.get("Color"):
                try:
                    v = int(p.get("Color")) & 0xFFFFFF
                    col = colore_vicino(((v >> 16) & 255, (v >> 8) & 255, v & 255))
                except ValueError:
                    col = None
            nome = p.get("Name", "")
            out.append({"num": num if num >= 0 else None, "t": t, "len": lun,
                        "name": "" if re.match(r"^(Cue|Loop)\s*\d*$", nome) else nome,
                        "color": col})
        return out
    return []


# ------------------------------------------------------------------ rekordbox
def da_rekordbox(xml, brano):
    chiave = _norm(brano)
    for _ev, t in ET.iterparse(xml, events=("end",)):
        if t.tag != "TRACK" or t.get("Location") is None:
            continue
        u = urlparse(t.get("Location"))
        p = unquote(u.path)
        if re.match(r"^/[A-Za-z]:/", p):
            p = p[1:]
        if _norm(p) != chiave:
            t.clear()
            continue
        out = []
        for m in t.findall("POSITION_MARK"):
            try:
                tipo = int(m.get("Type", "0"))
                num = int(m.get("Num", "-1"))
                start = float(m.get("Start", "0"))
                fine = float(m.get("End")) if m.get("End") else None
            except ValueError:
                continue
            loop = tipo == 4 and fine is not None and fine > start
            if tipo not in (0, 4) or (num < 0 and not loop):
                continue                        # i memory cue restano in rekordbox
            col = None
            if m.get("Red") is not None:
                try:
                    col = colore_vicino((int(m.get("Red")), int(m.get("Green")),
                                         int(m.get("Blue"))))
                except (TypeError, ValueError):
                    col = None
            out.append({"num": num if num >= 0 else None, "t": start,
                        "len": (fine - start) if loop else 0.0,
                        "name": m.get("Name", ""), "color": col})
        return out
    return []


# ------------------------------------------------------------------ tag Serato nel file
def _geob_serato(tag):
    """Dati del frame GEOB «Serato Markers2» in un tag ID3v2, o None."""
    if len(tag) < 10 or tag[:3] != b"ID3":
        return None
    ver, flags = tag[3], tag[5]
    size = (tag[6] << 21) | (tag[7] << 14) | (tag[8] << 7) | tag[9]
    body = tag[10:10 + size]
    p = 0
    if flags & 0x40:
        p = ((body[0] << 21) | (body[1] << 14) | (body[2] << 7) | body[3]) if ver == 4 \
            else struct.unpack(">I", body[0:4])[0] + 4
    while p + 10 <= len(body):
        fid = body[p:p + 4]
        if not fid.isalnum():
            break
        n = ((body[p + 4] << 21) | (body[p + 5] << 14) | (body[p + 6] << 7) | body[p + 7]) \
            if ver == 4 else struct.unpack(">I", body[p + 4:p + 8])[0]
        fr = body[p + 10:p + 10 + n]
        if fid == b"GEOB" and fr and fr[0] in (0, 3):
            try:
                i = fr.index(b"\x00", 1)
                j = fr.index(b"\x00", i + 1)
                k = fr.index(b"\x00", j + 1)
                if fr[j + 1:k] == b"Serato Markers2":
                    return fr[k + 1:]
            except ValueError:
                pass
        p += 10 + n
    return None


def _id3_del_file(path):
    with open(path, "rb") as f:
        testa = f.read(12)
        if testa[:3] == b"ID3":                            # MP3
            f.seek(0)
            h = f.read(10)
            n = (h[6] << 21) | (h[7] << 14) | (h[8] << 7) | h[9]
            return h + f.read(n)
        if testa[:4] in (b"RIFF", b"FORM"):                # WAV / AIFF: blocco «id3 »
            big = testa[:4] == b"FORM"
            f.seek(12)
            while True:
                h = f.read(8)
                if len(h) < 8:
                    return None
                cid, n = h[:4], struct.unpack(">I" if big else "<I", h[4:])[0]
                if cid.lower() == b"id3 ":
                    return f.read(n)
                f.seek(n + (n & 1), 1)
        if testa[:4] == b"fLaC":                           # FLAC: commento SERATO_MARKERS_V2
            f.seek(4)
            while True:
                h = f.read(4)
                if len(h) < 4:
                    return None
                ultimo, tipo = h[0] & 0x80, h[0] & 0x7F
                n = int.from_bytes(h[1:], "big")
                dati = f.read(n)
                if tipo == 4:
                    return ("flac", dati)
                if ultimo:
                    return None
    return None


def _markers2(data):
    """Voci di Serato Markers2 → cue e loop."""
    if not data or data[:2] != b"\x01\x01":
        return []
    testo = data[2:].split(b"\x00", 1)[0].replace(b"\n", b"")
    testo += b"=" * (-len(testo) % 4)
    try:
        raw = base64.b64decode(testo)
    except ValueError:
        return []
    if raw[:2] != b"\x01\x01":
        return []
    p, out = 2, []
    while p < len(raw):
        try:
            z = raw.index(b"\x00", p)
        except ValueError:
            break
        nome = raw[p:z].decode("ascii", "replace")
        if not nome:
            break
        n = struct.unpack(">I", raw[z + 1:z + 5])[0]
        d = raw[z + 5:z + 5 + n]
        p = z + 5 + n
        try:
            if nome == "CUE":
                idx, ms = d[1], struct.unpack(">I", d[2:6])[0]
                rgb = tuple(d[7:10])
                testo = d[12:].split(b"\x00", 1)[0].decode("utf-8", "replace")
                out.append({"num": idx, "t": ms / 1000.0, "len": 0.0, "name": testo,
                            "color": colore_vicino(rgb)})
            elif nome == "LOOP":
                a, b = struct.unpack(">II", d[2:10])
                testo = d[20:].split(b"\x00", 1)[0].decode("utf-8", "replace")
                if b > a:
                    out.append({"num": None, "t": a / 1000.0, "len": (b - a) / 1000.0,
                                "name": testo, "color": colore_vicino(tuple(d[15:18])),
                                "_serato_loop": d[1]})
        except (IndexError, struct.error):
            continue
    return out


def da_tag(path):
    try:
        tag = _id3_del_file(path)
    except OSError:
        return []
    if tag is None:
        return []
    if isinstance(tag, tuple):                             # FLAC
        dati = tag[1]
        try:
            n = struct.unpack("<I", dati[:4])[0]
            p = 4 + n
            quanti = struct.unpack("<I", dati[p:p + 4])[0]
            p += 4
            for _ in range(quanti):
                m = struct.unpack("<I", dati[p:p + 4])[0]
                voce = dati[p + 4:p + 4 + m].decode("utf-8", "replace")
                p += 4 + m
                k, _, v = voce.partition("=")
                if k.upper() == "SERATO_MARKERS_V2":
                    geob = base64.b64decode(v + "=" * (-len(v) % 4))
                    parti = geob.split(b"\x00", 3)
                    return _markers2(parti[3] if len(parti) == 4 else b"")
        except (struct.error, ValueError):
            return []
        return []
    return _markers2(_geob_serato(tag))


# ------------------------------------------------------------------ insieme
def percorso(fonte, scelto, brano):
    """File da leggere per quella fonte (scelto a mano o trovato), o None."""
    if fonte == "tag":
        return brano
    if scelto and os.path.isfile(scelto):
        return scelto
    if fonte == "traktor":
        return traktor_predefinita()
    if fonte == "virtualdj":
        return virtualdj_predefinito()
    return None                                            # rekordbox: solo scelto a mano


def stato(fonte, scelto):
    """Testo per le impostazioni: cosa si leggerà per questa fonte."""
    if fonte == "tag":
        return "dentro il file del brano"
    p = percorso(fonte, scelto, None)
    if fonte == "virtualdj" and p is None:
        return "non trovato (si guarda anche sul disco del brano)"
    if p is None:
        return "scegli il file XML esportato da rekordbox" if fonte == "rekordbox" \
            else "non trovato"
    if fonte == "traktor":
        return f"{os.path.basename(os.path.dirname(p))}: collection.nml trovato"
    return f"{os.path.basename(p)} trovato"


def importa(brano, fonti, durata=None):
    """fonti: [(fonte, percorso scelto o "")] nell'ordine. → (cue, fonte) della prima che
    ne ha; ([], None) se nessuna."""
    for fonte, scelto in fonti:
        try:
            if fonte == "virtualdj":
                cue = []
                for db in dict.fromkeys(x for x in (percorso(fonte, scelto, brano),
                                                    virtualdj_del_disco(brano)) if x):
                    cue = da_virtualdj(db, brano)
                    if cue:
                        break
            else:
                p = percorso(fonte, scelto, brano)
                if not p:
                    continue
                cue = {"traktor": da_traktor, "rekordbox": da_rekordbox}[fonte](p, brano) \
                    if fonte != "tag" else da_tag(p)
        except (OSError, ET.ParseError, ValueError, KeyError):
            continue
        cue = _sistema(cue, durata)
        if cue:
            for c in cue:
                c.pop("_serato_loop", None)
            return cue, fonte
    return [], None
