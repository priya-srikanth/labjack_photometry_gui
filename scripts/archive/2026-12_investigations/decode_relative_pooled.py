"""Hemisphere-pooled decoding of RELATIVE spout position (ipsi/contra to the recorded fibre).

Each fibre is its own sample: features = that hemisphere's GCaMP + rdLight time bins (same windows and
processing as decode_spout_position.py), label = position relative to that fibre.  L and R samples are
pooled into one decoder, so the code must be shared (mirror-symmetric) across hemispheres.

Analyses per session x alignment x task:
  pooled      : train/test on both hemispheres, leave-blocks-out CV (both fibre-samples of a trial share a fold)
  own+other   : features = [own hemisphere, opposite hemisphere], label relative to own; L and R samples pooled,
                so a contra-vs-ipsi code must have the same sign in both hemispheres (mirror-symmetric) but can
                use the between-hemisphere difference
  L->R, R->L  : train on one hemisphere, test on the other (still leave-blocks-out, so no trial is in both)
  licks       : lick-timing features in the same frame.  A trial's L and R samples have identical lick features
                but opposite ipsi/contra labels, so this is near chance by construction for ipsi/contra:
                any pooled ipsi/contra decoding cannot come from lateral lick asymmetry.
Tasks: ipsi vs contra (mid excluded); six relative positions (near/far x ipsi/mid/contra).
Features are standardized within each hemisphere using training-fold statistics.
Null: permute physical position across blocks, then recode to relative labels (100 perms).

    python decode_relative_pooled.py <h5> [...] --output <dir> [--perms 100]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import zlib
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

from labjack_photometry_gui.analysis.config import load_analysis_config  # noqa: E402
from labjack_photometry_gui.analysis.geometry import relative_labels  # noqa: E402

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("dsp", HERE / "decode_spout_position.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)

HEMI = {"L": ("left", ("L_470_detect", "L_565_detect")), "R": ("right", ("R_470_detect", "R_565_detect"))}
TASKS = {"ic": "ipsi vs contra", "dist": "near vs far", "six": "6 relative positions"}
ANALYSES = ("pooled", "own+other", "L->R", "R->L", "licks")


def rel(codes, hemi, task):
    lab = np.array(relative_labels(codes, HEMI[hemi][0]), dtype=object)
    if task == "ic":
        side = np.array([s.split()[1] for s in lab])
        return (side == "contra").astype(int), side != "mid"
    if task == "dist":
        return np.array([s.split()[0] == "far" for s in lab], int), np.ones(lab.size, bool)
    return lab.astype(str), np.ones(lab.size, bool)


def build(F, codes, task, use_licks=False, with_other=False):
    """Stack L and R fibre-samples. Returns X, y, hemi, trial index (into F rows).
    with_other: features = [own hemisphere, opposite hemisphere] (mirror-symmetric use of both fibres)."""
    Xs, ys, hs, ts = [], [], [], []
    for h in HEMI:
        y, keep = rel(codes, h, task)
        other = "R" if h == "L" else "L"
        chans = HEMI[h][1] + (HEMI[other][1] if with_other else ())
        X = F["beh"] if use_licks else np.hstack([F["ch"][ch] for ch in chans])
        Xs.append(X[keep]); ys.append(y[keep]); hs.append(np.full(keep.sum(), h)); ts.append(np.flatnonzero(keep))
    return np.vstack(Xs), np.concatenate(ys), np.concatenate(hs), np.concatenate(ts)


def _std(Xtr, htr, Xte, hte):
    """Per-hemisphere z-scoring with training-fold stats; a hemisphere absent from training (cross-hemisphere
    test) is z-scored with its own label-free test stats."""
    Xtr, Xte = Xtr.astype(float).copy(), Xte.astype(float).copy()
    for h in HEMI:
        m, mt = htr == h, hte == h
        ref = Xtr[m] if m.any() else Xte[mt]
        if not ref.size:
            continue
        mu, sd = ref.mean(0), ref.std(0) + 1e-9
        Xtr[m] = (Xtr[m] - mu) / sd
        Xte[mt] = (Xte[mt] - mu) / sd
    return Xtr, Xte


def predict(X, y, hemi, groups, analysis, n_splits=10):
    pred = np.full(y.shape, None, dtype=object)
    for test in D._folds(groups, n_splits):
        if analysis in ("pooled", "own+other", "licks"):
            tr, te = ~test, test
        else:
            a, b = analysis.split("->")
            tr, te = ~test & (hemi == a), test & (hemi == b)
        if not te.any():
            continue
        if np.unique(y[tr]).size < 2:
            pred[te] = y[tr][0]
            continue
        Xtr, Xte = _std(X[tr], hemi[tr], X[te], hemi[te])
        pred[te] = LogisticRegression(max_iter=2000, C=D.C_REG).fit(Xtr, y[tr]).predict(Xte)
    m = np.array([p is not None for p in pred])
    return m, pred


def score(X, y, hemi, groups, analysis):
    m, p = predict(X, y, hemi, groups, analysis)
    return D.balanced_acc(y[m], p[m].astype(y.dtype))


def run(paths, outdir: Path, n_perm: int):
    config = load_analysis_config(D.REPO / "config" / "analysis.yaml")
    outdir.mkdir(parents=True, exist_ok=True)
    results = []
    for path in paths:
        S = D.session_features(path, config)
        print(f"{S['stem']}: {S['n_trials']} trials, {S['n_blocks']} blocks", flush=True)
        for a in D.ALIGN:
            F = S["feats"][a]
            codes = S["pos"][F["idx"]]
            blocks = S["block"][F["idx"]]
            for task in TASKS:
                for an in ANALYSES:
                    kw = dict(use_licks=(an == "licks"), with_other=(an == "own+other"))
                    X, y, hemi, ti = build(F, codes, task, **kw)
                    g = blocks[ti]
                    acc = score(X, y, hemi, g, an)
                    rng = np.random.default_rng(zlib.crc32(f"{S['stem']}|{a}|{task}|{an}".encode()))
                    null = []
                    for _ in range(n_perm):
                        cp = D.block_perm(codes, blocks, rng)
                        Xp, yp, hp, tp = build(F, cp, task, **kw)
                        null.append(score(Xp, yp, hp, blocks[tp], an))
                    null = np.array(null)
                    r = dict(session=S["stem"], animal=S["animal"], align=a, task=task, analysis=an, acc=acc,
                             n=int(y.size), chance_emp=float(null.mean()), null_lo=float(np.percentile(null, 2.5)),
                             null_hi=float(np.percentile(null, 97.5)),
                             p_perm=float((1 + (null >= acc).sum()) / (1 + null.size)))
                    results.append(r)
                    print(f"  {a:6} {task:4} {an:7} acc={acc:.3f} chance={r['chance_emp']:.3f} p={r['p_perm']:.3f} "
                          f"n={r['n']}", flush=True)
    (outdir / "relative_pooled_results.json").write_text(json.dumps({"results": results, "method": __doc__},
                                                                     indent=2), encoding="utf-8")
    return results


def plot(results, outdir: Path, tag: str):
    sessions = sorted({r["session"] for r in results})
    acols = ["#1b6ca8", "#d9822b", "#3a9d5d", "#8e5ea2"]
    fig, axes = plt.subplots(len(TASKS), len(D.ALIGN), figsize=(14, 11), sharey="row")
    for i, task in enumerate(TASKS):
        for j, a in enumerate(D.ALIGN):
            ax = axes[i, j]
            for si, s in enumerate(sessions):
                for k, an in enumerate(ANALYSES):
                    r = next(r for r in results if r["session"] == s and r["align"] == a and r["task"] == task
                             and r["analysis"] == an)
                    x = k + (si - (len(sessions) - 1) / 2) * 0.22
                    ax.plot([x, x], [r["null_lo"], r["null_hi"]], color="0.78", lw=5, solid_capstyle="butt")
                    ax.scatter(x, r["acc"], s=44, color=acols[si] if r["p_perm"] < 0.05 else "white",
                               edgecolor=acols[si], lw=1.5, zorder=3, label=s.split("_")[0] if k == 0 else None)
            ax.axhline(1 / 6 if task == "six" else 0.5, color="k", ls="--", lw=0.7)
            ax.set_xticks(range(len(ANALYSES)))
            ax.set_xticklabels(["own fibre\n(pooled)", "own + other\nfibre", "train L\ntest R", "train R\ntest L",
                                "licks only"], fontsize=9)
            ax.spines[["top", "right"]].set_visible(False)
            if i == 0:
                ax.set_title({"precue": "pre-cue, lick-free", "cue": "cue-aligned (hits)",
                              "lick": "first-lick-aligned (hits)"}[a])
            if j == 0:
                ax.set_ylabel(f"{TASKS[task]}\nbalanced accuracy")
    axes[0, 0].legend(frameon=False, fontsize=9)
    fig.suptitle(f"Relative-position decoding with hemispheres pooled (each fibre = one sample, own GCaMP+rdLight bins), "
                 f"{tag}\nfilled = p<0.05 vs block-permutation null (gray = null 95%); licks-only is near chance for "
                 "ipsi/contra by construction", fontsize=11)
    fig.tight_layout()
    fig.savefig(outdir / f"decoding_relative_pooled_{tag}.png", dpi=150)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("h5", nargs="+", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--perms", type=int, default=100)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    res = run(a.h5, a.output, a.perms)
    plot(res, a.output, a.tag or "_".join(sorted({p.stem.split("_")[1] for p in a.h5})))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
