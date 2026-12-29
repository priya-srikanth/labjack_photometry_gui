"""Behavior-GUI logs on the H5 clock: cross-checks and trial starts.

The H5 is the ground truth for events and positions; the behavior log
(``<behavior_root>\\<log folder>\\events.csv``) is used only to cross-check it
and, when the position strobe failed, to recover trial-start times.

The log is put on the H5 clock by its sync pulses: the log's ``sync`` events
are matched to the H5 Sync rising edges by their inter-pulse pattern, then a
linear clock fit is refined three times on nearest-neighbour matches (< 80 ms).
See docs/analysis_decisions.md, "The H5 is the ground truth".

Used by ``photometry check-logs`` and ``photometry trial-starts`` (and the
scripts in ``scripts/qc/``).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis import events as E
from labjack_photometry_gui.analysis.config import settings
from labjack_photometry_gui.analysis.events import TRIAL_STARTS_SUFFIX, rising_edges
from labjack_photometry_gui.analysis.session import PhotometrySession

PATTERN_LEN = 40       # sync intervals used for the initial pattern match
SPAN_PAD_S = 2.0       # H5 cues within this margin of the log's sync span count as "in the log's run"


def parse_pairs(pairs: list[str]) -> list[tuple[str, str]]:
    """``"<h5 stem>:<log folder>"`` arguments -> [(stem, log folder)]."""
    out = []
    for pair in pairs:
        if ":" not in pair:
            raise SystemExit(f"expected <h5 stem>:<log folder>, got {pair!r} "
                             "(e.g. PS137_20261222_173617:PS137_20261222_173628)")
        stem, log = pair.split(":", 1)
        out.append((Path(stem).stem, log))
    return out


def rising_min_width(line: np.ndarray, min_samples: int) -> np.ndarray:
    """Rising edges whose high pulse lasts at least ``min_samples`` (a pulse still high at the end is kept)."""
    r = rising_edges(line)
    f = np.flatnonzero(np.diff(line.astype(np.int8)) < 0) + 1
    j = np.searchsorted(f, r, side="right")
    width = np.full(r.size, np.iinfo(np.int64).max, dtype=np.int64)
    has_end = j < f.size
    width[has_end] = f[j[has_end]] - r[has_end]
    return r[width >= min_samples]


def read_log(log_folder: str, usecols: list[str]):
    import pandas as pd

    return pd.read_csv(Path(settings().output.behavior_root) / log_folder / "events.csv", usecols=usecols)


def fit_clock(h5_sync_s: np.ndarray, log_sync_s: np.ndarray):
    """Linear map log time -> H5 time from the sync pulses.

    Returns ``(a, b, j, ok)``: H5 time = a * log time + b; ``j`` = index of the
    nearest H5 sync for each log sync and ``ok`` = matched within 80 ms.
    The log's first sync intervals are searched for across the whole H5 sync
    train, so a log for a second behavior run inside one recording (e.g. PS135
    12/24 run 2) is found wherever it starts.
    """
    hs, ls = h5_sync_s, log_sync_s
    dh, dl = np.diff(hs), np.diff(ls)
    L = min(PATTERN_LEN, len(dl))
    windows = np.lib.stride_tricks.sliding_window_view(dh, L)
    best = int(np.argmin(np.abs(windows - dl[:L]).sum(axis=1)))
    a, b = np.polyfit(ls[:L + 1], hs[best:best + L + 1], 1)
    for _ in range(3):  # refine with nearest-neighbour matches over the whole session
        m = a * ls + b
        j = np.clip(np.searchsorted(hs, m), 1, len(hs) - 1)
        j = np.where(np.abs(hs[j - 1] - m) < np.abs(hs[j] - m), j - 1, j)
        ok = np.abs(hs[j] - m) < 0.08
        a, b = np.polyfit(ls[ok], hs[j[ok]], 1)
    return a, b, j, ok


def _nearest(sorted_t: np.ndarray, x: np.ndarray) -> np.ndarray:
    k = np.clip(np.searchsorted(sorted_t, x), 1, len(sorted_t) - 1)
    return np.where(np.abs(sorted_t[k - 1] - x) < np.abs(sorted_t[k] - x), k - 1, k)


# --------------------------------------------------------------------------- cross-check
def compare_log_to_h5(stem: str, log_folder: str, say=print) -> dict:
    """Align a behavior log to its H5 and report unmatched cues and position agreement."""
    with PhotometrySession(settings().output.data_dir / f"{stem}.h5") as s:
        fs = s.sample_rate_hz
        sync = s.digital("Sync")
        cue_line = s.digital("Cue")
        bits = [s.digital(f"Position_bit {k}").astype(int) for k in range(3)]
    hs = rising_edges(sync) / fs
    hc_i = rising_edges(cue_line)
    hc = hc_i / fs
    code = bits[0] + 2 * bits[1] + 4 * bits[2]
    hpos = code[hc_i]
    ev = read_log(log_folder, ["device_t_ms", "event_name", "trial_id", "pos_idx", "state"])
    ls = ev.loc[ev.event_name == "sync", "device_t_ms"].to_numpy() / 1000
    lc = ev[ev.event_name == "cue"]
    a, b, j, ok = fit_clock(hs, ls)
    resid_ms = 1000 * np.abs(hs[j[ok]] - (a * ls[ok] + b))
    lct = a * lc["device_t_ms"].to_numpy() / 1000 + b
    # only H5 cues inside this log's run (a recording can hold several behavior runs)
    t0, t1 = hs[j[ok]].min() - SPAN_PAD_S, hs[j[ok]].max() + SPAN_PAD_S
    inside = (hc >= t0) & (hc <= t1)
    n_outside = int((~inside).sum())
    hc_i, hc, hpos = hc_i[inside], hc[inside], hpos[inside]
    # match each H5 cue to the nearest log cue
    k = _nearest(lct, hc)
    dt = np.abs(lct[k] - hc) * 1000
    matched = dt < 150
    lpos = lc["pos_idx"].to_numpy()[k]
    agree = np.mean(hpos[matched] == lpos[matched])
    # log cues with no H5 cue
    k2 = np.clip(np.searchsorted(hc, lct), 1, len(hc) - 1)
    d2 = np.minimum(np.abs(hc[k2 - 1] - lct), np.abs(hc[k2] - lct)) * 1000
    say(f"\n=== {stem} vs {log_folder}: sync matched {ok.sum()}/{len(ls)} (resid median "
        f"{np.median(resid_ms):.2f} ms, max {resid_ms.max():.2f}); clock ratio {a:.6f}")
    if n_outside:
        say(f"  log run covers H5 {t0 + SPAN_PAD_S:.1f}-{t1 - SPAN_PAD_S:.1f} s; "
            f"{n_outside} H5 cue edge(s) outside it (another behavior run, or the "
            "start-of-recording artifact) are not compared")
    say(f"  H5 cues {len(hc)}: matched to a log cue {matched.sum()}, unmatched {(~matched).sum()} at t = "
        f"{np.round(hc[~matched], 2).tolist()[:12]} s")
    say(f"  log cues {len(lct)}: without an H5 cue {(d2 >= 150).sum()} at H5 t = "
        f"{np.round(lct[d2 >= 20], 2).tolist()[:12]} s")
    say(f"  position agreement on matched cues: {agree:.4f}  "
        f"(mismatches {int((hpos[matched] != lpos[matched]).sum())})")
    if (~matched).sum():
        def width_ms(x):
            return (np.argmax(cue_line[x:x + 50000] == 0)) / fs * 1000

        real_ms = np.median([width_ms(x) for x in hc_i[1:40]]) if len(hc_i) > 1 else float("nan")
        near = ev.assign(t=a * ev.device_t_ms / 1000 + b)
        for t in hc[~matched][:6]:
            w = near[(near.t > t - 1.5) & (near.t < t + 1.5) & (near.event_name != "sync")]
            ci = int(t * fs)
            say(f"   extra H5 cue at {t:.2f} s, width {width_ms(ci):.1f} ms (real cues median {real_ms:.1f} ms), "
                f"pos bits {code[ci]}; log events within 1.5 s: "
                f"{w[['t', 'event_name', 'trial_id', 'state']].round(2).values.tolist()[:8]}")
    return {"sync_matched": int(ok.sum()), "n_log_sync": len(ls), "h5_cues": len(hc),
                "unmatched_h5_cues": int((~matched).sum()), "log_cues_without_h5": int((d2 >= 150).sum()),
                "position_agreement": float(agree), "h5_cues_other_runs": n_outside}


# --------------------------------------------------------------------------- trial starts
def trial_starts_from_log(stem: str, log_folder: str, out_dir: Path | None = None, say=print) -> Path:
    """Write ``<stem>_trial_starts_from_log.csv`` (log trial starts and spout arrivals on the H5 clock).

    For every real H5 cue (pulse >= ``events.MIN_PULSE_S``), takes the last log
    ``trial_start`` (spout starts moving) and ``position`` (spout arrived)
    before the matching log cue. ``extract_events`` uses the file automatically
    when the strobe is unusable. Default folder: the session's analysis folder.
    """
    import pandas as pd

    cfg = settings()
    with PhotometrySession(cfg.output.data_dir / f"{stem}.h5") as s:
        fs = s.sample_rate_hz
        min_w = max(1, round(E.MIN_PULSE_S * fs))
        hs = rising_min_width(s.digital("Sync"), min_w) / fs
        hc = rising_min_width(s.digital("Cue"), min_w) / fs
        hst = (rising_min_width(s.digital("Position_strobe"), min_w) / fs
               if "Position_strobe" in s.digital_names else np.array([]))
    ev = read_log(log_folder, ["device_t_ms", "event_name", "pos_idx"])
    t = ev.device_t_ms.to_numpy() / 1000
    ls = t[ev.event_name == "sync"]
    a, b, _, _ = fit_clock(hs, ls)
    T = a * t + b
    lc = T[ev.event_name == "cue"]
    ts = T[ev.event_name == "trial_start"]
    ps = T[ev.event_name == "position"]
    rows = []
    for c in hc:
        k = np.argmin(np.abs(lc - c))
        if abs(lc[k] - c) > 0.15:
            continue
        s0 = ts[ts < lc[k]]
        p0 = ps[ps < lc[k]]
        rows.append({"cue_s": c, "log_cue_s": lc[k], "trial_start_s": s0[-1] if s0.size else np.nan,
                         "position_arrived_s": p0[-1] if p0.size else np.nan})
    df = pd.DataFrame(rows)
    out_dir = Path(out_dir) if out_dir else cfg.output.session_dir(stem)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{stem}{TRIAL_STARTS_SUFFIX}"
    df.to_csv(out, index=False)
    say(f"{stem}: {len(df)} cues; start->cue median {np.nanmedian(df.cue_s - df.trial_start_s):.2f} s, "
        f"arrived->cue median {np.nanmedian(df.cue_s - df.position_arrived_s):.2f} s; "
        f"missing starts {int(df.trial_start_s.isna().sum())}")
    if hst.size:
        def near(x):
            x = x.to_numpy()
            return (hst[_nearest(hst, x)] - x) * 1000

        say(f"   H5 strobes {len(hst)}; strobe - trial_start median {np.nanmedian(near(df.trial_start_s)):.0f} ms, "
            f"strobe - arrived median {np.nanmedian(near(df.position_arrived_s)):.0f} ms; "
            f"strobe - cue median {np.nanmedian(near(df.cue_s)):.0f} ms")
    say(f"   wrote {out}")
    return out
