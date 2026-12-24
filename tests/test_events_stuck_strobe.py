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


def test_events_outside_sync_window_are_dropped():
    s = _Session(strobe_high=False)
    sync = np.zeros(50_000, np.uint8)
    for c in range(20_000, 40_001, 5_000):  # pulses 20 000 .. 40 000, 10 ms each
        sync[c:c + 50] = 1
    s.lines["Sync"] = sync
    reward = np.zeros(50_000, np.uint8)
    for c in (1_000, 30_000, 45_000):  # before, inside, after the sync train
        reward[c:c + 250] = 1
    s.lines["Reward"] = reward
    ev = extract_events(s)
    assert np.allclose(ev.reward_s, [30_000 / 5000])
    assert ev.cue_s.tolist() == [35_000 / 5000]  # cue at 10 000 precedes the first sync
    assert ev.sync_window_s == (20_000 / 5000, 40_050 / 5000)


def test_restarted_behavior_session_drops_the_sync_gap():
    s = _Session(strobe_high=False)
    sync = np.zeros(50_000, np.uint8)
    for c in list(range(5_000, 15_001, 2_500)) + list(range(32_000, 45_001, 2_500)):
        sync[c:c + 50] = 1  # two runs, 1.0-3.0 s and 6.4-9.0 s: a 3.4 s gap
    s.lines["Sync"] = sync
    reward = np.zeros(50_000, np.uint8)
    for c in (10_000, 25_000, 40_000):  # first run, gap, second run
        reward[c:c + 250] = 1
    s.lines["Reward"] = reward
    import labjack_photometry_gui.analysis.events as E
    old = E.SYNC_GAP_S
    E.SYNC_GAP_S = 2.0  # the fake session is only 10 s long
    try:
        ev = extract_events(s)
    finally:
        E.SYNC_GAP_S = old
    assert np.allclose(ev.reward_s, [2.0, 8.0])  # the reward in the gap is dropped
    assert ev.cue_s.tolist() == [2.0, 7.0]  # cues at 10 000 and 35 000 fall in the two runs
    assert ev.sync_segments_s == ((1.0, 3.01), (6.4, 8.91))  # last pulse of run 2 at 44 500


def test_stuck_strobe_uses_log_arrival_sidecar(tmp_path):
    s = _Session(strobe_high=True)
    s.path = tmp_path / "PS999_20261223_000000.h5"
    (tmp_path / "PS999_20261223_000000_trial_starts_from_log.csv").write_text(
        "cue_s,log_cue_s,trial_start_s,position_arrived_s\n"
        "2.0,2.001,0.5,1.5\n7.0,7.001,5.0,6.2\n")
    ev = extract_events(s)
    assert ev.spout_position.tolist() == [1, 4]  # positions still from the H5 bits
    assert np.allclose(ev.trial_start_s, [1.5, 6.2])


def test_sidecar_that_does_not_cover_every_cue_is_ignored(tmp_path):
    s = _Session(strobe_high=True)
    s.path = tmp_path / "PS999_20261223_000000.h5"
    (tmp_path / "PS999_20261223_000000_trial_starts_from_log.csv").write_text(
        "cue_s,log_cue_s,trial_start_s,position_arrived_s\n2.0,2.001,0.5,1.5\n")
    ev = extract_events(s)
    assert np.allclose(ev.trial_start_s, ev.cue_s)


def test_working_strobe_is_unchanged():
    ev = extract_events(_Session(strobe_high=False))
    assert ev.spout_position.tolist() == [1, 4]
    assert np.allclose(ev.trial_start_s, [9_000 / 5000, 34_000 / 5000])
