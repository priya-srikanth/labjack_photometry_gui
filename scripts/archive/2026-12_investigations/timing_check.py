import numpy as np
from pathlib import Path
from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.session import PhotometrySession
for f in ["PS135_20261209_101227", "PS136_20261209_115741", "PS137_20261218_143913", "PS136_20261218_124149"]:
    with PhotometrySession(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{f}.h5")) as s:
        ev = extract_events(s); tr = build_trials(ev)
    lat = np.asarray(tr.first_lick_latency_s, float); lat = lat[np.isfinite(lat)]
    cue = np.asarray(tr.cue_s); rew = np.asarray(ev.reward_s)
    nxt = np.array([rew[np.searchsorted(rew, c)] - c if np.searchsorted(rew, c) < rew.size else np.nan for c in cue])
    nxt = nxt[nxt < 10]
    print(f, f"resp window {getattr(tr, 'response_window_s', None)}", "| first-lick latency pct 10/25/50/75/90:",
          np.round(np.percentile(lat, [10, 25, 50, 75, 90]), 2), f"| frac <0.3 s {np.mean(lat < 0.3):.2f}, <1.2 s {np.mean(lat < 1.2):.2f}",
          "| reward after cue pct 10/50/90:", np.round(np.percentile(nxt, [10, 50, 90]), 2), "| ITI median", np.round(np.median(np.diff(cue)), 1))