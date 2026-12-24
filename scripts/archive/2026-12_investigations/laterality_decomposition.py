"""(1) Behavioural side bias per animal.  (2) What carries laterality: hemisphere DIFFERENCE vs SUM.

For each sensor, per trial: diff = L - R fibre, sum = L + R (time-binned, rolling z, same windows as
decode_spout_position.py).  A mirror-symmetric contra>ipsi code makes the L-R difference flip with spout side;
a shared side bias (both fibres prefer the same physical side) lives in the sum.
Decoding physical left vs right (center excluded), leave-blocks-out CV, 100 block-permutations.
Note: decoding left/right from (L-R) is identical to the pooled own-minus-other ipsi/contra decoder, because
own-other and the relative label both flip sign between the two fibre-samples.
"""
import importlib.util
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.config import load_analysis_config

R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui")
spec = importlib.util.spec_from_file_location("dsp", R / "scripts/reporting/decode_spout_position.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
cfg = load_analysis_config(R / "config/analysis.yaml")
SIDE = {0: "C", 3: "C", 1: "L", 4: "L", 2: "R", 5: "R"}

for stem in ["PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116", "PS113_20260915_110019"]:
    S = D.session_features(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5"), cfg)
    print(f"\n=== {stem}")
    # ---- behaviour by side (all trials, using the precue keep-set index -> all cues)
    from labjack_photometry_gui.analysis.behavior import build_trials
    from labjack_photometry_gui.analysis.events import extract_events
    from labjack_photometry_gui.analysis.session import PhotometrySession
    with PhotometrySession(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5")) as s:
        tr = build_trials(extract_events(s))
    side = np.array([SIDE.get(int(p), "?") for p in tr.position])
    lk1 = tr.cue_s + tr.first_lick_latency_s
    nl = np.array([np.count_nonzero((tr.lick_s >= a) & (tr.lick_s <= a + 1.0)) if np.isfinite(a) else 0 for a in lk1])
    for sd in "LCR":
        m = side == sd
        h = m & tr.hit
        print(f"   behaviour {sd}: hit {100*tr.hit[m].mean():4.0f}% ({m.sum()} cues)  latency {1000*np.nanmedian(tr.first_lick_latency_s[h]):4.0f} ms"
              f"  licks/1 s after first {nl[h].mean():.2f}  pre-cue licks/trial {tr.n_licks_enl[m].mean():.2f}")
    # ---- decomposition
    for a in ("cue", "lick"):
        F = S["feats"][a]
        codes, g = S["pos"][F["idx"]], S["block"][F["idx"]]
        keep = np.array([SIDE[int(c)] != "C" for c in codes])
        y = np.array([SIDE[int(c)] == "R" for c in codes], int)[keep]
        gg = g[keep]
        ch = {k: v[keep] for k, v in F["ch"].items()}
        sets = {
            "diff GCaMP+rdLight (= own-other ipsi/contra)": np.hstack([ch["L_470_detect"] - ch["R_470_detect"],
                                                                     ch["L_565_detect"] - ch["R_565_detect"]]),
            "diff GCaMP": ch["L_470_detect"] - ch["R_470_detect"],
            "diff rdLight": ch["L_565_detect"] - ch["R_565_detect"],
            "sum GCaMP+rdLight (shared side bias)": np.hstack([ch["L_470_detect"] + ch["R_470_detect"],
                                                              ch["L_565_detect"] + ch["R_565_detect"]]),
            "sum rdLight": ch["L_565_detect"] + ch["R_565_detect"],
            "lick behaviour": F["beh"][keep],
        }
        print(f"   [{a}] left vs right, n={y.size}")
        for k, X in sets.items():
            r, _ = D.evaluate(X, y, gg, 100, seed=1)
            star = "**" if r["p_perm"] < 0.01 else "*" if r["p_perm"] < 0.05 else ""
            print(f"      {k:46} {r['acc']:.3f}{star:2}  (null {r['chance_emp']:.3f}, p={r['p_perm']:.3f})")
        # direction of the univariate effects (mean over window bins), right minus left spout, per fibre
        eff = {c: ch[c][y == 1].mean() - ch[c][y == 0].mean() for c in ch}
        print("      mean(right spout) - mean(left spout), z:  " +
              "  ".join(f"{c.replace('_detect','')} {v:+.2f}" for c, v in eff.items()))
