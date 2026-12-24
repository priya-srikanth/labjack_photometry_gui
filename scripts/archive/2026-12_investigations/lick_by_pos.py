import sys
from pathlib import Path
import numpy as np
from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.session import PhotometrySession
for f, cut in [(r"N:\MICROSCOPE\Priya\Photometry\data\PS135_20261221_114550.h5", None), (r"N:\MICROSCOPE\Priya\Photometry\data\PS135_20261218_105521.h5", None),
               (r"N:\MICROSCOPE\Priya\Photometry\data\PS136_20261221_133126.h5", 53), (r"N:\MICROSCOPE\Priya\Photometry\data\PS136_20261209_115741.h5", None)]:
    with PhotometrySession(Path(f)) as s:
        ev = extract_events(s); tr = build_trials(ev)
    cue = np.asarray(tr.cue_s); pos = np.asarray(tr.position); hit = np.asarray(tr.hit, bool); lick = np.asarray(ev.lick_s)
    t0 = cue.min() - 5
    per = [("all", np.ones(cue.size, bool))] if cut is None else [("<53", (cue - t0) / 60 < cut), (">=53", (cue - t0) / 60 >= cut)]
    for lab, m0 in per:
        out = []
        for p in range(6):
            m = m0 & (pos == p)
            n = [np.sum((lick > c) & (lick < c + 5)) for c in cue[m]]
            out.append(f"p{p}: hit {100 * hit[m].mean():3.0f}% lk/5s {np.mean(n):4.1f}")
        print(Path(f).stem[:14], lab.ljust(4), " | ".join(out))