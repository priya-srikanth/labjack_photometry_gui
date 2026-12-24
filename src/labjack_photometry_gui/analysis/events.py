"""Turn the digital lines into event times, trials and spout positions."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from labjack_photometry_gui.analysis.config import settings
from labjack_photometry_gui.analysis.session import PhotometrySession

# The filter values below come from the settings file (config/analysis.yaml,
# section "events"); they are module constants so existing code and tests can
# read or temporarily override them.

# Digital lines are held at their idle level most of the time. A line that sits
# high more often than this is treated as active-low, so its events are falling
# edges. The lick detector idles high; the trial lines idle low.
ACTIVE_LOW_DUTY_THRESHOLD = 0.5

# A strobe or event within this distance of sample 0 is an artefact of the
# recording starting mid-level, not a real event.
EDGE_GUARD_S = settings().events.edge_guard_s

# Position bits are read this long after a strobe edge (bits change on the edge
# sample; the cue follows seconds later, so 5 ms is far inside the trial).
STROBE_SETTLE_S = settings().events.strobe_settle_s

# Event pulses shorter than this are glitches, not events. The rig records rare
# one-sample (0.2 ms) scans in which every digital line reads high at once
# (found 2026-12-23; they coincide with electrical spikes on the left detector).
# The shortest real pulses are about 1.8 ms (licks) and 8 ms (cue, strobe,
# trial stop); see docs/analysis_decisions.md, "Digital glitches".
MIN_PULSE_S = settings().events.min_pulse_s

# Sync pulses come every 0.25-0.5 s while the behavior program runs. A longer gap
# means the behavior session was stopped and restarted within one recording
# (PS135 2026-12-24: 54.5 s gap); events in the gap are not part of any session.
SYNC_GAP_S = settings().events.sync_gap_s


@dataclass
class SessionEvents:
    """Event times in seconds, plus per-trial spout position."""

    reward_s: np.ndarray
    lick_s: np.ndarray
    cue_s: np.ndarray
    trial_stop_s: np.ndarray
    trial_start_s: np.ndarray
    spout_position: np.ndarray
    first_lick_after_reward_s: np.ndarray = field(default_factory=lambda: np.array([]))
    first_lick_reward_index: np.ndarray = field(default_factory=lambda: np.array([], dtype=int))
    consumption_lick_s: np.ndarray = field(default_factory=lambda: np.array([]))
    consumption_reward_index: np.ndarray = field(default_factory=lambda: np.array([], dtype=int))
    # (start, end) of the behavior session on the H5 clock: first Sync onset to
    # the end of the last Sync pulse.  None when the recording has no Sync train.
    sync_window_s: tuple[float, float] | None = None
    # The sync-covered segments, split at gaps longer than SYNC_GAP_S (one segment
    # per behavior run; several when the behavior session was restarted mid-recording).
    sync_segments_s: tuple[tuple[float, float], ...] = ()

    @property
    def positions(self) -> list[int]:
        """Sorted spout positions actually visited."""
        return sorted({int(p) for p in self.spout_position if p >= 0})

    def position_of(self, times_s: np.ndarray) -> np.ndarray:
        """Spout position in force at each of ``times_s``.

        Each event inherits the position latched by the most recent strobe.
        Events before the first strobe get ``-1``.
        """
        index = np.searchsorted(self.trial_start_s, times_s, side="right") - 1
        out = np.full(np.size(times_s), -1, dtype=int)
        valid = index >= 0
        out[valid] = self.spout_position[index[valid]]
        return out


def rising_edges(line: np.ndarray) -> np.ndarray:
    """Sample indices where a digital line goes low to high."""
    return np.flatnonzero(np.diff(line.astype(np.int8)) > 0) + 1


def falling_edges(line: np.ndarray) -> np.ndarray:
    """Sample indices where a digital line goes high to low."""
    return np.flatnonzero(np.diff(line.astype(np.int8)) < 0) + 1


def onset_edges(line: np.ndarray) -> np.ndarray:
    """Event onsets, choosing edge polarity from the line's duty cycle."""
    if float(np.mean(line)) > ACTIVE_LOW_DUTY_THRESHOLD:
        return falling_edges(line)
    return rising_edges(line)


def drop_short_pulses(line: np.ndarray, onsets: np.ndarray, min_samples: int) -> np.ndarray:
    """Keep only onsets whose pulse lasts at least ``min_samples`` samples.

    The pulse ends at the next edge of the opposite polarity. A pulse still
    active at the end of the recording is kept.
    """
    if onsets.size == 0 or min_samples <= 1:
        return onsets
    active_low = float(np.mean(line)) > ACTIVE_LOW_DUTY_THRESHOLD
    offsets = rising_edges(line) if active_low else falling_edges(line)
    j = np.searchsorted(offsets, onsets, side="right")
    width = np.full(onsets.size, np.iinfo(np.int64).max, dtype=np.int64)
    has_end = j < offsets.size
    width[has_end] = offsets[j[has_end]] - onsets[has_end]
    return onsets[width >= min_samples]


def extract_events(
    session: PhotometrySession,
    reward_window_s: float = 5.0,
    debounce_s: float = 0.02,
) -> SessionEvents:
    """Read all behavioural events out of a session.

    Args:
        session: Open session.
        reward_window_s: How long after a reward to look for the first lick.
        debounce_s: Minimum spacing between successive lick onsets.

    Returns:
        Event times in seconds on the session clock.
    """
    fs = session.sample_rate_hz
    guard = round(EDGE_GUARD_S * fs)
    min_pulse = max(1, round(MIN_PULSE_S * fs))

    def onsets(name: str) -> np.ndarray:
        line = session.digital(name)
        edges = drop_short_pulses(line, onset_edges(line), min_pulse)
        return edges[edges >= guard]

    # Analyse only the behavior session: from the first Sync pulse to the end of
    # the last one.  Events recorded before the behavior program starts (setup,
    # manual water flushes) or after it stops are not part of the session.  A
    # behavior session restarted within one recording gives several sync segments;
    # they are analysed together and the sync-free gap between them is dropped.
    segments = _sync_segments(session, guard, min_pulse)
    window = (segments[0][0], segments[-1][1]) if segments else None

    def in_window(edges: np.ndarray) -> np.ndarray:
        if not segments:
            return edges
        keep = np.zeros(edges.size, dtype=bool)
        for start, end in segments:
            keep |= (edges >= start) & (edges <= end)
        return edges[keep]

    reward = in_window(onsets("Reward"))
    cue = in_window(onsets("Cue"))
    trial_stop = in_window(onsets("Trial_stop"))

    lick = in_window(onsets("Lick_detector"))
    if debounce_s > 0 and lick.size:
        keep = np.concatenate(([True], np.diff(lick) > debounce_s * fs))
        lick = lick[keep]

    # Some recordings intentionally omit MIO0 (for example when trial timing
    # will be recovered from the separately saved behavior log).  Behavioral
    # TTLs in the H5 remain usable; only trial starts and position labels are
    # unavailable until that external log is synchronized.
    has_bits = all(f"Position_bit {k}" in session.digital_names for k in range(3))
    strobe = np.array([], dtype=int)
    if "Position_strobe" in session.digital_names:
        strobe_line = session.digital("Position_strobe")
        strobe = drop_short_pulses(strobe_line, rising_edges(strobe_line), min_pulse)
        strobe = in_window(strobe[strobe >= guard])
    if strobe.size:
        position = _latched_position(session, strobe)
    elif has_bits:
        # No usable strobe: MIO0 not recorded, or recorded but never pulsing
        # (PS135 2026-12-23: line held high all session).  Reading the bits at
        # each cue matched the strobe-latched position on every trial of the
        # four sessions checked (PS135-137 12/22, PS135 12/16); bit changes
        # were all at least 2.1 s from a cue.
        # The behavior controller holds the position bits continuously.  When
        # MIO0 was disabled, the code sampled at cue is therefore still an
        # exact per-trial position label.  Cue times act only as position
        # anchors here; true trial starts require the external behavior log.
        strobe = cue.copy()
        position = _position_at_samples(session, cue)
        # Trial starts: when a behavior-log sidecar exists (written by
        # scripts/qc/trial_starts_from_log.py, sync-aligned to the H5 clock), use
        # the log's "spout arrived" time, which is exactly when the strobe fires
        # (PS137 12/23: median difference 0 ms).  Cues stay the H5's own.
        arrived = _log_arrival_samples(session, cue, fs)
        if arrived is not None:
            strobe = arrived
    else:
        strobe = np.array([], dtype=int)
        position = np.array([], dtype=int)

    reward_s = reward / fs
    lick_s = lick / fs
    cue_s = cue / fs
    first_lick_s, first_lick_index = _first_lick_after_reward(reward_s, lick_s, reward_window_s)
    consumption_s, consumption_index = first_consumption_lick(reward_s, lick_s, cue_s)

    return SessionEvents(
        reward_s=reward_s,
        lick_s=lick_s,
        cue_s=cue_s,
        trial_stop_s=trial_stop / fs,
        trial_start_s=strobe / fs,
        spout_position=position,
        first_lick_after_reward_s=first_lick_s,
        first_lick_reward_index=first_lick_index,
        consumption_lick_s=consumption_s,
        consumption_reward_index=consumption_index,
        sync_window_s=None if window is None else (window[0] / fs, window[1] / fs),
        sync_segments_s=tuple((a / fs, b / fs) for a, b in segments),
    )


TRIAL_STARTS_SUFFIX = "_trial_starts_from_log.csv"


def _trial_starts_sidecar(session: PhotometrySession) -> Path | None:
    """Find <stem>_trial_starts_from_log.csv next to the H5 or in its sessions folder."""
    h5 = getattr(session, "path", None)
    if h5 is None:
        return None
    h5 = Path(h5)
    stem = h5.stem
    candidates = [h5.with_name(stem + TRIAL_STARTS_SUFFIX)]
    parts = stem.split("_")
    if len(parts) >= 2:
        candidates.append(settings().output.session_dir(stem) / (stem + TRIAL_STARTS_SUFFIX))
    for path in candidates:
        try:
            if path.is_file():
                return path
        except OSError:
            continue
    return None


def _log_arrival_samples(
    session: PhotometrySession, cue: np.ndarray, fs: float
) -> np.ndarray | None:
    """Per-cue spout-arrival sample from the behavior-log sidecar, or None.

    Used only when every cue has a matching row (within 20 ms) with an arrival
    time before the cue; otherwise the cue-time anchors are kept.
    """
    path = _trial_starts_sidecar(session)
    if path is None or not cue.size:
        return None
    table = np.genfromtxt(path, delimiter=",", names=True)
    table = np.atleast_1d(table)
    if "cue_s" not in table.dtype.names or "position_arrived_s" not in table.dtype.names:
        return None
    cue_s = cue / fs
    k = np.abs(table["cue_s"][None, :] - cue_s[:, None]).argmin(axis=1)
    arrived = table["position_arrived_s"][k]
    ok = (np.abs(table["cue_s"][k] - cue_s) < 0.02) & np.isfinite(arrived) & (arrived < cue_s)
    if not ok.all():
        return None
    return np.round(arrived * fs).astype(int)


def _sync_segments(
    session: PhotometrySession, guard: int, min_pulse: int
) -> list[tuple[int, int]]:
    """Sample ranges covered by the Sync train, split at gaps longer than SYNC_GAP_S.

    Each segment runs from a Sync onset to the end of the last pulse before the
    next gap (or the end of the train).  Returns [] (use the whole recording)
    when there is no Sync line or fewer than two Sync pulses.
    """
    if "Sync" not in session.digital_names:
        return []
    line = session.digital("Sync")
    on = drop_short_pulses(line, rising_edges(line), min_pulse)
    on = on[on >= guard]
    if on.size < 2:
        return []
    off = falling_edges(line)
    gap = round(SYNC_GAP_S * session.sample_rate_hz)
    breaks = np.flatnonzero(np.diff(on) > gap)
    starts = np.r_[on[0], on[breaks + 1]]
    lasts = np.r_[on[breaks], on[-1]]
    segments = []
    for start, last in zip(starts, lasts):
        after = off[off > last]
        end = int(after[0]) if after.size else line.size - 1
        segments.append((int(start), end))
    return segments


def _latched_position(session: PhotometrySession, strobe: np.ndarray) -> np.ndarray:
    """Decode the 3-bit spout position latched at each strobe.

    The bits are sampled ``STROBE_SETTLE_S`` AFTER the strobe edge.  The
    behavior controller writes the new position bits together with the strobe
    (same 5 kHz sample in every recording checked), so the sample before the
    edge still holds the PREVIOUS trial's position.  Until 2026-12-08 this
    function read ``strobe - 1`` and therefore mislabelled the first trial of
    every position block (about 16 % of trials).  See
    ``docs/analysis_decisions.md``, "Position strobe: read the bits after the
    edge".
    """
    if strobe.size == 0:
        return np.array([], dtype=int)
    n = session.digital("Position_bit 0").size
    settle = max(1, round(STROBE_SETTLE_S * session.sample_rate_hz))
    sample = np.minimum(strobe + settle, n - 1)
    return _position_at_samples(session, sample)


def _position_at_samples(session: PhotometrySession, sample: np.ndarray) -> np.ndarray:
    """Decode the continuously latched three-bit position at sample indices."""
    bits = [session.digital(f"Position_bit {k}") for k in range(3)]
    code = np.zeros(sample.size, dtype=int)
    for k, line in enumerate(bits):
        code |= line[sample].astype(int) << k
    return code


def first_consumption_lick(
    reward_s: np.ndarray,
    lick_s: np.ndarray,
    cue_s: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """First lick that consumes each reward, bounded by the next trial's cue.

    A fixed post-reward window discards miss trials, where the animal collects
    late -- often after the next trial has already started. Bounding the search
    at the next cue instead keeps those consumption licks while still refusing
    to attribute a lick that follows the next cue, by which point the animal is
    responding to new information.

    Args:
        reward_s: Reward onset times.
        lick_s: Lick onset times.
        cue_s: Cue onset times, used only as the upper bound.

    Returns:
        ``(times, reward_index)`` -- consumption lick times and which reward
        each belongs to. Rewards never collected before the next cue are
        dropped.
    """
    if reward_s.size == 0 or lick_s.size == 0:
        return np.array([]), np.array([], dtype=int)
    times: list[float] = []
    indices: list[int] = []
    for n, reward_time in enumerate(reward_s):
        later_cues = cue_s[cue_s > reward_time]
        bound = float(later_cues[0]) if later_cues.size else float("inf")
        candidates = lick_s[(lick_s >= reward_time) & (lick_s < bound)]
        if candidates.size:
            times.append(float(candidates[0]))
            indices.append(n)
    return np.asarray(times), np.asarray(indices, dtype=int)


def _first_lick_after_reward(
    reward_s: np.ndarray,
    lick_s: np.ndarray,
    window_s: float,
) -> tuple[np.ndarray, np.ndarray]:
    """First lick onset within ``window_s`` after each reward.

    Rewards with no lick in the window are dropped, so the returned index array
    says which reward each retained lick belongs to.
    """
    if reward_s.size == 0 or lick_s.size == 0:
        return np.array([]), np.array([], dtype=int)
    position = np.searchsorted(lick_s, reward_s, side="left")
    times: list[float] = []
    indices: list[int] = []
    for n, (reward_time, first) in enumerate(zip(reward_s, position)):
        if first >= lick_s.size:
            continue
        candidate = lick_s[first]
        if candidate - reward_time <= window_s:
            times.append(float(candidate))
            indices.append(n)
    return np.asarray(times), np.asarray(indices, dtype=int)
