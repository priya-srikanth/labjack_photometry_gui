# scripts/

Day to day, use the `photometry` command or the `.bat` files in the repo root (README, "Daily use").
The scripts here keep their original command lines; the code they run is in the package.

| Folder | Contents |
| --- | --- |
| `reporting/` | daily report, decoding and summary scripts (thin wrappers around `labjack_photometry_gui.reporting`) |
| `reporting/helpers/` | `write_findings.py`, `cam_dropcheck_multi.py`, `avi_check.py`, `spike_count.py`, `burst_check.py` (wrappers) |
| `qc/` | `behavior_log_vs_h5.py`, `trial_starts_from_log.py` (wrappers), `burst_check.py` (noise-burst classifier) |
| `archive/` | one-off investigations and historical report drivers, unchanged; see `archive/INDEX.md` |
| `infer_carriers.py` | carrier/channel routing check for test recordings (docs/empirical_carrier_qc.md) |
| `setup_windows.ps1`, `run_gui.ps1` | install and launch the GUI |

Code layout, settings and conventions: `docs/developer.md`.
