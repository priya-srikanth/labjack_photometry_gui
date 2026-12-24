"""Write decoding/<date>/lick_regressed/findings.txt.  usage: write_findings.py <YYYYMMDD> [...] [--root DIR]

Thin wrapper: the code is labjack_photometry_gui.reporting.findings.
"""
from labjack_photometry_gui.reporting.findings import main

if __name__ == "__main__":
    raise SystemExit(main())