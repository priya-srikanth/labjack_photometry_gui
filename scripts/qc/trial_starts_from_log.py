"""Trial starts from the behavior log, on the H5 clock (for sessions whose strobe failed).

usage: trial_starts_from_log.py <h5 stem>:<log folder> [...]
Writes <session dir>/<stem>_trial_starts_from_log.csv. Same as `photometry trial-starts`;
code: labjack_photometry_gui.analysis.behavior_log.
"""
import sys

from labjack_photometry_gui.analysis.behavior_log import parse_pairs, trial_starts_from_log

if __name__ == "__main__":
    for stem, log in parse_pairs(sys.argv[1:]):
        trial_starts_from_log(stem, log)