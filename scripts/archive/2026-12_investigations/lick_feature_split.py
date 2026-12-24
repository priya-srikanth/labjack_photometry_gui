"""Which lick features carry spout distance in the first-lick-aligned window? (no permutations; leave-blocks-out)"""
import importlib.util
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.config import load_analysis_config

R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui")
spec = importlib.util.spec_from_file_location("dsp", R / "scripts/reporting/decode_spout_position.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
cfg = load_analysis_config(R / "config/analysis.yaml")
for stem in ["PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116"]:
    S = D.session_features(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5"), cfg)
    F = S["feats"]["lick"]
    codes, g = S["pos"][F["idx"]], S["block"][F["idx"]]
    y = (codes >= 3).astype(int)
    beh = F["beh"]  # [latency, n_resp, n_enl, 6 lick bins -0.2..1.0 s around first lick]
    photo = np.hstack([F["ch"][c] for c in D.CHANNELS])
    sets = {"latency only": beh[:, [0]], "post-first-lick lick bins only": beh[:, 3:],
            "lick bins + n_resp + pre-cue licks (no latency)": beh[:, 1:], "all lick features": beh,
            "photometry (first-lick)": photo, "photometry + lick bins (no latency)": np.hstack([photo, beh[:, 1:]])}
    print(stem, "near vs far, first-lick aligned, n =", y.size)
    for k, X in sets.items():
        print(f"   {k:48} {D.balanced_acc(y, D.cv_predict(X, y, g)):.3f}")
    far, near = F["beh"][y == 1], F["beh"][y == 0]
    print(f"   median latency near {np.median(near[:,0])*1000:.0f} ms, far {np.median(far[:,0])*1000:.0f} ms; "
          f"licks in 0-1 s after first lick near {near[:,4:].sum(1).mean():.2f}, far {far[:,4:].sum(1).mean():.2f}")
