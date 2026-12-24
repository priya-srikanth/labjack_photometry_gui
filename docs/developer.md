# Developer guide: analysis and daily workflow code

For day-to-day use see "Daily use" in the top-level `README.md`. This page is for changing the code.

## Principles

1. **One source for every setting.** Folders, animals, channel names, carriers, event filters
   and signal-processing parameters live in `src/labjack_photometry_gui/analysis/config.py`
   (dataclass defaults) and are overridden by the one settings file `config/analysis.yaml`.
   Code reads them with `settings()`; it never re-types a value. Changing the file changes
   every command and script.
2. **Logic lives in the package, scripts are wrappers.** Anything reused or run daily is a
   function in `labjack_photometry_gui` with a test where practical. Files in `scripts/` only
   parse arguments and call the package.
3. **The H5 is the ground truth.** Events come from `analysis.events.extract_events`; nothing
   else re-parses the digital lines for analysis (the behavior-log cross-check in
   `analysis/behavior_log.py` reads raw edges on purpose; see its docstring).
4. **One-offs go to `scripts/archive/`** with a line in `scripts/archive/INDEX.md`. They are
   kept unchanged as the record of past results.

## Layout

```
config/analysis.yaml            the settings file (paths, animals, rig, event filters, DSP)
src/labjack_photometry_gui/
  app.py, hardware/, ...        acquisition GUI (independent of everything below)
  cli.py                        the `photometry` command (archive, analyze, summary, ...)
  analysis/                     reusable, tested building blocks
    config.py                   settings: dataclasses + settings() loader
    session.py                  read an H5 (PhotometrySession)
    events.py                   digital lines -> events, trials, positions (+ glitch/sync rules)
    demodulate.py, pipeline.py  despiking, demodulation, cached canonical traces
    quality.py                  channel QC, raw spike counts
    camera_qc.py                dropped frames, AVI integrity
    archive.py                  copy -> verify (size + SHA-256) -> delete; verify logs
    behavior_log.py             behavior log on the H5 clock: cross-check, trial starts
    behavior.py, align.py, response.py, pooling.py, geometry.py, ...  (unchanged)
    *_cli.py                    older single-purpose commands (photometry-align, -pool, ...)
  reporting/                    the PS135+ daily reports (rig-specific orchestration)
    standard_figures.py         standardized per-session figures + <stem>_metrics.json
    session_report.py           signal QC, position overlays; daily_photometry_report CLI
    decks.py                    per-animal, cohort and single decks
    position_decoding.py        decoder, block CV, permutation null, feature binning
    lick_regressed.py           decoding before/after lick regression (standard + extra windows)
    summary_traces.py, summary_decoding.py, summary_confusion.py, findings.py
    daily.py                    the daily steps chained (used by `photometry analyze/summary`)
scripts/
  reporting/*.py, reporting/helpers/*.py, qc/*.py   thin wrappers (original command lines)
  archive/                      one-off and historical scripts, unchanged (INDEX.md)
tests/                          pytest; archive safety and settings have their own tests
*.bat (repo root)               double-click wrappers around `photometry`
```

## Commands

`photometry <command>` (installed by `pip install -e .[analysis]`), or without reinstalling:
`.venv\Scripts\python.exe -m labjack_photometry_gui.cli <command>` (also
`python -m labjack_photometry_gui.analysis <command>`). `photometry --help` lists them all;
each has its own `--help`.

| Command | What it runs | Replaces |
| --- | --- | --- |
| `archive <animal> [--date] [--dry-run]` | `analysis.archive.archive_h5` + `archive_cameras` | the ad hoc robocopy / Get-FileHash / camera QC steps |
| `analyze <animal\|stem\|h5\|all> [--date] [--power-note]` | `reporting.daily.analyze` | `daily_photometry_report.py session`, `decode_lick_regressed.py` (x2), `write_findings.py`, `spike_count.py` |
| `daily <animal>` | archive, then analyze | |
| `summary [--date] [--animals] [--no-decks]` | `reporting.daily.summary` | `summary_position_traces.py`, `summary_decoding.py`, `summary_confusion.py`, `daily_photometry_report.py decks` |
| `decks [--animals]` | `reporting.decks.build_split_decks` | `daily_photometry_report.py decks` |
| `check-logs STEM:LOG ...` | `analysis.behavior_log.compare_log_to_h5` | `scripts/qc/behavior_log_vs_h5.py` |
| `trial-starts STEM:LOG ...` | `analysis.behavior_log.trial_starts_from_log` | `scripts/qc/trial_starts_from_log.py` |
| `spikes <target>` | `analysis.quality.raw_spike_counts` | `helpers/spike_count.py` |
| `camera-qc <date>` / `avi-check <folder>` | `analysis.camera_qc.dropcheck` / `avi_check` | `helpers/cam_dropcheck_multi.py` / `helpers/avi_check.py` |
| `note --who X "text"` | appends to `experiment_notes.md` (newest first) | editing the file by hand |
| `settings` | prints the settings in effect and their file | |

The original scripts still work with the same arguments (they now call the package):
`scripts/reporting/daily_photometry_report.py {session,deck,decks}`,
`decode_lick_regressed.py <h5> --output <dir> [--extra] [--from-min]`, `decode_spout_position.py`,
`summary_position_traces.py`, `summary_decoding.py [--root]`, `summary_confusion.py [--decoding-root]`,
`helpers/write_findings.py <date> [--root]`, `helpers/cam_dropcheck_multi.py`, `helpers/avi_check.py`,
`helpers/spike_count.py`, `helpers/burst_check.py` (= `scripts/qc/burst_check.py`),
`scripts/qc/behavior_log_vs_h5.py`, `scripts/qc/trial_starts_from_log.py`.

## Settings

* `config/analysis.yaml` is read on first use (`settings()` caches it per file).
* `PHOTOMETRY_SETTINGS=<file>` (or `photometry --settings <file>`) uses another file, e.g. one
  whose `output:` folders point at a scratch directory, to test changes without touching the
  server. Every output folder derives from `output.photometry_root` / `camera_root`.
* Unknown or misspelt keys stop with an error listing the known keys.
* Event filter constants (`events.MIN_PULSE_S`, `SYNC_GAP_S`, `EDGE_GUARD_S`,
  `STROBE_SETTLE_S`) are module constants initialised from the settings, so tests can still
  override them temporarily.
* The demodulation cache key uses only the `demodulation` section, so adding other settings
  does not invalidate cached envelopes.
* Adding a setting: add a field (with a comment) to the right dataclass in `config.py`, add it
  with a comment to `config/analysis.yaml`, read it with `settings().<section>.<name>`.

## Archive safety (analysis/archive.py)

Never relax these; `tests/test_archive.py` checks them:

* refuse to start unless the server folder exists;
* a local file is deleted only if the server copy has the same size and SHA-256;
  mismatches and copy errors keep the local file;
* every file is logged (`name, size, SHA-256, MATCH/MISMATCH, time`) in
  `data/verify_h5_<date>.tsv` or `<camera_root>/<date>/verify_cam_<date>_<animal>.tsv` on
  the server and in `output.local_records_dir`;
* H5 files written in the last 3 minutes are skipped (the GUI may still be recording);
* `--dry-run` changes nothing.

Copies use `robocopy` (restartable, 3 retries) when available, else `shutil.copy2`.
Camera files are matched to the animal by their start time (the recording closest to the
animal's H5 start, within 15 min); `--stamp` chooses one explicitly.

## Daily outputs (server, under `output.photometry_root`)

* `data/<stem>.h5`, `data/verify_h5_<date>.tsv`
* `sessions/<animal>/<date>/<stem>/`: standardized figures, `<stem>_metrics.json`,
  `<stem>_qc.png`, `<stem>_signal_qc.json`, position overlays, `<stem>_session_info.json`,
  optional `<stem>_trial_starts_from_log.csv`, `derived_cache_200Hz/`
* `decoding/<date>/lick_regressed/`: `lick_regressed_decoding.json`, `predictions/<stem>.json`,
  figures, `findings.txt`
* `summary/<date>/`: position traces, decoding summary, confusion matrices
* `photometry_<animal>_sessions.pptx`, `photometry_cohort_analysis.pptx`, `experiment_notes.md`
* cameras: `output.camera_root/<date>/<animal>/`, plus `dropped_frames_summary_<date>[_<animal>].{txt,csv}`
  and `verify_cam_<date>_<animal>.tsv` in the date folder.

## Decoding details

Tasks: near/far, left/right, azimuth (3-way L/C/R, 2026-12-23) and six positions. Standard
windows: cue 0-1.2 s and first lick -0.2-1.0 s (hit trials) and the cue engaged window;
`--extra` adds cue 0-3 s (hit and engaged) and the pre-cue -2-0 s lick-free window. Per-trial
cross-validated predictions go to `predictions/<stem>.json` for the confusion matrices.
Fixed seeds (`seed=7` for the lick-regressed permutations; fold assignment seed 0), so reruns
reproduce the same numbers. Sessions below `cohort.decode_min_mb` are not decoded (too few
blocks); `cohort.decode_from_min` lists sessions decoded only from a given minute.

## Checks before committing

```powershell
$env:PYTHONPATH = "$PWD\src"   # only needed when testing a second checkout
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests scripts\reporting scripts\qc
```

Before changing anything that affects numbers, rerun one or two sessions into a scratch
folder (`photometry --settings scratch.yaml analyze <h5>`) and compare the JSON outputs with
the server's; see "Minimum validation before changing the pipeline" in
`docs/analysis_decisions.md`.

## September 2026 scripts

The PS111/PS113 September report drivers are in `scripts/archive/2026-09_reporting/`; the
canonical September decks and rationale are described in `docs/analysis_decisions.md`,
`docs/findings_index.md` and the dated session notes. Outputs these scripts produced before
2026-12-08 used position labels read before the strobe; see
`scripts/archive/regen_fixed_labels_20261208/README.md`.
