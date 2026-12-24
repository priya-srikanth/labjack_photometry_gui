"""Cross-session summary of spout-position decoding, raw vs lick-regressed (from decode_lick_regressed.py outputs).

Reads decoding/<date>/lick_regressed/lick_regressed_decoding.json for every date, keeps the requested animals.
Figure: rows = alignment (cue, first lick); columns = task (near/far, left/right, 6 positions).
Per animal: one point per session for raw (diamond) and lick-regressed (circle) photometry, and licks only (x);
short sessions (< 25 min) drawn open. Horizontal bars = mean over full-length sessions.
Feature set: all 4 channels for near/far and 6 positions; rdLight L-R for left/right (the set that carries laterality).
usage: summary_decoding.py --animals PS135 PS136 PS137 --output <dir> [--tag 20261207]
"""
# The module docstring above is saved verbatim as "method" in summary_decoding_<tag>.json: keep it
# unchanged. Optional: --root <photometry root> (default: the settings file).
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from labjack_photometry_gui.analysis.config import settings

ROOT = Path(settings().output.photometry_root)
TASKS = [("near/far", "near vs far", "all 4", 0.5), ("left/right", "left vs right", "rdLight L-R", 0.5),
         ("left/right", "left vs right", "GCaMP L+R", 0.5), ("azimuth", "azimuth L/C/R", "all 4", 1 / 3),
         ("six", "6 positions", "all 4", 1 / 6)]
ALIGNS = [("cue", "cue 0–1.2 s\n(hit trials)"), ("cue_engaged", "cue 0–1.2 s, engaged window\n(all trials to last lick)"),
          ("lick", "first lick −0.2–1.0 s\n(hit trials)")]
# second figure: the task's full response window and the lick-free pre-cue readout (added 2026-12-21)
ALIGNS_EXTRA = [("cue3", "cue 0–3 s\n(hit trials)"), ("cue3_engaged", "cue 0–3 s, engaged window\n(all trials to last lick)"),
                ("precue_nolick", "pre-cue −2–0 s, no detected lick\n(engaged window)")]
FIGS = [("", ALIGNS), ("_windows", ALIGNS_EXTRA)]
ANIMAL_COLORS = settings().cohort.animal_colors


def load(animals, root: Path | None = None):
    root = Path(root) if root else ROOT
    rows = []
    for f in sorted(root.glob("decoding/[0-9]*/lick_regressed/lick_regressed_decoding.json")):
        res = json.loads(f.read_text(encoding="utf-8"))["results"]
        for stem, v in res.items():
            an, dd = stem.split("_")[:2]
            if an not in animals:
                continue
            m = root / "sessions" / an / dd / stem / f"{stem}_metrics.json"
            dur = json.loads(m.read_text(encoding="utf-8")).get("duration_s", 0) / 60 if m.exists() else np.nan
            rows.append(dict(stem=stem, animal=an, date=dd, minutes=dur, short=bool(dur < 25), dec=v["decoding"]))
    return rows


def get(dec, key):
    r = dec.get(key)
    return (r["acc"], r["p_perm"]) if r else (np.nan, np.nan)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--animals", nargs="+", required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--tag", default="")
    ap.add_argument("--through", default="99999999", help="last session date to include (YYYYMMDD)")
    ap.add_argument("--root", type=Path, default=None,
                    help="photometry root holding decoding/ and sessions/ (default: settings file)")
    a = ap.parse_args(argv)
    rows = [r for r in load(a.animals, a.root) if not r["short"] and r["date"] <= a.through]  # short sessions: too few blocks for leave-blocks-out CV
    a.output.mkdir(parents=True, exist_ok=True)
    animals = sorted({r["animal"] for r in rows})
    table = []
    for suffix, aligns in FIGS:
        if not any(get(s["dec"], f"{aligns[0][0]}|near/far|raw all 4")[0] == get(s["dec"], f"{aligns[0][0]}|near/far|raw all 4")[0]
                   for s in rows):
            continue  # no session has this window yet
        draw(rows, aligns, table, a.output / f"summary_decoding{suffix}_{a.tag}.png")
    (a.output / f"summary_decoding_{a.tag}.json").write_text(json.dumps(
        {"sessions": [{k: v for k, v in r.items() if k != "dec"} for r in rows], "table": table, "method": __doc__},
        indent=1), encoding="utf-8")
    print("wrote", a.output)


def draw(rows, aligns, table, path):
    animals = sorted({r["animal"] for r in rows})
    fig, axes = plt.subplots(len(aligns), len(TASKS), figsize=(22, 12.4), squeeze=False)
    kinds = [("raw", "D", -0.22), ("lick-regressed", "o", 0.0), ("licks", "x", 0.22)]
    for r, (al, al_lab) in enumerate(aligns):
        for c, (task, tlab, fs, chance) in enumerate(TASKS):
            ax = axes[r, c]
            for i, an in enumerate(animals):
                col = ANIMAL_COLORS.get(an, "k")
                sess = sorted((x for x in rows if x["animal"] == an), key=lambda x: x["date"])
                for kind, mk, off in kinds:
                    key = f"{al}|{task}|lick behaviour" if kind == "licks" else f"{al}|{task}|{kind} {fs}"
                    vals = []
                    for j, s in enumerate(sess):
                        acc, p = get(s["dec"], key)
                        x = i + off + (j - (len(sess) - 1) / 2) * 0.05
                        filled = not s["short"] and p < 0.05
                        ax.scatter(x, acc, marker=mk, s=34 if mk != "x" else 30,
                                   facecolors=(col if (filled or mk == "x") else "none"),
                                   edgecolors=col if mk != "x" else None, color=col if mk == "x" else None,
                                   linewidths=1.2, alpha=0.95 if not s["short"] else 0.6, zorder=3)
                        if not s["short"]:
                            vals.append(acc)
                    if vals:
                        ax.plot([i + off - 0.08, i + off + 0.08], [np.mean(vals)] * 2, color=col, lw=2.2, zorder=4)
                        table.append(dict(animal=an, align=al, task=task, features=fs if kind != "licks" else "licks",
                                          kind=kind, mean_full=float(np.mean(vals)), n_full=len(vals),
                                          per_session={s["date"]: get(s["dec"], key)[0] for s in sess}))
            ax.axhline(chance, color="0.5", lw=0.9, ls="--")
            ax.set_xticks(range(len(animals)))
            ax.set_xticklabels(animals)
            ax.set_xlim(-0.5, len(animals) - 0.5)
            ax.grid(alpha=0.2, axis="y")
            if r == 0:
                ax.set_title(f"{tlab}\n(photometry: {fs})", fontsize=11)
            if c == 0:
                ax.set_ylabel(f"{al_lab}\nbalanced accuracy")
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], marker="D", ls="", color="0.3", label="raw photometry"),
               Line2D([], [], marker="o", ls="", color="0.3", label="lick-regressed photometry"),
               Line2D([], [], marker="x", ls="", color="0.3", label="licks only"),
               Line2D([], [], marker="o", ls="", mfc="none", color="0.3", label="open: p≥0.05"),
               Line2D([], [], color="0.3", lw=2.2, label="mean of full-length sessions"),
               Line2D([], [], color="0.5", ls="--", label="chance")]
    fig.legend(handles=handles, loc="lower center", ncol=6, frameon=False, fontsize=9)
    dates = sorted({r["date"] for r in rows})
    fig.suptitle(f"Spout-position decoding across sessions ({', '.join(d[4:6] + '/' + d[6:] for d in dates)}): "
                 "raw vs lick-regressed\n200–300-ms time bins, leave-blocks-out CV, 100 block permutations; engaged window = "
                 "every trial through the last trial with a detected lick (licks can be missed, never false); "
                 "points left→right within a marker group = sessions in date order\n"
                 "short (~20 min) sessions excluded: too few blocks for leave-blocks-out CV; licks only (×) = first-lick "
                 "latency, hit flag and lick counts in the window (for pre-cue: the upcoming trial's latency and hit)", fontsize=11)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)

