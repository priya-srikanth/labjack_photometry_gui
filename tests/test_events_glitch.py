import numpy as np

from labjack_photometry_gui.analysis.events import drop_short_pulses, onset_edges


def _line(n, pulses, idle=0):
    line = np.full(n, idle, dtype=np.uint8)
    for start, width in pulses:
        line[start:start + width] = 1 - idle
    return line


def test_one_sample_glitch_is_dropped_real_pulse_kept():
    line = _line(1000, [(100, 40), (500, 1), (700, 2), (900, 5)])
    kept = drop_short_pulses(line, onset_edges(line), min_samples=5)
    assert kept.tolist() == [100, 900]


def test_active_low_line_uses_low_pulse_width():
    # idles high (lick detector); a 1-sample dip is a glitch, a 9-sample dip a lick
    line = _line(1000, [(100, 9), (300, 1)], idle=1)
    kept = drop_short_pulses(line, onset_edges(line), min_samples=5)
    assert kept.tolist() == [100]


def test_pulse_running_to_end_of_recording_is_kept():
    line = _line(100, [(98, 2)])
    assert drop_short_pulses(line, onset_edges(line), min_samples=5).tolist() == [98]
