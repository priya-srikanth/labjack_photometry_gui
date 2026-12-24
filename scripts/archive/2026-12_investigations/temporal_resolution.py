"""Does finer temporal resolution help? And per-lick (lick-triggered average) features.

All 4 channels, 200 Hz rolling-z traces, hit trials, leave-blocks-out CV (10 folds), logistic regression with
C chosen from a grid (best reported, plus C=0.5 for reference -- best-of-grid is mildly optimistic).
"""
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import importlib.util
from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui")
spec = importlib.util.spec_from_file_location("dsp", R / "scripts/reporting/decode_spout_position.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
cfg = load_analysis_config(R / "config/analysis.yaml")
CS = [0.003, 0.01, 0.03, 0.1, 0.5]


def cvp(X, y, g, C):
    pred = np.empty_like(y)
    for te in D._folds(g, 10):
        tr = ~te
        pred[te] = make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=3000)).fit(X[tr], y[tr]).predict(X[te])
    return D.balanced_acc(y, pred)


def labels(pos):
    side = np.array([D.SPOUT_LAYOUT[int(c)][0] for c in pos])
    return {"near/far": ((pos >= 3).astype(int), np.ones(pos.size, bool)),
            "left/right": ((side == "right").astype(int), side != "center"),
            "six": (pos.astype(int), np.ones(pos.size, bool))}


def report(name, X, pos, g):
    out = []
    for t, (y, k) in labels(pos).items():
        accs = [cvp(X[k], y[k], g[k], C) for C in CS]
        out.append(f"{t} {max(accs):.3f} (C={CS[int(np.argmax(accs))]}; C=.5: {accs[-1]:.3f})")
    print(f"   {name:34} " + " | ".join(out), flush=True)


for stem in ["PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116"]:
    a, d = stem.split("_")[:2]
    cache = D.SESSIONS_ROOT / a / d / stem / "derived_cache_200Hz"
    with PhotometrySession(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5")) as s:
        tr = build_trials(extract_events(s))
        T = {ch: process_channel(s, ch, D.CARRIER[ch], "zscore", cfg, cache) for ch in D.CHANNELS}
    pos = tr.position
    block = np.cumsum(np.r_[0, np.diff(pos) != 0])
    lick1 = tr.cue_s + tr.first_lick_latency_s
    ok = tr.hit & (pos >= 0) & np.isfinite(lick1)
    print(f"\n{stem}  n={ok.sum()} hit trials")
    for align, ev, lo, hi in (("cue", tr.cue_s, 0.0, 1.2), ("first lick", lick1, -0.2, 1.0)):
        for bw in (0.25, 0.1, 0.05, 0.025):
            nb = int(round((hi - lo) / bw))
            X = np.hstack([D.binned(T[ch].time_s, np.asarray(T[ch].values, float), ev[ok], lo, hi, nb)
                           for ch in D.CHANNELS])
            good = np.isfinite(X).all(1)
            report(f"{align} {lo:+.1f}..{hi:+.1f}s, {int(bw*1000)} ms bins", X[good], pos[ok][good], block[ok][good])
    # lick-triggered average per trial: every lick from the first lick to +2 s, -50..+250 ms, 25 ms bins,
    # each snippet baselined to its own -50..0 ms, averaged over licks within the trial.
    lta, keep = [], []
    for i in np.flatnonzero(ok):
        licks = tr.lick_s[(tr.lick_s >= lick1[i]) & (tr.lick_s <= lick1[i] + 2.0)]
        feats = []
        for ch in D.CHANNELS:
            t, v = T[ch].time_s, np.asarray(T[ch].values, float)
            sn = D.binned(t, v, licks, -0.05, 0.25, 12)
            sn = sn[np.isfinite(sn).all(1)]
            sn = sn - sn[:, :2].mean(1, keepdims=True)
            feats.append(sn.mean(0) if sn.size else np.full(12, np.nan))
        lta.append(np.concatenate(feats))
    lta = np.array(lta)
    good = np.isfinite(lta).all(1)
    report("lick-triggered avg (per-lick shape)", lta[good], pos[ok][good], block[ok][good])
    nl = np.array([np.count_nonzero((tr.lick_s >= lick1[i]) & (tr.lick_s <= lick1[i] + 2.0)) for i in np.flatnonzero(ok)])
    report("  control: lick count 0-2 s only", nl[good, None].astype(float), pos[ok][good], block[ok][good])
