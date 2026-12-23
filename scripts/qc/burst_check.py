"""Find brief noise bursts in each photometry fiber and classify them.

For each detector, compute at 100 Hz:
  env  - lock-in amplitude at the detector's own LED carrier (470 det @ 470 carrier, 565 det @ 565 carrier)
  dc   - raw low-passed at 3 Hz (fluorescence from the LED offset + any ambient light)
  oob  - RMS in 40-170 Hz and 1000-2400 Hz bands (no carriers there): electrical / ambient flicker
Also the LED drive monitors (470/565_freq_mod_out) carrier amplitude.

Bursts: |robust z| > THRESH of env minus a 5-s rolling median, merged within 1 s.
For each L burst, report what the other channels did at the same time and nearby behavior events.

usage: burst_check.py H5 OUTDIR [--detect-only]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import h5py
import numpy as np
from scipy import ndimage, signal

FS_OUT = 100
THRESH = 8.0


def names(ds):
    return [x.decode() if isinstance(x, bytes) else str(x) for x in ds[:]]


def lockin(x, fs, f, sos):
    t = np.arange(x.size) / fs
    i = signal.sosfiltfilt(sos, x * np.cos(2 * np.pi * f * t))
    q = signal.sosfiltfilt(sos, x * np.sin(2 * np.pi * f * t))
    return 2 * np.hypot(i, q)


def band_rms(x, fs, lo, hi, step):
    sos = signal.butter(6, [lo, hi], btype="band", fs=fs, output="sos")
    y = signal.sosfiltfilt(sos, x) ** 2
    n = y.size // step
    return np.sqrt(y[: n * step].reshape(n, step).mean(1))


def robust_z(e):
    hp = e - ndimage.median_filter(e, size=5 * FS_OUT, mode="nearest")
    mad = np.median(np.abs(hp - np.median(hp))) * 1.4826
    return hp / mad, hp


def events_from(z, thresh=THRESH, merge_s=1.0):
    idx = np.flatnonzero(np.abs(z) > thresh)
    if idx.size == 0:
        return []
    groups, start, prev = [], idx[0], idx[0]
    for k in idx[1:]:
        if k - prev > merge_s * FS_OUT:
            groups.append((start, prev))
            start = k
        prev = k
    groups.append((start, prev))
    return [(a, b, a + int(np.argmax(np.abs(z[a : b + 1])))) for a, b in groups]


def main():
    h5, out = Path(sys.argv[1]), Path(sys.argv[2])
    detect_only = "--detect-only" in sys.argv
    out.mkdir(parents=True, exist_ok=True)
    with h5py.File(h5, "r") as h:
        an = names(h["analog_channel_names"])
        dn = names(h["digital_channel_names"])
        rc = json.loads(h.attrs["rig_config_json"])
        fs = float(rc["sample_rate_hz"])
        carriers = {m["name"].split()[0]: float(m["frequency_hz"]) for m in rc["modulations"]}
        step = int(fs // FS_OUT)
        sos_lp = signal.butter(4, 20, fs=fs, output="sos")
        sos_dc = signal.butter(4, 3, fs=fs, output="sos")
        res = {}
        chans = ["L_470_detect", "R_470_detect", "L_565_detect", "R_565_detect"]
        if not detect_only:
            chans += ["470_freq_mod_out", "565_freq_mod_out"]
        for ch in chans:
            x = h["analog"][:, an.index(ch)].astype(np.float64)
            f = carriers["470"] if "470" in ch else carriers["565"]
            env = lockin(x, fs, f, sos_lp)[::step]
            d = {"env": env}
            if not detect_only and "detect" in ch:
                d["dc"] = signal.sosfiltfilt(sos_dc, x)[::step]
                d["oob_lo"] = band_rms(x, fs, 40, 170, step)
                d["oob_hi"] = band_rms(x, fs, 1000, 2400, step)
            res[ch] = d
            del x
        n = min(len(v["env"]) for v in res.values())
        dig = {}
        if not detect_only:
            for nm in ["Lick_detector", "Cue", "Reward", "Sync"]:
                b = h["digital"][:, dn.index(nm)].astype(np.int8)
                dig[nm] = np.flatnonzero(np.diff(b) > 0) / fs
    for v in res.values():
        for k in v:
            v[k] = v[k][:n]

    zs = {ch: robust_z(res[ch]["env"])[0] for ch in ["L_470_detect", "R_470_detect", "L_565_detect", "R_565_detect"]}
    summary = {"file": h5.name, "minutes": n / FS_OUT / 60}
    for ch, z in zs.items():
        ev = events_from(z)
        summary[f"{ch}_events"] = len(ev)
        summary[f"{ch}_per_10min"] = round(len(ev) / (n / FS_OUT / 600), 2)
    print(json.dumps(summary))
    if detect_only:
        return

    rows = []
    for a, b, pk in events_from(zs["L_470_detect"]):
        w0, w1 = max(0, pk - 5 * FS_OUT), max(0, pk - 2 * FS_OUT)  # baseline 5-2 s before
        r = {"t_s": round(pk / FS_OUT, 2), "dur_s": round((b - a + 1) / FS_OUT, 2)}
        for ch in ["L_470_detect", "L_565_detect", "R_470_detect", "R_565_detect"]:
            base = res[ch]["env"][w0:w1].mean()
            seg = slice(max(0, a - 10), b + 11)
            e = res[ch]["env"][seg]
            k = int(np.argmax(np.abs(e - base)))
            r[f"{ch[:5]}_env_pct"] = round(100 * (e[k] - base) / base, 2)
            r[f"{ch[:5]}_z"] = round(float(zs[ch][seg][np.argmax(np.abs(zs[ch][seg]))]), 1)
            if ch.startswith("L"):
                dcb = res[ch]["dc"][w0:w1].mean()
                dce = res[ch]["dc"][seg]
                r[f"{ch[:5]}_dc_pct"] = round(100 * (dce[np.argmax(np.abs(dce - dcb))] - dcb) / dcb, 2)
                for bnd in ("oob_lo", "oob_hi"):
                    ob = res[ch][bnd][w0:w1].mean()
                    r[f"{ch[:5]}_{bnd}_x"] = round(float(res[ch][bnd][seg].max() / ob), 2)
        for ch in ["470_freq_mod_out", "565_freq_mod_out"]:
            base = res[ch]["env"][w0:w1].mean()
            e = res[ch]["env"][max(0, a - 10) : b + 11]
            r[f"drive{ch[:3]}_pct"] = round(100 * float(np.max(np.abs(e - base)) / base), 3)
        t = pk / FS_OUT
        for nm, ts in dig.items():
            if nm == "Sync":
                continue
            d = ts - t
            near = d[np.abs(d) < 2]
            r[f"{nm}_within2s"] = int(near.size)
        rows.append(r)

    import csv
    if rows:
        with open(out / f"{h5.stem}_L470_bursts.csv", "w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
            wr.writeheader()
            wr.writerows(rows)

    # chance rate of behavior events within +-2 s of a random time
    rng = np.random.default_rng(0)
    rt = rng.uniform(5, n / FS_OUT - 5, 2000)
    chance = {nm: float(np.mean([np.any(np.abs(ts - x) < 2) for x in rt])) for nm, ts in dig.items() if nm != "Sync"}
    summary["chance_any_within2s"] = {k: round(v, 3) for k, v in chance.items()}
    if rows:
        summary["bursts_with_any_within2s"] = {
            nm: round(float(np.mean([r[f"{nm}_within2s"] > 0 for r in rows])), 3) for nm in chance
        }
    (out / f"{h5.stem}_burst_summary.json").write_text(json.dumps(summary, indent=1))

    # figure: 6 largest L bursts
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    top = sorted(rows, key=lambda r: -abs(r["L_470_z"]))[:6]
    if top:
        fig, axes = plt.subplots(len(top), 1, figsize=(11, 2.4 * len(top)), squeeze=False)
        for ax, r in zip(axes[:, 0], top):
            pk = int(r["t_s"] * FS_OUT)
            s = slice(max(0, pk - 6 * FS_OUT), pk + 6 * FS_OUT)
            tt = np.arange(s.start, s.start + len(res["L_470_detect"]["env"][s])) / FS_OUT - r["t_s"]
            for ch, c, ls in [("L_470_detect", "tab:green", "-"), ("L_565_detect", "tab:red", "-"),
                              ("R_470_detect", "tab:green", ":"), ("R_565_detect", "tab:red", ":")]:
                e = res[ch]["env"][s]
                ax.plot(tt, 100 * (e / e[: 3 * FS_OUT].mean() - 1), c, ls=ls, lw=1, label=ch[:5] + " env")
            dc = res["L_470_detect"]["dc"][s]
            ax.plot(tt, 100 * (dc / dc[: 3 * FS_OUT].mean() - 1), "k", lw=0.8, alpha=0.6, label="L_470 DC")
            for nm, c in [("Lick_detector", "0.5"), ("Cue", "tab:blue"), ("Reward", "tab:orange")]:
                for x in dig[nm][np.abs(dig[nm] - r["t_s"]) < 6] - r["t_s"]:
                    ax.axvline(x, color=c, lw=0.6, alpha=0.6)
            ax.set_title(f"t = {r['t_s']/60:.1f} min   (grey = licks, blue = cue, orange = reward)", fontsize=9)
            ax.set_ylabel("% change")
        axes[0, 0].legend(fontsize=7, ncol=5, loc="upper left")
        axes[-1, 0].set_xlabel("s from burst peak")
        fig.tight_layout()
        fig.savefig(out / f"{h5.stem}_L_bursts.png", dpi=110)

    # burst times across the session
    import matplotlib.pyplot as plt  # noqa: F811
    fig, ax = plt.subplots(figsize=(11, 2.6))
    for i, ch in enumerate(["L_470_detect", "L_565_detect", "R_470_detect", "R_565_detect"]):
        ev = events_from(zs[ch])
        ax.plot([pk / FS_OUT / 60 for _, _, pk in ev], [i] * len(ev), "|", ms=14)
    ax.set_yticks(range(4), ["L 470", "L 565", "R 470", "R 565"])
    ax.set_xlabel("minutes")
    ax.set_title(f"{h5.stem}: envelope bursts (|robust z| > {THRESH:g})")
    fig.tight_layout()
    fig.savefig(out / f"{h5.stem}_burst_raster.png", dpi=110)


if __name__ == "__main__":
    main()
