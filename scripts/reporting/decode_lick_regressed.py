"""Spout-position decoding before/after lick regression.

Thin wrapper: the code is labjack_photometry_gui.reporting.lick_regressed.

  python scripts/reporting/decode_lick_regressed.py <h5> --output <dir> [--extra] [--from-min M]
"""
from labjack_photometry_gui.reporting.lick_regressed import *
from labjack_photometry_gui.reporting.lick_regressed import main

if __name__ == "__main__":
    raise SystemExit(main())