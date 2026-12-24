"""Cross-check behavior-GUI logs against the H5 (the H5 is the ground truth).

usage: behavior_log_vs_h5.py <h5 stem>:<log folder name> [...]
  e.g. PS137_20261222_173617:PS137_20261222_173628
Same as `photometry check-logs`; code: labjack_photometry_gui.analysis.behavior_log.
"""
import sys

from labjack_photometry_gui.analysis.behavior_log import compare_log_to_h5, parse_pairs

if __name__ == "__main__":
    for stem, log in parse_pairs(sys.argv[1:]):
        compare_log_to_h5(stem, log)