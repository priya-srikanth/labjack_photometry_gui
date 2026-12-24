"""Decoder confusion matrices pooled over full-length sessions, per animal and across animals.

Reads the per-trial cross-validated predictions written by decode_lick_regressed.py
(decoding/<date>/lick_regressed/predictions/<stem>.json). For each window, task and feature set, the
trial counts are summed over an animal's sessions and each row is normalised to 1 (row = true position,
column = predicted). The cohort panel is the mean of the per-animal normalised matrices, so each animal
counts equally. Spout positions are physical (not ipsi/contra).

usage: summary_confusion.py --animals PS135 PS136 PS137 --output <summary dir> --tag <YYYYMMDD> [--through YYYYMMDD]
                            [--decoding-root <dir>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.config import settings

DECODING = settings().output.decoding_dir
TASKS = {
    "six": ("6 positions", [1, 0, 2, 4, 3, 5], ["near L", "near C", "near R", "far L", "far C", "far R"]),
    "near/far": ("Distance (near vs far)", [0, 1], ["near", "far"]),
    "azimuth": ("Azimuth (left / center / right)", [0, 1, 2], ["left", "center", "right"]),
}
WINDOWS = {
    "cue_engaged": "Cue 0–1.2 s, engaged window (every trial through the last detected lick)",
    "precue_nolick": "Pre-cue −2–0 s, engaged trials with no detected lick (lick-independent)",
    "cue": "Cue 0–1.2 s, hit trials",
}
SETS = {"raw all 4": "Photometry (all 4 channels)", "lick-regressed all 4": "Photometry, lick-regressed",
        "lick behaviour": "Licks alone"}


def collect(animals, through, decoding_root: Path | None = None):
    out = {}  # (animal, window, task, set) -> list of (y, pred)
    for f in sorted(Path(decoding_root or DECODING).glob("2026[0-9][0-9][0-9][0-9]/lick_regressed/predictions/*.json")):
        stem = f.stem
        an, dd = stem.split("_")[:2]
        if an not in animals or (through and dd > through):
            continue
        P = json.loads(f.read_text(encoding="utf-8"))
        for key, v in P.items():
            win, task, fs = key.split("|")
            if win in WINDOWS and task in TASKS and fs in SETS:
                out.setdefault((an, win, task, fs), []).append((np.array(v["y"]), np.array(v["pred"]), stem))
    return out


def confusion(pairs, labels):
    k = len(labels)
    cm = np.zeros((k, k))
    for y, p, _ in pairs:
        for i, a in enumerate(labels):
            for j, b in enumerate(labels):
                cm[i, j] += np.sum((y == a) & (p == b))
    rows = cm.sum(1, keepdims=True)
    return np.divide(cm, rows, out=np.full_like(cm, np.nan), where=rows > 0), cm


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--animals", nargs="+", required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--through", default=None)
    ap.add_argument("--decoding-root", type=Path, default=None,
                    help="folder holding <date>/lick_regressed/predictions (default: settings file)")
    a = ap.parse_args(argv)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    data = collect(a.animals, a.through, a.decoding_root)
    a.output.mkdir(parents=True, exist_ok=True)
    summary = {}
    for win, wlab in WINDOWS.items():
        for task, (tlab, labels, names) in TASKS.items():
            cols = list(a.animals) + ["Cohort"]
            fig, axes = plt.subplots(len(SETS), len(cols), figsize=(3.1 * len(cols), 3.0 * len(SETS)), squeeze=False)
            any_data = False
            for r, (fs, flab) in enumerate(SETS.items()):
                per_animal = []
                for c, an in enumerate(cols):
                    ax = axes[r, c]
                    if an == "Cohort":
                        if not per_animal:
                            ax.axis("off")
                            continue
                        cm = np.nanmean(per_animal, axis=0)
                        n_txt = f"mean of {len(per_animal)} animals"
                    else:
                        pairs = data.get((an, win, task, fs), [])
                        if not pairs:
                            ax.axis("off")
                            continue
                        cm, counts = confusion(pairs, labels)
                        per_animal.append(cm)
                        n_txt = f"{len(pairs)} sessions, {int(counts.sum())} trials"
                        summary[f"{win}|{task}|{fs}|{an}"] = dict(
                            n_sessions=len(pairs), n_trials=int(counts.sum()),
                            balanced_acc=float(np.nanmean(np.diag(cm))), matrix=cm.round(4).tolist())
                    any_data = True
                    # magma, as in the widefield pipeline's confusion matrices (dark = low, yellow = high)
                    # one fixed scale per task (all panels comparable): 2.5x chance, capped at 1
                    # (six positions 0-0.42, azimuth 0-0.83, near/far 0-1)
                    vmax = min(1.0, 2.5 / len(labels))
                    ax.imshow(cm, vmin=0, vmax=vmax, cmap="magma")
                    for i in range(len(labels)):
                        for j in range(len(labels)):
                            if np.isfinite(cm[i, j]):
                                ax.text(j, i, f"{cm[i, j]:.2f}", ha="center", va="center", fontsize=7 if len(labels) > 3 else 9,
                                        color="black" if cm[i, j] > 0.6 * vmax else "white")
                    ax.set_xticks(range(len(labels)), names, rotation=45 if len(labels) > 3 else 0, fontsize=7)
                    ax.set_yticks(range(len(labels)), names, fontsize=7)
                    acc = np.nanmean(np.diag(cm))
                    ax.set_title(f"{an}: {acc:.2f} (chance {1 / len(labels):.2f})\n{n_txt}", fontsize=8)
                    ax.set_ylabel(f"{flab}\ntrue", fontsize=8)
                    if r == len(SETS) - 1:
                        ax.set_xlabel("predicted", fontsize=8)
            if any_data:
                fig.suptitle(f"{tlab} · {wlab}\nrow-normalised; diagonal mean = balanced accuracy; full-length sessions"
                             + (f" through {a.through}" if a.through else ""), fontsize=10)
                fig.tight_layout()
                name = f"confusion_{win}_{task.replace('/', '-')}_{a.tag}.png"
                fig.savefig(a.output / name, dpi=120)
            plt.close(fig)
    (a.output / f"summary_confusion_{a.tag}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print("wrote", a.output)
    return 0

