"""Decode spout position from photometry (GCaMP + rdLight, L and R hemispheres kept as separate features).

Method mirrors the widefield position decoder (widefield_pipeline/wfield_local/locanmf_position_decoder.py):
multinomial L2 logistic regression (C = 0.5, features standardized on the training fold), cross-validation
that leaves out WHOLE spout blocks (positions are presented in blocks, so random k-fold would leak each
block's slow-drift fingerprint), and an empirical chance level from permuting position labels across blocks.
Needs scikit-learn (installed into labjack_photometry_gui/.venv on 2026-12-05).

Features: rolling z-scored 200 Hz traces (same processing as the per-session deck), no per-trial baseline,
mean in time bins.  Alignments:
  precue : -2.0..0 s before the cue, 8 x 250 ms bins, trials with no lick in that window (hits and misses)
  cue    :  0..1.2 s after the cue, 6 x 200 ms bins, hit trials
  lick   : -0.2..1.0 s around the first response lick, 6 x 200 ms bins, hit trials
Feature sets: all four channels; GCaMP L+R; rdLight L+R; L hemisphere (GCaMP+rdLight); R hemisphere;
lick-behaviour control (latency, licks in the response window, pre-cue licks).
Tasks (physical positions; left/right = ipsi/contra for either fibre):
  six   : all six positions (chance 1/6)
  dist  : near vs far
  side  : left vs right (center positions excluded)
Metric: balanced accuracy.

    python decode_spout_position.py <h5> [<h5> ...] --output <dir> [--perms 200]
"""
from __future__ import annotations

import argparse
import json
import zlib
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

from labjack_photometry_gui.analysis.behavior import build_trials  # noqa: E402
from labjack_photometry_gui.analysis.config import load_analysis_config  # noqa: E402
from labjack_photometry_gui.analysis.events import extract_events  # noqa: E402
from labjack_photometry_gui.analysis.geometry import SPOUT_LAYOUT  # noqa: E402
from labjack_photometry_gui.analysis.pipeline import process_channel  # noqa: E402
from labjack_photometry_gui.analysis.session import PhotometrySession  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SESSIONS_ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry\sessions")
CHANNELS = ("L_470_detect", "L_565_detect", "R_470_detect", "R_565_detect")
CARRIER = {"L_470_detect": 211.0, "R_470_detect": 211.0, "L_565_detect": 331.0, "R_565_detect": 331.0}
ALIGN = {"precue": (-2.0, 0.0, 8), "cue": (0.0, 1.2, 6), "lick": (-0.2, 1.0, 6)}
FEATSETS = {
    "all 4 channels": CHANNELS,
    "GCaMP L+R": ("L_470_detect", "R_470_detect"),
    "rdLight L+R": ("L_565_detect", "R_565_detect"),
    "L hemisphere": ("L_470_detect", "L_565_detect"),
    "R hemisphere": ("R_470_detect", "R_565_detect"),
    "lick behaviour": (),
    "all 4 + licks": CHANNELS,
}
MAIN_SETS = ("all 4 channels", "lick behaviour", "all 4 + licks")
TASKS = {"six": "6 positions", "dist": "near vs far", "side": "left vs right"}
C_REG = 0.5


# --------------------------------------------------------------------------- classifier
def _clf():
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=C_REG))


def _folds(groups, n_splits, seed=0):
    ug = np.unique(groups)
    rng = np.random.default_rng(seed)
    ug = ug[rng.permutation(ug.size)]
    n_splits = min(n_splits, ug.size)
    return [np.isin(groups, ug[i::n_splits]) for i in range(n_splits)]


def cv_predict(X, y, groups, n_splits=10):
    pred = np.empty_like(y)
    for test in _folds(groups, n_splits):
        tr = ~test
        if np.unique(y[tr]).size < 2:
            pred[test] = y[tr][0]
            continue
        pred[test] = _clf().fit(X[tr], y[tr]).predict(X[test])
    return pred


def balanced_acc(y, p):
    return float(np.mean([np.mean(p[y == c] == c) for c in np.unique(y)]))


def block_perm(y, groups, rng):
    """Shuffle position labels across blocks (each block keeps one label)."""
    ug, first = np.unique(groups, return_index=True)
    lab = y[first][rng.permutation(ug.size)]
    return lab[np.searchsorted(ug, groups)]


def evaluate(X, y, groups, n_perm, seed):
    p = cv_predict(X, y, groups)
    acc = balanced_acc(y, p)
    rng = np.random.default_rng(seed)
    null = np.array([balanced_acc(yp, cv_predict(X, yp, groups)) for yp in
                     (block_perm(y, groups, rng) for _ in range(n_perm))]) if n_perm else np.array([])
    out = {"acc": acc, "n": int(y.size), "n_blocks": int(np.unique(groups).size),
           "chance_analytic": 1 / np.unique(y).size}
    if null.size:
        out.update(chance_emp=float(null.mean()), null_lo=float(np.percentile(null, 2.5)),
                   null_hi=float(np.percentile(null, 97.5)),
                   p_perm=float((1 + (null >= acc).sum()) / (1 + null.size)))
    return out, p


def gain_ci(y, p_full, p_base, groups, n_boot=2000, seed=0):
    """Balanced-accuracy gain of p_full over p_base; 95% CI by resampling whole blocks."""
    d = balanced_acc(y, p_full) - balanced_acc(y, p_base)
    ug = np.unique(groups)
    members = [np.flatnonzero(groups == g) for g in ug]
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        idx = np.concatenate([members[i] for i in rng.integers(0, ug.size, ug.size)])
        if np.unique(y[idx]).size == np.unique(y).size:
            boots.append(balanced_acc(y[idx], p_full[idx]) - balanced_acc(y[idx], p_base[idx]))
    return float(d), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))


# --------------------------------------------------------------------------- features
def task_labels(codes, task):
    side = np.array([SPOUT_LAYOUT[int(c)][0] for c in codes])
    dist = np.array([SPOUT_LAYOUT[int(c)][1] for c in codes])
    if task == "six":
        return codes.copy(), np.ones(codes.size, bool)
    if task == "dist":
        return (dist == "far").astype(int), np.ones(codes.size, bool)
    keep = side != "center"
    return (side == "right").astype(int), keep


def binned(trace_t, trace_v, events, lo, hi, nb):
    edges = np.linspace(lo, hi, nb + 1)
    dt = trace_t[1] - trace_t[0]
    out = np.full((events.size, nb), np.nan)
    for i, e in enumerate(events):
        idx = np.round((e + edges - trace_t[0]) / dt).astype(int)
        if idx[0] < 0 or idx[-1] >= trace_v.size:
            continue
        cs = np.cumsum(np.r_[0.0, trace_v[idx[0]:idx[-1]]])
        rel = idx - idx[0]
        out[i] = np.diff(cs[rel]) / np.diff(rel)
    return out


def session_features(path: Path, config):
    stem = path.stem
    animal, date = stem.split("_")[:2]
    cache = SESSIONS_ROOT / animal / date / stem / "derived_cache_200Hz"
    with PhotometrySession(path) as s:
        ev = extract_events(s)
        tr = build_trials(ev)
        traces = {ch: process_channel(s, ch, CARRIER[ch], "zscore", config, cache) for ch in CHANNELS}
    pos = tr.position
    runs = np.r_[0, np.flatnonzero(np.diff(pos) != 0) + 1]
    block = np.zeros(pos.size, int)
    block[runs[1:]] = 1
    block = np.cumsum(block)
    lick_t = tr.cue_s + tr.first_lick_latency_s
    events = {"precue": tr.cue_s, "cue": tr.cue_s, "lick": lick_t}
    keep = {"precue": (tr.n_lickfree_violations == 0) & (pos >= 0),
            "cue": tr.hit & (pos >= 0), "lick": tr.hit & (pos >= 0) & np.isfinite(lick_t)}
    feats = {}
    for a, (lo, hi, nb) in ALIGN.items():
        ok = keep[a]
        per_ch = {ch: binned(traces[ch].time_s, np.asarray(traces[ch].values, float), np.where(ok, events[a], 0.0),
                             lo, hi, nb) for ch in CHANNELS}
        good = ok & np.all([np.isfinite(v).all(1) for v in per_ch.values()], axis=0)
        edges = np.linspace(lo, hi, nb + 1)
        lick_bins = np.array([np.histogram(tr.lick_s - e, edges)[0] if np.isfinite(e) else np.zeros(nb)
                              for e in events[a]])
        beh = np.c_[np.nan_to_num(tr.first_lick_latency_s, nan=tr.response_window_s), tr.n_licks_response,
                    tr.n_licks_enl, lick_bins]
        feats[a] = {"idx": np.flatnonzero(good), "ch": {ch: v[good] for ch, v in per_ch.items()},
                    "beh": beh[good].astype(float)}
    # time-resolved: single 200 ms bins, all 4 channels, cue-aligned, hit trials
    tgrid = np.arange(-2.0, 2.0, 0.2)
    ok = tr.hit & (pos >= 0)
    tres = np.stack([binned(traces[ch].time_s, np.asarray(traces[ch].values, float), np.where(ok, tr.cue_s, 0.0),
                            -2.0, 2.0, tgrid.size) for ch in CHANNELS], axis=2)
    good = ok & np.isfinite(tres).all((1, 2))
    return dict(stem=stem, animal=animal, date=date, pos=pos, block=block, feats=feats,
                tres=(tgrid + 0.1, tres[good], np.flatnonzero(good)), n_trials=int(pos.size),
                n_blocks=int(block.max() + 1))


def featmat(F, fs):
    if fs == "lick behaviour":
        return F["beh"]
    if fs == "all 4 + licks":
        return np.hstack([F["ch"][ch] for ch in CHANNELS] + [F["beh"]])
    return np.hstack([F["ch"][ch] for ch in FEATSETS[fs]])


# --------------------------------------------------------------------------- main
def run(paths, outdir: Path, n_perm: int):
    config = load_analysis_config(REPO / "config" / "analysis.yaml")
    outdir.mkdir(parents=True, exist_ok=True)
    results, confusions, tres_all = [], {}, {}
    for path in paths:
        S = session_features(path, config)
        print(f"{S['stem']}: {S['n_trials']} trials, {S['n_blocks']} blocks", flush=True)
        for a in ALIGN:
            F = S["feats"][a]
            codes = S["pos"][F["idx"]]
            groups = S["block"][F["idx"]]
            for task in TASKS:
                y, k = task_labels(codes, task)
                preds = {}
                for fs in FEATSETS:
                    X = featmat(F, fs)[k]
                    perms = n_perm if fs in MAIN_SETS else n_perm // 4
                    r, p = evaluate(X, y[k], groups[k], perms, seed=zlib.crc32(f"{S['stem']}|{a}|{task}|{fs}".encode()))
                    results.append(dict(session=S["stem"], animal=S["animal"], date=S["date"], align=a, task=task,
                                        featset=fs, **r))
                    print(f"  {a:6} {task:4} {fs:15} acc={r['acc']:.3f} chance={r.get('chance_emp', np.nan):.3f} "
                          f"p={r.get('p_perm', np.nan):.3f} n={r['n']}", flush=True)
                    preds[fs] = p
                    if fs == "all 4 + licks":
                        d, lo_, hi_ = gain_ci(y[k], preds["all 4 + licks"], preds["lick behaviour"], groups[k])
                        results.append(dict(session=S["stem"], animal=S["animal"], date=S["date"], align=a,
                                            task=task, featset="gain over licks", acc=d, ci_lo=lo_, ci_hi=hi_,
                                            n=int(k.sum())))
                        print(f"  {a:6} {task:4} gain over licks = {d:+.3f} [{lo_:+.3f}, {hi_:+.3f}]", flush=True)
                    if task == "six" and fs == "all 4 channels":
                        cm = np.zeros((6, 6))
                        for t_, p_ in zip(y[k], p):
                            cm[t_, p_] += 1
                        confusions[(S["stem"], a)] = cm
        t, X3, idx = S["tres"]
        y = S["pos"][idx]
        g = S["block"][idx]
        tres_all[S["stem"]] = (t, [balanced_acc(y, cv_predict(X3[:, j, :], y, g)) for j in range(t.size)])
    (outdir / "decoding_results.json").write_text(json.dumps(
        {"results": results, "time_resolved": {k: {"t": v[0].tolist(), "acc": v[1]} for k, v in tres_all.items()},
         "confusion_six_all4": {f"{k[0]}|{k[1]}": v.tolist() for k, v in confusions.items()},
         "method": __doc__}, indent=2), encoding="utf-8")
    return results, confusions, tres_all


def plot(results, confusions, tres_all, outdir: Path, tag: str):
    sessions = sorted({r["session"] for r in results})
    animals = [s.split("_")[0] for s in sessions]
    acols = ["#1b6ca8", "#d9822b", "#3a9d5d", "#8e5ea2", "#c0392b", "#7f8c8d"]
    fsl = list(FEATSETS)
    fig, axes = plt.subplots(len(TASKS), len(ALIGN), figsize=(16, 11), sharey="row")
    for i, task in enumerate(TASKS):
        for j, a in enumerate(ALIGN):
            ax = axes[i, j]
            for si, s in enumerate(sessions):
                for fi, fs in enumerate(fsl):
                    r = next(r for r in results if r["session"] == s and r["align"] == a and r["task"] == task
                             and r["featset"] == fs)
                    x = fi + (si - (len(sessions) - 1) / 2) * 0.22
                    if "null_hi" in r:
                        ax.plot([x, x], [r["null_lo"], r["null_hi"]], color="0.75", lw=5, solid_capstyle="butt")
                    sig = r.get("p_perm", 1) < 0.05
                    ax.scatter(x, r["acc"], s=42, color=acols[si] if sig else "white", edgecolor=acols[si], lw=1.5,
                               zorder=3, label=animals[si] if fi == 0 else None)
            ax.axhline(1 / 6 if task == "six" else 0.5, color="k", ls="--", lw=0.7)
            ax.set_xticks(range(len(fsl)))
            ax.set_xticklabels(fsl, rotation=30, ha="right", fontsize=9)
            ax.spines[["top", "right"]].set_visible(False)
            if i == 0:
                lo, hi, nb = ALIGN[a]
                ax.set_title({"precue": "pre-cue, lick-free", "cue": "cue-aligned (hits)",
                              "lick": "first-lick-aligned (hits)"}[a] + f"\n{lo:+g} to {hi:+g} s, {nb} bins", fontsize=12)
            if j == 0:
                ax.set_ylabel(f"{TASKS[task]}\nbalanced accuracy")
    axes[0, 0].legend(frameon=False, fontsize=9, loc="upper left")
    fig.suptitle(f"Spout-position decoding from photometry, {tag}\n"
                 "multinomial logistic regression, leave-blocks-out CV; filled = p<0.05 vs block-permutation null "
                 "(gray bar = null 95% range); dashed = analytic chance", fontsize=12)
    fig.tight_layout()
    fig.savefig(outdir / f"decoding_summary_{tag}.png", dpi=150)
    plt.close(fig)

    names = [f"{SPOUT_LAYOUT[c][1]} {SPOUT_LAYOUT[c][0]}" for c in range(6)]
    fig, axes = plt.subplots(len(ALIGN), len(sessions), figsize=(4.2 * len(sessions), 4 * len(ALIGN)), squeeze=False)
    for j, s in enumerate(sessions):
        for i, a in enumerate(ALIGN):
            cm = confusions[(s, a)]
            cmn = cm / cm.sum(1, keepdims=True).clip(1)
            ax = axes[i, j]
            vmax = 2.5 / 6  # fixed: 2.5x chance for six positions, same scale as summary_confusion.py
            ax.imshow(cmn, vmin=0, vmax=vmax, cmap="magma")  # widefield pipeline's confusion colormap
            for (u, v), val in np.ndenumerate(cmn):
                ax.text(v, u, f"{val:.2f}", ha="center", va="center", fontsize=7,
                        color="k" if val > 0.6 * vmax else "white")
            ax.set_xticks(range(6)); ax.set_yticks(range(6))
            ax.set_xticklabels(names, rotation=45, ha="right", fontsize=8); ax.set_yticklabels(names, fontsize=8)
            ax.set_title(f"{s.split('_')[0]} {a}", fontsize=10)
            if j == 0:
                ax.set_ylabel("true")
    fig.suptitle(f"Six-position confusion (all 4 channels), row-normalized, {tag}")
    fig.tight_layout()
    fig.savefig(outdir / f"decoding_confusion_{tag}.png", dpi=140)
    plt.close(fig)

    fig, axes = plt.subplots(1, len(TASKS), figsize=(14, 4.5), sharey=True)
    for i, task in enumerate(TASKS):
        ax = axes[i]
        for j, a in enumerate(ALIGN):
            for si, s in enumerate(sessions):
                r = next(r for r in results if r["session"] == s and r["align"] == a and r["task"] == task
                         and r["featset"] == "gain over licks")
                x = j + (si - (len(sessions) - 1) / 2) * 0.2
                ax.errorbar(x, r["acc"], yerr=[[r["acc"] - r["ci_lo"]], [r["ci_hi"] - r["acc"]]], fmt="o",
                            color=acols[si], mfc=acols[si] if r["ci_lo"] > 0 else "white", capsize=3,
                            label=animals[si] if j == 0 else None)
        ax.axhline(0, color="k", lw=0.7)
        ax.set_xticks(range(len(ALIGN)))
        ax.set_xticklabels(["pre-cue", "cue", "first lick"])
        ax.set_title(TASKS[task])
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("balanced-accuracy gain\n(all 4 + licks) - (licks alone)")
    axes[0].legend(frameon=False, fontsize=9)
    fig.suptitle(f"Does photometry add position information beyond lick timing? {tag}\n"
                 "95% CI by block bootstrap; filled = CI above 0", fontsize=11)
    fig.tight_layout()
    fig.savefig(outdir / f"decoding_gain_over_licks_{tag}.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    for si, s in enumerate(sessions):
        t, acc = tres_all[s]
        ax.plot(t, acc, "-o", ms=3, color=acols[si], label=s.split("_")[0])
    ax.axhline(1 / 6, color="k", ls="--", lw=0.7)
    ax.axvline(0, color="k", lw=0.5)
    ax.set(xlabel="time from cue (s)", ylabel="6-position balanced accuracy",
           title=f"Time-resolved decoding, all 4 channels, 200 ms bins (hits), {tag}")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(outdir / f"decoding_time_resolved_{tag}.png", dpi=150)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("h5", nargs="+", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--perms", type=int, default=200)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    res, cms, tres = run(a.h5, a.output, a.perms)
    plot(res, cms, tres, a.output, a.tag or "_".join(sorted({p.stem.split("_")[1] for p in a.h5})))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
