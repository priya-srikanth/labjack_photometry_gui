"""Cross-session summary traces by spout position (one figure per sensor).

Thin wrapper: the code is labjack_photometry_gui.reporting.summary_traces.

  python scripts/reporting/summary_position_traces.py <h5 ...> --output <dir> --tag <YYYYMMDD>
"""
from labjack_photometry_gui.reporting.summary_traces import main

if __name__ == "__main__":
    raise SystemExit(main())