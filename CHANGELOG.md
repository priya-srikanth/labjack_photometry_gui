# Changelog

Changes to the acquisition GUI (`src/labjack_photometry_gui/app.py`) and, from 0.1.4, the
analysis package. Acquisition, saving (HDF5 format) and the LabJack/mock backends are
unchanged in all of these versions.

## Unreleased (2026-12-24), docs and helpers only

- No code changes to the GUI or the analysis package.
- `docs/analysis_decisions.md`: the one-sample all-high glitch also reads full scale (10.117 V)
  on every analog input, LED drive readbacks included; two more on 2026-12-24 (PS136 18.8 min,
  PS137 83.1 min), both already handled by the 1 ms pulse rule and despiking. Likely a corrupted
  or placeholder stream scan; how to pin it down is noted.
- Daily-workflow helpers added to `scripts/reporting/helpers/`: `cam_dropcheck_multi.py`,
  `avi_check.py`, `spike_count.py` (documented in `scripts/reporting/README.md`); local verify
  logs and dropped-frame summaries are git-ignored.

## 0.1.8 (2026-12-24), analysis only

- **Restarted behavior sessions within one recording.** The sync window is now split into
  segments at any gap in the Sync train longer than `SYNC_GAP_S` = 5 s (normal spacing is at
  most 0.5 s); events are kept only inside a segment, so the runs are analysed together and
  the sync-free gap is spliced out (`SessionEvents.sync_segments_s`). PS135 2026-12-24: two
  runs (9.5-349.7 s and 404.0-6356.5 s, 54.5 s gap); 469 cues, 450 rewards. Single-run
  sessions are unchanged (PS135 12/22: one segment, 527 cues, 450 rewards).
- Confusion matrices use the widefield pipeline's `magma` colormap on one fixed scale per
  task (2.5x chance, capped at 1: six positions 0-0.42, azimuth 0-0.83, near/far 0-1).

## 0.1.7 (2026-12-23), analysis only

- **Events are restricted to the behavior session**, from the first Sync pulse to the end
  of the last one (`SessionEvents.sync_window_s`). On the 34 December sessions no cue or
  reward changed; 0-25 stray lick onsets per session (mostly after the session) are dropped.
- **Trial starts from the behavior log when the strobe failed.** New
  `scripts/qc/trial_starts_from_log.py` writes `<stem>_trial_starts_from_log.csv` (log
  aligned to the H5 by sync pulses); `extract_events` uses its spout-arrival times as trial
  starts when the strobe is unusable. Positions and event times still come from the H5.
- Rig GUI defaults (`config/*.json`) now hold the current lower LED settings
  (470: 1.3 V offset, 0.433 V amplitude; 565: 0.7 V, 0.233 V).

## 0.1.6 (2026-12-23), analysis only

- **Positions fall back to the bits at each cue when the strobe never pulses.** On PS135
  2026-12-23 the `Position_strobe` line read high for the whole session, so no trial had a
  position and decoding found 0 trials. `extract_events` now reads the three position bits
  at each cue whenever the strobe has no valid pulses, as it already did when the strobe
  channel was not recorded. Checked on PS135-137 2026-12-22 and PS135 2026-12-16: the
  cue-time bits matched the strobe-latched position on every trial, and every bit change
  was at least 2.1 s from a cue. Sessions with a working strobe are unchanged.

## 0.1.5 (2026-12-23), analysis only

- **Raw detector traces are despiked before demodulation** (`demodulate.despike`,
  `DemodulationConfig.despike_z` = 10 robust SD; 0 disables). Removes the single-sample
  electrical spikes found on the left detectors from 2026-12-22. Clean channels are
  essentially untouched (4–29 samples per session; median envelope change 0 %). Applied in
  the cached canonical demodulation and in the signal-QC trace. Changes the demodulation
  cache key, so all sessions are recomputed. The GUI is unchanged.

## 0.1.4 (2026-12-23), analysis only

- **Event pulses shorter than 1 ms are ignored** (`events.MIN_PULSE_S`). Rare one-sample
  scans read every digital line high at once; each one used to add a fake cue, reward,
  trial stop and strobe (position 7). Affected PS135 2026-12-14, 12-16, 12-22 and PS137
  2026-12-17 (1–3 fake trials each). Counts now match the behavior logs. The GUI is unchanged.
- Documented in `docs/analysis_decisions.md`: the H5 is the ground truth; behavior logs
  match it once aligned by sync (pairing by row number gives a false off-by-one); the
  glitches; and the 2026-12-22 left-detector electrical spikes.

## 0.1.3 (2026-12-22)

- **Save HDF5** is greyed out while an acquisition is running. It is only read when Start is
  pressed, so toggling it mid-run had no effect (a test run with it unticked mid-way still
  saved the whole acquisition); now the GUI makes that explicit. Re-enabled on Stop.

## 0.1.2 (2026-12-22)

- **Play mode live LED changes.** While running with Save HDF5 off, turning an LED on/off or
  changing its offset or amplitude restarts the stream on the same LabJack connection with
  the new settings (no disconnect, so no device re-claim; ~1 s gap). Changes within 300 ms
  are coalesced into one restart; typed values apply on Enter or leaving the box. The elapsed
  time in the status line keeps counting across restarts.
- **Record mode lock.** While saving, all LED controls are disabled until Stop, so the
  recording always matches the config saved in the H5.

## 0.1.1 (2026-12-22)

- **Start/Stop is mouse-only.** The button no longer takes keyboard focus. On 2026-12-22,
  keystrokes reaching the focused button toggled Stop → Start → Stop → Start during a
  session, ending the recording ~30 s early, leaving an empty second H5, and failing with LJM
  error 1230 (`LJME_DEVICE_CURRENTLY_CLAIMED_BY_ANOTHER_PROCESS`) because the last Start
  reached the LabJack before the previous connection was released.
- **Stop asks for confirmation** while an acquisition is running; Cancel is the default.
- **Recording status line** replaces the `Samples: N` counter: red
  `● RECORDING to <file> | m:ss min | N samples` while saving, `● RUNNING (not saving)` in
  play mode, grey `Not recording (last: <file>, m:ss min)` after Stop.
- **LED offset/amplitude boxes select their whole number on focus**, so typing `1.8`
  replaces the value instead of editing digit by digit. Ranges, decimals and suffixes are
  unchanged.

## 0.1.0

- Initial rig version.
