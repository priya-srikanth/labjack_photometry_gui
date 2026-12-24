"""Grant-style decoder, GCaMP-only vs rdLight-only, PS113 9/15 vs PS135-137 (no permutations)."""
import importlib.util
import json
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.config import load_analysis_config

R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui")
spec = importlib.util.spec_from_file_location("rg", R / "scripts/reporting/replicate_grant_decoder.py")
rg = importlib.util.module_from_spec(spec); spec.loader.exec_module(rg)
cfg = load_analysis_config(R / "config/analysis.yaml")
cache = Path(r"N:\MICROSCOPE\Priya\Photometry\decoding\20261204\grant_replication\cache_rolling_dff")
SETS = {"GCaMP L": ["L_470_detect"], "GCaMP R": ["R_470_detect"], "GCaMP L+R": ["L_470_detect", "R_470_detect"],
        "rdLight L+R": ["L_565_detect", "R_565_detect"], "all 4": list(rg.CARRIER)}
for stem in ["PS113_20260915_110019", "PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116"]:
    F = rg.features(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5"), cfg, cache)
    print(stem)
    for name, chans in SETS.items():
        X = np.hstack([F["ch"][c] for c in chans])
        accs = []
        for tname, K, y, m in rg.tasks(F["pos"]):
            accs.append(f"{tname}={rg.cvfit(X[m], y[m], F['blocks'][m], K):.3f}")
        print(f"   {name:12} " + "  ".join(accs))
    qc = Path(rf"N:\MICROSCOPE\Priya\Photometry\sessions\{stem.split('_')[0]}\{stem.split('_')[1]}\{stem}\{stem}_signal_qc.json")
    if qc.exists():
        c = json.loads(qc.read_text())["channels"]
        print("   reward peak/SEM:", {k: round(v.get("reward_peak_over_sem", np.nan), 1) for k, v in c.items()},
              " noise %dF/F:", {k: round(v["noise_pct_dff"], 2) for k, v in c.items()})
