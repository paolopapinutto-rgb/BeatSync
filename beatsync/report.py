"""Report JSON e grafico delle battute."""
import json

import numpy as np


def make_report(path_in, path_out, an, plan, engine, elapsed):
    return {
        "input": path_in,
        "output": path_out,
        "motore_stretch": engine,
        "tempo_gia_fisso": bool(getattr(plan, "steady_tempo", False)),
        "modalita": plan.mode,
        "battiti_per_battuta": plan.bpb,
        "bpm_stimato_iniziale": round(an.tempo_estimate, 3),
        "bpm_mediana_battute": round(plan.bpm_raw_median, 3),
        "bpm_media_battute": round(plan.bpm_raw_mean, 3),
        "bpm_finale": plan.bpm_target,
        "sezioni_di_tempo": ([{"dalla_battuta": x["bar"] + 1, "bpm": x["bpm"]} for x in plan.sections]
                             if getattr(plan, "sections", None) else None),
        "durata_battuta_ms": round(plan.bar_len * 1000, 3),
        "battute": int(len(plan.bar_src_durations)),
        "primo_downbeat_originale_s": round(float(an.downbeats[0]), 4),
        "primo_downbeat_uscita_s": round(plan.first_downbeat_out / plan.sr, 4),
        "intro": plan.intro,
        "affidabilita_downbeat": (None if np.isnan(an.downbeat_confidence)
                                  else round(an.downbeat_confidence, 3)),
        "downbeat_scelto_da": getattr(an, "downbeat_source", "classica"),
        "battiti_con_attacco_preciso_pct": round(100 * float(an.beats_refined.mean()), 1),
        "stretch_battute_pct": {
            "min": round(float(plan.bar_stretch_pct.min()), 3),
            "max": round(float(plan.bar_stretch_pct.max()), 3),
            "medio_assoluto": round(float(np.abs(plan.bar_stretch_pct).mean()), 3),
        },
        "stretch_max_pct": round(plan.max_beat_stretch_pct, 3),
        "deriva_tempo_pct": round(plan.drift_pct, 2),
        "battute_oltre_limite": [
            {"battuta": i + 1,
             "inizio_s": round(float(an.downbeats[i]), 3),
             "durata_ms": round(float(plan.bar_src_durations[i] * 1000), 2),
             "stretch_pct": round(float(plan.bar_stretch_pct[i]), 2)}
            for i in plan.flagged_bars],
        "durata_battute_originali_ms": [round(float(d * 1000), 2)
                                        for d in plan.bar_src_durations],
        "avvisi": plan.warnings,
        "tempo_elaborazione_s": round(elapsed, 2),
    }


def save_report(report, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)


def save_plot(plan, path, title=""):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return False
    d = plan.bar_src_durations * 1000
    idx = np.arange(1, len(d) + 1)
    fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
    ax[0].plot(idx, d, color="#4C6EF5", lw=1.5, marker="o", ms=3,
               label="prima (originale)")
    ax[0].axhline(plan.bar_len * 1000, color="#E8590C", lw=2,
                  label=f"dopo: {plan.bpm_target:g} BPM fissi")
    ax[0].set_ylabel("durata battuta (ms)")
    ax[0].legend(frameon=False, fontsize=9)
    ax[0].set_title(title, fontsize=11, loc="left")
    s = plan.bar_stretch_pct
    cols = ["#C92A2A" if i in plan.flagged_bars else "#868E96" for i in range(len(s))]
    ax[1].bar(idx, s, color=cols, width=0.8)
    ax[1].axhline(0, color="#212529", lw=0.8)
    ax[1].set_ylabel("stretch (%)")
    ax[1].set_xlabel("battuta")
    for a in ax:
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return True
