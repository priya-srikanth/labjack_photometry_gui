"""Azimuth decoding (3-way), raw vs lick-regressed, physical L/C/R and relative ipsi/mid/contra (hemispheres pooled)."""
import importlib.util
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.behavior import build_trials
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.pipeline import process_channel
from labjack_photometry_gui.analysis.session import PhotometrySession

R = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui\scripts\reporting")
def load(name, file):
    s = importlib.util.spec_from_file_location(name, R / file); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
D = load("dsp", "decode_spout_position.py")
G = load("glm", "decode_lick_regressed.py")
P = load("rel", "decode_relative_pooled.py")
cfg = load_analysis_config(D.REPO / "config/analysis.yaml")
AZ = {"left": 0, "center": 1, "right": 2}
NPERM = 100


def star(p):
    return "**" if p < 0.01 else "*" if p < 0.05 else "  "


for stem in ["PS135_20261204_121330", "PS136_20261204_140552", "PS137_20261204_155116"]:
    an, dd = stem.split("_")[:2]
    cache = D.SESSIONS_ROOT / an / dd / stem / "derived_cache_200Hz"
    with PhotometrySession(Path(rf"N:\MICROSCOPE\Priya\Photometry\data\{stem}.h5")) as s:
        ev = extract_events(s); tr = build_trials(ev)
        T = {ch: process_channel(s, ch, D.CARRIER[ch], "zscore", cfg, cache) for ch in D.CHANNELS}
    events = {"lick": ev.lick_s, "cue": tr.cue_s, "reward": ev.reward_s}
    resid = {ch: G.lick_regressed(T[ch], events)[0] for ch in D.CHANNELS}
    raw = {ch: np.asarray(T[ch].values, float) for ch in D.CHANNELS}
    pos = tr.position
    block = np.cumsum(np.r_[0, np.diff(pos) != 0])
    lick1 = tr.cue_s + tr.first_lick_latency_s
    ok = tr.hit & (pos >= 0) & np.isfinite(lick1)
    print(f"\n{stem}  azimuth, chance 0.333")
    for align, evt in (("cue 0-1.2", tr.cue_s), ("lick -0.2-1.0", lick1)):
        lo, hi = (0.0, 1.2) if align.startswith("cue") else (-0.2, 1.0)
        F = {k: {c: D.binned(T[c].time_s, src[c], evt[ok], lo, hi, 6) for c in D.CHANNELS} for k, src in (("raw", raw), ("regr", resid))}
        edges = np.linspace(lo, hi, 7)
        beh = np.c_[tr.first_lick_latency_s[ok], np.array([np.histogram(tr.lick_s - e, edges)[0] for e in evt[ok]])]
        good = np.all([np.isfinite(F[k][c]).all(1) for k in F for c in D.CHANNELS], axis=0)
        p, g = pos[ok][good], block[ok][good]
        y = np.array([AZ[D.SPOUT_LAYOUT[int(c)][0]] for c in p])
        line = []
        for k in ("raw", "regr"):
            f = {c: F[k][c][good] for c in D.CHANNELS}
            sets = {f"{k} all4": np.hstack(list(f.values())),
                    f"{k} rdLight L-R": f["L_565_detect"] - f["R_565_detect"],
                    f"{k} rdLight L,R": np.hstack([f["L_565_detect"], f["R_565_detect"]]),
                    f"{k} GCaMP L,R": np.hstack([f["L_470_detect"], f["R_470_detect"]])}
            for nm, X in sets.items():
                r, _ = D.evaluate(X, y, g, NPERM, seed=3)
                line.append(f"{nm} {r['acc']:.3f}{star(r['p_perm'])}")
        r, _ = D.evaluate(beh[good].astype(float), y, g, NPERM, seed=3)
        line.append(f"licks {r['acc']:.3f}{star(r['p_perm'])}")
        print(f"  [{align}] physical L/C/R: " + " | ".join(line))
        # relative ipsi/mid/contra, hemispheres pooled, own+other features (regressed and raw), and licks
        line = []
        for k in ("raw", "regr"):
            Fk = {"ch": {c: F[k][c][good] for c in D.CHANNELS}, "beh": beh[good].astype(float)}
            X, yy, hh, ti = P.build(Fk, p, "six", with_other=True)
            yy = np.array([s.split()[1] for s in yy])
            acc = P.score(X, yy, hh, g[ti], "own+other")
            rng = np.random.default_rng(5); null = []
            for _ in range(NPERM):
                cp = D.block_perm(p, g, rng)
                Xp, yp, hp, tp = P.build(Fk, cp, "six", with_other=True)
                null.append(P.score(Xp, np.array([s.split()[1] for s in yp]), hp, g[tp], "own+other"))
            pp = (1 + np.sum(np.array(null) >= acc)) / (1 + NPERM)
            line.append(f"{k} own+other {acc:.3f}{star(pp)} (null {np.mean(null):.3f})")
        X, yy, hh, ti = P.build(Fk, p, "six", use_licks=True)
        yy = np.array([s.split()[1] for s in yy])
        line.append(f"licks {P.score(X, yy, hh, g[ti], 'licks'):.3f}")
        print(f"  [{align}] relative ipsi/mid/contra, pooled: " + " | ".join(line))
