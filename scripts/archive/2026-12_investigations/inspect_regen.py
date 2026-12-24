import glob
import numpy as np
from pathlib import Path

D = Path(r"N:\MICROSCOPE\Priya\Photometry\regen_20260930")
z = np.load(D / "tr_PS113_20260915_110019.npz", allow_pickle=True)
for k in z.files:
    v = z[k]
    print("tr", k, v.shape, v.dtype, v.ravel()[:4] if v.size else "")
for sub in ("bout", "feat600", "z600", "ziti"):
    fs = sorted((D / sub).glob("*"))
    print(sub, len(fs), [f.name for f in fs[:4]])
    if fs:
        f = fs[0]
        if f.suffix == ".npz":
            q = np.load(f, allow_pickle=True)
            for k in q.files:
                print("   ", k, q[k].shape, q[k].dtype)
        elif f.suffix == ".npy":
            print("   ", np.load(f, allow_pickle=True).shape)
        else:
            print("   ", f.read_text(errors="ignore")[:300])
print(sorted(glob.glob(r"N:\MICROSCOPE\Priya\Photometry\data\PS113_2026091*")))
import csv
r = list(csv.DictReader(open(D / "uf_PS113_20260915_110019.csv")))
lick = np.array([x["licked"] for x in r])
print("rows", len(r), "licked", np.unique(lick, return_counts=True))
miss = [x for x in r if x["licked"] == "0"][:1]
print("miss example lick col:", miss[0]["L_565_lick_0.15_0.45"] if miss else None)
