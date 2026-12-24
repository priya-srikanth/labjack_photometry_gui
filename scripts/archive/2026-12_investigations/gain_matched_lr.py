"""Is the rdLight L-R laterality decode a shared side bias read through unequal fibre gains?
Left vs right spouts (near+far, centre excluded), hit trials, rolling-z binned features, leave-blocks-out CV.
Feature sets (rdLight):
  L-R              original difference
  L alone, R alone each fibre alone (physical left/right labels)
  L - kR (resp)    k = ratio of mean evoked response (window minus pre-cue), all trials, label-free
  L - kR (LS)      k = least-squares regression of L on R across all trials/bins, label-free
  R - kL (LS)      the same in the other direction
  resid both       per-bin regression residuals L|R and R|L together
If gain-matched versions fall to chance while single fibres decode, the result is a shared side bias.
"""
import importlib.util
import warnings
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

warnings.filterwarnings("ignore")
R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\scripts\reporting")
spec = importlib.util.spec_from_file_location("dsp", R / "decode_spout_position.py")
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)
cfg = load_analysis_config(D.REPO / "config/analysis.yaml")
SC = Path(r"C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad")
STEMS = ["PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116", "PS113_20260915_110019"]
NPERM = 200


def resid(a, b):
    """per-column residual of a regressed on b (with intercept)."""
    out = np.empty_like(a)
    for j in range(a.shape[1]):
        A = np.c_[np.ones(len(b)), b[:, j]]
        out[:, j] = a[:, j] - A @ np.linalg.lstsq(A, a[:, j], rcond=None)[0]
    return out


def star(p):
    return "**" if p < .01 else "*" if p < .05 else "  "


for stem in STEMS:
    an, dd = stem.split("_")[:2]
    cache = D.SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
    if not cache.parent.exists():
        cache = SC / "cache_ps113z"
    with PhotometrySession(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5")) as s:
        tr = build_trials(extract_events(s))
        T = {ch: process_channel(s, ch, D.CARRIER[ch], "zscore", cfg, cache) for ch in ("L_565_detect", "R_565_detect")}
    pos = tr.position
    block = np.cumsum(np.r_[0, np.diff(pos) != 0])
    hit = tr.hit & (pos >= 0)
    for align, ev_all, (lo, hi, nb) in (("cue", tr.cue_s, (0.0, 1.2, 6)),
                                        ("lick", tr.cue_s + tr.first_lick_latency_s, (-0.2, 1.0, 6))):
        Xa, base = {}, {}
        for ch in T:
            t, v = T[ch].time_s, np.asarray(T[ch].values, float)
            Xa[ch] = D.binned(t, v, ev_all, lo, hi, nb)
            base[ch] = D.binned(t, v, tr.cue_s, -1.0, 0.0, 1)[:, 0]
        ok = hit & np.isfinite(ev_all) & np.isfinite(Xa["L_565_detect"]).all(1) & np.isfinite(Xa["R_565_detect"]).all(1) & np.isfinite(base["L_565_detect"]) & np.isfinite(base["R_565_detect"])
        L, Rr = Xa["L_565_detect"][ok], Xa["R_565_detect"][ok]
        bL, bR = base["L_565_detect"][ok], base["R_565_detect"][ok]
        # label-free gains, all hit trials incl. centre
        k_resp = np.abs((L - bL[:, None]).mean()) / np.abs((Rr - bR[:, None]).mean())
        k_ls = float(np.dot((Rr - Rr.mean()).ravel(), (L - L.mean()).ravel()) / np.dot((Rr - Rr.mean()).ravel(), (Rr - Rr.mean()).ravel()))
        k_ls2 = float(np.dot((L - L.mean()).ravel(), (Rr - Rr.mean()).ravel()) / np.dot((L - L.mean()).ravel(), (L - L.mean()).ravel()))
        y_all, keep = D.task_labels(pos[ok], "lr")
        y, g = y_all[keep], block[ok][keep]
        sets = {"L-R": L - Rr, "L alone": L, "R alone": Rr,
                f"L-kR resp(k={k_resp:.2f})": L - k_resp * Rr,
                f"L-kR LS(k={k_ls:.2f})": L - k_ls * Rr,
                f"R-kL LS(k={k_ls2:.2f})": Rr - k_ls2 * L,
                "resid both": np.hstack([resid(L, Rr), resid(Rr, L)])}
        out = []
        for nm, X in sets.items():
            r, _ = D.evaluate(X[keep], y, g, NPERM, seed=7)
            out.append(f"{nm} {r['acc']:.2f}{star(r['p_perm'])}")
        rLR = np.corrcoef(L.ravel(), Rr.ravel())[0, 1]
        print(f"{an} {dd} [{align}] n={y.size} r(L,R)={rLR:.2f}: " + " | ".join(out), flush=True)
