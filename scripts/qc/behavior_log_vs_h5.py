"""Cross-check behavior-GUI logs against the H5 (the H5 is the ground truth).

Aligns each log to its H5 by the sync pulses (log `sync` events vs H5 Sync rising
edges, linear clock fit), matches every H5 cue to a log cue by time, and reports
unmatched cues (with pulse width and nearby log events) and position agreement.
See docs/analysis_decisions.md, "The H5 is the ground truth".

usage: behavior_log_vs_h5.py <h5 stem>:<log folder name> [...]
  e.g. PS137_20261222_173617:PS137_20261222_173628
"""
import sys, h5py, numpy as np, pandas as pd
fs = 5000.0
B = r"N:\MICROSCOPE\Priya\Behavior_logs\GB219"; D = r"N:\MICROSCOPE\Priya\Photometry\data"
def names(ds): return [x.decode() if isinstance(x, bytes) else str(x) for x in ds[:]]
for pair in sys.argv[1:]:
    h5s, lk = pair.split(":")
    with h5py.File(rf"{D}\{h5s}.h5", "r") as h:
        dn = names(h["digital_channel_names"]); G = h["digital"][:]
    rise = lambda nm: (np.flatnonzero(np.diff(G[:, dn.index(nm)].astype(np.int8)) > 0) + 1)
    hs = rise("Sync") / fs; hc_i = rise("Cue"); hc = hc_i / fs
    code = G[:, dn.index("Position_bit 0")].astype(int) + 2 * G[:, dn.index("Position_bit 1")] + 4 * G[:, dn.index("Position_bit 2")]
    hpos = code[hc_i]
    ev = pd.read_csv(rf"{B}\{lk}\events.csv", usecols=["device_t_ms", "event_name", "trial_id", "pos_idx", "state"])
    ls = ev.loc[ev.event_name == "sync", "device_t_ms"].to_numpy() / 1000
    lc = ev[ev.event_name == "cue"]
    # align by inter-sync-interval pattern
    dh, dl = np.diff(hs), np.diff(ls); L = 40
    best = min(range(0, 200), key=lambda j: np.abs(dh[j:j + L] - dl[:L]).sum())
    a, b = np.polyfit(ls[:L + 1], hs[best:best + L + 1], 1)
    for _ in range(3):  # refine with nearest-neighbour matches over the whole session
        m = a * ls + b; j = np.clip(np.searchsorted(hs, m), 1, len(hs) - 1)
        j = np.where(np.abs(hs[j - 1] - m) < np.abs(hs[j] - m), j - 1, j); ok = np.abs(hs[j] - m) < 0.08
        a, b = np.polyfit(ls[ok], hs[j[ok]], 1)
    resid_ms = 1000 * np.abs(hs[j[ok]] - (a * ls[ok] + b))
    lct = a * lc["device_t_ms"].to_numpy() / 1000 + b
    # match each H5 cue to nearest log cue
    k = np.clip(np.searchsorted(lct, hc), 1, len(lct) - 1); k = np.where(np.abs(lct[k - 1] - hc) < np.abs(lct[k] - hc), k - 1, k)
    dt = np.abs(lct[k] - hc) * 1000; matched = dt < 150
    lpos = lc["pos_idx"].to_numpy()[k]
    agree = np.mean(hpos[matched] == lpos[matched])
    # log cues with no H5 cue
    k2 = np.clip(np.searchsorted(hc, lct), 1, len(hc) - 1); d2 = np.minimum(np.abs(hc[k2 - 1] - lct), np.abs(hc[k2] - lct)) * 1000
    print(f"\n=== {h5s} vs {lk}: sync matched {ok.sum()}/{len(ls)} (resid median {np.median(resid_ms):.2f} ms, max {resid_ms.max():.2f}); clock ratio {a:.6f}")
    print(f"  H5 cues {len(hc)}: matched to a log cue {matched.sum()}, unmatched {(~matched).sum()} at t = {np.round(hc[~matched], 2).tolist()[:12]} s")
    print(f"  log cues {len(lct)}: without an H5 cue {(d2 >= 150).sum()} at H5 t = {np.round(lct[d2 >= 20], 2).tolist()[:12]} s")
    print(f"  position agreement on matched cues: {agree:.4f}  (mismatches {int((hpos[matched] != lpos[matched]).sum())})")
    if (~matched).sum():
        for t in hc[~matched][:6]:
            near = ev.assign(t=a * ev.device_t_ms / 1000 + b)
            w = near[(near.t > t - 1.5) & (near.t < t + 1.5) & (near.event_name != "sync")]
            ci = int(t * fs); cue_line = G[:, dn.index("Cue")]; w_ms = (np.argmax(cue_line[ci:ci + 50000] == 0)) / fs * 1000; print(f"   extra H5 cue at {t:.2f} s, width {w_ms:.1f} ms (real cues median {np.median([(np.argmax(cue_line[x:x+50000]==0))/fs*1000 for x in hc_i[1:40]]):.1f} ms), pos bits {code[ci]}; log events within 1.5 s:", w[["t", "event_name", "trial_id", "state"]].round(2).values.tolist()[:8])