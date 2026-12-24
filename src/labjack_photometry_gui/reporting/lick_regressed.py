"""Decode spout position after regressing lick-locked activity out of each channel (event-kernel GLM).

Per channel, the 200 Hz rolling-z trace is fit with a linear event-kernel model (ridge, whole session):
  lick kernel   -0.1 .. +0.6 s around EVERY lick (25 ms boxcar lags)
  cue kernel     0   .. +1.5 s
  reward kernel  0   .. +2.0 s
Kernels are shared across spout positions, so the fit uses no position information (no label leakage).
Only the LICK-predicted component is subtracted; the residual keeps cue/reward responses and anything
position-specific.  Overlapping lick responses are handled by superposition, so a spout with more licks
loses proportionally more lick-driven signal.

The residual is decoded with the same windows, features and leave-blocks-out CV as decode_spout_position.py
(cue 0..1.2 s and first-lick -0.2..1.0 s, 6 bins, hit trials; 100 block permutations).  Also reported:
raw (not regressed), lick-behaviour-only, and the rdLight L-R difference for left/right.

    python decode_lick_regressed.py <h5> [...] --output <dir>
"""
# The module docstring above is saved verbatim as "method" in lick_regressed_decoding.json:
# keep it unchanged so outputs stay comparable. Daily use: run once with the standard windows,
# then again with --extra (added to the same JSON); `photometry analyze` does both.
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import scipy.sparse as sp

from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import settings
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession
from labjack_photometry_gui.reporting import position_decoding as D

LAG_BIN_S = 0.025
KERNELS = {"lick": (-0.1, 0.6), "cue": (0.0, 1.5), "reward": (0.0, 2.0)}
RIDGE = 1.0


def design(t0, dt, n, events: dict[str, np.ndarray]):
    """Sparse boxcar-lag design matrix; returns X and the column slice for each event type."""
    rows, cols, slices, c0 = [], [], {}, 0
    per = int(round(LAG_BIN_S / dt))
    for name, (lo, hi) in KERNELS.items():
        nl = int(round((hi - lo) / LAG_BIN_S))
        idx = np.round((events[name] - t0) / dt).astype(int)
        start = int(round(lo / dt))
        for k in range(nl):
            for j in range(per):
                r = idx + start + k * per + j
                ok = (r >= 0) & (r < n)
                rows.append(r[ok]); cols.append(np.full(ok.sum(), c0 + k))
        slices[name] = slice(c0, c0 + nl)
        c0 += nl
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    X = sp.csr_matrix((np.ones(rows.size), (rows, cols)), shape=(n, c0))
    X.sum_duplicates()
    return X, slices


def lick_regressed(trace, events, fit_from_s=None):
    t, v = trace.time_s, np.asarray(trace.values, float)
    dt = t[1] - t[0]
    X, sl = design(t[0], dt, v.size, events)
    good = np.isfinite(v)
    if fit_from_s is not None:  # fit kernels only where lick detection is trusted
        good &= t >= fit_from_s
    Xg = X[good]
    A = (Xg.T @ Xg).toarray() + RIDGE * np.eye(X.shape[1])
    beta = np.linalg.solve(A, Xg.T @ (v[good] - v[good].mean()))
    lick_part = X[:, sl["lick"]] @ beta[sl["lick"]]
    full = X @ beta
    r2 = 1 - np.nanvar(v - v[good].mean() - full) / np.nanvar(v)
    r2_lick_only = 1 - np.nanvar(v - v[good].mean() - lick_part) / np.nanvar(v)
    return v - lick_part, beta, sl, float(r2), float(r2_lick_only)


ANIMAL_COLORS = ["#1b6ca8", "#d9822b", "#3a9d5d", "#8e5ea2", "#c0392b"]
PLOT_SETS = [("all 4", "all 4"), ("rdLight L-R", "rdL L−R"), ("GCaMP L+R", "GCaMP")]
PLOT_TASKS = [("near/far", "near vs far", 0.5), ("left/right", "left vs right", 0.5), ("six", "6 positions", 1 / 6)]


def plot(outdir: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    data = json.loads((outdir / "lick_regressed_decoding.json").read_text(encoding="utf-8"))["results"]
    stems = sorted(data)
    fig, axes = plt.subplots(2, 3, figsize=(16, 9), sharey="col")
    for i, align in enumerate(("cue", "lick")):
        for j, (task, tlabel, chance) in enumerate(PLOT_TASKS):
            ax = axes[i, j]
            xt, xl = [], []
            x0 = 0
            for key, label in PLOT_SETS + [("lick behaviour", "licks only")]:
                kinds = ["raw", "lick-regressed"] if key != "lick behaviour" else [None]
                for ki, kind in enumerate(kinds):
                    name = key if kind is None else f"{kind} {key}"
                    for si, s in enumerate(stems):
                        r = data[s]["decoding"].get(f"{align}|{task}|{name}")
                        if r is None:
                            continue
                        x = x0 + ki * 0.9 + (si - (len(stems) - 1) / 2) * 0.2
                        ax.plot([x, x], [r["null_lo"], r["null_hi"]], color="0.85", lw=4, solid_capstyle="butt", zorder=1)
                        sig = r["p_perm"] < 0.05
                        ax.scatter(x, r["acc"], s=46, zorder=3, marker="o" if kind != "raw" else "D",
                                   color=ANIMAL_COLORS[si] if sig else "white", edgecolor=ANIMAL_COLORS[si], lw=1.5)
                    xt.append(x0 + ki * 0.9)
                    xl.append(label if kind is None else f"{label}\n{'raw' if kind == 'raw' else 'regr.'}")
                x0 += 2.4
            ax.axhline(chance, color="k", ls="--", lw=0.7)
            ax.set_xticks(xt)
            ax.set_xticklabels(xl, fontsize=8)
            ax.spines[["top", "right"]].set_visible(False)
            if i == 0:
                ax.set_title(tlabel, fontsize=13)
            if j == 0:
                ax.set_ylabel(("cue 0–1.2 s" if align == "cue" else "first lick −0.2–1.0 s") + "\nbalanced accuracy")
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], ls="", marker="o", color=ANIMAL_COLORS[si], label=s.split("_")[0])
               for si, s in enumerate(stems)]
    fig.legend(handles=handles, loc="upper right", frameon=False, fontsize=10, ncol=len(stems))
    fig.suptitle("Spout-position decoding before (◆) and after (●) regressing lick-locked activity out of each channel\n"
                 "filled = p<0.05 vs block-permutation null (gray = null 95%); dashed = chance; hit trials, "
                 "leave-blocks-out CV", fontsize=12)
    fig.tight_layout()
    fig.savefig(outdir / "decoding_raw_vs_lick_regressed.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(12, 7.5), sharex=True)
    axes = axes.ravel()
    lo, hi = KERNELS["lick"]
    for ci, ch in enumerate(("L_470_detect", "R_470_detect", "L_565_detect", "R_565_detect")):
        ax = axes[ci]
        for si, s in enumerate(stems):
            g = data[s]["glm"][ch]
            k = np.asarray(g["lick_kernel"])
            t = (lo + LAG_BIN_S * (np.arange(k.size) + 0.5)) * 1000
            ax.plot(t, k, color=ANIMAL_COLORS[si], lw=1.8,
                    label=f"{s.split('_')[0]} (R² lick {g['r2_lick']:.2f}, all {g['r2_full']:.2f})")
        ax.axvline(0, color="k", lw=0.5)
        ax.axhline(0, color="k", lw=0.5)
        ax.set_title(f"{ch.split('_')[0]} {'GCaMP' if '470' in ch else 'rdLight'}")
        if ci >= 2:
            ax.set_xlabel("time from lick (ms)")
        if ci % 2 == 0:
            ax.set_ylabel("lick kernel (rolling z per lick)")
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(frameon=False, fontsize=8.5)
    fig.suptitle("GLM lick kernels: response to each lick, fit jointly with cue and reward kernels over the whole session",
                 fontsize=11)
    fig.tight_layout()
    fig.savefig(outdir / "glm_lick_kernels.png", dpi=150)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("h5", nargs="*", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--perms", type=int, default=100)
    ap.add_argument("--plot-only", action="store_true")
    ap.add_argument("--from-min", type=float, default=None,
                    help="use only trials (and fit lick kernels only on data) from this many minutes into the session, "
                         "e.g. when lick detection failed early in the session")
    ap.add_argument("--extra", action="store_true",
                    help="run only the extra windows (cue 0-3 s on hit and engaged trials; pre-cue -2-0 s lick-free) and "
                         "add them to the existing lick_regressed_decoding.json in --output")
    a = ap.parse_args(argv)
    if a.plot_only:
        plot(a.output)
        return 0
    a.output.mkdir(parents=True, exist_ok=True)
    cfg = settings()
    out = {}
    for h5 in a.h5:
        stem = h5.stem
        an, dd = stem.split("_")[:2]
        cache = D.SESSIONS_ROOT / an / dd / stem / D.CACHE_SUBDIR
        with PhotometrySession(h5) as s:
            ev = extract_events(s)
            tr = build_trials(ev)
            T = {ch: process_channel(s, ch, D.CARRIER[ch], "zscore", cfg, cache) for ch in D.CHANNELS}
        events = {"lick": ev.lick_s, "cue": tr.cue_s, "reward": ev.reward_s}
        resid, info = {}, {}
        t_from = None if a.from_min is None else T[D.CHANNELS[0]].time_s[0] + 60 * a.from_min
        for ch in D.CHANNELS:
            r, beta, sl, r2, r2l = lick_regressed(T[ch], events, t_from)
            resid[ch] = r
            info[ch] = dict(r2_full=r2, r2_lick=r2l, lick_kernel=beta[sl["lick"]].tolist())
        pos = tr.position
        block = np.cumsum(np.r_[0, np.diff(pos) != 0])
        lick1 = tr.cue_s + tr.first_lick_latency_s
        ok = tr.hit & (pos >= 0) & np.isfinite(lick1)
        if t_from is not None:
            ok &= tr.cue_s >= t_from
        print(f"{stem}: {ok.sum()} hit trials; variance explained (full / lick part): " +
              ", ".join(f"{c.replace('_detect','')} {info[c]['r2_full']:.2f}/{info[c]['r2_lick']:.2f}" for c in D.CHANNELS),
              flush=True)
        # ENGAGED WINDOW (Priya, 2026-12-21): every trial from session start (or --from-min) through the last trial
        # with a detected lick, hit or not. Contact detection only ever MISSES licks (no false positives), so
        # cue-aligned decoding on this set does not depend on licks being detected trial by trial, and the
        # window can only be shorter than the true one, never longer.
        hit_idx = np.flatnonzero(np.asarray(tr.hit, bool))
        last_hit = int(hit_idx[-1]) if hit_idx.size else -1
        eng = (pos >= 0) & (np.arange(pos.size) <= last_hit)
        if t_from is not None:
            eng &= tr.cue_s >= t_from
        print(f"  engaged window: {eng.sum()} trials ({(eng & ~np.asarray(tr.hit, bool)).sum()} without a detected lick)",
              flush=True)
        res, n_trials, preds = {}, {}, {}
        side = np.array([D.SPOUT_LAYOUT[int(p)][0] if p >= 0 else "" for p in pos])
        lat_fill = np.nan_to_num(np.asarray(tr.first_lick_latency_s, float), nan=np.nanmax(tr.first_lick_latency_s))
        # EXTRA WINDOWS (Priya, 2026-12-21). Reward arrives AT the cue and the median first lick is ~0.13 s, so no
        # post-cue window is lick-free. cue3* = the task's full 3-s response window (10 x 300 ms). precue_nolick =
        # -2..0 s before the cue, engaged-window trials with no detected lick in that window: the lick-independent
        # readout (an undetected pre-cue lick could still slip in, but pre-cue licking is rare).
        lk = np.asarray(ev.lick_s, float)
        pre_lick = np.array([np.any((lk >= c - 2.0) & (lk < c)) for c in tr.cue_s])
        pre = eng & ~pre_lick
        if a.extra:
            print(f"  pre-cue lick-free: {pre.sum()} of {eng.sum()} engaged trials", flush=True)
            plan = (("cue3", tr.cue_s, (0.0, 3.0, 10), ok), ("cue3_engaged", tr.cue_s, (0.0, 3.0, 10), eng),
                    ("precue_nolick", tr.cue_s, (-2.0, 0.0, 8), pre))
        else:
            plan = (("cue", tr.cue_s, (0.0, 1.2, 6), ok), ("lick", lick1, (-0.2, 1.0, 6), ok),
                    ("cue_engaged", tr.cue_s, (0.0, 1.2, 6), eng))
        for align, evt, (lo, hi, nb), trials in plan:
            ok_saved, ok = ok, trials
            feats = {}
            for kind, src in (("raw", {c: np.asarray(T[c].values, float) for c in D.CHANNELS}), ("lick-regressed", resid)):
                feats[kind] = {c: D.binned(T[c].time_s, src[c], evt[ok], lo, hi, nb) for c in D.CHANNELS}
            edges = np.linspace(lo, hi, nb + 1)
            licks = np.array([np.histogram(tr.lick_s - e, edges)[0] for e in evt[ok]], float)
            # licks-alone features: latency (misses filled with the session's longest latency) + hit flag + lick counts
            beh = np.c_[lat_fill[ok], np.asarray(tr.hit, float)[ok], licks]
            good = np.all([np.isfinite(feats[k][c]).all(1) for k in feats for c in D.CHANNELS], axis=0)
            y_all, g = pos[ok][good], block[ok][good]
            sd = side[ok][good]
            # azimuth (added 2026-12-23): 3-way left/center/right, near and far pooled (0 = left, 1 = center, 2 = right)
            az = np.select([sd == "left", sd == "center", sd == "right"], [0, 1, 2], -1)
            tasks = {"near/far": ((y_all >= 3).astype(int), np.ones(y_all.size, bool)),
                     "left/right": ((sd == "right").astype(int), sd != "center"),
                     "azimuth": (az, az >= 0),
                     "six": (y_all.astype(int), np.ones(y_all.size, bool))}
            for tname, (y, k) in tasks.items():
                sets = {f"{kind} all 4": np.hstack([feats[kind][c][good] for c in D.CHANNELS]) for kind in feats}
                sets["lick behaviour"] = beh[good]
                for kind in feats:
                    sets[f"{kind} rdLight L-R"] = feats[kind]["L_565_detect"][good] - feats[kind]["R_565_detect"][good]
                    sets[f"{kind} GCaMP L+R"] = np.hstack([feats[kind][c][good] for c in ("L_470_detect", "R_470_detect")])
                for sname, X in sets.items():
                    r, p = D.evaluate(X[k], y[k], g[k], a.perms, seed=7)
                    res[f"{align}|{tname}|{sname}"] = r
                    # per-trial cross-validated predictions, for confusion matrices (added 2026-12-23)
                    preds[f"{align}|{tname}|{sname}"] = dict(y=y[k].astype(int).tolist(), pred=p.astype(int).tolist())
                    star = "**" if r["p_perm"] < 0.01 else "*" if r["p_perm"] < 0.05 else ""
                    print(f"  {align:5} {tname:10} {sname:26} {r['acc']:.3f}{star:2} (null {r['chance_emp']:.3f})", flush=True)
            n_trials[align] = int(good.sum())
            ok = ok_saved
        out[stem] = dict(glm=info, decoding=res, n_trials=n_trials,
                         engaged_window=dict(last_lick_trial_1based=last_hit + 1, from_min=a.from_min))
        pdir = a.output / "predictions"
        pdir.mkdir(exist_ok=True)
        ppath = pdir / f"{stem}.json"
        old_p = json.loads(ppath.read_text(encoding="utf-8")) if (a.extra and ppath.exists()) else {}
        old_p.update(preds)
        ppath.write_text(json.dumps(old_p), encoding="utf-8")
    jpath = a.output / "lick_regressed_decoding.json"
    if a.extra and jpath.exists():  # add the extra windows to the existing results instead of replacing them
        old = json.loads(jpath.read_text(encoding="utf-8"))
        for stem, v in out.items():
            o = old["results"].setdefault(stem, dict(glm=v["glm"], decoding={}, n_trials={}))
            o["decoding"].update(v["decoding"])
            o.setdefault("n_trials", {}).update(v["n_trials"])
        out = old["results"]
    elif jpath.exists():  # replace only the sessions just run; keep other sessions already in this folder
        old = json.loads(jpath.read_text(encoding="utf-8"))
        old["results"].update(out)
        out = old["results"]
    jpath.write_text(json.dumps({"results": out, "method": __doc__}, indent=1), encoding="utf-8")
    plot(a.output)
    return 0

