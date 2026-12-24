"""Does the response shrink across the session?  Raw demodulated envelope (no normalisation).
Per hit trial: baseline F = mean raw -1..0 s before cue; response = mean raw in window - baseline F
(reward: 0-1 s after first lick; cue: 0-0.5 s after cue).  dF/F = response / baseline F.
If the sensor bleaches: F and raw response fall together, dF/F constant.
If background (cord/tissue autofluorescence) bleaches: F falls, raw response constant, dF/F rises.
Sessions split into 5 equal-time bins; values shown relative to bin 1.
"""
import importlib.util
import warnings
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
STEMS = ["PS135_20261203_113448", "PS136_20261203_124754", "PS137_20261203_135548",
         "PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116"]
OUT = Path(r"N:\MICROSCOPE\Priya\Photometry\qc\response_vs_time_20261204")
NB = 5


def wm(t, v, e, lo, hi):
    out = np.full(e.size, np.nan); dt = t[1] - t[0]
    for i, x in enumerate(e):
        if np.isfinite(x):
            a, b = int(round((x + lo - t[0]) / dt)), int(round((x + hi - t[0]) / dt))
            if a >= 0 and b <= v.size:
                out[i] = v[a:b].mean()
    return out


rows = []
for stem in STEMS:
    an, dd = stem.split("_")[:2]
    cache = D.SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
    with PhotometrySession(DATA / f"{stem}.h5") as s:
        tr = build_trials(extract_events(s))
        T = {ch: process_channel(s, ch, D.CARRIER[ch], "raw", cfg, cache) for ch in D.CHANNELS}
    keep = tr.hit & np.isfinite(tr.first_lick_latency_s)
    cue = tr.cue_s[keep]; lick = cue + tr.first_lick_latency_s[keep]
    t0, t1 = T[D.CHANNELS[0]].time_s[0], T[D.CHANNELS[0]].time_s[-1]
    tbin = np.clip(((cue - t0) / (t1 - t0) * NB).astype(int), 0, NB - 1)
    for ch in D.CHANNELS:
        t, v = T[ch].time_s, np.asarray(T[ch].values, float)
        F = wm(t, v, cue, -1.0, 0.0)
        rew = wm(t, v, lick, 0.0, 1.0) - F
        cr = wm(t, v, cue, 0.0, 0.5) - F
        for i in range(cue.size):
            rows.append(dict(animal=an, date=dd, fibre=ch.replace("_detect", ""), tbin=tbin[i],
                             minute=(cue[i] - t0) / 60, F=F[i], rew_raw=rew[i], cue_raw=cr[i],
                             rew_dff=rew[i] / F[i], cue_dff=cr[i] / F[i], nlick=np.sum((tr.lick_s >= lick[i]) & (tr.lick_s < lick[i] + 1))))
    print(stem, keep.sum(), "hits", f"{(t1 - t0) / 60:.0f} min")
df = pd.DataFrame(rows).dropna()
OUT.mkdir(parents=True, exist_ok=True)
df.to_csv(OUT / "trial_responses_raw.csv", index=False)

g = df.groupby(["animal", "date", "fibre", "tbin"]).agg(F=("F", "mean"), rew_raw=("rew_raw", "mean"),
                                                         rew_dff=("rew_dff", "mean"), cue_dff=("cue_dff", "mean"),
                                                         nlick=("nlick", "mean"), n=("F", "size")).reset_index()
first = g[g.tbin == 0].set_index(["animal", "date", "fibre"])
for c in ["F", "rew_raw", "rew_dff", "cue_dff", "nlick"]:
    g[c + "_rel"] = g.apply(lambda r: r[c] / first.loc[(r.animal, r.date, r.fibre), c], axis=1)
g.to_csv(OUT / "binned_relative.csv", index=False)

pd.set_option("display.width", 200)
last = g[g.tbin == NB - 1].set_index(["animal", "date", "fibre"])
summ = last[["F_rel", "rew_raw_rel", "rew_dff_rel", "cue_dff_rel", "nlick_rel", "n"]].round(2)
print("\nlast fifth of session relative to first fifth (1.00 = unchanged)\n", summ)

fig, axes = plt.subplots(2, 4, figsize=(16, 7), sharex=True)
cols = {"PS135": "#1f77b4", "PS136": "#d62728", "PS137": "#2ca02c"}
for j, fib in enumerate(["L_470", "R_470", "L_565", "R_565"]):
    for i, (meas, lab) in enumerate((("F_rel", "baseline F"), ("rew_dff_rel", "reward ΔF/F"))):
        ax = axes[i, j]
        for (an, dd), h in g[g.fibre == fib].groupby(["animal", "date"]):
            ax.plot(h.tbin + 1, h[meas], "-o", color=cols[an], ls="-" if dd.endswith("04") else "--", ms=4,
                    label=f"{an} {dd[4:6]}/{dd[6:]}")
        h = g[g.fibre == fib]
        ax.axhline(1, color="0.6", lw=0.8)
        ax.set_title(f"{fib} · {lab}", fontsize=10)
        if j == 0:
            ax.set_ylabel("relative to first fifth")
        if i == 1:
            ax.set_xlabel("session fifth")
axes[0, 0].legend(fontsize=7)
fig.suptitle("Does the signal shrink over the session? Raw envelope, hit trials (solid 12/4, dashed 12/3)")
fig.tight_layout()
fig.savefig(OUT / "response_vs_time.png", dpi=130)
