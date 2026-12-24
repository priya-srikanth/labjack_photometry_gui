"""Near vs far, first-lick aligned, shrinking the window: photometry vs lick counts in the same 100 ms bins."""
import importlib.util
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui")
spec = importlib.util.spec_from_file_location("dsp", R / "scripts/reporting/decode_spout_position.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
cfg = load_analysis_config(R / "config/analysis.yaml")
WINDOWS = [(-0.2, 0.15), (-0.2, 0.3), (-0.2, 0.5), (-0.2, 1.0), (0.0, 0.5)]
rng = np.random.default_rng(0)

for stem in ["PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116"]:
    a, d = stem.split("_")[:2]
    cache = D.SESSIONS_ROOT / a / d / stem / "derived_cache_200Hz"
    with PhotometrySession(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5")) as s:
        tr = build_trials(extract_events(s))
        T = {ch: process_channel(s, ch, D.CARRIER[ch], "zscore", cfg, cache) for ch in D.CHANNELS}
    pos = tr.position
    block = np.cumsum(np.r_[0, np.diff(pos) != 0])
    lick = tr.cue_s + tr.first_lick_latency_s
    ok = tr.hit & (pos >= 0) & np.isfinite(lick)
    y = (pos[ok] >= 3).astype(int)
    g = block[ok]
    ev = lick[ok]
    print(f"{stem}  near vs far, first-lick aligned, n={y.size}")
    print(f"   {'window':14}{'licks near/far':>16}{'licks only':>12}{'photometry':>12}{'photo+licks':>13}{'null 95%':>10}")
    for lo, hi in WINDOWS:
        nb = int(round((hi - lo) / 0.1)) or 1
        photo = np.hstack([D.binned(T[ch].time_s, np.asarray(T[ch].values, float), ev, lo, hi, nb) for ch in D.CHANNELS])
        edges = np.linspace(lo, hi, nb + 1)
        lk = np.array([np.histogram(tr.lick_s - e, edges)[0] for e in ev], float)
        good = np.isfinite(photo).all(1)
        Xp, Xl, yy, gg = photo[good], lk[good], y[good], g[good]
        post = lk[good][:, edges[:-1] >= 0.0].sum(1) if (edges[:-1] >= 0).any() else lk[good].sum(1)
        accs = [D.balanced_acc(yy, D.cv_predict(X, yy, gg)) for X in (Xl, Xp, np.hstack([Xp, Xl]))]
        null = [D.balanced_acc(yp, D.cv_predict(Xp, yp, gg)) for yp in (D.block_perm(yy, gg, rng) for _ in range(40))]
        print(f"   {lo:+.1f}..{hi:+.2f} s  {post[yy==0].mean():6.2f} / {post[yy==1].mean():4.2f}"
              f"{accs[0]:12.3f}{accs[1]:12.3f}{accs[2]:13.3f}   <={np.percentile(null, 97.5):.3f}")
