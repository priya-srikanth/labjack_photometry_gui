"""Regenerate the standard per-session figures with corrected position labels (2026-12-08).

Why: until 2026-12-08 events._latched_position read the position bits one sample BEFORE the strobe, which gave the
previous trial's position on the first trial of every block (~16 % of trials). Every per-position figure under
Photometry/sessions/ for a session with a recorded strobe is affected. See README_POSITION_LABEL_WARNING.md and
labjack_photometry_gui docs/analysis_decisions.md.

This runs scripts/reporting/analyze_ps113_20260915.py (unchanged) from the fixed repo (branch
fix/position-strobe-latch) on the server h5 files and writes into THIS folder, mirroring sessions/<animal>/<date>/<session>/.
Nothing under sessions/ is touched. Demodulation caches go to a local folder (CACHE), not the server.

    PYTHONPATH=<repo>/src:<repo>/scripts/reporting python regen_sessions.py [session_stem ...]
"""
import json
import os
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import analyze_ps113_20260915 as analysis
from labjack_photometry_gui.analysis import pipeline

ROOT = Path('/Volumes/MICROSCOPE/Priya/Photometry')
HERE = Path(__file__).resolve().parent
REPO = Path(os.path.expanduser('~/Github/labjack_photometry_gui'))
CACHE = Path(os.environ.get('PHOT_CACHE', os.path.expanduser('~/Documents/data/photometry_cache_200Hz')))

_orig = analysis.process_channel


def _process(session, channel, carrier, norm, config, cache_dir=None):
    return _orig(session, channel, carrier, norm, config, CACHE)


analysis.process_channel = _process
analysis.CONFIG = REPO / 'config' / 'analysis.yaml'


def old_dir(stem):
    hits = [p for p in (ROOT / 'sessions').glob('*/*/' + stem) if p.is_dir()]
    return hits[0] if hits else None


def run(stem):
    src = ROOT / 'data' / (stem + '.h5')
    old = old_dir(stem)
    animal = stem.split('_')[0]
    date = re.search(r'(20\d{6})', stem).group(1)
    note = 'session excitation power documented separately'
    mj = None
    for cand in (ROOT / 'sessions').glob('*/*/' + stem + '_metrics.json'):   # 9/21-9/24: files sit in the date folder
        mj, old = cand, cand.parent
    if old is not None:
        mj = mj or old / (stem + '_metrics.json')
        if mj.exists():
            note = json.loads(mj.read_text()).get('excitation_note', note)
    analysis.SOURCE = src
    analysis.OUTPUT = HERE / animal / date / stem
    analysis.SESSION_DAY = '%d/%d' % (int(date[4:6]), int(date[6:8]))
    analysis.SUBJECT = 'PS113-2' if stem.startswith('PS113_2_') else animal
    analysis.OUTPUT_STEM = stem
    analysis.POWER_NOTE = note
    analysis.main()
    info = {'source': str(src), 'animal': animal, 'date': date, 'excitation_note': note,
            'position_labels': 'bits read 5 ms after the strobe (fixed 2026-12-08)',
            'repo_commit': pipeline.git_commit(REPO), 'replaces': str(old) if old else None}
    (analysis.OUTPUT / (stem + '_session_info.json')).write_text(json.dumps(info, indent=2))


if __name__ == '__main__':
    for s in sys.argv[1:]:
        print('==', s, flush=True)
        run(s)
