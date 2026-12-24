r"""Count raw single-sample detector spikes per channel.  usage: spike_count.py <h5 stem> [...]

Same as `photometry spikes <stem>`; code: labjack_photometry_gui.analysis.quality.raw_spike_counts.
Reads <photometry_root>\data\<stem>.h5. A clean session has roughly 5-30 per channel; hundreds
or more mean electrical pickup (docs/analysis_decisions.md, "Left-detector electrical spikes").
"""
import sys

from labjack_photometry_gui.analysis.config import settings
from labjack_photometry_gui.analysis.quality import raw_spike_counts
from labjack_photometry_gui.analysis.session import PhotometrySession

if __name__ == "__main__":
    for stem in sys.argv[1:]:
        with PhotometrySession(settings().output.data_dir / f"{stem}.h5") as session:
            counts = raw_spike_counts(session)
        print(stem, " | ".join(f"{ch[:5]} {n}" for ch, n in counts.items()))