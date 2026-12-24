"""AVI integrity without OpenCV.  usage: avi_check.py <folder>

Thin wrapper around labjack_photometry_gui.analysis.camera_qc.avi_check (same as `photometry avi-check`).
"""
import sys

from labjack_photometry_gui.analysis.camera_qc import avi_check_folder, avi_check_line

if __name__ == "__main__":
    for row in avi_check_folder(sys.argv[1]):
        print(avi_check_line(row))