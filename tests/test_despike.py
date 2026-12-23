import numpy as np

from labjack_photometry_gui.analysis.demodulate import despike, lockin_envelope


def _carrier(n=50_000, fs=5000.0, f=211.0, amp=0.08, noise=0.01, seed=0):
    t = np.arange(n) / fs
    rng = np.random.default_rng(seed)
    return 0.3 + amp * np.sin(2 * np.pi * f * t) + noise * rng.standard_normal(n)


def test_clean_trace_is_untouched():
    x = _carrier()
    y, n = despike(x)
    assert n == 0
    assert np.array_equal(y, x)


def test_spikes_removed_and_envelope_recovered():
    clean = _carrier()
    x = clean.copy()
    spikes = [5_000, 5_013, 20_000, 33_333]
    x[spikes] += np.array([0.6, -0.4, 0.9, 0.5])
    y, n = despike(x)
    assert 4 <= n <= 12                      # each spike plus at most its neighbours
    assert np.max(np.abs(y - clean)) < 0.06  # nothing left near spike size
    fs = 5000.0
    e_clean = lockin_envelope(clean, 211.0, fs, lowpass_hz=20.0)
    e_spiky = lockin_envelope(x, 211.0, fs, lowpass_hz=20.0)
    e_fixed = lockin_envelope(y, 211.0, fs, lowpass_hz=20.0)
    err_spiky = np.nanmax(np.abs(e_spiky - e_clean))  # settling edges are NaN
    err_fixed = np.nanmax(np.abs(e_fixed - e_clean))
    assert err_fixed < 0.25 * err_spiky


def test_zero_threshold_disables():
    x = _carrier()
    x[1000] += 1.0
    y, n = despike(x, z_threshold=0)
    assert n == 0 and y[1000] == x[1000]
