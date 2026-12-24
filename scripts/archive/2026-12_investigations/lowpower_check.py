"""Compare PS135 12/21 (lower power) with its earlier sessions."""
import importlib.util, json, sys, warnings
from pathlib import Path
import numpy as np
import pandas as pd
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

warnings.filterwarnings("ignore")
R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\scripts\reporting")
spec = importlib.util.spec_from_file_location("dsp", R / "decode_spout_position.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
cfg = load_analysis_config(D.REPO / "config/analysis.yaml")
ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry")
h5 = Path(sys.argv[1]); stem = h5.stem; an, dd = stem.split("_")[:2]

# raw envelope start / drop, same method as bleach_vs_activity
cache = D.SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
with PhotometrySession(h5) as s:
    T = {ch: process_channel(s, ch, D.CARRIER[ch], "raw", cfg, cache) for ch in D.CHANNELS}
M = pd.read_csv(ROOT / "qc/bleach_vs_activity_20261218/per_minute.csv")
M = M[M.animal == an]
for ch in D.CHANNELS:
    t, v = T[ch].time_s, np.asarray(T[ch].values, float)
    m = ((t - t[0]) // 60).astype(int); nb = m.max()
    F = np.bincount(m, v) / np.bincount(m)
    for k in range(nb):
        M = pd.concat([M, pd.DataFrame([dict(animal=an, date=int(dd), fibre=ch.replace("_detect", ""), minute=k, F=F[k])])])
g = M.groupby(["fibre", "date"])
start = g.apply(lambda h: h[(h.minute >= 1) & (h.minute < 6)].F.mean())
end = g.apply(lambda h: h[h.minute >= h.minute.max() - 4].F.mean())
tab = pd.DataFrame({"start_vs_1204_%": (start / start.xs(20261204, level="date").reindex(start.index, level="fibre") * 100).round(0),
                    "within_drop_%": ((end / start - 1) * 100).round(0)})

rows = []
for sd in sorted((ROOT / "sessions" / an).glob("2026*/*")):
    if sd.name.split("_")[1] < "20261204":
        continue
    q = json.loads((sd / f"{sd.name}_signal_qc.json").read_text())["channels"]
    mt = json.loads((sd / f"{sd.name}_metrics.json").read_text())
    r = dict(date=sd.name.split("_")[1], hits=mt["n_cue_lick"], misses=mt["n_cue_no_lick"])
    for fib in ["L_470", "R_470", "L_565", "R_565"]:
        c = q[f"{fib}_detect"]
        r[f"{fib} V"] = round(c["light_v"], 3)
        r[f"{fib} rew%"] = round(c.get("reward_peak_dff_pct", np.nan), 2)
        r[f"{fib} noise%"] = round(c["noise_pct_dff"], 2)
        r[f"{fib} pk/sem"] = round(c.get("reward_peak_over_sem", np.nan), 1)
    rows.append(r)
Q = pd.DataFrame(rows).set_index("date")
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 50)
for fam in ["470", "565"]:
    print(f"\n=== {fam}  (signal_qc)")
    print(Q[[c for c in Q.columns if fam in c] + ["hits", "misses"]].to_string())
print("\n=== raw envelope: start light vs 12/4 and within-session drop")
print(tab.unstack("fibre").to_string())
