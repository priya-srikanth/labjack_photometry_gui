"""Grant photometry decoder (Photometry/grant_figs/decoding_code_20260930/glm_final.py) applied to new sessions.

Decoder, folds, tasks and null are copied from glm_final.py: L2 logistic regression C = 1, five folds split
by spout-position block (block index mod 5), balanced accuracy, null from shuffling labels across whole blocks.
Features rebuilt to match the saved uf_*.csv tables (the original feature builder was not saved): per-trial
dF/F (rolling_dff, 200 Hz NTA) minus the mean of -1..0 s before the cue, mean in five cue windows
(0-0.25, 0.25-0.5, 0.5-0.75, 0.75-1.0, 1.0-1.5 s) and four first-lick windows (-0.1-0.15, 0.15-0.45,
0.45-0.75, 0.75-1.05 s); hit trials only; z-scored within session.  Validated against the saved PS113 9/15
table: r = 0.93-0.95 for rdLight, 0.88 / 0.73 for GCaMP cue / lick windows.

Channel sets: grant (L rdLight, R rdLight, L GCaMP: the curated PS113 set), all 4, licks only (lick counts
in the same nine windows + first-lick latency), all 4 + licks.
Tasks: laterality (L vs R, four lateral spouts), distance (near vs far, all six), azimuth (left/center/right),
six positions.

    python replicate_grant_decoder.py <h5> [...] --output <dir> [--perms 500]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

REPO = Path(__file__).resolve().parents[2]
CARRIER = {"L_470_detect": 211.0, "R_470_detect": 211.0, "L_565_detect": 331.0, "R_565_detect": 331.0}
CUE_W = [(0, .25), (.25, .5), (.5, .75), (.75, 1.0), (1.0, 1.5)]
LICK_W = [(-.1, .15), (.15, .45), (.45, .75), (.75, 1.05)]
SETS = {"grant (L565,R565,L470)": ("L_565_detect", "R_565_detect", "L_470_detect"),
        "all 4": ("L_565_detect", "R_565_detect", "L_470_detect", "R_470_detect"),
        "licks only": (), "all 4 + licks": ("L_565_detect", "R_565_detect", "L_470_detect", "R_470_detect")}
LAT = {0: 1, 3: 1, 1: 0, 4: 0, 2: 2, 5: 2}  # azimuth: left 0, center 1, right 2
M = lambda: LogisticRegression(C=1.0, solver="lbfgs", max_iter=500)  # noqa: E731


def wmean(t, v, ev, lo, hi):
    out = np.full(ev.size, np.nan)
    for i, e in enumerate(ev):
        if np.isfinite(e):
            m = (t >= e + lo) & (t < e + hi)
            if m.any():
                out[i] = v[m].mean()
    return out


def features(path: Path, config, cache: Path):
    with PhotometrySession(path) as s:
        tr = build_trials(extract_events(s))
        traces = {ch: process_channel(s, ch, c, "rolling_dff", config, cache) for ch, c in CARRIER.items()}
    cue = tr.cue_s
    lick = cue + tr.first_lick_latency_s
    ch_feats = {}
    for ch, T in traces.items():
        t, v = T.time_s, np.asarray(T.values, float)
        base = wmean(t, v, cue, -1.0, 0.0)
        cols = [wmean(t, v, cue, a, b) - base for a, b in CUE_W] + [wmean(t, v, lick, a, b) - base for a, b in LICK_W]
        ch_feats[ch] = np.column_stack(cols)
    lk = tr.lick_s
    lick_cols = [[np.count_nonzero((lk >= e + a) & (lk < e + b)) for a, b in CUE_W] for e in cue]
    lick_cols = np.hstack([np.array(lick_cols),
                           np.array([[np.count_nonzero((lk >= e + a) & (lk < e + b)) if np.isfinite(e) else 0
                                      for a, b in LICK_W] for e in lick]),
                           np.nan_to_num(tr.first_lick_latency_s, nan=9)[:, None]]).astype(float)
    keep = tr.hit & (tr.position >= 0) & np.all([np.isfinite(f).all(1) for f in ch_feats.values()], axis=0)
    z = lambda X: (X - X.mean(0)) / (X.std(0) + 1e-12)  # noqa: E731
    return dict(ch={ch: z(f[keep]) for ch, f in ch_feats.items()}, licks=z(lick_cols[keep]),
                pos=tr.position[keep], blocks=np.cumsum(np.r_[0, np.diff(tr.position) != 0])[keep])


def bal(y, p, K):
    return np.mean([(p[y == k] == k).mean() for k in range(K) if (y == k).sum() > 0])


def cvfit(X, y, g, K, nf=5):
    pred = np.full(len(y), -1)
    ug = np.unique(g)
    fold = ug % nf
    for f in range(nf):
        te = np.isin(g, ug[fold == f])
        tr = ~te
        if te.sum() == 0 or len(np.unique(y[tr])) < K:
            continue
        pred[te] = M().fit(X[tr], y[tr]).predict(X[te])
    ok = pred >= 0
    return bal(y[ok], pred[ok], K)


def tasks(pos):
    return [("laterality", 2, np.isin(pos, [2, 5]).astype(int), np.isin(pos, [1, 2, 4, 5])),
            ("distance", 2, (pos >= 3).astype(int), np.ones(len(pos), bool)),
            ("azimuth", 3, np.array([LAT[p] for p in pos]), np.ones(len(pos), bool)),
            ("six", 6, pos.astype(int), np.ones(len(pos), bool))]


def run_one(F, n_perm):
    out = {}
    for sname, chans in SETS.items():
        parts = [F["ch"][c] for c in chans] + ([F["licks"]] if "licks" in sname else [])
        X = np.hstack(parts)
        for name, K, y, m in tasks(F["pos"]):
            Xi, yi, gi = X[m], y[m], F["blocks"][m]
            a = cvfit(Xi, yi, gi, K)
            rng = np.random.RandomState(0)
            ug = np.unique(gi)
            blab = np.array([yi[gi == u][0] for u in ug])
            nu = np.empty(n_perm)
            for i in range(n_perm):
                bl = rng.permutation(blab)
                ysh = np.empty_like(yi)
                for u, v in zip(ug, bl):
                    ysh[gi == u] = v
                nu[i] = cvfit(Xi, ysh, gi, K)
            p = (int(np.sum(nu >= a)) + 1) / (n_perm + 1)
            out[f"{sname}|{name}"] = dict(acc=float(a), null=float(nu.mean()), p=float(p), n=int(len(yi)),
                                          chance=1 / K)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("h5", nargs="+", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--perms", type=int, default=500)
    a = ap.parse_args()
    config = load_analysis_config(REPO / "config" / "analysis.yaml")
    a.output.mkdir(parents=True, exist_ok=True)
    res = {}
    for h5 in a.h5:
        F = features(h5, config, a.output / "cache_rolling_dff")
        r = run_one(F, a.perms)
        res[h5.stem] = r
        print(h5.stem, f"{F['pos'].size} hit trials, {np.unique(F['blocks']).size} blocks", flush=True)
        for k, v in r.items():
            print(f"  {k:40} acc={v['acc']:.3f} null={v['null']:.3f} p={v['p']:.4f} n={v['n']}", flush=True)
    (a.output / "grant_decoder_replication.json").write_text(json.dumps({"results": res, "method": __doc__},
                                                                         indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
