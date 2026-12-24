"""Trial starts from the behavior log, put on the H5 clock (for sessions whose strobe failed).

For every real H5 cue (pulse >= 1 ms), takes the last log `trial_start` (spout starts moving)
and `position` (spout arrived) before the matching log cue, converted to H5 time by the
sync-pulse clock fit. Writes <session dir>/<stem>_trial_starts_from_log.csv.
usage: trial_starts_from_log.py <h5 stem>:<log folder> [...]
"""
import sys, glob, h5py, numpy as np, pandas as pd
fs = 5000.0
B = r"N:\MICROSCOPE\Priya\Behavior_logs\GB219"; D = r"N:\MICROSCOPE\Priya\Photometry\data"
S = r"N:\MICROSCOPE\Priya\Photometry\sessions"
def names(ds): return [x.decode() if isinstance(x, bytes) else str(x) for x in ds[:]]
for pair in sys.argv[1:]:
    stem, lk = pair.split(":")
    with h5py.File(rf"{D}\{stem}.h5", "r") as h:
        dn = names(h["digital_channel_names"]); G = h["digital"][:]
    def rise(nm):
        x = G[:, dn.index(nm)].astype(np.int8); r = np.flatnonzero(np.diff(x) > 0) + 1
        f = np.flatnonzero(np.diff(x) < 0) + 1
        w = np.array([f[f > i][0] - i if (f > i).any() else 99 for i in r])
        return r[w >= 5]
    hs = rise("Sync") / fs; hc = rise("Cue") / fs; hst = rise("Position_strobe") / fs if "Position_strobe" in dn else np.array([])
    ev = pd.read_csv(rf"{B}\{lk}\events.csv", usecols=["device_t_ms", "event_name", "pos_idx"])
    t = ev.device_t_ms.to_numpy() / 1000
    ls = t[ev.event_name == "sync"]
    dh, dl = np.diff(hs), np.diff(ls); L = 40
    best = min(range(0, 200), key=lambda j: np.abs(dh[j:j + L] - dl[:L]).sum())
    a, b = np.polyfit(ls[:L + 1], hs[best:best + L + 1], 1)
    for _ in range(3):
        m = a * ls + b; j = np.clip(np.searchsorted(hs, m), 1, len(hs) - 1)
        j = np.where(np.abs(hs[j - 1] - m) < np.abs(hs[j] - m), j - 1, j); ok = np.abs(hs[j] - m) < 0.08
        a, b = np.polyfit(ls[ok], hs[j[ok]], 1)
    T = a * t + b
    lc = T[ev.event_name == "cue"]; ts = T[ev.event_name == "trial_start"]; ps = T[ev.event_name == "position"]
    rows = []
    for c in hc:
        k = np.argmin(np.abs(lc - c))
        if abs(lc[k] - c) > 0.15: continue
        s0 = ts[ts < lc[k]]; p0 = ps[ps < lc[k]]
        rows.append(dict(cue_s=c, log_cue_s=lc[k], trial_start_s=s0[-1] if s0.size else np.nan,
                         position_arrived_s=p0[-1] if p0.size else np.nan))
    df = pd.DataFrame(rows)
    an, dd = stem.split("_")[:2]
    import os; od = rf"{S}\{an}\{dd}\{stem}"; os.makedirs(od, exist_ok=True); out = rf"{od}\{stem}_trial_starts_from_log.csv"
    df.to_csv(out, index=False)
    print(f"{stem}: {len(df)} cues; start->cue median {np.nanmedian(df.cue_s - df.trial_start_s):.2f} s, arrived->cue median {np.nanmedian(df.cue_s - df.position_arrived_s):.2f} s; missing starts {int(df.trial_start_s.isna().sum())}")
    if hst.size:
        def near(x):
            x = x.to_numpy(); j = np.clip(np.searchsorted(hst, x), 1, len(hst) - 1)
            j = np.where(np.abs(hst[j - 1] - x) < np.abs(hst[j] - x), j - 1, j); return (hst[j] - x) * 1000
        print(f"   H5 strobes {len(hst)}; strobe - trial_start median {np.nanmedian(near(df.trial_start_s)):.0f} ms, strobe - arrived median {np.nanmedian(near(df.position_arrived_s)):.0f} ms; strobe - cue median {np.nanmedian(near(df.cue_s)):.0f} ms")
    print("   wrote", out)