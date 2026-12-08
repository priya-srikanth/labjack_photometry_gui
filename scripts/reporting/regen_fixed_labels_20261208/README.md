# Regeneration with corrected position labels (2026-12-08)

Scripts used on 2026-12-08 to redo every per-position output after the strobe fix
(`docs/analysis_decisions.md`, "Position strobe: read the bits after the edge"). They run on the Mac against the
MICROSCOPE share and write only into new folders.

| Script | Does | Output on the share |
|---|---|---|
| `regen_sessions.py` | runs `../analyze_ps113_20260915.py` unchanged on each session h5 | `Photometry/sessions_fixed_labels_20261208/` |
| `regen_position_overlay.py` | December position-overlay figures (rebuild; reproduces the old outputs exactly under the old label rule) | same |
| `regen_pooled.py` | runs `../cross_session_relative_pooling.py` and `../analyze_retraction_across_sessions.py` unchanged, paths remapped | `Photometry/pooled_fixed_labels_20261208/` |
| `update_decks.py` | corrected deck copies: swaps per-position pictures, flags slides that could not be regenerated | `Photometry/*_fixed_labels_20261208.pptx` |

Run with `PYTHONPATH=src:scripts/reporting:scripts/reporting/regen_fixed_labels_20261208`.
The corrected position decoder is `scripts/decoding/grant_decoder_position.py`.
