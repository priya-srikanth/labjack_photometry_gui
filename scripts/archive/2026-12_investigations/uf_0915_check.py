"""glm_final decoder on the SAVED uf table for PS113 9/15 alone (per-session value to compare with my rebuild)."""
import csv
import importlib.util
import numpy as np

spec = importlib.util.spec_from_file_location(
    "rg", r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\scripts\reporting\replicate_grant_decoder.py")
rg = importlib.util.module_from_spec(spec); spec.loader.exec_module(rg)
for stem in ["PS113_20260915_110019"]:
    r = list(csv.DictReader(open(rf"N:\MICROSCOPE\Priya\Photometry\regen_20260930\uf_{stem}.csv")))
    keys = [k for k in r[0] if k.startswith(("L_565_", "R_565_", "L_470_")) and ("_cue_" in k or "_lick_" in k)]
    X = np.array([[float(x[k]) if x[k] else np.nan for k in keys] for x in r])
    pos = np.array([int(x["pos"]) for x in r])
    blocks = np.cumsum(np.r_[0, np.diff(pos) != 0])
    good = np.all(np.isfinite(X), 1)
    Xz = (X - np.nanmean(X, 0)) / (np.nanstd(X, 0) + 1e-12)
    Xz, pos, blocks = Xz[good], pos[good], blocks[good]
    for name, K, y, m in rg.tasks(pos):
        print(stem, name, f"{rg.cvfit(Xz[m], y[m], blocks[m], K):.3f}", "n", m.sum())
