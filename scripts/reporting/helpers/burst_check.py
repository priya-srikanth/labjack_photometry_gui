"""Noise-burst check per detector channel.  usage: burst_check.py H5 OUTDIR [--detect-only]

Same script as scripts/qc/burst_check.py (the one copy of the code); kept here so the
documented helpers path still works.
"""
import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[2] / "qc" / "burst_check.py"), run_name="__main__")