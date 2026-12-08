import numpy as np

from labjack_photometry_gui.analysis.behavior import build_trials, trial_quality
from labjack_photometry_gui.analysis.events import SessionEvents, _latched_position, _position_at_samples


def events(**overrides):
    values = {
        "reward_s": np.array([10.5]), "lick_s": np.array([8.5, 9.0, 10.25, 10.4]),
        "cue_s": np.array([10.0, 20.0]), "trial_stop_s": np.array([15.0, 25.0]),
        "trial_start_s": np.array([1.0, 7.0, 17.0]),
        "spout_position": np.array([3, 1, 4]),
    }
    values.update(overrides)
    return SessionEvents(**values)


def test_trials_pair_each_cue_to_most_recent_strobe_and_count_enl():
    trials = build_trials(events())
    assert trials.position.tolist() == [1, 4]
    assert trials.trial_start_s.tolist() == [7.0, 17.0]
    assert trials.n_licks_enl.tolist() == [2, 0]
    assert trials.n_lickfree_violations.tolist() == [2, 0]
    assert trials.hit.tolist() == [True, False]
    assert trials.first_lick_latency_s[0] == .25
    assert trials.reward_delivered.tolist() == [True, False]


def test_response_window_is_capped_at_next_cue():
    trials = build_trials(events(cue_s=np.array([10.0, 11.0]),
                                trial_start_s=np.array([7.0, 8.0]),
                                spout_position=np.array([1, 2]),
                                lick_s=np.array([11.5]), reward_s=np.array([])))
    assert trials.hit.tolist() == [False, True]


def test_trial_stop_defines_response_window_with_nominal_duration_only_as_fallback():
    trials = build_trials(events(
        cue_s=np.array([10.0, 20.0]),
        trial_stop_s=np.array([12.0, 23.0]),
        lick_s=np.array([12.5, 22.5]),
        reward_s=np.array([]),
    ))
    assert trials.hit.tolist() == [False, True]


def test_quality_flags_collapsed_position_codes():
    trials = build_trials(events(cue_s=np.arange(6.) + 10,
                                trial_start_s=np.arange(6.) + 9,
                                spout_position=np.array([0, 1, 4, 5, 0, 1]),
                                lick_s=np.array([]), reward_s=np.array([])))
    ok, reason = trial_quality(trials)
    assert not ok
    assert "dead position bit" in reason


def test_trials_preserve_cue_scoring_when_position_strobe_is_absent():
    trials = build_trials(events(
        trial_start_s=np.array([]), spout_position=np.array([]),
        lick_s=np.array([10.25]), reward_s=np.array([10.0]),
    ))
    assert trials.trial_start_s.tolist() == [10.0, 20.0]
    assert trials.position.tolist() == [-1, -1]
    assert trials.hit.tolist() == [True, False]
    assert trials.reward_delivered.tolist() == [True, False]
    assert trials.n_licks_enl.tolist() == [0, 0]


def test_continuously_latched_position_bits_can_be_sampled_without_strobe():
    class Session:
        def __init__(self):
            codes = np.array([4, 4, 2, 2])
            self.lines = {
                f"Position_bit {k}": ((codes >> k) & 1).astype(np.int8)
                for k in range(3)
            }

        def digital(self, name):
            return self.lines[name]

    decoded = _position_at_samples(Session(), np.array([0, 2, 3]))
    assert decoded.tolist() == [4, 2, 2]


def test_strobe_position_is_read_after_the_edge_not_before():
    # The controller changes the position bits on the strobe sample itself, so
    # the sample before the edge holds the previous trial's position.
    class Session:
        sample_rate_hz = 5000.0

        def __init__(self):
            codes = np.repeat([4, 4, 2, 2, 5], 1000)
            self.lines = {
                f"Position_bit {k}": ((codes >> k) & 1).astype(np.int8)
                for k in range(3)
            }

        def digital(self, name):
            return self.lines[name]

    strobe = np.array([1000, 2000, 3000, 4000])
    assert _latched_position(Session(), strobe).tolist() == [4, 2, 2, 5]
