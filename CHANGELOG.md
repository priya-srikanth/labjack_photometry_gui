# Changelog

Changes to the acquisition GUI (`src/labjack_photometry_gui/app.py`) and, from 0.1.4, the
analysis package. Acquisition, saving (HDF5 format) and the LabJack/mock backends are
unchanged in all of these versions.

## Unreleased (2026-12-24 to 2026-12-30)

- `photometry archive --cameras-only` can be resumed after an interrupted run (e.g. stopped to free the
  rig for a recording). Camera files left in `<camera dir>\<date>\<animal>\` are picked up again even
  when another animal's recording is lying around loose, and any loose file of the same recording is
  moved in with them; a `--stamp` that is not the one left behind is refused. A destination file that
  already matches the source byte for byte is verified and logged instead of being transferred again
  (this would have saved re-copying 14 GB for PS136 on 12/30). Verification before deletion is
  unchanged: size and SHA-256 must match.

- `photometry check-logs` (`analysis/behavior_log.py`): a behavior log is now found anywhere in the
  H5's sync train, not only within its first 200 pulses, so a second behavior run inside one recording
  (PS135 12/24, `PS135_2_...`) aligns. H5 cues are compared only within the log's own sync span; cues
  of the other run, and the start-of-recording artifact, are counted separately instead of being
  reported as unmatched. Single-run results are unchanged. Event extraction and decoding are unaffected
  (they use the H5 only). New test: `tests/test_behavior_log_clock.py`.
- Cohort deck (`photometry_cohort_analysis.pptx`) slimmed to the cross-session summaries: QC table,
  traces by position, decoding summaries and confusion matrices (115 -> 21 slides). Experiment notes,
  per-day decoding pages and the 12/4 stability/bleaching section are no longer in it; notes and
  per-day decoding tables remain in the per-animal decks. No analysis changes.

## 0.2.0 (2026-12-24), analysis tooling only

Restructure for "change one thing, everything follows". No change to acquisition (GUI,
hardware backends, HDF5 format, GUI config files, launchers) and none to analysis numerics:
re-running PS135 2026-12-24 and PS137 2026-12-23 reproduced the server's session metrics, event
counts and decoding accuracies exactly.

- **One settings file.** `config/analysis.yaml` now also holds the server and local folders,
  the animal list and colours, the default power note, size thresholds for summaries/decoding,
  per-session decode start minutes, the rig's carriers and decoding channel order, and the
  event filters (`min_pulse_s`, `sync_gap_s`, edge guard, strobe settle). Code reads them with
  `analysis.config.settings()`; nothing re-types them (43 scripts hard-coded `N:\...` paths).
  `PHOTOMETRY_SETTINGS=<file>` / `photometry --settings <file>` points everything at another
  file (e.g. a scratch output folder). Misspelt keys are an error. `events.MIN_PULSE_S` etc.
  remain importable.
- **`photometry` command** (`photometry --help`; or `python -m labjack_photometry_gui.cli`):
  `archive`, `analyze`, `daily`, `summary`, `decks`, `check-logs`, `trial-starts`, `spikes`,
  `camera-qc`, `avi-check`, `note`, `settings`. Double-click wrappers in the repo root:
  `archive_recordings.bat`, `analyze_session.bat`, `daily_summary.bat`, `photometry_prompt.bat`.
- **Archive** (`analysis/archive.py`) automates the H5 and camera copy: refuses to run if the
  server is unreachable, deletes a local file only after a size + SHA-256 match, logs every
  file (`verify_h5_<date>.tsv`, `verify_cam_<date>_<animal>.tsv`; now always
  `name, size, sha256, MATCH|MISMATCH, time`), skips an H5 written in the last 3 minutes,
  `--dry-run`. Camera QC (dropped frames, AVI check) runs before the copy; the summary gets an
  `_<animal>` suffix when the date already has one, and both its .txt and .csv are copied.
- **Daily reporting moved into the package** (`labjack_photometry_gui.reporting`): session
  report, standardized figures (from `analyze_ps113_20260915.py`), decks, decoding, summaries,
  findings. The scripts in `scripts/reporting/`, `scripts/reporting/helpers/` and `scripts/qc/`
  are thin wrappers with their original arguments. New output overrides:
  `summary_decoding.py --root`, `summary_confusion.py --decoding-root` (replaces the
  `CONF_DECODING` environment variable), `write_findings.py --root`.
- Behavior-log alignment and trial starts moved to `analysis/behavior_log.py` (same results;
  the pulse-width rule now follows `events.min_pulse_s`). Camera QC and the AVI check moved to
  `analysis/camera_qc.py`; raw spike counts to `analysis/quality.raw_spike_counts`.
- Small behaviour changes: `--power-note` is optional (default `cohort.default_power_note`;
  `photometry analyze` reuses a session's earlier note when re-run); the decks now show the
  camera QC rows of every animal archived that day (previously only the first animal's CSV
  was read); the standardized figures share the 200-Hz demodulation cache with the overlays
  (carriers as floats from the settings; same values).
- One-off investigations, dated reruns and the September report drivers moved unchanged to
  `scripts/archive/` (index: `scripts/archive/INDEX.md`). `scripts/reporting/README.md` became
  `docs/developer.md`; the top-level README has a "Daily use" section.
- `scikit-learn` added to the `analysis` extras (the decoders always needed it).
- Tests: archive safety (match/mismatch/truncation/copy error/dry run/unreachable server/file
  still recording/camera end-to-end) and settings overrides.

## 2026-12-24, docs and helpers only (after 0.1.8)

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
