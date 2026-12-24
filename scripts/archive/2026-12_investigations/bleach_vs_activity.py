"""Bleaching vs activity: does the within-session fall in raw light follow time on the light or licking?
Per session/fibre, 1-min bins of raw envelope F and lick rate.
 (1) Within session: log F ~ a + b t + c t^2 + k * lickrate  -> k = % F per (lick/s) from minute-to-minute
     fluctuations (time trend absorbed by the quadratic).  Bleaching predicts k ~ 0.
 (2) Pre-cue F on miss vs hit trials, vs time-matched neighbours (residual from a smooth time fit).
 (3) Across sessions: whole-session drop in F (last 5 min / first 5 min) vs drop in lick rate.
"""
import importlib.util, json, re, warnings
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

warnings.filterwarnings("ignore")
R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\scripts\reporting")
spec = importlib.util.spec_from_file_location("dsp", R / "decode_spout_position.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
cfg = load_analysis_config(D.REPO / "config/analysis.yaml")
DATA = Path(r"N:\MICROSCOPE\Priya\Photometry\data")
OUT = Path(r"N:\MICROSCOPE\Priya\Photometry\qc\bleach_vs_activity_20261218")
OUT.mkdir(parents=True, exist_ok=True)

files = sorted(p for p in DATA.glob("PS13[5-7]_202612*.h5")
               if p.stat().st_size > 10e6 and re.search(r"_202612(0[4-9]|1\d)_", p.name))
mins, sess, trials = [], [], []
for h5 in files:
    stem = h5.stem; an, dd = stem.split("_")[:2]
    cache = D.SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
    with PhotometrySession(h5) as s:
        tr = build_trials(extract_events(s))
        T = {ch: process_channel(s, ch, D.CARRIER[ch], "raw", cfg, cache) for ch in D.CHANNELS}
    t = T[D.CHANNELS[0]].time_s; t0, t1 = t[0], t[-1]
    dur = (t1 - t0) / 60
    if dur < 25:
        print("skip short", stem, f"{dur:.0f} min"); continue
    nb = int(dur)
    edges = t0 + 60 * np.arange(nb + 1)
    lick = np.histogram(tr.lick_s, edges)[0] / 60.0
    hit = np.asarray(tr.hit, bool); cue = np.asarray(tr.cue_s, float)
    for ch in D.CHANNELS:
        tc, v = T[ch].time_s, np.asarray(T[ch].values, float)
        idx = np.clip(np.searchsorted(edges, tc) - 1, -1, nb)
        ok = (idx >= 0) & (idx < nb)
        F = np.bincount(idx[ok], v[ok], nb) / np.maximum(np.bincount(idx[ok], minlength=nb), 1)
        fib = ch.replace("_detect", "")
        for m in range(nb):
            mins.append(dict(animal=an, date=dd, fibre=fib, minute=m, F=F[m], lick=lick[m]))
        # within-session regression on minutes 1..end (drop minute 0 transient)
        mm = np.arange(1, nb); x = (mm - mm.mean()) / mm.std()
        y = np.log(F[1:]); L = lick[1:]
        X = np.column_stack([np.ones_like(x), x, x ** 2, L])
        beta, res, *_ = np.linalg.lstsq(X, y, rcond=None)
        resid = y - X @ beta; s2 = resid @ resid / (len(y) - 4)
        se = np.sqrt(np.diag(s2 * np.linalg.inv(X.T @ X)))
        Xt = X[:, :3]; bt = np.linalg.lstsq(Xt, y, rcond=None)[0]; rt = y - Xt @ bt
        r_fluct = np.corrcoef(rt, L - Xt @ np.linalg.lstsq(Xt, L, rcond=None)[0])[0, 1]
        # whole-session drops (first 5 min after minute 0 vs last 5 min)
        f_first, f_last = F[1:6].mean(), F[-5:].mean()
        l_first, l_last = lick[1:6].mean(), lick[-5:].mean()
        # part of drop explainable by licking via k
        pred_from_lick = np.exp(beta[3] * (l_last - l_first)) - 1
        # pre-cue F per trial, residual from smooth time fit, miss vs hit
        dt = tc[1] - tc[0]
        Fc = np.array([v[max(0, int((c - 1 - tc[0]) / dt)):int((c - tc[0]) / dt)].mean()
                       if np.isfinite(c) and c - 1 > tc[0] and c < tc[-1] else np.nan for c in cue])
        g = np.isfinite(Fc)
        tt = (cue[g] - t0) / 60
        p = np.polyfit(tt, np.log(Fc[g]), 3); rr = np.log(Fc[g]) - np.polyval(p, tt)
        h = hit[g]
        miss_vs_hit = (rr[~h].mean() - rr[h].mean()) * 100 if (~h).sum() >= 5 and h.sum() >= 5 else np.nan
        sess.append(dict(animal=an, date=dd, fibre=fib, minutes=nb, k_pct_per_lps=beta[3] * 100,
                         k_t=beta[3] / se[3], r_fluct=r_fluct,
                         F_drop_pct=(f_last / f_first - 1) * 100, lick_first=l_first, lick_last=l_last,
                         lick_drop_pct=(l_last / l_first - 1) * 100 if l_first > 0 else np.nan,
                         drop_explained_by_lick_pct=pred_from_lick * 100,
                         precue_miss_minus_hit_pct=miss_vs_hit, n_miss=int((~h).sum()), n_hit=int(h.sum())))
    print(stem, f"{nb} min", flush=True)

S = pd.DataFrame(sess); M = pd.DataFrame(mins)
S.to_csv(OUT / "per_session.csv", index=False); M.to_csv(OUT / "per_minute.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 300)
cols = ["animal", "date", "fibre", "F_drop_pct", "lick_drop_pct", "k_pct_per_lps", "k_t", "r_fluct",
        "drop_explained_by_lick_pct", "precue_miss_minus_hit_pct", "n_miss"]
print(S[cols].round(2).to_string(index=False))

summary = {}
for fib, h in S.groupby("fibre"):
    ok = h.dropna(subset=["lick_drop_pct"])
    r = np.corrcoef(ok.F_drop_pct, ok.lick_drop_pct)[0, 1]
    summary[fib] = dict(n=len(h), median_F_drop=h.F_drop_pct.median(), median_k=h.k_pct_per_lps.median(),
                        frac_k_pos_sig=float((h.k_t > 2).mean()), median_r_fluct=h.r_fluct.median(),
                        median_drop_explained=h.drop_explained_by_lick_pct.median(),
                        median_miss_minus_hit=h.precue_miss_minus_hit_pct.median(),
                        r_across_sessions_Fdrop_vs_lickdrop=r)
print(json.dumps(summary, indent=1, default=float))
(OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float))

# figure: per fibre type, (a) across-session F drop vs lick drop, (b) example session minute traces
colors = {"PS135": "#1f77b4", "PS136": "#d62728", "PS137": "#2ca02c"}
fig, axes = plt.subplots(2, 4, figsize=(17, 8))
for j, fib in enumerate(["L_470", "R_470", "L_565", "R_565"]):
    ax = axes[0, j]; h = S[S.fibre == fib]
    for _, r in h.iterrows():
        ax.scatter(r.lick_drop_pct, r.F_drop_pct, color=colors[r.animal], s=25)
        ax.annotate(r.date[4:], (r.lick_drop_pct, r.F_drop_pct), fontsize=6, color=colors[r.animal])
    ax.axhline(0, color="0.7", lw=0.8); ax.axvline(0, color="0.7", lw=0.8)
    ax.set_title(f"{fib}: session light drop vs lick-rate drop\nr = {summary[fib]['r_across_sessions_Fdrop_vs_lickdrop']:.2f}", fontsize=10)
    ax.set_xlabel("lick rate, last 5 vs first 5 min (%)"); ax.set_ylabel("raw light, last 5 vs first 5 min (%)")
    ax = axes[1, j]
    ax.scatter(h.date.str[4:].astype(int) + h.animal.map({"PS135": -0.2, "PS136": 0, "PS137": 0.2}),
               h.k_pct_per_lps, c=h.animal.map(colors), s=25)
    ax.axhline(0, color="0.7", lw=0.8)
    ax.set_title(f"{fib}: light change per lick/s, time trend removed", fontsize=10)
    ax.set_xlabel("December date"); ax.set_ylabel("% F per (lick/s)")
for an, c in colors.items():
    axes[0, 0].scatter([], [], color=c, label=an)
axes[0, 0].legend(fontsize=8)
fig.suptitle("Bleaching vs activity: does the within-session fall in light follow licking? (full sessions 12/4–12/18)")
fig.tight_layout(); fig.savefig(OUT / "bleach_vs_activity.png", dpi=130)
