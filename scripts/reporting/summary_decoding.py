"""Cross-session summary of spout-position decoding, raw vs lick-regressed.

Thin wrapper: the code is labjack_photometry_gui.reporting.summary_decoding.

  python scripts/reporting/summary_decoding.py --animals PS135 PS136 PS137 --output <dir> --tag <YYYYMMDD>
"""
from labjack_photometry_gui.reporting.summary_decoding import main

if __name__ == "__main__":
    raise SystemExit(main())