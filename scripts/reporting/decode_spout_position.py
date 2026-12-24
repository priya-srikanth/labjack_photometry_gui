"""Spout-position decoder (classifier, block CV, permutation null, feature binning).

Thin wrapper: the code is labjack_photometry_gui.reporting.position_decoding. Archived
investigation scripts load this file to reach those functions; they still can.

  python scripts/reporting/decode_spout_position.py <h5> [...] --output <dir> [--perms 200] [--tag T]
"""
from labjack_photometry_gui.reporting.position_decoding import *
from labjack_photometry_gui.reporting.position_decoding import _clf, _folds, main  # noqa: F401

if __name__ == "__main__":
    raise SystemExit(main())