r"""Dropped-frame QC for every C:\camera\<date>\<animal> folder (one summary per date).

usage: cam_dropcheck_multi.py <out_dir> <date> [<date> ...]
Thin wrapper around labjack_photometry_gui.analysis.camera_qc.dropcheck; `photometry archive`
runs the same QC per animal. Camera folder: output.local_camera_dir in the settings file.
"""
import sys
from pathlib import Path

from labjack_photometry_gui.analysis.camera_qc import dropcheck, dropcheck_summary_line
from labjack_photometry_gui.analysis.config import settings

if __name__ == "__main__":
    root = Path(settings().output.local_camera_dir)
    out_dir = Path(sys.argv[1])
    for date in sys.argv[2:]:
        folders = [(d.name, d) for d in sorted((root / date).iterdir())]
        rows, _, _ = dropcheck(folders, date, out_dir)
        print(dropcheck_summary_line(date, rows))