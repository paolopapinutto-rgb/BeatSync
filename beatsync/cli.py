"""BeatSync - mette il brano a tempo fisso e lo allinea alla griglia.

Esempi:
  python -m beatsync brano.mp3
  python -m beatsync brano.mp3 --mode beat --bpm 124
  python -m beatsync cartella_brani/ -o cartella_uscita/ --click
"""
import argparse
import os
import sys
import time

import numpy as np

from .analysis import analyze
from .audio_io import AUDIO_EXT, OUT_FORMATS, convert_with_tags, load_audio, read_tags
from .report import make_report, save_plot, save_report
from .warp import out_bar_starts, out_beat_times, render
from . import djgrid, effects
from .wavtags import write_wav


def _parse_eq(text):
    """'0,2,0,-1,1' -> (0, 2, 0, -1, 1): dB per banda (80, 250, 1k, 3,5k, 10k Hz)."""
    if not text:
        return (0.0,) * 5
    vals = [float(v) for v in text.replace(";", ",").split(",") if v.strip()]
    return tuple((vals + [0.0] * 5)[:5])


def process(path_in, path_out, args, log=print):
    t0 = time.time()
    audio, sr = load_audio(path_in)
    log(f"• {os.path.basename(path_in)}  ({len(audio) / sr:.1f}s, {sr} Hz)")
    an = analyze(audio, sr, bpb=args.bpb, min_bpm=args.min_bpm,
                 max_bpm=args.max_bpm, downbeat_phase=args.downbeat_phase,
                 first_downbeat=args.first_downbeat)
    if args.ai and args.downbeat_phase is None and args.first_downbeat is None:
        from . import ai
        from .analysis import to_mono
        log("  " + ai.apply_to_analysis(an, to_mono(audio), sr))
    from types import SimpleNamespace
    from .session import make_plan
    plan = make_plan(audio, sr, an, SimpleNamespace(
        mode=args.mode, bpm=args.bpm, round_to=args.round, target=args.target,
        max_stretch=args.max_stretch, intro=args.intro, keep_pitch=not args.vinyl,
        sections=not args.one_tempo))
    log(f"  BPM mediana {plan.bpm_raw_median:.2f} (media {plan.bpm_raw_mean:.2f}) "
        f"→ {plan.bpm_target:g} BPM | {len(plan.bar_src_durations)} battute | "
        f"stretch {plan.bar_stretch_pct.min():+.2f}% … {plan.bar_stretch_pct.max():+.2f}%")
    out, engine = render(audio, sr, plan, engine=args.engine)
    if args.fx:
        from types import SimpleNamespace
        out, _ = effects.apply(out, sr, SimpleNamespace(
            fx_enabled=True, fx_width_on=True, fx_width=args.width / 100.0,
            fx_warmth_on=True, fx_warmth=args.warmth / 100.0,
            fx_eq_on=bool(args.eq), fx_eq=_parse_eq(args.eq)))

    bars = (out_bar_starts(plan) * sr).round().astype(np.int64)
    bars = bars[(bars >= 0) & (bars < plan.out_len)]
    base = os.path.splitext(path_out)[0]
    title = os.path.splitext(os.path.basename(path_in))[0]
    grid = djgrid.grid_info(plan, sr)
    tags = read_tags(path_in)
    title = tags.get("title") or title
    fmt = {".aif": "aiff", ".aiff": "aiff", ".flac": "flac", ".mp3": "mp3"}.get(
        os.path.splitext(path_out)[1].lower(), "wav")
    wav_target = path_out if fmt == "wav" else path_out + ".tmp.wav"
    write_wav(wav_target, out, sr, bits=args.bits, bpm=plan.bpm_target,
              bpb=args.bpb, bar_samples=bars if args.markers else None,
              title=title, serato_first_beat=grid[1] if (args.dj and fmt == "wav") else None,
              serato_markers=djgrid.tempo_markers(plan, sr),
              artist=tags.get("artist"), album=tags.get("album"))
    if fmt != "wav":
        try:
            convert_with_tags(wav_target, path_in, path_out, fmt, plan.bpm_target,
                              bits=args.bits, title=title)
        finally:
            if os.path.exists(wav_target):
                os.remove(wav_target)
    if args.dj:
        djgrid.export_grid(plan, sr, path_out, title, len(out))
    if args.click:
        from .session import click_track
        times, down = out_beat_times(plan)
        clk = out + click_track(len(out), sr, times, down)[:, None]
        write_wav(base + "_click.wav", clk, sr, bits=16, bpm=plan.bpm_target,
                  bpb=args.bpb)
    rep = make_report(path_in, path_out, an, plan, engine, time.time() - t0)
    if args.report:
        save_report(rep, base + "_report.json")
        save_plot(plan, base + "_battute.png", title)
    for w in plan.warnings:
        log(f"  ⚠ {w}")
    log(f"  ✓ {os.path.basename(path_out)}  (motore: {engine}, "
        f"{rep['tempo_elaborazione_s']}s)")
    return rep


def build_parser():
    p = argparse.ArgumentParser(prog="beatsync", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", nargs="+", help="file audio o cartelle")
    p.add_argument("-o", "--output", help="file (un solo input) o cartella di uscita")
    p.add_argument("--mode", choices=["bar", "beat"], default="bar",
                   help="bar = allinea ogni battuta, conserva il groove (default); "
                        "beat = allinea ogni battito, tutto quantizzato")
    p.add_argument("--bpb", type=int, default=4, help="battiti per battuta (default 4)")
    p.add_argument("--bpm", type=float, help="forza il BPM finale")
    p.add_argument("--round", type=float, default=1.0,
                   help="arrotonda il BPM a multipli di questo valore (0 = no). Default 1")
    p.add_argument("--target", choices=["median", "mean"], default="median",
                   help="tempo di riferimento: mediana (default) o media delle battute")
    p.add_argument("--max-stretch", type=float, default=4.0,
                   help="soglia di avviso per battuta in %% (default 4)")
    p.add_argument("--intro", choices=["auto", "pad", "cut"], default="auto",
                   help="cosa fare prima del primo '1': pad = completa la battuta con "
                        "silenzio, cut = taglia, auto = taglia solo se è silenzio")
    p.add_argument("--downbeat-phase", type=int,
                   help="correzione manuale: quale battito (0-3) è l'1")
    p.add_argument("--first-downbeat", type=float,
                   help="correzione manuale: secondi del primo '1' nel brano originale")
    p.add_argument("--min-bpm", type=float, default=70.0)
    p.add_argument("--max-bpm", type=float, default=180.0)
    p.add_argument("--engine", choices=["auto", "rubberband", "wsola"], default="auto",
                   help="auto = trasparente (il brano resta identico all'originale salvo "
                        "piccoli tagli); rubberband; wsola")
    p.add_argument("--fx", action="store_true", help="attiva gli effetti (Stereo, Calore ed eventuale --eq)")
    p.add_argument("--width", type=float, default=130, help="ampiezza stereo %% (100-160)")
    p.add_argument("--warmth", type=float, default=40, help="calore %% (0-100)")
    p.add_argument("--eq", default="", help="equalizzazione in dB per 80,250,1k,3.5k,10k Hz, es. 0,2,0,-1,1 (attiva con --fx)")
    p.add_argument("--bits", type=int, choices=[16, 24, 32], default=24)
    p.add_argument("--format", choices=list(OUT_FORMATS), default="wav",
                   help="formato del file in uscita (default wav; aiff/flac/mp3 richiedono ffmpeg)")
    p.add_argument("--ai", action="store_true",
                   help="l'«1» lo sceglie l'AI (Beat This!, sul computer, senza internet)")
    p.add_argument("--one-tempo", action="store_true",
                   help="un solo BPM per tutto il brano, anche se ci sono cambi di tempo voluti")
    p.add_argument("--vinyl", action="store_true",
                   help="con --bpm lontano dal tempo naturale: cambia velocità come un "
                        "giradischi (cambia anche l'intonazione) invece di mantenerla")
    p.add_argument("--no-dj", dest="dj", action="store_false",
                   help="non scrivere la griglia per Serato e BeatSync_rekordbox.xml")
    p.add_argument("--no-markers", dest="markers", action="store_false",
                   help="non scrivere i marker delle battute nel WAV")
    p.add_argument("--click", action="store_true",
                   help="salva anche una copia con metronomo per controllare a orecchio")
    p.add_argument("--no-report", dest="report", action="store_false")
    return p


def main(argv=None):
    # le console di Windows (cp1252) non hanno simboli come → e ✓: li sostituisce
    # invece di fermarsi con un errore
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:  # noqa: BLE001
            pass
    args = build_parser().parse_args(argv)
    files = []
    for item in args.input:
        if os.path.isdir(item):
            for name in sorted(os.listdir(item)):
                if name.lower().endswith(AUDIO_EXT):
                    files.append(os.path.join(item, name))
        else:
            files.append(item)
    if not files:
        print("Nessun file audio trovato.")
        return 1
    out_dir = None
    if args.output and (len(files) > 1 or os.path.isdir(args.output)
                        or args.output.endswith(os.sep)):
        out_dir = args.output
        os.makedirs(out_dir, exist_ok=True)
    errors = 0
    for f in files:
        stem = os.path.splitext(os.path.basename(f))[0]
        if out_dir:
            dst = os.path.join(out_dir, stem + "_sync" + OUT_FORMATS[args.format][0])
        elif args.output:
            dst = args.output
        else:
            dst = os.path.join(os.path.dirname(f) or ".", stem + "_sync" + OUT_FORMATS[args.format][0])
        try:
            process(f, dst, args)
        except Exception as e:  # continua con gli altri file
            errors += 1
            print(f"  ✗ {os.path.basename(f)}: {e}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
