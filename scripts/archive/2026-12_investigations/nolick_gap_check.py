"""Was a long run of no-lick trials real disengagement or failed lick detection?
Compares, per photometry channel, the cue/reward response (mean z 0-1.2 s minus mean -1-0 s) on
(a) hits outside the run, (b) no-lick trials inside the longest no-lick run, (c) isolated no-lick trials elsewhere.
Also prints the timing of the run, rewards delivered and any licks inside it.
usage: nolick_gap_check.py <h5>"""
import importlib.util
import sys
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

REP = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("dsp", REP / "decode_spout_position.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)

h5 = Path(sys.argv[1])
stem = h5.stem
an, dd = stem.split("_")[:2]
cfg = load_analysis_config(D.REPO / "config" / "analysis.yaml")
cache = D.SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
with PhotometrySession(h5) as s:
    ev = extract_events(s)
    tr = build_trials(ev)
    T = {ch: process_channel(s, ch, D.CARRIER[ch], "zscore", cfg, cache) for ch in D.CHANNELS}

cue = np.asarray(tr.cue_s)
hit = np.asarray(tr.hit, bool)
lick = np.asarray(ev.lick_s)
rew = np.asarray(ev.reward_s)
t0 = T[D.CHANNELS[0]].time_s[0]

# longest run of consecutive no-lick trials, allowing single isolated hits inside it
miss = ~hit
best, cur_s, i = (0, 0, 0), None, 0
runs = []
k = 0
while k < miss.size:
    if miss[k]:
        j = k
        while j + 1 < miss.size and (miss[j + 1] or (j + 2 < miss.size and miss[j + 2])):
            j += 1
        runs.append((k, j))
        k = j + 1
    else:
        k += 1
a, b = max(runs, key=lambda r: r[1] - r[0])
inrun = np.zeros(miss.size, bool)
inrun[a:b + 1] = True
print(f"{stem}: longest no-lick run trials {a + 1}-{b + 1} (1-based), {inrun.sum()} trials, "
      f"{(miss & inrun).sum()} no-lick / {(hit & inrun).sum()} lick")
print(f"  time {(cue[a] - t0) / 60:.1f}-{(cue[b] - t0) / 60:.1f} min; session cues end {(cue[-1] - t0) / 60:.1f} min")
lm = (lick >= cue[a] - 1) & (lick <= cue[b] + 5)
print(f"  licks detected inside the run: {lm.sum()} (times min: {np.round((lick[lm] - t0) / 60, 2).tolist()[:20]})")
rm = (rew >= cue[a] - 0.5) & (rew <= cue[b] + 3.5)
print(f"  rewards delivered inside the run: {rm.sum()} for {inrun.sum()} cues")
pre = (lick >= cue[a] - 120) & (lick < cue[a])
post = (lick > cue[b]) & (lick <= cue[b] + 120)
print(f"  licks in the 2 min before / after the run: {pre.sum()} / {post.sum()}")
if post.any():
    first = lick[post][0]
    bout = lick[(lick >= first) & (lick < first + 10)]
    print(f"  first lick after run at {(first - t0) / 60:.2f} min; licks in the next 10 s: {bout.size}")

rewarded = np.array([((rew >= c - 0.5) & (rew <= c + 3.5)).any() for c in cue])
groups = {"hits outside run": hit & ~inrun,
          "no-lick outside run": miss & ~inrun,
          "run, rewarded": miss & inrun & rewarded,
          "run, no reward": miss & inrun & ~rewarded}
print("\nresponse = mean z (0-1.2 s) - mean z (-1-0 s) after the cue; mean +- sem (n)")
print(f"{'channel':14}" + "".join(f"{g:>30}" for g in groups))
for ch in D.CHANNELS:
    tt, y = T[ch].time_s, T[ch].values
    dt = np.median(np.diff(tt))
    resp = np.full(cue.size, np.nan)
    for n, c in enumerate(cue):
        i0 = int(round((c - tt[0]) / dt))
        bl, rs = y[i0 - int(1 / dt):i0], y[i0:i0 + int(1.2 / dt)]
        if bl.size and rs.size:
            resp[n] = np.nanmean(rs) - np.nanmean(bl)
    cells = []
    for g, m in groups.items():
        v = resp[m & np.isfinite(resp)]
        cells.append(f"{v.mean():8.2f} +- {v.std(ddof=1) / np.sqrt(v.size) if v.size > 1 else np.nan:4.2f} ({v.size:3d})")
    print(f"{ch:14}" + "".join(f"{c:>30}" for c in cells))
