"""Run the standardized per-session reporting (scripts/reporting/analyze_ps113_20260915.py)
unchanged on new recordings by overriding its module-level session settings."""
import importlib.util
import sys
from pathlib import Path

REPO = Path(r"C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui")
spec = importlib.util.spec_from_file_location(
    "std_report", REPO / "scripts" / "reporting" / "analyze_ps113_20260915.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

power_note = sys.argv[1]
for src in map(Path, sys.argv[2:]):
    subject, date = src.stem.split("_")[0], src.stem.split("_")[1]
    mod.SOURCE = src
    mod.SUBJECT = subject
    mod.SESSION_DAY = f"{int(date[4:6])}/{int(date[6:8])}"
    mod.OUTPUT_STEM = src.stem
    mod.POWER_NOTE = power_note
    mod.OUTPUT = Path(r"N:\MICROSCOPE\Priya\Photometry\sessions") / subject / date / src.stem
    print(f"=== {src.name} -> {mod.OUTPUT}", flush=True)
    mod.main()
