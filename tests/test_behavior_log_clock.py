"""fit_clock finds a behavior log's sync train anywhere in the H5 (e.g. a second run)."""
import numpy as np

from labjack_photometry_gui.analysis.behavior_log import fit_clock


def _sync_train(n, rng, start=0.0):
    # irregular ~0.38 s intervals, like the behavior GUI's sync pulses
    return start + np.cumsum(rng.uniform(0.3, 0.46, n))


def test_second_run_found_after_many_pulses():
    rng = np.random.default_rng(0)
    run1 = _sync_train(900, rng, start=9.5)
    run2 = _sync_train(1500, rng, start=run1[-1] + 55.0)   # pause, then a second run
    h5 = np.concatenate([run1, run2])
    log2 = (run2 - 400.0) / 1.000004                       # second log's own clock
    a, b, j, ok = fit_clock(h5, log2)
    assert ok.all()
    assert j[0] == len(run1)
    assert np.allclose(a * log2 + b, run2, atol=1e-6)


def test_single_run_unchanged():
    rng = np.random.default_rng(1)
    h5 = _sync_train(500, rng, start=4.6)
    log = h5 - 3.0
    a, b, j, ok = fit_clock(h5, log)
    assert ok.all() and j[0] == 0
    assert abs(a - 1) < 1e-9 and abs(b - 3.0) < 1e-6
