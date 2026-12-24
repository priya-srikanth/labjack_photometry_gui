"""Count raw single-sample detector spikes per channel (the samples despiking replaces).

usage: spike_count.py <h5 stem> [<h5 stem> ...]
Reads N:\\MICROSCOPE\\Priya\\Photometry\\data\\<stem>.h5 and prints, per detector input, how many
samples exceed the despike threshold (10 robust SD of the second difference; analysis 0.1.5).
A clean session has roughly 5-30 per channel; hundreds or more mean electrical pickup
(see docs/analysis_decisions.md, "Left-detector electrical spikes").
"""
import sys

from labjack_photometry_gui.analysis.demodulate import despike
from labjack_photometry_gui.analysis.session import PhotometrySession

DATA = r"N:\MICROSCOPE\Priya\Photometry\data"
CHANNELS = ("L_470_detect", "L_565_detect", "R_470_detect", "R_565_detect")

for stem in sys.argv[1:]:
    with PhotometrySession(rf"{DATA}\{stem}.h5") as session:
        counts = []
        for channel in CHANNELS:
            _, n = despike(session.analog(channel), 10.0)
            counts.append(f"{channel[:5]} {n}")
    print(stem, " | ".join(counts))
