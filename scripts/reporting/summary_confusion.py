"""Decoder confusion matrices per animal and cohort.

Thin wrapper: the code is labjack_photometry_gui.reporting.summary_confusion.

  python scripts/reporting/summary_confusion.py --animals PS135 PS136 PS137 --output <dir> --tag <YYYYMMDD>
"""
from labjack_photometry_gui.reporting.summary_confusion import main

if __name__ == "__main__":
    raise SystemExit(main())