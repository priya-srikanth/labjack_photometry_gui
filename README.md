# LabJack Photometry GUI

Python GUI for two-color, bilateral fiber photometry with a LabJack T7.

The app can:

- Generate two LabJack DAC sine carriers for LED-driver modulation.
- Record detector amplifier, DAC monitor, lick, and behavior TTL channels.
- Save streaming data to HDF5 while showing WaveSurfer-style live strip charts.
- Save/load editable rig configs, channel maps, display order, and output settings.
- Run in mock mode without hardware.

## Daily Use

Everything below runs on the rig computer from this folder. Each step has a file you can
double-click (in this folder) and a command you can type. To type commands, double-click
`photometry_prompt.bat`; it opens a window where `photometry ...` works. Every command
explains itself with `--help`, e.g. `photometry archive --help`.

**1. Record.** Double-click `launch_photometry_gui.bat` (see "Using The GUI" below).

**2. Archive each animal after its session** (`archive_recordings.bat`, or `photometry archive PS137`).
Copies the animal's H5 from `C:\Users\SabatiniLab\data` to the server, moves its camera files
from `C:\camera` into `C:\camera\<date>\<animal>`, checks them for dropped frames and broken AVI
files, and copies them to the server. Every file is checked after copying (same size and same
SHA-256 checksum); only then is the local copy deleted. A file that does not match is kept and
reported. If the N: drive is not connected, nothing happens. Add `--dry-run` to see what it
would do without changing anything (the .bat file always shows this first and asks).

**3. Analyse each animal** (`analyze_session.bat`, or `photometry analyze PS137`).
Session figures and signal QC, a count of electrical spikes, spout-position decoding and the
day's findings. About 15-25 minutes per animal. Add a note about laser power or gain with
`--power-note "470 ~50 uW, gain 10"`; it is shown in the decks. To redo every session after an
analysis change: `photometry analyze all` (many hours; keeps each session's power note).

**4. End of the day** (`daily_summary.bat`, or `photometry summary`).
Cross-session summary figures, decoding summaries and confusion matrices, then one PowerPoint
deck per animal (`photometry_PS137_sessions.pptx`) and the cohort deck
(`photometry_cohort_analysis.pptx`).

(`photometry daily PS137` does steps 2 and 3 in one go.)

**Where the results are** (`N:\MICROSCOPE\Priya\Photometry`):

| Folder or file | Contents |
| --- | --- |
| `data\` | the H5 recordings and the copy-check logs `verify_h5_<date>.tsv` |
| `sessions\<animal>\<date>\<recording>\` | per-session figures and QC numbers |
| `decoding\<date>\lick_regressed\` | decoding results and `findings.txt` |
| `summary\<date>\` | cross-session figures and confusion matrices |
| `photometry_<animal>_sessions.pptx`, `photometry_cohort_analysis.pptx` | the decks |
| `experiment_notes.md` | the experiment notes shown in the decks |
| `N:\MICROSCOPE\Priya\Behavior_cameras\photometry\<date>\<animal>\` | camera videos, plus the day's dropped-frame summary and copy-check logs |

**Add an experiment note** (something that happened to an animal, the rig or a recording):

```
photometry note --who PS137 "Lick detector unplugged for 2 min at minute 40"
```

Use `--who rig` or `--who analysis` for notes that apply to everyone; `--date 20261223` for an
earlier day. Notes appear in the decks the next time they are built. (You can also edit
`experiment_notes.md` directly; one line per entry, newest first.)

**Behavior logs and the position strobe.** To cross-check a behavior log against its H5:
`photometry check-logs PS137_20261222_173617:PS137_20261222_173628` (recording name, then log
folder name). If the strobe failed, run `photometry trial-starts <recording>:<log folder>`
before `analyze`.

**Change a setting** (a server folder, the list of animals, the default power note, an event
filter...): open `config\analysis.yaml` in a text editor (e.g. Notepad), change the value, save.
Every command uses the new value from then on. `photometry settings` shows what is in effect.
The comments in the file say what each setting does; the event filters and signal-processing
settings change results, so read `docs/analysis_decisions.md` before changing those.

If something goes wrong, the command prints what happened and stops; nothing is deleted unless
its server copy was verified. Code details for developers: [docs/developer.md](docs/developer.md).

## Current Rig Defaults

The committed startup config is `config/default_gui_config.json`. It loads automatically on launch.

| Setting | Default |
| --- | --- |
| Backend | `LabJack T7` |
| Connection | `USB` |
| Sample rate | `5000 Hz` |
| AIN settle | `50 us` |
| Stream out | `Trailing` |
| 470 nm carrier | `211 Hz`, `2.5 V` offset, `1.0 V` amplitude |
| 565 nm carrier | `331 Hz`, `2.5 V` offset, `1.0 V` amplitude |

USB is the acquisition connection for this rig. Ethernet was tested but is intentionally disabled in the GUI because bench tests showed intermittent artifacts and less reliable first-attempt recognition than USB.

## Install On A New Windows Machine

1. Install Python 3.11 or newer.
2. Install LabJack's native LJM software.
3. Clone this repo.
4. Open PowerShell in the repo folder.
5. Run:

```powershell
.\scripts\setup_windows.ps1
```

For development tools:

```powershell
.\scripts\setup_windows.ps1 -Dev
```

Mock/demo mode without LabJack Python packages:

```powershell
.\scripts\setup_windows.ps1 -NoHardware
```

More detail: [docs/setup.md](docs/setup.md).

## Run

```powershell
.\scripts\run_gui.ps1
```

or:

```powershell
.\.venv\Scripts\photometry-gui.exe
```

To update an existing checkout:

```powershell
git pull
.\scripts\setup_windows.ps1
.\scripts\run_gui.ps1
```

Close any already-running GUI before testing code changes.

## Using The GUI

The **Start/Stop** button starts and stops an acquisition. Whether it is saved is set by
**Save HDF5** at the moment you press Start.

- **Record mode** (Save HDF5 checked): data are written to `<prefix>_<timestamp>.h5` in the
  output folder. The LED controls and the Save HDF5 box are greyed out until Stop, so the
  recording always matches the LED settings saved in the file.
- **Play mode** (Save HDF5 unchecked; the GUI asks you to confirm): nothing is saved. You
  can turn each LED on or off and change its offset and amplitude while it runs. Each change
  restarts the LabJack stream on the same connection with the new settings (about a 1 s gap,
  LEDs blink off briefly). Typed values apply when you press Enter or leave the box; arrow
  clicks apply immediately. Name, output channel and carrier frequency still apply at the
  next Start.
- To switch between play and record mode, press Stop, change Save HDF5, press Start.

Safety and display:

- The Start/Stop button responds to the mouse only (it never takes keyboard focus), so
  typing while the GUI window is focused cannot stop or restart a recording.
- Stopping a running acquisition asks for confirmation; Cancel is the default.
- The line at the top right shows the state: red `● RECORDING to <file> | m:ss min | N
  samples` while saving, `● RUNNING (not saving)` in play mode, and grey `Not recording
  (last: <file>, m:ss min)` after Stop.
- Clicking or tabbing into an LED offset/amplitude box selects the whole number, so typing
  `1.8` replaces the value.

See [CHANGELOG.md](CHANGELOG.md) for version history.

## Startup Configs

On launch, the GUI loads the first existing config in this order:

1. `config/default_gui_config.json`
2. `data/default_gui_config.json`
3. `data/labjack_photometry_config.json`

To override this for one launch, set `LABJACK_PHOTOMETRY_CONFIG` to a JSON config path before running the GUI.

Config loading intentionally does not overwrite the current session prefix. Each recording uses:

```text
<prefix>_YYYYMMDD_HHMMSS.h5
```

## Current Channel Map

Full CB37/DB37 pinout: [docs/labjack_cb37_pinout.md](docs/labjack_cb37_pinout.md).

For empirical carrier validation and the September 2026 routing discoveries,
see [docs/empirical_carrier_qc.md](docs/empirical_carrier_qc.md). Run
`scripts/infer_carriers.py` on each test recording before assigning detector
channels to modulation frequencies.

| Signal | LabJack channel |
| --- | --- |
| Left green detector | `AIN0` |
| Right green detector | `AIN1` |
| DAC0 monitor | `AIN2` |
| DAC1 monitor | `AIN3` |
| Left red detector | `AIN4` |
| Right red detector | `AIN5` |
| Lick analog board | `AIN6` disabled by default |
| Sync | `FIO0` |
| Position bit 0 | `FIO1` |
| Position bit 1 | `FIO2` |
| Position bit 2 | `FIO3` |
| Lick detector digital output | `FIO4` |
| Cue | `FIO5` |
| Reward | `FIO6` |
| Trial stop | `FIO7` |
| Position strobe | `MIO0` optional, disabled by default |

The current photometry config uses the lick detector board output on `FIO4` as a digital lick line named `Lick_detector`; on this rig it is active-low, so licks appear as brief low pulses. Analog lick on `AIN6` is disabled by default. If position strobe is needed in the LabJack file, wire the Teensy position-strobe output on Teensy pin `20` to CB37-accessible `MIO0` and enable that row.

## Bench Notes

- Power on the Doric detector amplifier boxes before recording. Unpowered amplifier outputs can float and mimic channel bleed-through.
- Keep LED drivers in modulation mode only when the GUI is commanding safe voltages.
- On stop/disconnect, the GUI writes `0 V` to `DAC0` and `DAC1`.
- Use `0 Hz` carrier frequency to hold a static DAC offset for wiring checks.
- Use `Trailing` stream-out for normal nonzero DAC carriers.
- Leave `Stream debug` off for long recordings; enable it only for LabJack stream troubleshooting.
- Analog lick on `AIN6` is disabled by default because it can contaminate detector channels on this rig. Use the lick detector board output on `FIO4` instead.
- Keep carrier amplitude at or below `1.5 V` on a `2.5 V` offset. At `2.0 V` the DAC command flat-tops near `4.5 V` and generates harmonics.
- Choose carriers away from 60 Hz harmonics. A lock-in at `f` converts a line at `f + d` into an envelope ripple at `d`, so a `231 Hz` carrier turns 60 Hz x 4 = `240 Hz` mains pickup into a 9 Hz oscillation sitting on top of the signal. `211 Hz` or `271 Hz` keep the beat outside a 4 Hz signal band.
- Check detector gain before recording. A 565 channel run at gain 100 saturated at ~5.94 V for 81% of a session while still reporting a plausible carrier.

## Recording Files

HDF5 recordings include:

- `analog`: float32 analog samples
- `digital`: uint8 digital state samples
- `time_seconds`
- channel names
- rig config JSON
- runtime metadata, including actual LabJack connection, app version, and git commit

Files are appended and flushed periodically, so a crash should usually leave a readable file up to the last flush. A typical `5000 Hz`, `7 analog + 8 digital`, 80-minute session is roughly on the order of 1 GB.

Quick recording checks:

```powershell
.\.venv\Scripts\photometry-h5-check.exe data\your_file.h5
.\.venv\Scripts\photometry-demod-check.exe data\your_file.h5
```

## Offline Analysis

The reusable acquisition and analysis package lives under `src`. The daily
PS135+ reports are the `labjack_photometry_gui.reporting` package, run by the
`photometry` command ("Daily Use" above; code layout in
[docs/developer.md](docs/developer.md)). The September 2026 report scripts are
kept in `scripts/archive/2026-09_reporting`; see
`docs/findings_index.md`, `docs/analysis_decisions.md`, and the dated session
notes for findings, inclusion rules, event definitions, time windows, and
position recoding.

`src/labjack_photometry_gui/analysis/` reads recorded HDF5 files back. Install
its extras with `pip install -e .[analysis]` (matplotlib, pandas, scipy).

| Module | Purpose |
| --- | --- |
| `session` | Read-only session access. Opens with `locking=False`, so a file the GUI still holds open can be inspected mid-recording. |
| `carrier_qc` | Carrier amplitude, SNR, modulation depth and rail-pinning for every input at every carrier. |
| `timecourse` | The same measurements in consecutive short windows, so mid-session changes appear as steps. |
| `demodulate` | Spectrogram demodulation matching the `nta` pipeline, quadrature lock-in, oscillation removal, rolling z-score, dF/F. |
| `events` | Digital lines to event times, trials and spout positions. |
| `behavior` | Widefield-compatible cue/strobe pairing, trial scoring, ENL counts, and per-position lick data. |
| `sync` | Irregular heartbeat matching and affine Blackfly-camera to LabJack clock alignment. |
| `align` | Event-aligned matrices. |
| `response` | Event-aligned dF/F and peak magnitude. dF/F for comparing conditions, z-scores for detection. |
| `quality` | Build a channel's trace whether or not it was modulated, and decide on quality grounds alone whether it is usable. |
| `pooling` | Combine sessions and animals, averaging per session before across sessions. |
| `summary` | Compare one event-aligned response across excitation conditions, mixing modulated and constant-illumination recordings. |
| `plots` | Event-aligned, carrier time-course and pooled-grid figures. |
| `config` | All settings: one YAML file (`config/analysis.yaml`) for folders, animals, rig channels, event filters, demodulation, normalization, alignment and behavior; read with `settings()`. |
| `archive` | Copy recordings to the server, verify size + SHA-256, then delete local copies. |
| `behavior_log` | Behavior logs on the H5 clock: cross-check and trial starts. |
| `camera_qc` | Dropped frames and AVI integrity for the behavior cameras. |
| `pipeline` | Canonical cached preprocessing plus source and software provenance. |

```powershell
.\.venv\Scripts\photometry-carrier-qc.exe C:\data\session.h5
.\.venv\Scripts\photometry-align.exe C:\data\session.h5 --carrier 231 --channels L_565_detect R_565_detect
.\.venv\Scripts\photometry-pool.exe "C:\data\PS1*.h5" --output pooled.png
.\.venv\Scripts\photometry-summary.exe --condition "565 nm 231 Hz=C:\data\sess.h5@231" --dark C:\data\dark.h5 --output summary.png
.\.venv\Scripts\photometry-behavior.exe C:\data\session.h5 --output-dir behavior_figures
.\.venv\Scripts\photometry-camera-qc.exe C:\camera --date 20260921 --animal PS113 --output-dir daily_qc
.\.venv\Scripts\photometry-daily.exe --date 20260921 --animal PS113 --h5 C:\data\session.h5 --camera-root C:\camera --output-dir daily_qc --server-root N:\
.\.venv\Scripts\photometry-batch.exe C:\data\PS111_*.h5 --config config\analysis.yaml
.\.venv\Scripts\photometry-deck.exe photometry --config config\analysis.yaml
.\.venv\Scripts\photometry-deck.exe behavior --config config\analysis.yaml
```

The canonical batch path uses NTA-compatible Hamming-window spectrogram
demodulation at 50 Hz. It demodulates each detector/carrier pair once and
caches the envelope using a fingerprint of the source file and demodulation
configuration. Every event alignment then reuses that envelope.

Normalization names are scientifically explicit:

- `rolling_f`: the NTA `deltaF` transform (detrend, rolling min-max scale,
  rolling-median subtraction). This is the default comparison with prior NTA
  work, but it is not a conventional ratio.
- `rolling_dff`: conventional `(F-F0)/F0`, using a rolling percentile as F0.
- `zscore`: rolling z-score of the demodulated envelope for plotting.

Every batch session writes `analysis_manifest.json` with the input SHA-256,
input timestamps, complete config, code commit, package versions, and outputs.
The default destinations follow the widefield session hierarchy under
`N:\MICROSCOPE\Priya\Photometry` and
`N:\MICROSCOPE\Priya\Behavior_logs\GB219`.

`photometry-behavior` mirrors the widefield DAQ behavior rules. Each cue is
paired to the most recent position strobe, response windows stop at the next
cue, and pre-cue timer-reset licks are counted in `[position strobe, cue)`.
Violations are separately counted only inside the required final lick-free
window (2 s by default). It writes a trial
CSV plus a six-position lick raster. The current photometry TTL set has no
separate `trial_start` line, so position strobe is explicitly used as its
trial-start proxy.

`photometry-summary` takes repeatable `--condition LABEL=PATH[@CARRIER]`
arguments; omit `@CARRIER` for constant illumination. Pass `--dark` so the
amplifier offsets that unmodulated dF/F needs are measured rather than assumed.

Run carrier QC before interpreting any demodulated trace. Conventions and the
mistakes that motivated them: [docs/analysis_decisions.md](docs/analysis_decisions.md).

## Useful Docs

- [Setup on a new computer](docs/setup.md)
- [LabJack T7 + CB37 pinout](docs/labjack_cb37_pinout.md)
- [Design notes](docs/design.md)
- [Empirical carrier QC and routing](docs/empirical_carrier_qc.md)
- [Analysis decisions and pitfalls](docs/analysis_decisions.md)
- [Developer guide: analysis code, commands, settings](docs/developer.md)
- [Archived one-off scripts](scripts/archive/INDEX.md)
- [Session notes, 8 Sept 2026](docs/session_notes_20260908.md)
- [Rig commissioning notes, 11 Sept 2026](docs/session_notes_20260911.md)

## Development

- GUI: PySide6
- Plotting: pyqtgraph
- Package metadata: `pyproject.toml`
- Hardware abstraction: `src/labjack_photometry_gui/hardware/base.py`
- LabJack backend: `src/labjack_photometry_gui/hardware/labjack_t7.py`
- Mock backend: `src/labjack_photometry_gui/hardware/mock.py`

Run lint:

```powershell
.\.venv\Scripts\python.exe -m ruff check src
```

Run tests:

```powershell
.\.venv\Scripts\python.exe -m pytest
```
