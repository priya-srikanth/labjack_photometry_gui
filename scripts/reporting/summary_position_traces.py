"""Cross-session summary traces: one figure per sensor (GCaMP, rdLight), all six spout positions overlaid.

Hit trials only (lick detected in the trial window, before Trial_stop). 200-Hz rolling z, each trial baseline-
corrected to -1..-0.5 s before the cue (same baseline for cue- and first-lick-aligned traces). Positions are
relative to the recorded hemisphere (ipsi / mid / contra), so L and R fibres are pooled per trial.
Columns: each animal (all its sessions and both hemispheres pooled, mean +/- SEM over fibre-trials), then the
grand mean over animals (mean +/- SEM over animals).  Rows: cue-aligned, first-lick-aligned.

usage: summary_position_traces.py <h5 ...> --output <dir> [--tag 20261207]
"""
import argparse
import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from labjack_photometry_gui.analysis.behavior import build_trials  # noqa: E402
from labjack_photometry_gui.analysis.config import load_analysis_config  # noqa: E402
from labjack_photometry_gui.analysis.events import extract_events  # noqa: E402
from labjack_photometry_gui.analysis.geometry import CHANNEL_HEMISPHERE, relative_labels  # noqa: E402
from labjack_photometry_gui.analysis.pipeline import process_channel  # noqa: E402
from labjack_photometry_gui.analysis.session import PhotometrySession  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
_spec = importlib.util.spec_from_file_location("std_report", HERE / "analyze_ps113_20260915.py")
STD = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(STD)
SESSIONS_ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry\sessions")
CARRIER = {"L_470_detect": 211.0, "R_470_detect": 211.0, "L_565_detect": 331.0, "R_565_detect": 331.0}
SENSOR = {"470": "GCaMP", "565": "rdLight"}
WINDOWS = {"470": {"cue": (-1.0, 1.5), "first lick": (-1.0, 1.5)},
           "565": {"cue": (-1.0, 3.5), "first lick": (-1.0, 3.5)}}
GROUPS, COLORS = STD.POSITION_GROUPS, STD.POSITION_COLORS


def segments(t, v, events, lo, hi):
    dt = t[1] - t[0]
    n = int(round((hi - lo) / dt))
    out = np.full((events.size, n), np.nan)
    for i, e in enumerate(events):
        a = int(round((e + lo - t[0]) / dt))
        if np.isfinite(e) and a >= 0 and a + n <= v.size:
            out[i] = v[a:a + n]
    return np.arange(n) * dt + lo, out


def collect(paths, cfg):
    """data[fam][animal][align][group] -> list of trial arrays; sessions[animal] -> list of (stem, n_hits)."""
    data, sessions = {}, {}
    for p in paths:
        stem = p.stem
        an, dd = stem.split("_")[:2]
        cache = SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
        with PhotometrySession(p) as s:
            tr = build_trials(extract_events(s))
            T = {ch: process_channel(s, ch, CARRIER[ch], "zscore", cfg, cache) for ch in CARRIER}
        hit = tr.hit & (tr.position >= 0) & np.isfinite(tr.first_lick_latency_s)
        sessions.setdefault(an, []).append((stem, int(hit.sum())))
        ev = {"cue": tr.cue_s[hit], "first lick": (tr.cue_s + tr.first_lick_latency_s)[hit]}
        for ch in CARRIER:
            fam = ch.split("_")[1]
            t, v = T[ch].time_s, np.asarray(T[ch].values, float)
            _, b = segments(t, v, tr.cue_s[hit], -1.0, -0.5)
            base = np.nanmean(b, axis=1, keepdims=True)
            lab = np.asarray(relative_labels(tr.position[hit], CHANNEL_HEMISPHERE[ch]), dtype=object)
            for align, (lo, hi) in WINDOWS[fam].items():
                tt, seg = segments(t, v, ev[align], lo, hi)
                seg = seg - base
                d = data.setdefault(fam, {}).setdefault(an, {}).setdefault(align, {"t": tt})
                for g in GROUPS:
                    sel = (lab == g) & np.isfinite(seg).all(1)
                    d.setdefault(g, []).append(seg[sel])
    return data, sessions


def plot(data, sessions, out, tag):
    out.mkdir(parents=True, exist_ok=True)
    animals = sorted(sessions)
    summary = {}
    for fam, by_an in data.items():
        aligns = list(WINDOWS[fam])
        fig, axes = plt.subplots(len(aligns), len(animals) + 1, figsize=(4.6 * (len(animals) + 1), 4.0 * len(aligns)),
                                 sharex="row", squeeze=False)
        summary[fam] = {}
        for r, align in enumerate(aligns):
            grand = {g: [] for g in GROUPS}
            for c, an in enumerate(animals):
                ax = axes[r, c]
                d = by_an[an][align]
                t = d["t"]
                for g, col in zip(GROUPS, COLORS):
                    x = np.vstack(d[g]) if d[g] else np.empty((0, t.size))
                    if x.shape[0] < 2:
                        continue
                    m, s = STD.mean_sem(x)
                    m, s = STD.lowpass(m), STD.lowpass(s)
                    grand[g].append(m)
                    ax.plot(t, m, color=col, lw=1.8, label=f"{g} (n={x.shape[0]})")
                    ax.fill_between(t, m - s, m + s, color=col, alpha=0.12, lw=0)
                    summary[fam].setdefault(an, {}).setdefault(align, {})[g] = int(x.shape[0])
                STD.style(ax)
                ax.legend(frameon=False, fontsize=6.5, loc="upper right")
                if r == 0:
                    items = [f"{s.split('_')[1][4:6]}/{s.split('_')[1][6:]} ({n})" for s, n in sorted(sessions[an], key=lambda x: x[0].split('_')[1])]
                    ns = "\n".join(", ".join(items[i:i + 4]) for i in range(0, len(items), 4))
                    ax.set_title(f"{an}: {len(items)} sessions (trials)\n{ns}", fontsize=9)
                if c == 0:
                    ax.set_ylabel(f"{align}-aligned\nz (pre-cue baseline)")
                if r == len(aligns) - 1:
                    ax.set_xlabel(f"time from {align} (s)")
            ax = axes[r, -1]
            for g, col in zip(GROUPS, COLORS):
                if len(grand[g]) < 2:
                    continue
                G = np.vstack(grand[g])
                m, s = G.mean(0), G.std(0, ddof=1) / np.sqrt(G.shape[0])
                ax.plot(t, m, color=col, lw=2.0, label=f"{g} ({G.shape[0]} animals)")
                ax.fill_between(t, m - s, m + s, color=col, alpha=0.15, lw=0)
            STD.style(ax)
            ax.legend(frameon=False, fontsize=6.5, loc="upper right")
            if r == 0:
                ax.set_title(f"All animals (n={len(animals)})\nmean ± SEM across animals", fontsize=10)
            if r == len(aligns) - 1:
                ax.set_xlabel(f"time from {align} (s)")
            lo = min(a.get_ylim()[0] for a in axes[r]); hi = max(a.get_ylim()[1] for a in axes[r])
            for a in axes[r]:
                a.set_ylim(lo, hi)
        n_sess = sum(len(v) for v in sessions.values())
        fig.suptitle(f"{SENSOR[fam]} ({fam} nm), all six spout positions: {n_sess} sessions, {len(animals)} animals; "
                     "hit trials only (lick before Trial_stop)\npositions relative to recorded hemisphere, L and R fibres "
                     f"pooled; per-animal SEM over fibre-trials; {STD.LOWPASS_HZ:g} Hz display low-pass; rows share y-scale",
                     fontsize=11)
        fig.tight_layout()
        fig.savefig(out / f"summary_{fam}_position_traces_{tag}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
    (out / f"summary_position_traces_{tag}.json").write_text(json.dumps(
        {"sessions": sessions, "n_trials": summary, "method": __doc__}, indent=1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("h5", nargs="+", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    cfg = load_analysis_config(REPO / "config" / "analysis.yaml")
    cfg = replace(cfg, demodulation=replace(cfg.demodulation, target_rate_hz=STD.RATE))
    data, sessions = collect(a.h5, cfg)
    plot(data, sessions, a.output, a.tag)
    print("wrote", a.output)


if __name__ == "__main__":
    main()
