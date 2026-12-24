"""Univariate contra vs ipsi GCaMP (and rdLight) response per fibre; block = unit of replication.

Response = mean rolling-z in a window minus the mean of -1..-0.5 s before the event (baseline-corrected,
matching the overlay figures). Contra/ipsi relative to the fibre; mid excluded; near and far kept separate
and pooled.  Stats: Welch t-test on per-block means (blocks are ~6 consecutive trials at one spout).
"""
from pathlib import Path

import numpy as np
from scipy import stats

from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.geometry import CHANNEL_HEMISPHERE, relative_labels
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui")
cfg = load_analysis_config(R / "config/analysis.yaml")
CAR = {"L_470_detect": 211.0, "R_470_detect": 211.0, "L_565_detect": 331.0, "R_565_detect": 331.0}
EVENTS = {"cue 0-0.5": ("cue", 0.0, 0.5), "first lick 0-0.3": ("lick", 0.0, 0.3),
          "first lick 0.3-1.0": ("lick", 0.3, 1.0), "reward 0-1.5": ("reward", 0.0, 1.5)}


def wm(t, v, e, lo, hi):
    out = np.full(e.size, np.nan)
    dt = t[1] - t[0]
    for i, x in enumerate(e):
        if np.isfinite(x):
            a, b = int(round((x + lo - t[0]) / dt)), int(round((x + hi - t[0]) / dt))
            if a >= 0 and b <= v.size and b > a:
                out[i] = v[a:b].mean()
    return out


for stem in ["PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116", "PS113_20260915_110019"]:
    an, d = stem.split("_")[:2]
    cache = Path(rf"N:\MICROSCOPE\Priya\Photometry\sessions\{an}\{d}\{stem}\derived_cache_200Hz")
    if not cache.parent.exists():
        cache = Path(r"C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad\cache_ps113z")
    with PhotometrySession(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5")) as s:
        ev = extract_events(s)
        tr = build_trials(ev)
        T = {ch: process_channel(s, ch, c, "zscore", cfg, cache) for ch, c in CAR.items()}
    pos = tr.position
    block = np.cumsum(np.r_[0, np.diff(pos) != 0])
    hit = tr.hit & (pos >= 0)
    # reward time per trial: first reward after cue within 5 s
    rw = np.full(pos.size, np.nan)
    for i, c in enumerate(tr.cue_s):
        k = np.searchsorted(ev.reward_s, c)
        if k < ev.reward_s.size and ev.reward_s[k] - c < 5:
            rw[i] = ev.reward_s[k]
    times = {"cue": tr.cue_s, "lick": tr.cue_s + tr.first_lick_latency_s, "reward": rw}
    print(f"\n{stem}  (hit trials; contra - ipsi in baseline-corrected z; block-level Welch t)")
    for ch in CAR:
        t, v = T[ch].time_s, np.asarray(T[ch].values, float)
        lab = np.array(relative_labels(pos, CHANNEL_HEMISPHERE[ch]), dtype=object)
        side = np.array([x.split()[1] if x else "" for x in lab])
        dist = np.array([x.split()[0] if x else "" for x in lab])
        row = []
        for name, (kind, lo, hi) in EVENTS.items():
            e = times[kind]
            r = wm(t, v, e, lo, hi) - wm(t, v, e, -1.0, -0.5)
            parts = []
            for dsel, dname in ((dist != "", "all"), (dist == "near", "near"), (dist == "far", "far")):
                bm = {}
                for sd in ("contra", "ipsi"):
                    m = hit & (side == sd) & dsel & np.isfinite(r)
                    bm[sd] = np.array([r[m & (block == b)].mean() for b in np.unique(block[m])])
                diff = bm["contra"].mean() - bm["ipsi"].mean()
                p = stats.ttest_ind(bm["contra"], bm["ipsi"], equal_var=False).pvalue
                star = "**" if p < 0.01 else "*" if p < 0.05 else ""
                parts.append(f"{dname} {diff:+.2f}{star}")
            row.append(f"{name}: " + " ".join(parts))
        print(f"  {ch:13} | " + " | ".join(row))
