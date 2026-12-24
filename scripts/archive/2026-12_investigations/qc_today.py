"""Signal-quality QC for GCaMP (470/211 Hz) and rdLight (565/331 Hz) channels."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import butter, sosfiltfilt

from labjack_photometry_gui.analysis.session import PhotometrySession
from labjack_photometry_gui.analysis.quality import channel_signal
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.align import align_to_events

CHANNELS = {"L_470_detect": 211.0, "R_470_detect": 211.0, "L_565_detect": 331.0, "R_565_detect": 331.0}
LABEL = {"L_470_detect": "L GCaMP", "R_470_detect": "R GCaMP", "L_565_detect": "L rdLight", "R_565_detect": "R rdLight"}
out_dir = Path(sys.argv[1])
files = [Path(p) for p in sys.argv[2:]]


def hp(x, fc, fs):
    sos = butter(2, fc, btype="high", fs=fs, output="sos")
    return sosfiltfilt(sos, x)


for path in files:
    with PhotometrySession(path) as s:
        ev = extract_events(s)
        sigs = {ch: channel_signal(s, ch, carrier_hz=c) for ch, c in CHANNELS.items()}
        fs = s.sample_rate_hz
        t_full = s.time(0, s.n_samples)
    rate = sigs["L_470_detect"].rate_hz
    t = t_full[:: sigs["L_470_detect"].decimation][: sigs["L_470_detect"].trace.size]
    print(f"\n===== {path.name}  ({t[-1]/60:.1f} min)  rewards={ev.reward_s.size} cues={ev.cue_s.size} "
          f"licks={ev.lick_s.size} first-lick-after-reward={ev.first_lick_after_reward_s.size} "
          f"positions={ev.positions}")
    print(f"{'channel':<11}{'light_V':>8}{'bleach%':>9}{'noise%':>8}{'osc_Hz':>7}{'osc_prom':>9}"
          f"{'jumps':>6}{'pass':>6} | {'rew_n':>5}{'peak dF/F%':>11}{'t_pk':>6}{'peak/SEM':>9}")
    fig, axes = plt.subplots(4, 2, figsize=(14, 11), gridspec_kw={"width_ratios": [3, 1]})
    envs = {}
    for row, (ch, sig) in enumerate(sigs.items()):
        x = sig.trace.astype(float)
        good = np.isfinite(x)
        xi = np.interp(np.arange(x.size), np.flatnonzero(good), x[good])
        envs[ch] = xi
        # bleaching: median of first vs last 60 s (skip 5 s settling)
        n60, n5 = int(60 * rate), int(5 * rate)
        first, last = np.median(xi[n5:n5 + n60]), np.median(xi[-n5 - n60:-n5])
        bleach = 100 * (last - first) / first
        # noise floor: SD of the >0.5 Hz component of the 4 Hz envelope, relative to mean, as % dF/F
        fast = hp(xi, 0.5, rate)[n5:-n5]
        mad = np.median(np.abs(fast - np.median(fast))) * 1.4826
        noise = 100 * mad / np.mean(xi)
        # abrupt jumps: 50 ms differences > 8 robust SD of their own distribution
        d = xi[10:] - xi[:-10]
        dmad = np.median(np.abs(d - np.median(d))) * 1.4826
        jumps = int(np.sum(np.diff((np.abs(d) > 8 * dmad).astype(int)) == 1))
        # reward-aligned dF/F (baseline -2..0 s)
        al = align_to_events(xi, t, ev.reward_s, 2.0, 4.0)
        if al.values.shape[0]:
            base = al.values[:, al.time_s < 0].mean(axis=1, keepdims=True)
            dff = 100 * (al.values - base) / base
            m = dff.mean(0)
            sem = dff.std(0, ddof=1) / np.sqrt(dff.shape[0])
            win = (al.time_s > 0) & (al.time_s < 1.5)
            k = np.argmax(np.abs(m[win]))
            pk, tpk = m[win][k], al.time_s[win][k]
            psem = pk / sem[win][k]
        else:
            dff, pk, tpk, psem = None, np.nan, np.nan, np.nan
        print(f"{ch:<11}{sig.light_v:8.3f}{bleach:9.1f}{noise:8.2f}{sig.oscillation_hz:7.1f}"
              f"{sig.oscillation_prominence:9.0f}{jumps:6d}{str(sig.passes()):>6} | "
              f"{0 if dff is None else dff.shape[0]:5d}{pk:11.2f}{tpk:6.2f}{psem:9.1f}")
        ax = axes[row, 0]
        ax.plot(t / 60, xi, lw=0.4, color="tab:green" if "470" in ch else "tab:red")
        ax.set_ylabel(f"{LABEL[ch]}\nenvelope V")
        for r in ev.reward_s:
            ax.axvline(r / 60, color="k", lw=0.2, alpha=0.3)
        ax2 = axes[row, 1]
        if dff is not None:
            ax2.plot(al.time_s, dff.T, color="0.8", lw=0.3)
            ax2.plot(al.time_s, m, color="tab:green" if "470" in ch else "tab:red", lw=1.5)
            ax2.fill_between(al.time_s, m - sem, m + sem, alpha=0.3,
                             color="tab:green" if "470" in ch else "tab:red")
            lim = np.nanpercentile(np.abs(dff), 99)
            ax2.set_ylim(-lim, lim)
        ax2.axvline(0, color="k", lw=0.5)
        ax2.set_ylabel("dF/F % (reward)")
    axes[-1, 0].set_xlabel("time (min)")
    axes[-1, 1].set_xlabel("time from reward (s)")
    fig.suptitle(f"{path.stem}: GCaMP 211 Hz / rdLight 331 Hz")
    fig.tight_layout()
    fig.savefig(out_dir / f"{path.stem}_qc.png", dpi=110)
    plt.close(fig)

    def corr(a, b):
        fa, fb = hp(envs[a], 0.1, rate), hp(envs[b], 0.1, rate)
        return np.corrcoef(fa[500:-500], fb[500:-500])[0, 1]
    print(f"envelope r (>0.1 Hz): L-R GCaMP {corr('L_470_detect','R_470_detect'):.2f}  "
          f"L-R rdLight {corr('L_565_detect','R_565_detect'):.2f}  "
          f"L GCaMP-rdLight {corr('L_470_detect','L_565_detect'):.2f}  "
          f"R GCaMP-rdLight {corr('R_470_detect','R_565_detect'):.2f}")
