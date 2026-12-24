"""12/3 (470 ~60 uW) vs 12/4 (470 ~70 uW), matched first 20 min of each session.
Raw envelope. Per channel: F (mean min 0-2), bleach = F(min 18-20)/F(min 0-2) - 1,
noise = SD of 20-Hz trace minus 2-s running mean in pre-cue gaps (-4..-0.5 s), as % of local F,
reward dF/F (mean 0-1 s after first lick on hits, minus pre-cue F), SNR = reward dF/F / noise.
"""
import importlib.util
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.ndimage import uniform_filter1d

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
STEMS = ["PS135_20261203_113448", "PS135_20261204_121330", "PS136_20261203_124754", "PS136_20261204_140552",
         "PS137_20261203_135548", "PS137_20261204_155116"]
rows = []
for stem in STEMS:
    an, dd = stem.split("_")[:2]
    cache = D.SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
    with PhotometrySession(DATA / f"{stem}.h5") as s:
        tr = build_trials(extract_events(s))
        T = {ch: process_channel(s, ch, D.CARRIER[ch], "raw", cfg, cache) for ch in D.CHANNELS}
    for ch in D.CHANNELS:
        t, v = T[ch].time_s, np.asarray(T[ch].values, float)
        t0 = t[0]; m = (t - t0) / 60
        F0, F20 = v[m < 2].mean(), v[(m >= 18) & (m < 20)].mean()
        # 20 Hz
        k = int(round(1 / (t[1] - t[0]) / 20))
        n = v.size // k
        t20 = t[:n * k].reshape(n, k).mean(1); v20 = v[:n * k].reshape(n, k).mean(1)
        hp = v20 - uniform_filter1d(v20, 40)
        F20loc = uniform_filter1d(v20, 1200)
        cues = tr.cue_s[(tr.cue_s - t0) < 1200]
        gap = np.zeros(n, bool)
        for c in cues:
            gap |= (t20 >= c - 4) & (t20 < c - 0.5)
        noise = np.std(hp[gap] / F20loc[gap]) * 100
        hit = tr.hit & np.isfinite(tr.first_lick_latency_s) & ((tr.cue_s - t0) < 1200)
        dt = t[1] - t[0]
        resp = []
        for c, l in zip(tr.cue_s[hit], (tr.cue_s + tr.first_lick_latency_s)[hit]):
            a = int((c - 1 - t0) / dt); b = int((l - t0) / dt)
            base = v[a:a + int(1 / dt)].mean()
            resp.append((v[b:b + int(1 / dt)].mean() - base) / base * 100)
        rows.append(dict(animal=an, day=dd[4:], fibre=ch.replace("_detect", ""), F0_V=F0,
                         bleach20_pct=(F20 / F0 - 1) * 100, noise_pct=noise, reward_dff_pct=np.mean(resp),
                         snr=np.mean(resp) / noise, n=len(resp)))
df = pd.DataFrame(rows)
pd.set_option("display.width", 220)
print(df.round(3).to_string(index=False))
df.to_csv(r"N:\MICROSCOPE\Priya\Photometry\qc\response_vs_time_20261204\power_1203_vs_1204_first20min.csv", index=False)
w = df.pivot_table(index=["animal", "fibre"], columns="day", values=["F0_V", "bleach20_pct", "noise_pct", "reward_dff_pct", "snr"])
print("\n12/4 vs 12/3 (first 20 min)\n", w.round(3).to_string())
