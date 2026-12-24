"""Lick detection before/after a cut minute, per 10-min bin, from the H5 events."""
import sys
from pathlib import Path
import numpy as np
from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.session import PhotometrySession

h5, cut = Path(sys.argv[1]), float(sys.argv[2])
with PhotometrySession(h5) as s:
    ev = extract_events(s)
    tr = build_trials(ev)
t0 = min(np.nanmin(tr.cue_s), np.nanmin(ev.lick_s) if ev.lick_s.size else np.inf) if False else np.nanmin(tr.cue_s) - 5
cue = np.asarray(tr.cue_s); hit = np.asarray(tr.hit, bool); lick = np.asarray(ev.lick_s); rew = np.asarray(ev.reward_s)
print(f"{h5.stem}: session start ~ first cue - 5 s; cut at {cut} min")
print(" minutes   cues  hit%  licks/min  licks/hit  ILI<0.2s%")
edges = np.arange(0, (cue.max() - t0) / 60 + 10, 10)
for a, b in list(zip(edges[:-1], edges[1:])) + [(0, cut), (cut, 1e9)]:
    m = ((cue - t0) / 60 >= a) & ((cue - t0) / 60 < b)
    lm = ((lick - t0) / 60 >= a) & ((lick - t0) / 60 < b)
    L = lick[lm]; ili = np.diff(L)
    dur = min(b, (cue.max() - t0) / 60) - a
    lab = f"{a:4.0f}-{b:4.0f}" if b < 1e8 else f"{a:4.0f}-end"
    if m.sum():
        print(f"{lab:>9} {m.sum():5d} {100 * hit[m].mean():5.0f} {lm.sum() / max(dur, 1e-9):10.1f} {lm.sum() / max(hit[m].sum(), 1):10.1f} "
              f"{100 * np.mean(ili < 0.2) if ili.size else np.nan:9.0f}")
