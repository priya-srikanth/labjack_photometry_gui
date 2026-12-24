"""Check trial position labels (fixed strobe read) against the position bits sampled at each cue."""
import sys
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis import events as E
from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.session import PhotometrySession

for p in sys.argv[1:]:
    with PhotometrySession(Path(p)) as s:
        ev = E.extract_events(s)
        tr = build_trials(ev)
        cue_samp = np.round(tr.cue_s * s.sample_rate_hz).astype(int)
        at_cue = E._position_at_samples(s, np.minimum(cue_samp + 1, s.n_samples - 1))
    ok = tr.position >= 0
    agree = np.mean(tr.position[ok] == at_cue[ok])
    print(f"{Path(p).stem}: {ok.sum()} trials with position; label == bits at cue in {100 * agree:.1f}%")
