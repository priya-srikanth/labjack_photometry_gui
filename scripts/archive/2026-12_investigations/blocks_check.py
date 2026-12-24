import numpy as np
import sklearn
from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.geometry import CHANNEL_HEMISPHERE, relative_labels
from labjack_photometry_gui.analysis.session import PhotometrySession

print(sklearn.__version__, CHANNEL_HEMISPHERE)
for f in ["PS136_20261204_140552", "PS135_20261203_113448"]:
    with PhotometrySession(rf"N:\MICROSCOPE\Priya\Photometry\data\{f}.h5") as s:
        ev = extract_events(s)
        tr = build_trials(ev)
    p = tr.position
    runs = np.flatnonzero(np.diff(p) != 0) + 1
    L = np.diff(np.r_[0, runs, p.size])
    print(f, tr.n_trials, "hits", tr.hit.sum(), "blocks", L.size, "len median", np.median(L),
          np.bincount(L)[:15], np.bincount(p), p[:30])
    print(relative_labels(p[:6], CHANNEL_HEMISPHERE["L_470_detect"]), p[:6])
