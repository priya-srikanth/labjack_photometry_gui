"""``python -m labjack_photometry_gui.analysis <command>``: same as the ``photometry`` command."""

from labjack_photometry_gui.cli import main

if __name__ == "__main__":
    raise SystemExit(main())