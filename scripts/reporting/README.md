# September 2026 reporting scripts

This directory preserves the scripts used to generate the standardized
per-session figures, selected cross-session pools, retraction analyses, and
canonical PowerPoint decks for the September 2026 PS111/PS113 recordings.

The reusable signal-processing and behavior primitives live in
`src/labjack_photometry_gui/analysis`. These scripts are intentionally
rig-specific orchestration: they record the exact session selections, channel
inclusion decisions, event definitions, display windows, and output layout
used for the delivered reports.

Run the session scripts before `cross_session_relative_pooling.py`, then run
`analyze_retraction_across_sessions.py`. Finally,
`build_canonical_decks.mjs` assembles the already-generated figures into the
two canonical decks. The deck builder uses the Codex artifact-tool runtime;
the Python analysis scripts use the project's analysis dependencies.

The scripts currently reference the lab's Windows data and MICROSCOPE paths.
Review those constants before using them on another computer. Generated data,
figures, caches, and decks are outputs and should not be committed to Git.

See `docs/analysis_decisions.md` and the dated session notes for the scientific
rationale and the authoritative inclusion rules.

## December 2026 daily pipeline (PS135–PS137)

Per recording day, with the repo's `.venv\Scripts\python.exe`:

1. `daily_photometry_report.py session <h5> --power-note "..."`: per-session figures and signal QC.
2. `decode_lick_regressed.py <h5...> --output decoding/<date>/lick_regressed`, then the same with
   `--extra` (0–3 s and pre-cue windows). Tasks: near/far, left/right, azimuth (3-way L/C/R, added
   2026-12-23) and six positions. Per-trial cross-validated predictions are written to
   `predictions/<stem>.json` for confusion matrices (added 2026-12-23).
3. `summary_position_traces.py <all h5> --output summary/<date> --tag <date>`,
   `summary_decoding.py --animals ... --output summary/<date> --tag <date>` and
   `summary_confusion.py --animals ... --output summary/<date> --tag <date>` (row-normalised
   confusion matrices per animal and cohort, for six positions, distance and azimuth; cue engaged,
   pre-cue lick-free and cue hit-trial windows; photometry, lick-regressed photometry and licks alone).
4. `daily_photometry_report.py decks --animals PS135 PS136 PS137`: one deck per animal
   (`photometry_<animal>_sessions.pptx`: that animal's experiment notes plus rig-wide ones, signal QC,
   camera QC, per-session figures and its per-day decoding tables) and one cross-animal deck
   (`photometry_cohort_analysis.pptx`: all notes, QC table, cross-session traces, decoding summaries
   and tables, confusion matrices, per-day findings and figures, stability/bleaching). This replaced
   the single `photometry_PS135-137_per_session.pptx` (471 slides by 2026-12-22), following the
   widefield layout. The old single-deck `deck` command still works.

`helpers/rerun_all_20261223.ps1` reruns every December session after the 0.1.4–0.1.7 analysis
changes (glitch filter, despiking, cue-time positions when the strobe fails, sync window and
log trial starts), then rebuilds the 12/23 summary, confusion matrices and split decks.

QC scripts in `scripts/qc/` (the H5 is the ground truth; logs are only cross-checks):

- `behavior_log_vs_h5.py <h5 stem>:<log folder> ...`: aligns a behavior-GUI log to its H5 by the
  sync pulses and reports unmatched cues and position agreement.
- `trial_starts_from_log.py <h5 stem>:<log folder> ...`: for sessions whose position strobe failed,
  writes `<stem>_trial_starts_from_log.csv` in the session folder (log trial starts and spout-arrival
  times on the H5 clock). `extract_events` picks it up automatically. Run it before the session
  analysis once the day's logs are on the server.
- `helpers/burst_check.py`: counts electrical spikes and bursts per detector channel.
- `helpers/spike_count.py <h5 stem> ...`: quick per-channel count of the raw single-sample spikes
  that despiking replaces (clean sessions about 5–30 per channel).

Daily camera QC (run before archiving; files are moved into `C:\camera\<YYYYMMDD>\<animal>\` first):

- `helpers/cam_dropcheck_multi.py <out dir> <YYYYMMDD> ...`: dropped frames, frame interval, fps and
  sync-pulse count per camera from the frame CSVs; writes `dropped_frames_summary_<date>.txt`, which is
  copied to `Behavior_cameras\photometry\<date>\` (suffix `_<animal>` if one exists for that date).
- `helpers/avi_check.py <folder>`: AVI integrity without OpenCV (RIFF chunks must tile the file;
  frame counts vs the CSV).

## Position labels (2026-12-08)

Outputs these scripts produced before 2026-12-08 used position labels read
before the strobe (wrong on about 16 % of trials in sessions with a recorded
strobe). The scripts themselves are unchanged; the fix is in
`analysis/events.py`. Regeneration drivers and what was redone:
`regen_fixed_labels_20261208/README.md`.
