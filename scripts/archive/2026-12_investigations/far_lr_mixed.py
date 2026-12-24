"""Contra vs ipsi per fibre with ALL TRIALS: linear mixed model (random intercept per block), lateral vs far-only.
Also decoding far-left vs far-right (GCaMP L+R, rdLight L-R, licks), leave-blocks-out CV, 100 block permutations.
"""
import importlib.util
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.geometry import CHANNEL_HEMISPHERE, relative_labels
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

warnings.filterwarnings("ignore")
R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\scripts\reporting")
spec = importlib.util.spec_from_file_location("dsp", R / "decode_spout_position.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
cfg = load_analysis_config(D.REPO / "config/analysis.yaml")
WIN = {"cue 0-0.5": ("cue", 0.0, 0.5), "lick 0-0.3": ("lick", 0.0, 0.3), "lick 0.3-1.0": ("lick", 0.3, 1.0)}


def wm(t, v, e, lo, hi):
    out = np.full(e.size, np.nan); dt = t[1] - t[0]
    for i, x in enumerate(e):
        if np.isfinite(x):
            a, b = int(round((x + lo - t[0]) / dt)), int(round((x + hi - t[0]) / dt))
            if a >= 0 and b <= v.size:
                out[i] = v[a:b].mean()
    return out


def mixed(df):
    m = smf.mixedlm("resp ~ contra", df, groups=df["block"]).fit(reml=True)
    return m.params["contra"], m.pvalues["contra"]


for stem in ["PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116", "PS113_20260915_110019"]:
    an, dd = stem.split("_")[:2]
    cache = D.SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
    if not cache.parent.exists():
        cache = Path(r"C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad\cache_ps113z")
    with PhotometrySession(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5")) as s:
        tr = build_trials(extract_events(s))
        T = {ch: process_channel(s, ch, D.CARRIER[ch], "zscore", cfg, cache) for ch in D.CHANNELS}
    pos = tr.position
    block = np.cumsum(np.r_[0, np.diff(pos) != 0])
    times = {"cue": tr.cue_s, "lick": tr.cue_s + tr.first_lick_latency_s}
    hit = tr.hit & (pos >= 0)
    nfar = {sd: int((hit & np.isin(pos, c)).sum()) for sd, c in (("farL", [4]), ("farR", [5]))}
    print(f"\n{stem}: hit trials far-left {nfar['farL']}, far-right {nfar['farR']}  "
          "(contra - ipsi, baseline-corrected z; mixed model, random intercept per block)")
    for ch in D.CHANNELS:
        t, v = T[ch].time_s, np.asarray(T[ch].values, float)
        lab = np.array(relative_labels(pos, CHANNEL_HEMISPHERE[ch]), dtype=object)
        side = np.array([x.split()[1] if x else "" for x in lab])
        dist = np.array([x.split()[0] if x else "" for x in lab])
        out = []
        for wname, (k, lo, hi) in WIN.items():
            r = wm(t, v, times[k], lo, hi) - wm(t, v, times[k], -1.0, -0.5)
            for sub, dsel in (("lateral", dist != ""), ("far", dist == "far")):
                m = hit & dsel & np.isin(side, ["contra", "ipsi"]) & np.isfinite(r)
                df = pd.DataFrame(dict(resp=r[m], contra=(side[m] == "contra").astype(int), block=block[m]))
                b, p = mixed(df)
                out.append(f"{wname} {sub} {b:+.2f}{'**' if p < .01 else '*' if p < .05 else '  '}")
        print(f"  {ch.replace('_detect',''):6} " + " | ".join(out))
    # far-left vs far-right decoding
    F = D.session_features(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5"), cfg) if False else None
    for align, (lo, hi, nb) in (("cue", (0.0, 1.2, 6)), ("lick", (-0.2, 1.0, 6))):
        ev = times[align]
        m = hit & np.isin(pos, [4, 5]) & np.isfinite(ev)
        X = {c: D.binned(T[c].time_s, np.asarray(T[c].values, float), ev[m], lo, hi, nb) for c in D.CHANNELS}
        edges = np.linspace(lo, hi, nb + 1)
        lk = np.c_[tr.first_lick_latency_s[m], np.array([np.histogram(tr.lick_s - e, edges)[0] for e in ev[m]])]
        good = np.all([np.isfinite(x).all(1) for x in X.values()], axis=0)
        y = (pos[m][good] == 5).astype(int); g = block[m][good]
        sets = {"GCaMP L+R": np.hstack([X["L_470_detect"], X["R_470_detect"]])[good],
                "GCaMP L-R": (X["L_470_detect"] - X["R_470_detect"])[good],
                "rdLight L-R": (X["L_565_detect"] - X["R_565_detect"])[good],
                "all 4": np.hstack(list(X.values()))[good], "licks": lk[good].astype(float)}
        res = []
        for nm, Xs in sets.items():
            r, _ = D.evaluate(Xs, y, g, 100, seed=11)
            res.append(f"{nm} {r['acc']:.2f}{'**' if r['p_perm'] < .01 else '*' if r['p_perm'] < .05 else '  '}")
        print(f"  decode far-L vs far-R [{align}] n={y.size}, {np.unique(g).size} blocks: " + " | ".join(res))
