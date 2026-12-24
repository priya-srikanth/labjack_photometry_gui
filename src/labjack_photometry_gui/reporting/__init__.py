"""Daily reporting for the PS135+ photometry cohort.

These modules hold the rig-specific orchestration that used to live only in
``scripts/reporting``: they decide which figures, decoders and decks are made
and where they go. Settings (folders, channels, carriers, animals) come from
:func:`labjack_photometry_gui.analysis.config.settings`; the signal processing
comes from :mod:`labjack_photometry_gui.analysis`.

``standard_figures``   standardized per-session figures and ``<stem>_metrics.json``
``session_report``     daily session report (signal QC, position overlays) + its CLI
``decks``              PowerPoint decks (per animal, cohort, or everything)
``position_decoding``  spout-position decoder: classifier, block CV, permutation null
``lick_regressed``     decoding before/after regressing lick-locked activity (daily)
``summary_traces``     cross-session position traces
``summary_decoding``   cross-session decoding summary
``summary_confusion``  confusion matrices per animal and cohort
``findings``           per-day findings text for the cohort deck
``daily``              the daily steps chained (used by the ``photometry`` command)

The scripts in ``scripts/reporting`` are thin wrappers around these modules and
keep their original command lines.
"""
