"""Position-overlay figures (all six spout positions overlaid; L, R, hemispheres pooled) with corrected labels.

Rebuild (2026-12-08) of the December '*_470_position_overlay.png' / '*_565_position_overlay.png' /
'*_position_overlay_metrics.json'. The script that made the originals is not in the repo (rig clone only), so this
follows what the originals state in their titles and what plot_channel_positions() does in
scripts/reporting/analyze_ps113_20260915.py: rolling z-score at 200 Hz, baseline -1..-0.5 s, mean and SEM low-passed at
6 Hz for display, positions relative to the recorded hemisphere, pooled = mean of the L and R hemisphere means
(pooled band = mean of the two SEMs; an assumption, the original rule is not recorded). Peak = maximum of the displayed
mean in 0..0.5 s.

    PYTHONPATH=<repo>/src:<repo>/scripts/reporting python regen_position_overlay.py session_stem [...]
"""
import json
import re
import sys
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

import regen_sessions as rs
from regen_sessions import analysis
from labjack_photometry_gui.analysis.align import align_to_events
from labjack_photometry_gui.analysis.config import load_analysis_config
from labjack_photometry_gui.analysis.events import extract_events
from labjack_photometry_gui.analysis.geometry import CHANNEL_HEMISPHERE, relative_labels
from labjack_photometry_gui.analysis.session import PhotometrySession

GROUPS, COLORS = analysis.POSITION_GROUPS, analysis.POSITION_COLORS
ORDER = ('near ipsi', 'near mid', 'near contra', 'far ipsi', 'far mid', 'far contra')
COL = dict(zip(GROUPS, COLORS))


def one_family(session, events, config, title, channels, carrier, specs, window, out):
    fig, axes = plt.subplots(len(specs), 3, figsize=(14.35, 3.5 * len(specs) + (0.05 if len(specs) == 3 else 0.03)),
                             sharex=True, squeeze=False)
    metrics = {}
    traces = {ch: analysis.process_channel(session, ch, carrier, 'zscore', config) for ch in channels}
    for r, (name, ev) in enumerate(specs):
        metrics[name] = {}
        per = {}
        for c, ch in enumerate(channels):
            tr = traces[ch]
            al = align_to_events(tr.values, tr.time_s, ev, abs(window[0]) + .05, window[1] + .05).baseline_corrected((-1, -.5))
            show = (al.time_s >= window[0]) & (al.time_s <= window[1])
            t = al.time_s[show]
            lab = np.asarray(relative_labels(events.position_of(al.event_s), CHANNEL_HEMISPHERE[ch]), dtype=object)
            per[c] = {}
            for g in ORDER:
                sel = lab == g
                if sel.sum() < 2:
                    continue
                m, s = analysis.mean_sem(al.values[sel][:, show])
                per[c][g] = (t, analysis.lowpass(m), analysis.lowpass(s), int(sel.sum()))
        per[2] = {}
        for g in ORDER:
            if g in per[0] and g in per[1]:
                n = min(per[0][g][0].size, per[1][g][0].size)
                per[2][g] = (per[0][g][0][:n], (per[0][g][1][:n] + per[1][g][1][:n]) / 2,
                             (per[0][g][2][:n] + per[1][g][2][:n]) / 2, per[0][g][3] + per[1][g][3])
        for c, head in enumerate(('L hemisphere', 'R hemisphere', 'hemispheres pooled')):
            ax = axes[r, c]
            metrics[name][head] = {}
            for g in ORDER:
                if g not in per[c]:
                    continue
                t, m, s, n = per[c][g]
                ax.plot(t * 1000, m, color=COL[g], lw=2.1, label='%s (n=%d)' % (g, n))
                ax.fill_between(t * 1000, m - s, m + s, color=COL[g], alpha=.13, lw=0)
                k = (t >= 0) & (t <= .5)
                i = int(np.argmax(m[k]))
                metrics[name][head][g] = {'peak_z': float(m[k][i]), 'latency_s': float(t[k][i]), 'n': n}
            analysis.style(ax)
            ax.legend(frameon=False, fontsize=7.5, loc='upper right')
            if r == 0:
                ax.set_title(head, fontsize=13)
            if c == 0:
                ax.set_ylabel(name + '\nbaseline-corrected rolling z')
            if r == len(specs) - 1:
                ax.set_xlabel('time from event (ms)')
        lo = min(a.get_ylim()[0] for a in axes[r]); hi = max(a.get_ylim()[1] for a in axes[r])
        for a in axes[r]:
            a.set_ylim(lo, hi)
    fig.suptitle('%s %s: %s responses, all six spout positions overlaid (position labels corrected 2026-12-08)\n'
                 'positions relative to recorded hemisphere; pooled = mean of L and R hemisphere means; 200 Hz NTA '
                 'spectrogram, 6 Hz display low-pass; rows share y-scale' % (analysis.SUBJECT, analysis.SESSION_DAY, title),
                 fontsize=11.5)
    fig.tight_layout()
    fig.savefig(out, dpi=200, bbox_inches='tight')
    plt.close(fig)
    return metrics


def run(stem):
    animal = stem.split('_')[0]
    date = re.search(r'(20\d{6})', stem).group(1)
    analysis.SUBJECT = 'PS113-2' if stem.startswith('PS113_2_') else animal
    analysis.SESSION_DAY = '%d/%d' % (int(date[4:6]), int(date[6:8]))
    out = rs.HERE / animal / date / stem
    out.mkdir(parents=True, exist_ok=True)
    config = load_analysis_config(analysis.CONFIG)
    config = replace(config, demodulation=replace(config.demodulation, target_rate_hz=analysis.RATE))
    with PhotometrySession(rs.ROOT / 'data' / (stem + '.h5')) as session:
        ev = extract_events(session)
        bouts = analysis.first_bout_licks(ev.lick_s)
        m = {'470': one_family(session, ev, config, 'GCaMP (470 nm)', ('L_470_detect', 'R_470_detect'), 211,
                               (('all licks', ev.lick_s), ('first lick of bout', bouts),
                                ('first lick after reward', ev.first_lick_after_reward_s)), (-1.0, 1.0),
                               out / (stem + '_470_position_overlay.png')),
             '565': one_family(session, ev, config, 'rdLight (565 nm)', ('L_565_detect', 'R_565_detect'), 331,
                               (('reward', ev.reward_s), ('first lick after reward', ev.first_lick_after_reward_s)),
                               (-1.0, 3.5), out / (stem + '_565_position_overlay.png'))}
    (out / (stem + '_position_overlay_metrics.json')).write_text(json.dumps(m, indent=2))


if __name__ == '__main__':
    for s in sys.argv[1:]:
        print('==', s, flush=True)
        run(s)
