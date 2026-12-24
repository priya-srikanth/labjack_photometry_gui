# Archived scripts

One-off investigations, dated reruns and the September 2026 report drivers. They are kept
**unchanged** as the record of how past results were made; none of them is part of the daily
workflow (see the "Daily use" section of the top-level README and `docs/developer.md`).

Running one again may need edits: many hard-code `N:\...` paths or the main checkout path, and
several load `scripts/reporting/decode_spout_position.py` or `analyze_ps113_20260915.py` by a
path relative to their old location (`scripts/reporting/` or `scripts/reporting/helpers/`).
`scripts/reporting/decode_spout_position.py` still exists and still exposes the same functions
(it now forwards to `labjack_photometry_gui.reporting.position_decoding`). The standardized
per-session figures now live in `labjack_photometry_gui.reporting.standard_figures`;
`2026-09_reporting/analyze_ps113_20260915.py` is the original they were copied from.

Dates: first commit for tracked files, last modification for the rest.

## 2026-09_reporting/ (PS111/PS113 September reports; moved from scripts/reporting/)

Run the session scripts before `cross_session_relative_pooling.py`, then
`analyze_retraction_across_sessions.py`; `build_canonical_decks.mjs` assembled the two September
decks (Codex artifact-tool runtime). Rationale: `docs/analysis_decisions.md` and the dated session notes.

| Script | Date | Purpose |
| --- | --- | --- |
| `analyze_ps113_20260915.py` | 2026-09-17 | Standardized per-session figures and metrics; the September engine the other session scripts import. Copied to `reporting/standard_figures.py`. |
| `analyze_ps111_20260911_standardized.py` | 2026-09-17 | Standardized analysis for PS111 2026-09-11 (sets inputs, runs the 09-15 module). |
| `analyze_ps113_2_20260911.py` | 2026-09-17 | Same for PS113-2 2026-09-11. |
| `analyze_ps113_20260914.py` | 2026-09-17 | Same for PS113 2026-09-14. |
| `analyze_ps113_20260916.py` | 2026-09-17 | Same for PS113 2026-09-16. |
| `analyze_ps113_20260917.py` | 2026-09-17 | Same for PS113 2026-09-17. |
| `analyze_ps113_20260916_first20min.py` | 2026-09-17 | First 20 min vs full 9/16 PS113 470-nm session. |
| `analyze_retraction_across_sessions.py` | 2026-09-17 | Candidate 565-nm responses around spout retraction / trial stop. |
| `cross_session_relative_pooling.py` | 2026-09-17 | Cross-session, hemisphere-relative pooled comparison. |
| `build_canonical_decks.mjs` | 2026-09-17 | Assembled the two canonical September decks. |
| `analyze_565_no_lick_over_time.py` | 2026-09-18 | Longitudinal 565-nm cue response after licking stops. |
| `analyze_ps113_20260921_cue_states.py` | 2026-09-21 | Cue-evoked 565 responses by lick state, no-lick epoch and reward state. |

## regen_fixed_labels_20261208/ (moved from scripts/reporting/)

2026-12-08: regeneration of every per-position output after the position-strobe fix; see its README.

## 2026-12_investigations/ (PS135-PS137; moved from scripts/reporting/, scripts/reporting/helpers/, scripts/decoding/ and the repo root)

| Script | Date | Purpose |
| --- | --- | --- |
| `build_deck.py` | 2026-12-03 | 12/3 short-test-session deck. |
| `qc_today.py` | 2026-12-03 | First signal-quality QC for GCaMP 470/211 Hz and rdLight 565/331 Hz (became the session report's signal QC). |
| `build_page_20261204.py` | 2026-12-04 | 12/4 responses web page from the session folders. |
| `cam_dropcheck_20261204.py` | 2026-12-04 | Dropped-frame QC for 12/4 (superseded by `photometry archive` / `camera_qc.dropcheck`). |
| `azimuth.py` | 2026-12-05 | 3-way azimuth decoding, raw vs lick-regressed, physical and relative. |
| `blocks_check.py` | 2026-12-05 | Position-block structure check per session. |
| `contra_ipsi_univariate.py` | 2026-12-05 | Univariate contra vs ipsi response per fibre (block = replicate). |
| `decode_relative_pooled.py` | 2026-12-05 | Hemisphere-pooled decoding of relative (ipsi/contra) spout position. |
| `far_lr_mixed.py` | 2026-12-05 | Contra vs ipsi with all trials (mixed model); far-left vs far-right decoding. |
| `gain_matched_lr.py` | 2026-12-05 | Is the rdLight L-R laterality decode a side bias read through unequal fibre gains? |
| `girasole_replication.py` | 2026-12-05 | Girasole et al. replication: contra vs ipsi after the first rewarded lick. |
| `inspect_regen.py` | 2026-12-05 | Inspect saved September regen arrays. |
| `laterality_decomposition.py` | 2026-12-05 | Behavioural side bias; hemisphere difference vs sum as laterality carrier. |
| `lick_feature_split.py` | 2026-12-05 | Which lick features carry spout distance (first-lick window). |
| `match_uf.py` | 2026-12-05 | Which signal/baseline reproduces the saved PS113 9/15 `uf_` feature tables. |
| `power_compare.py` | 2026-12-05 | 12/3 (~60 uW) vs 12/4 (~70 uW) 470 power, first 20 min. |
| `replicate_grant_decoder.py` | 2026-12-05 | Grant decoder (`glm_final.py`) applied to the new sessions. |
| `response_vs_time.py` | 2026-12-05 | Does the response shrink across the session (raw envelope, fifths)? Feeds the decks' stability section. |
| `sensor_split.py` | 2026-12-05 | Grant-style decoder, GCaMP-only vs rdLight-only. |
| `temporal_resolution.py` | 2026-12-05 | Finer time bins and per-lick features for decoding. |
| `test_retest.py` | 2026-12-05 | Day-to-day reliability, 12/3 vs first 20 min of 12/4. |
| `uf_0915_check.py` | 2026-12-05 | `glm_final` decoder on the saved PS113 9/15 table. |
| `window_length.py` | 2026-12-05 | Near vs far with shrinking first-lick windows. |
| `build_page_20261207.py` | 2026-12-07 | 12/7 web page. |
| `cam_dropcheck_20261207.py` | 2026-12-07 | Dropped-frame QC for 12/7 (superseded). |
| `h5_attrs.py` | 2026-12-07 | Print H5 attributes. |
| `page_style.css` | 2026-12-07 | Style sheet for the build_page scripts. |
| `build_page_20261208.py` | 2026-12-08 | 12/8 web page. |
| `cam_dropcheck_20261208.py` | 2026-12-08 | Dropped-frame QC for 12/8 (superseded). |
| `check_labels.py` | 2026-12-08 | Strobe-latched position labels vs bits at each cue. |
| `print_dec_table.py` | 2026-12-08 | Print a summary_decoding table. |
| `grant_decoder/` | 2026-12-08 | Validated rebuild of the grant decoder for laterality/distance/azimuth/six positions (see its README). |
| `append_1221_notes.py` | 2026-12-21 | Appended notes to the 12/21 findings. |
| `bleach_vs_activity.py` | 2026-12-21 | Within-session light fall: time on light vs licking. |
| `build_page_20261218.py` | 2026-12-21 | 12/18 web page. |
| `eng_compare.py` | 2026-12-21 | Engaged-window vs hit-trial decoding across days. |
| `lick_by_pos.py` | 2026-12-21 | Lick counts by spout position. |
| `lick_split.py` | 2026-12-21 | Lick detection before/after a cut minute (PS136 12/21). |
| `merge_dec.py`, `merge_dec2.py` | 2026-12-21 | Merged the PS136 12/21 from-minute-53 decoding into the day's JSON. |
| `precue_peek.py` | 2026-12-21 | Quick look at pre-cue decoding results. |
| `ps136_r470.py` | 2026-12-21 | PS136 right 470 fibre QC across sessions. |
| `startF.py` | 2026-12-21 | Start-of-session F per fibre and day. |
| `timing_check.py` | 2026-12-21 | Event timing checks on four sessions. |
| `lowpower_check.py` | 2026-12-22 | PS135 12/21 (lower power) vs earlier sessions. |
| `nolick_gap_check.py` | 2026-12-22 | Was a no-lick run disengagement or failed lick detection? |
| `rerun_engaged.ps1`, `run_extra.ps1` | 2026-12-22 | Reruns of the engaged-window / extra-window decoding. |
| `run_standard_per_session.py` | 2026-12-22 | Ran the standardized figures on new recordings (now `standard_figures.run`). |
| `resume_decoding_after_restart.ps1` | 2026-12-22 | Resumed the 12/16-12/21 decoding after a computer restart. |
| `rerun_all_20261223.ps1` | 2026-12-23 | Full rerun after analysis 0.1.4-0.1.7. Now: `photometry analyze all` then `photometry summary`. |
