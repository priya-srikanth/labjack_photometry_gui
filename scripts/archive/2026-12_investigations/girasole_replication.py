"""Girasole et al. replication: mean z 0-3 s after the first (rewarded) lick, contra vs ipsi, per fibre.
Hit trials only, lateral spouts (near+far L/R) and far only. Pooled 12/3 + 12/4 per animal.
Mixed model: resp ~ contra + session (+ n_licks 0-3 s), random intercept per block.
Also split by previous-trial outcome (prev hit / prev miss).
"""
import importlib.util
import json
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
DATA = Path(r"N:\MICROSCOPE\Priya\Photometry\data")
SESS = {"PS135": ["PS135_20261203_113448", "PS135_20261204_121330"],
        "PS136": ["PS136_20261203_124754", "PS136_20261204_140552"],
        "PS137": ["PS137_20261203_135548", "PS137_20261204_155116"]}
OUT = Path(r"N:\MICROSCOPE\Priya\Photometry\decoding\20261204\girasole_replication")


def wm(t, v, e, lo, hi):
    out = np.full(e.size, np.nan); dt = t[1] - t[0]
    for i, x in enumerate(e):
        if np.isfinite(x):
            a, b = int(round((x + lo - t[0]) / dt)), int(round((x + hi - t[0]) / dt))
            if a >= 0 and b <= v.size:
                out[i] = v[a:b].mean()
    return out


rows = []
for an, stems in SESS.items():
    for si, stem in enumerate(stems):
        dd = stem.split("_")[1]
        cache = D.SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
        with PhotometrySession(DATA / f"{stem}.h5") as s:
            tr = build_trials(extract_events(s))
            T = {ch: process_channel(s, ch, D.CARRIER[ch], "zscore", cfg, cache) for ch in D.CHANNELS}
        pos = tr.position
        block = np.cumsum(np.r_[0, np.diff(pos) != 0])
        lick = tr.cue_s + tr.first_lick_latency_s
        prev_hit = np.r_[np.nan, tr.hit[:-1].astype(float)]
        nl = np.array([np.sum((tr.lick_s >= x) & (tr.lick_s < x + 3.0)) if np.isfinite(x) else np.nan for x in lick])
        keep = tr.hit & tr.reward_delivered & (pos >= 0) & np.isfinite(lick)
        print(f"{stem}: rewarded hits {keep.sum()}")
        for ch in D.CHANNELS:
            t, v = T[ch].time_s, np.asarray(T[ch].values, float)
            lab = np.array(relative_labels(pos, CHANNEL_HEMISPHERE[ch]), dtype=object)
            raw = wm(t, v, lick, 0.0, 3.0)
            base = wm(t, v, tr.cue_s, -1.0, 0.0)
            for i in np.flatnonzero(keep):
                if not lab[i]:
                    continue
                dist, side = lab[i].split()
                rows.append(dict(animal=an, session=si, fibre=ch.replace("_detect", ""), dist=dist, side=side,
                                 block=f"{si}_{block[i]}", raw=raw[i], corr=raw[i] - base[i], nlick=nl[i],
                                 prev_hit=prev_hit[i]))
df = pd.DataFrame(rows).dropna(subset=["raw", "corr"])
OUT.mkdir(parents=True, exist_ok=True)
df.to_csv(OUT / "trial_means_0-3s_after_lick.csv", index=False)


def fit(d, resp, lickcov):
    f = f"{resp} ~ contra + C(session)" + (" + nlick" if lickcov else "")
    if d["session"].nunique() < 2:
        f = f.replace(" + C(session)", "")
    m = smf.mixedlm(f, d, groups=d["block"]).fit(reml=True)
    return float(m.params["contra"]), float(m.bse["contra"]), float(m.pvalues["contra"])


def star(p):
    return "**" if p < .01 else "*" if p < .05 else "  "


res = []
for (an, fib), g in df.groupby(["animal", "fibre"]):
    g = g[g.side.isin(["contra", "ipsi"])].copy()
    g["contra"] = (g.side == "contra").astype(int)
    line = []
    for sub, sel in (("lateral", g.dist.isin(["near", "far"])), ("far", g.dist == "far")):
        d = g[sel]
        mc, mi = d[d.contra == 1]["raw"].mean(), d[d.contra == 0]["raw"].mean()
        for resp, lk, nm in (("raw", False, "z"), ("corr", False, "z-base"), ("raw", True, "z|licks")):
            b, se, p = fit(d, resp, lk)
            res.append(dict(animal=an, fibre=fib, subset=sub, measure=nm, beta=b, se=se, p=p,
                            n_contra=int(d.contra.sum()), n_ipsi=int((1 - d.contra).sum()),
                            mean_contra=mc, mean_ipsi=mi))
            line.append(f"{sub} {nm} {b:+.2f}{star(p)}")
        for ph, nm in ((1.0, "prevhit"), (0.0, "prevmiss")):
            dd = d[d.prev_hit == ph]
            if dd.contra.nunique() == 2 and len(dd) > 15:
                b, se, p = fit(dd, "raw", False)
                res.append(dict(animal=an, fibre=fib, subset=sub, measure=f"z {nm}", beta=b, se=se, p=p,
                                n_contra=int(dd.contra.sum()), n_ipsi=int((1 - dd.contra).sum())))
                line.append(f"{nm} {b:+.2f}{star(p)} (n={len(dd)})")
    print(f"{an} {fib:6} " + " | ".join(line))
    # lick counts contra vs ipsi (behavioural check)
pd.DataFrame(res).to_csv(OUT / "contra_ipsi_mixed_models.csv", index=False)
lk = df[df.fibre.str.endswith("470") & df.side.isin(["contra", "ipsi"])].groupby(["animal", "fibre", "side"])["nlick"].mean()
print("\nlicks 0-3 s after first lick (by side relative to fibre):\n", lk.unstack().round(2))
