"""Regenerate the September cross-session pools and the retraction analysis with corrected position labels (2026-12-08).

Runs scripts/reporting/cross_session_relative_pooling.py and analyze_retraction_across_sessions.py UNCHANGED from the
fixed repo (branch fix/position-strobe-latch), with the Windows paths remapped to the server h5 files and outputs
written into this folder. Nothing in Photometry/pooled/ or grant_figs/ is touched. Session selections are the ones in
the scripts (pool through 9/25). Demodulation caches are local.

    PYTHONPATH=<repo>/src:<repo>/scripts/reporting python regen_pooled.py [pool] [retraction]
"""
import os
import sys
from pathlib import Path, PureWindowsPath

import matplotlib
matplotlib.use('Agg')

DATA = Path('/Volumes/MICROSCOPE/Priya/Photometry/data')
HERE = Path(__file__).resolve().parent
REPO = Path(os.path.expanduser('~/Github/labjack_photometry_gui'))
CACHE = Path(os.environ.get('PHOT_CACHE', os.path.expanduser('~/Documents/data/photometry_cache_200Hz')))


def remap(x):
    if isinstance(x, Path) and str(x).lower().endswith('.h5'):
        p = DATA / PureWindowsPath(str(x)).name
        assert p.exists(), p
        return p
    if isinstance(x, tuple):
        return tuple(remap(y) for y in x)
    return x


def prepare(mod, out):
    for k, v in list(vars(mod).items()):
        if k.isupper():
            setattr(mod, k, remap(v))
    for k in list(vars(mod)):
        if k.startswith('ARCHIVED_'):
            setattr(mod, k, None)            # no special case: every session goes through process_channel
    mod.ROOT = out
    mod.CONFIG = REPO / 'config' / 'analysis.yaml'
    if hasattr(mod, 'GRANT_FIG_DIR'):
        mod.GRANT_FIG_DIR = out / 'grant_figs'
    orig = mod.process_channel
    mod.process_channel = lambda s, ch, c, n, cfg, cache=None: orig(s, ch, c, n, cfg, CACHE)


if __name__ == '__main__':
    what = sys.argv[1:] or ['pool', 'retraction']
    if 'pool' in what:
        import cross_session_relative_pooling as pool
        prepare(pool, HERE)
        pool.main()
    if 'retraction' in what:
        import analyze_retraction_across_sessions as ret
        prepare(ret, HERE / 'retraction_across_sessions')
        ret.main()
