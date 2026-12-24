"""Daily photometry report: `session`, `decks` and `deck` subcommands.

Thin wrapper: the code is labjack_photometry_gui.reporting.session_report (and .decks).
Day-to-day, `photometry analyze` / `photometry summary` run these steps for you.

  python scripts/reporting/daily_photometry_report.py session <h5> [--power-note "..."]
  python scripts/reporting/daily_photometry_report.py decks [--animals PS135 PS136 PS137]
"""
from labjack_photometry_gui.reporting.session_report import *
from labjack_photometry_gui.reporting.session_report import main

if __name__ == "__main__":
    raise SystemExit(main())