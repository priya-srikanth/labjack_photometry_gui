r"""Daily per-session report: signal QC, position overlays and the standardized figures.

For each recording, writes into ``<photometry_root>\sessions\<animal>\<YYYYMMDD>\<stem>\``:

1. standardized per-session figures and ``<stem>_metrics.json`` (:mod:`.standard_figures`)
2. signal-quality overview: 4-Hz lock-in envelopes, reward-aligned dF/F, noise budget
   -> ``<stem>_qc.png``, ``<stem>_signal_qc.json``
3. position overlays: all six spout positions overlaid, L hemisphere / R hemisphere /
   hemispheres pooled, for GCaMP and rdLight -> ``<stem>_{470,565}_position_overlay.png``
4. ``<stem>_session_info.json`` (excitation note etc.) for the deck

Pooled-hemisphere convention: spout positions are recoded relative to each fibre
(near/far x ipsi/mid/contra).  For each relative position the pooled trace is the mean of the
L- and R-hemisphere mean traces (equal hemisphere weight); the shaded band combines the two
SEMs as sqrt(semL^2 + semR^2) / 2.  The same trial can enter different relative positions in the
two hemispheres; mid positions use the same trials in both, so the pooled band is approximate.
Units are baseline-corrected rolling z-scores, matching the per-session deck.
"""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import butter, sosfiltfilt

from labjack_photometry_gui.analysis.align import align_to_events
from labjack_photometry_gui.analysis.config import settings
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.geometry import (
    CHANNEL_HEMISPHERE,
    relative_labels,
)
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.quality import channel_signal
from labjack_photometry_gui.analysis.session import PhotometrySession
from labjack_photometry_gui.reporting import standard_figures as STD

CARRIER = settings().rig.carriers_hz
SENSOR = settings().rig.sensors
GROUPS, COLORS = STD.POSITION_GROUPS, STD.POSITION_COLORS


def session_dir(stem: str) -> Path:
    return settings().output.session_dir(stem)

# --------------------------------------------------------------------------- signal QC
def _hp(x, fc, fs):
    return sosfiltfilt(butter(2, fc, btype="high", fs=fs, output="sos"), x)


def _noise_budget(raw, t, carrier, fs, seconds=600.0):
    """Envelope fluctuation (0.5-4 Hz) vs additive noise measured far from both carriers."""
    n = min(raw.size, int(seconds * fs))
    x = raw[:n].astype(float) - raw[:n].mean()
    t = t[:n] - t[0]
    lp = butter(4, 4.0, fs=fs, output="sos")
    bp = butter(2, [0.5, 3.9], btype="band", fs=fs / 25, output="sos")

    def comp(f, ref):
        return sosfiltfilt(lp, 2 * x * ref(2 * np.pi * f * t))[::25]

    amp = np.hypot(comp(carrier, np.cos), comp(carrier, np.sin))
    env = sosfiltfilt(bp, amp)[400:-400].std()
    far = np.mean([sosfiltfilt(bp, comp(f, np.cos))[400:-400].std() for f in (155.0, 165.0, 265.0, 285.0)])
    return {"envelope_fluct_pct": float(100 * env / amp.mean()), "additive_pct": float(100 * far / amp.mean()),
            "additive_share_pct": float(100 * (far / env) ** 2)}


def signal_qc(path: Path, out: Path, title: str) -> dict:
    with PhotometrySession(path) as s:
        ev = extract_events(s)
        fs = s.sample_rate_hz
        t_full = s.time(0, s.n_samples)
        sigs = {ch: channel_signal(s, ch, carrier_hz=c) for ch, c in CARRIER.items()}
        budgets = {ch: _noise_budget(s.analog(ch), t_full, c, fs) for ch, c in CARRIER.items()}
    first = sigs["L_470_detect"]
    rate = first.rate_hz
    t = t_full[:: first.decimation][: first.trace.size]
    metrics = {"duration_s": float(t[-1]), "n_rewards": int(ev.reward_s.size), "channels": {}}
    fig, axes = plt.subplots(4, 2, figsize=(14, 11), gridspec_kw={"width_ratios": [3, 1]})
    envs = {}
    for row, (ch, sig) in enumerate(sigs.items()):
        x = sig.trace.astype(float)
        good = np.isfinite(x)
        xi = np.interp(np.arange(x.size), np.flatnonzero(good), x[good])
        envs[ch] = xi
        n60, n5 = int(60 * rate), int(5 * rate)
        bleach = 100 * (np.median(xi[-n5 - n60:-n5]) - np.median(xi[n5:n5 + n60])) / np.median(xi[n5:n5 + n60])
        fast = _hp(xi, 0.5, rate)[n5:-n5]
        noise = 100 * 1.4826 * np.median(np.abs(fast - np.median(fast))) / np.mean(xi)
        al = align_to_events(xi, t, ev.reward_s, 2.0, 4.0)
        color = "tab:green" if "470" in ch else "tab:red"
        rec = {"light_v": float(sig.light_v), "bleach_pct": float(bleach), "noise_pct_dff": float(noise),
               "oscillation_hz": float(sig.oscillation_hz), "oscillation_prominence": float(sig.oscillation_prominence),
               "passes_quality_gate": bool(sig.passes()), **budgets[ch]}
        if al.values.shape[0]:
            base = al.values[:, al.time_s < 0].mean(axis=1, keepdims=True)
            dff = 100 * (al.values - base) / base
            m, sem = dff.mean(0), dff.std(0, ddof=1) / np.sqrt(dff.shape[0])
            win = (al.time_s > 0) & (al.time_s < 1.5)
            k = int(np.argmax(np.abs(m[win])))
            rec.update(reward_n=int(dff.shape[0]), reward_peak_dff_pct=float(m[win][k]),
                       reward_peak_t_s=float(al.time_s[win][k]), reward_peak_over_sem=float(m[win][k] / sem[win][k]))
            ax2 = axes[row, 1]
            ax2.plot(al.time_s, dff.T, color="0.85", lw=0.3)
            ax2.plot(al.time_s, m, color=color, lw=1.5)
            ax2.fill_between(al.time_s, m - sem, m + sem, alpha=0.3, color=color)
            lim = np.nanpercentile(np.abs(dff), 99)
            ax2.set_ylim(-lim, lim)
            ax2.axvline(0, color="k", lw=0.5)
            ax2.set_ylabel("dF/F % (reward)")
        metrics["channels"][ch] = rec
        ax = axes[row, 0]
        ax.plot(t / 60, xi, lw=0.4, color=color)
        ax.set_ylabel(f"{ch.split('_')[0]} {SENSOR[ch.split('_')[1]]}\nenvelope V")
        for r in ev.reward_s:
            ax.axvline(r / 60, color="k", lw=0.2, alpha=0.25)
    axes[-1, 0].set_xlabel("time (min)")
    axes[-1, 1].set_xlabel("time from reward (s)")
    fig.suptitle(f"{title}: GCaMP 211 Hz / rdLight 331 Hz, 4-Hz lock-in envelopes")
    fig.tight_layout()
    fig.savefig(out / f"{path.stem}_qc.png", dpi=110)
    plt.close(fig)

    def corr(a, b):
        fa, fb = _hp(envs[a], 0.1, rate), _hp(envs[b], 0.1, rate)
        return float(np.corrcoef(fa[500:-500], fb[500:-500])[0, 1])

    metrics["envelope_r"] = {"LR_470": corr("L_470_detect", "R_470_detect"),
                             "LR_565": corr("L_565_detect", "R_565_detect"),
                             "L_470_565": corr("L_470_detect", "L_565_detect"),
                             "R_470_565": corr("R_470_detect", "R_565_detect")}
    (out / f"{path.stem}_signal_qc.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


# --------------------------------------------------------------------------- position overlays
def _group_traces(session, events, config, channel, event_s, window_s, cache):
    trace = process_channel(session, channel, CARRIER[channel], "zscore", config, cache)
    pre, post = abs(window_s[0]) + 0.05, window_s[1] + 0.05
    al = align_to_events(trace.values, trace.time_s, event_s, pre, post).baseline_corrected((-1, -0.5))
    show = (al.time_s >= window_s[0]) & (al.time_s <= window_s[1])
    labels = np.asarray(relative_labels(events.position_of(al.event_s), CHANNEL_HEMISPHERE[channel]), dtype=object)
    out = {}
    for g in GROUPS:
        sel = labels == g
        if sel.sum() >= 2:
            v = al.values[sel][:, show]
            m, s = STD.mean_sem(v)
            out[g] = (STD.lowpass(m), STD.lowpass(s), int(sel.sum()))
    return al.time_s[show], out


def position_overlays(path: Path, out: Path, title: str, config) -> dict:
    cache = out / "derived_cache_200Hz"
    summary = {}
    with PhotometrySession(path) as session:
        events = extract_events(session)
        bouts = STD.first_bout_licks(events.lick_s)
        specs = {
            "470": [("all licks", events.lick_s, (-1.0, 1.0)), ("first lick of bout", bouts, (-1.0, 1.0)),
                    ("first lick after reward", events.first_lick_after_reward_s, (-1.0, 1.0))],
            "565": [("reward", events.reward_s, (-1.0, 3.5)),
                    ("first lick after reward", events.first_lick_after_reward_s, (-1.0, 3.5))],
        }
        for fam, rows in specs.items():
            chans = (f"L_{fam}_detect", f"R_{fam}_detect")
            fig, axes = plt.subplots(len(rows), 3, figsize=(17, 4.2 * len(rows)), sharex=True, squeeze=False)
            summary[fam] = {}
            for r, (ev_name, ev_s, win) in enumerate(rows):
                t, left = _group_traces(session, events, config, chans[0], ev_s, win, cache)
                _, right = _group_traces(session, events, config, chans[1], ev_s, win, cache)
                pooled = {g: ((left[g][0] + right[g][0]) / 2, np.sqrt(left[g][1] ** 2 + right[g][1] ** 2) / 2,
                              left[g][2] + right[g][2]) for g in GROUPS if g in left and g in right}
                summary[fam][ev_name] = {}
                for c, (label, data) in enumerate((("L hemisphere", left), ("R hemisphere", right),
                                                   ("hemispheres pooled", pooled))):
                    ax = axes[r, c]
                    for g, col in zip(GROUPS, COLORS):
                        if g not in data:
                            continue
                        m, s, n = data[g]
                        ax.plot(t * 1000, m, color=col, lw=2.0, label=f"{g} (n={n})")
                        ax.fill_between(t * 1000, m - s, m + s, color=col, alpha=0.12, lw=0)
                        mask = (t >= 0) & (t <= 0.5)
                        k = int(np.argmax(m[mask]))
                        summary[fam][ev_name].setdefault(label, {})[g] = {
                            "peak_z": float(m[mask][k]), "latency_s": float(t[mask][k]), "n": n}
                    STD.style(ax)
                    ax.legend(frameon=False, fontsize=7.5, loc="upper right")
                    if r == 0:
                        ax.set_title(label, fontsize=13)
                    if c == 0:
                        ax.set_ylabel(f"{ev_name}\nbaseline-corrected rolling z")
                    if r == len(rows) - 1:
                        ax.set_xlabel("time from event (ms)")
                lo = min(a.get_ylim()[0] for a in axes[r]); hi = max(a.get_ylim()[1] for a in axes[r])
                for a in axes[r]:
                    a.set_ylim(lo, hi)
            fig.suptitle(f"{title}: {SENSOR[fam]} ({fam} nm) responses, all six spout positions overlaid\n"
                         "positions relative to recorded hemisphere; pooled = mean of L and R hemisphere means; "
                         f"200 Hz NTA spectrogram, {STD.LOWPASS_HZ:g} Hz display low-pass; rows share y-scale")
            fig.tight_layout()
            fig.savefig(out / f"{path.stem}_{fam}_position_overlay.png", dpi=170, bbox_inches="tight")
            plt.close(fig)
    (out / f"{path.stem}_position_overlay_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary



# --------------------------------------------------------------------------- session command
def run_session(path: Path, power_note: str | None = None, skip_standard: bool = False) -> Path:
    """Analyse one recording into its session folder; returns the folder."""
    path = Path(path)
    if power_note is None:
        power_note = settings().cohort.default_power_note
    stem = path.stem
    animal, date = stem.split("_")[0], stem.split("_")[1]
    day = f"{int(date[4:6])}/{int(date[6:8])}"
    out = session_dir(stem)
    out.mkdir(parents=True, exist_ok=True)
    print(f"=== {path.name} -> {out}", flush=True)
    if not skip_standard:
        STD.run(path, out, animal, day, power_note, stem)
    config = settings()
    config = replace(config, demodulation=replace(config.demodulation, target_rate_hz=STD.RATE))
    signal_qc(path, out, f"{animal} {day}")
    position_overlays(path, out, f"{animal} {day}", config)
    (out / f"{stem}_session_info.json").write_text(json.dumps(
        {"source": str(path), "animal": animal, "date": date, "excitation_note": power_note}, indent=2), encoding="utf-8")
    return out

# --------------------------------------------------------------------------- command line
CLI_HELP = """Daily photometry reporting (bilateral GCaMP 470/211 Hz + rdLight 565/331 Hz).

  session  Analyse recordings into <photometry_root>\\sessions\\<animal>\\<YYYYMMDD>\\<stem>\\
  decks    One deck per animal + one cross-animal cohort deck (in photometry_root)
  deck     The original single deck with everything (--output required)

Examples:
  python scripts/reporting/daily_photometry_report.py session N:\\...\\data\\PS135_20261204_121330.h5 \\
      --power-note "470 ~70 uW; 470 detector gain 10"
  python scripts/reporting/daily_photometry_report.py decks --animals PS135 PS136 PS137

Folders come from config/analysis.yaml (section output). The same steps run from
`photometry analyze` and `photometry summary`.
"""


def main(argv=None) -> int:
    import argparse

    from labjack_photometry_gui.reporting.decks import build_deck, build_split_decks

    ap = argparse.ArgumentParser(description=CLI_HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("session", help="analyse recordings into their session folders")
    s.add_argument("h5", nargs="+", type=Path)
    s.add_argument("--power-note", default=None,
                   help="excitation/gain note recorded with the session (default: cohort.default_power_note)")
    s.add_argument("--skip-standard", action="store_true", help="skip the standardized per-session figures")
    d = sub.add_parser("deck", help="single deck with everything")
    d.add_argument("--animals", nargs="+", required=True)
    d.add_argument("--output", type=Path, required=True)
    d.add_argument("--title", default="Photometry: per-session analyses")
    ds = sub.add_parser("decks", help="photometry_<animal>_sessions.pptx per animal + photometry_cohort_analysis.pptx")
    ds.add_argument("--animals", nargs="+", default=None, help="default: cohort.animals in the settings file")
    ds.add_argument("--outdir", type=Path, default=None, help="default: photometry_root")
    args = ap.parse_args(argv)
    if args.cmd == "session":
        for h5 in args.h5:
            run_session(h5, args.power_note, args.skip_standard)
    elif args.cmd == "decks":
        build_split_decks(args.animals or list(settings().cohort.animals), args.outdir)
    else:
        build_deck(args.animals, args.output, args.title)
    return 0
