import numpy as np

from labjack_photometry_gui.analysis.events import extract_events

NAMES = ["Sync", "Position_bit 0", "Position_bit 1", "Position_bit 2", "Lick_detector",
         "Cue", "Reward", "Trial_stop", "Position_strobe"]


class _Session:
    sample_rate_hz = 5000.0
    digital_names = NAMES

    def __init__(self, strobe_high):
        n = 50_000
        codes = np.repeat([1, 4], n // 2)
        self.lines = {f"Position_bit {k}": ((codes >> k) & 1).astype(np.uint8) for k in range(3)}
        cue = np.zeros(n, np.uint8)
        for c in (10_000, 35_000):
            cue[c:c + 50] = 1
        strobe = np.full(n, 1 if strobe_high else 0, np.uint8)
        if not strobe_high:
            for c in (9_000, 34_000):
                strobe[c:c + 50] = 1
        self.lines.update({"Cue": cue, "Position_strobe": strobe,
                           "Lick_detector": np.ones(n, np.uint8)})
        for nm in ("Sync", "Reward", "Trial_stop"):
            self.lines[nm] = np.zeros(n, np.uint8)

    def digital(self, name):
        return self.lines[name]


def test_stuck_high_strobe_falls_back_to_bits_at_cue():
    ev = extract_events(_Session(strobe_high=True))
    assert ev.spout_position.tolist() == [1, 4]
    assert np.allclose(ev.trial_start_s, ev.cue_s)


def test_working_strobe_is_unchanged():
    ev = extract_events(_Session(strobe_high=False))
    assert ev.spout_position.tolist() == [1, 4]
    assert np.allclose(ev.trial_start_s, [9_000 / 5000, 34_000 / 5000])
