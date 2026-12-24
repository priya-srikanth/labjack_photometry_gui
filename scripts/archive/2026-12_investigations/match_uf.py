"""Find which signal/baseline definition reproduces the saved uf_ feature tables (PS113 9/15)."""
import csv
import importlib.util
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

REPO = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui")
cfg = load_analysis_config(REPO / "config" / "analysis.yaml")
STEM = "PS113_20260915_110019"
uf = list(csv.DictReader(open(rf"N:\MICROSCOPE\Priya\Photometry\regen_20260930\uf_{STEM}.csv")))
cue_uf = np.array([float(r["cue_s"]) for r in uf])
cache = Path(r"C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad\cache_ps113")
CH = {"L_565_detect": 331.0, "L_470_detect": 211.0, "R_565_detect": 331.0}
with PhotometrySession(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{STEM}.h5")) as s:
    ev = extract_events(s)
    tr = build_trials(ev)
    print("carriers in file?", s.attrs if hasattr(s, "attrs") else "")
    traces = {}
    for ch in CH:
        for mode in ("raw", "rolling_dff", "zscore"):
            try:
                traces[(ch, mode)] = process_channel(s, ch, CH[ch], mode, cfg, cache)
            except Exception as e:  # carriers may differ for 9/15
                print(ch, mode, "ERR", e)
print("cues: uf", cue_uf.size, "ours", tr.cue_s.size, "max |dcue|", np.abs(cue_uf[:5] - tr.cue_s[:5]))
lick_t = tr.cue_s + tr.first_lick_latency_s


def win(t, v, ev_t, lo, hi):
    out = np.full(ev_t.size, np.nan)
    for i, e in enumerate(ev_t):
        if np.isfinite(e):
            m = (t >= e + lo) & (t < e + hi)
            out[i] = v[m].mean()
    return out


for (ch, mode), T in traces.items():
    t, v = T.time_s, np.asarray(T.values, float)
    pref = ch.replace("_detect", "")
    tgt_c = np.array([float(r[f"{pref}_cue_0.25_0.5"]) for r in uf])
    tgt_l = np.array([float(r[f"{pref}_lick_0.15_0.45"]) if r[f"{pref}_lick_0.15_0.45"] else np.nan for r in uf])
    raw_c = win(t, v, tr.cue_s, 0.25, 0.5)
    raw_l = win(t, v, lick_t, 0.15, 0.45)
    for bname, (blo, bhi) in {"none": (0, 0), "pre1": (-1, 0), "pre0.5": (-0.5, 0), "pre2": (-2, 0)}.items():
        if bname == "none":
            c, l = raw_c, raw_l
        else:
            b = win(t, v, tr.cue_s, blo, bhi)
            c, l = raw_c - b, raw_l - b
            if mode == "raw":
                c, l = c / b, l / b
        ok = np.isfinite(c) & np.isfinite(tgt_c)
        okl = np.isfinite(l) & np.isfinite(tgt_l)
        rc = np.corrcoef(c[ok], tgt_c[ok])[0, 1]
        rl = np.corrcoef(l[okl], tgt_l[okl])[0, 1]
        sl = np.polyfit(c[ok], tgt_c[ok], 1)[0]
        print(f"{ch:13} {mode:11} base={bname:6} r_cue={rc:+.3f} r_lick={rl:+.3f} slope={sl:.3g}")
