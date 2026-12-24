# Analysis decisions and pitfalls

Conventions used by `labjack_photometry_gui.analysis`, and why. Several were
chosen after a specific failure on real data; those are marked.

## Order of operations

1. **Carrier QC before anything else** (`analysis.carrier_qc`). A demodulated
   trace is meaningless if the carrier is not clearly above that input's own
   noise floor. Channel names record the configured label, not the physical
   wiring.
2. **Time course when anything might have changed mid-session**
   (`analysis.timecourse`). A single mid-session QC window averages away LEDs
   switching on, drivers dropping out and intermittent connectors. On
   2026-09-08 a 565 LED coming on 56 s into a recording was invisible to a
   whole-session summary and obvious in 2 s windows.
3. **Demodulate**, then normalise, then align.

## Demodulation

Two demodulators, for different questions:

- `spectrogram_demodulate` matches the `neural-timeseries-analysis` (`nta`)
  pipeline, so traces stay comparable with existing analyses.
- `lockin_envelope` is quadrature and phase-coherent, so it does not care where
  spectrogram bins land. Prefer it when a weak carrier sits near a strong one.

### Canonical method for batch analysis

The batch default is **spectrogram demodulation**, because this is the method
used by `neural-timeseries-analysis` (`nta.preprocessing.signal_processing`) and
the Girasole preprocessing notebook. Specifically, it uses a Hamming-window
spectrogram and averages the bins nearest the carrier. NTA does not use a
quadrature lock-in as its main demodulator.

This choice is about comparability, not a claim that spectrogram demodulation
is universally superior. `lockin` remains a configuration option for leakage,
phase, and close-carrier investigations. Changing the method creates a new
cache fingerprint, so a lock-in result can never silently reuse a spectrogram
envelope.

`suggest_demod_params` requires **8 bins** between carriers, not the 3 that
merely makes them distinguishable. With one carrier orders of magnitude
stronger than the other -- the regime this rig has been in -- a Hamming
window's skirts overlap badly at 3 bins. Eight bins at 5 kHz with 157/231 Hz
carriers gives a ~110 ms window, comparable to the 958-sample window in the
reference notebook.

## Envelope filtering: low-pass, not notch

The instrumental oscillations here (8, 15 Hz) come with harmonics. A notch at
the fundamental leaves the rest, and a 2 Hz notch at 8 Hz visibly failed to
clean the traces. A **4 Hz low-pass on the envelope** rejects the whole
artefact family at once and costs nothing, because a reward transient is a ~1 s
event.

`regress_out_oscillation` is still provided for cases where the artefact
overlaps the signal band and a notch is the only option. It removes everything
within `bandwidth_hz` of the centre, biology included, so report the bandwidth
alongside any result and inspect the returned `removed` component.

### Nuisance-control sensitivity analysis (2026-09-14)

Fast GCaMP8m views exposed structured 10--15 Hz fluctuations that 40 ms
smoothing made look more transient-like. Smoothing is display-only: it must
never be described as removal of the oscillation. Downsampling an envelope to
50 Hz also does not remove a component below its 25 Hz Nyquist frequency.

`photometry-nuisance` writes three explicitly labeled versions side by side:
the uncorrected rolling z-score, a same-hemisphere 565-regressed residual, and
a narrowband oscillation-regressed residual. The 565 regression is fitted only
on samples at least one second from first-bout licks, so an event response is
not defined away merely because both channels are event locked. Neither
corrected trace replaces the uncorrected primary result: 565 may carry biology
or wavelength-dependent motion, and the narrow band may contain fast GCaMP8m
power.

Circular event-time shuffles use one global shift, preserving lick-train
intervals and continuous-trace autocorrelation. They are evaluated on first
licks preceded by at least one second without licking; individual licks inside
a bout are not independent and are shown descriptively only. Nuisance figures
are stratified by the continuously latched position bits sampled at cue.

At 5 kHz acquisition with 211/331 Hz carriers and the eight-bin separation
rule, the Hamming window is about 67 ms. Raising spectrogram output from 50 to
200 Hz creates denser overlapping estimates but does not create 5 ms physical
resolution. Keep 50 Hz for canonical NTA-compatible batch output and use 200
Hz only for labeled fast-timescale sensitivity figures.

**Filter ringing was checked, not assumed.** A synthetic transient matching the
measured response shape, pushed through the same 4 Hz Butterworth, produces
pre-event excursions of -0.013 to +0.007 on a peak of 2.91 -- 0.4%. The few-Hz
structure in real traces is in the data.

## Event definitions

`first_consumption_lick` bounds the search at the **next trial's cue**, not a
fixed post-reward window. A fixed window discards miss trials where the animal
collects late, often after the next trial has started. The next cue is the
point at which the animal is responding to new information, so it is the
principled bound.

Digital lines choose edge polarity from their duty cycle
(`ACTIVE_LOW_DUTY_THRESHOLD`). The lick detector on this rig idles high, so
lick onsets are falling edges; taking rising edges gives lick *offsets* and
shifts every alignment.

Event filters applied in `extract_events`, in order (details in the dated
sections below): edges in the first 50 ms are ignored (`EDGE_GUARD_S`, start-of-
recording artifact); pulses shorter than 1 ms are ignored (`MIN_PULSE_S`, 0.1.4);
only events between the first and last Sync pulse are kept (0.1.7); positions are
read just after each strobe, or at each cue when the strobe is unusable (0.1.6),
with trial starts then taken from the behavior-log sidecar when present (0.1.7).

## Normalisation

### Names introduced for the batch pipeline (2026-09-11)

The old function name `delta_f_over_f` was scientifically ambiguous. It
implemented NTA's function named `deltaF`, which is **not** the conventional
ratio `(F-F0)/F0`. The batch pipeline therefore requires an explicit choice:

- **`rolling_f`** reproduces NTA `deltaF`: optional linear detrending, centred
  rolling min-max normalization, then subtraction of a centred rolling median.
  This is the primary method requested for comparison with the existing NTA
  work. Its values are normalized deviations, not fractional fluorescence.
- **`rolling_dff`** computes conventional `(F-F0)/F0` from the demodulated
  voltage envelope. `F0` is a centred rolling percentile (median by default).
  Near-zero baselines become NaN instead of producing enormous ratios.
- **`zscore`** applies a centred rolling z-score after demodulation. It remains
  useful for visualization and detection, but its amplitude depends on local
  noise.
- **`raw`** preserves the carrier envelope in volts.

`delta_f_over_f` remains only as a backward-compatible alias to `rolling_f` so
old scripts do not break. New code must not use that alias. Figures place the
chosen normalization in both their title/filename and their provenance.

All three transforms receive the same cached demodulated envelope. This keeps
demodulation, event selection, time axes, and baseline intervals identical
when comparing normalization methods.

- **dF/F** for comparing conditions. A z-score divides by each session's own
  noise, which varied ~10x across 2026-09-08, so a noisier session's real
  response is shrunk. z-score is a detection statistic, not an effect size.
- **dF/F is undefined when there is no light.** The dark control has a
  light-driven F of 0.0006 V; its dF/F is division by zero and plotting it
  produces nonsense. Compare a dark control in absolute dF (mV) instead
  (`aligned_delta_f`).
- **Subtract the amplifier offset before forming a ratio, for unmodulated
  recordings only.** A demodulated envelope's amplitude is already the
  light-driven term, but a low-passed voltage still sits on whatever the
  amplifier reads in the dark -- -50 to -96 mV on this rig. `analysis.summary`
  measures those offsets from the dark control rather than assuming them.
- **Anything indexed per event must follow the events that survived.** dF/F
  drops events whose baseline is NaN or indistinguishable from zero, so
  `aligned_delta_f_over_f` returns the retained event times; filter spout
  position by those, not by the input order.
- **Rolling z-score** for pooling across sessions recorded at different gains
  and LED powers. Always read it next to raw volts and carrier amplitude: it
  inflates near-flat traces into something that looks like signal.

## Pooling across sessions

Implemented in `analysis.pooling`, driven by `photometry-pool`.

- Average **per session first, then across sessions** (`pool_by_position`). A
  65-minute session with 164 events must not outweigh a 5-minute one; n in the
  statistics is sessions, not trials.
- Decide inclusion on **signal quality only** -- light level, carrier SNR,
  artefact prominence, event count (`collect_responses`, gates in
  `analysis.quality`). Never on whether a response is present.
- Outcome-based selection lives in a **separate function**
  (`select_responsive`) so the distinction cannot be lost by accident. It keeps
  sessions whose peak falls within 0-0.5 s of the event and exceeds 1.0 z.
  Latency is the discriminating feature: on 2026-09-08 every responsive session
  peaked at 0.13-0.19 s while every other one peaked anywhere between -1.68 and
  +2.35 s. Using it biases the pooled amplitude upward, because a session is
  kept for having a large peak and that peak then enters the mean. The shape
  and timing survive; the magnitude does not.
- Sessions within an animal are not independent. Treating k sessions as k
  degrees of freedom is pseudoreplication, so `pool_by_animal` averages each
  animal's sessions first. Expect wider error bars -- that is the point.
- **Unmodulated sessions can still contribute.** A recording whose LEDs never
  followed their modulation command has no carrier, but its raw voltage still
  carries the signal, and `channel_signal` falls back to the 0 Hz path
  automatically when no carrier clears `min_carrier_snr_db`. That is what makes
  a mixed-mode comparison possible. It is also the weakest link in any pooled
  result: an unmodulated trace rejects neither ambient light nor movement, so
  it needs its own dark control before it can be trusted.

## Pitfalls found the hard way

**Rail detection must not anchor to the maximum.** A single transient (a plug
event) volts above the amplifier's real rail makes a saturated channel report
0% pinned. `R_565_detect` sat at 5.942 V for 81% of a record while a lone
10.117 V sample hid it behind a 0.00% reading. `carrier_qc` now takes the
ceiling at the 99th percentile; healthy channels read ~1.4%, so saturation
stands out by two orders of magnitude.

**scipy's default filtfilt padding is far too short for narrow filters.** It
pads by roughly 3x the filter order -- about 15 samples -- where a 1 Hz filter
needs seconds to settle. `lockin_envelope` returned edge samples overshooting
the true envelope by more than an order of magnitude (7.65 V on a trace whose
99.99th percentile was 1.34 V). Anything fitted downstream keyed on those
points: a narrowband fit produced a +/-13 V "oscillation" on a trace with
0.043 V of variation. Filters now pad by ten time constants
(`PAD_TIME_CONSTANTS`) and mark the settling region NaN, so edge samples cannot
be mistaken for measurements.

**Measure artefacts in a band the filter has not already removed.** Computing
3-20 Hz oscillation prominence on a trace low-passed at 4 Hz divides by the
filter's stopband and returns absurd values -- this silently excluded every
unmodulated session from a pooled analysis. Run `dominant_oscillation` on a
wide-bandwidth version of the trace.

**High SNR on a dark channel is not signal.** A 79 dB carrier in `L_565_detect`
in `PS111_..._cable_6_174159` was 35 mV riding on a channel sitting at
-0.207 V, i.e. dark or disconnected. The dB figure was high only because the
noise floor was low. Always read carrier amplitude in volts and the channel's
DC level alongside any SNR.

**Equal modulation depth means one LED.** Carrier amplitude over light-driven
DC is gain-invariant. Two detectors illuminated by the same modulated LED
report the same depth; a detector carrying its own unmodulated light source is
diluted below it. On 2026-09-08 all four detectors reported 0.50, which is what
established that the 565 channels were seeing only 470 nm light.

## Command-line entry points

```powershell
.\.venv\Scripts\photometry-carrier-qc.exe C:\data\session.h5
.\.venv\Scripts\photometry-align.exe C:\data\session.h5 --carrier 231 --channels L_565_detect R_565_detect
.\.venv\Scripts\photometry-pool.exe "C:\data\PS1*.h5" --output pooled.png
.\.venv\Scripts\photometry-summary.exe --condition "LABEL=C:\data\sess.h5@231" --dark C:\data\dark.h5 --output summary.png
.\.venv\Scripts\photometry-batch.exe C:\data\session.h5 --config config\analysis.yaml
.\.venv\Scripts\photometry-deck.exe photometry --config config\analysis.yaml
.\.venv\Scripts\photometry-deck.exe behavior --config config\analysis.yaml
.\.venv\Scripts\photometry-nuisance.exe C:\data\session.h5 --config config\analysis.yaml --output C:\analysis\session
```

`python -m labjack_photometry_gui.analysis.timecourse <file> --window-s 2`
prints the per-window table used to spot mid-session changes.

`photometry-pool` prints every inclusion and exclusion decision with its
reason, then the pooled peaks at both session and animal level. Add
`--responsive-only` for the outcome-selected preliminary version.

## Batch architecture and reproducibility (2026-09-11)

### One configuration

`config/analysis.yaml` owns the defaults used by `photometry-batch`: demodulator
and its time/frequency tradeoff, normalization methods and rolling window,
alignment/baseline windows, behavior scoring rules, output roots, cache name,
and figure DPI. Defaults should not be added independently to a new plotting
script. Add a typed field in `analysis.config`, document it here, and include it
in the YAML instead.

The YAML contents are copied into every analysis manifest. Editing the YAML
therefore changes the scientific provenance as well as runtime behavior.

### Demodulate once

The raw detector channel is the expensive input. `analysis.pipeline` computes
one envelope per `(source H5, detector, carrier, demodulation configuration)`
and saves it as compressed NPZ. Every normalization and event alignment reuses
that envelope. The key includes the source's resolved path, size, modification
time, channel, carrier, and complete demodulation section. Changing any of
those produces a new artifact instead of overwriting or incorrectly reusing an
old one.

The cache is derived data. It can be deleted and regenerated without altering
the H5 source. Do not hand-edit cached arrays.

### Manifest contract

Each analyzed session writes `analysis_manifest.json` containing:

- absolute source H5 path, byte size, modification time, and SHA-256;
- exact Git commit and whether the checkout was dirty;
- the complete resolved analysis configuration;
- Python and analysis-package versions;
- every output created for that session.

A result intended for comparison or publication should have `git_dirty:
false`. The first production manifests for PS111 and PS113 on 2026-09-11 were
regenerated after commit `de75906` specifically to satisfy this condition.

### Output and deck conventions

The directory hierarchy follows `widefield_pipeline`, rather than placing a
flat collection of ambiguously named PNGs in one directory:

```text
Photometry/sessions/<animal>/<YYYYMMDD>/<full-session-stem>/
Behavior_logs/GB219/sessions/<animal>/<YYYYMMDD>/<full-session-stem>/
```

Photometry filenames contain the session, event, carrier, and normalization.
Behavior writes a canonical trial CSV plus the per-position lick raster. Deck
builders discover files from this hierarchy and compute no scientific result;
they only assemble figures that already exist. This separation lets a deck be
rebuilt without touching demodulation or trial scoring.

Event heatmaps group rows in the same position order used by the mean traces.
Every block is labeled with the position name and its inclusive one-based row
range (for example, `close_L rows 1-53`), with a horizontal boundary between
blocks. Keep the row ranges explicit: on an all-lick raster containing
thousands of rows, boundary lines without labels are not sufficient to recover
which trials belong to which spout position.

Standing decks live at the roots as `photometry_summary_deck.pptx` and
`behavior_summary_deck.pptx`. The initial production decks intentionally
included only the two full 2026-09-11 recordings (`PS111_20260911_163909` and
`PS113_2_20260911_192740`). The many short hardware checks remain source data
but were excluded so they cannot be mistaken for behavioral sessions.

### Behavior semantics inherited from widefield

Cue/strobe pairing, response windows, ENL lick counts, and position grouping
are ported from `widefield_pipeline`. Pairing occurs by time, never row number.
When MIO0 is recorded, the most recent position strobe is used as the
trial-start proxy. When MIO0 is disabled but bits 0--2 are present, their
continuously latched value is sampled at cue; this recovered all 307 positions
in PS113 2026-09-14 with 100% agreement to the behavior log's cue events.
Cue-time fallback provides position but not true trial start or ENL duration;
those require synchronization to the external behavior log.

### Position strobe: read the bits after the edge (found 2026-12-08)

**Bug.** `events._latched_position` sampled the three position bits one sample
BEFORE each `Position_strobe` rising edge, on the assumption that the bits are
set first and the strobe follows. On this rig the bits change on the strobe
sample itself, and there is one strobe per trial (2.9-9 s before the cue). The
sample before the edge is therefore the PREVIOUS trial's position, so the first
trial of every position block was labelled with the previous block's position.

**Size.** About 16 % of trials (one per block of about six). Checked directly in
the raw H5 of seven sessions (PS113 2026-09-15; PS135, PS136, PS137 on
2026-12-04 and 2026-12-07): every position-bit change falls within 1 ms after a
strobe (427 of 427), bits after the strobe equal bits at the cue in 100 % of
trials, bits before the strobe equal bits at the cue in only 83-85 %. The bits
are constant from cue to cue + 1.5 s in every trial.

**Rule.** The position of a trial is the bit code AFTER its strobe, equivalently
the code at the cue. `_latched_position` now reads `STROBE_SETTLE_S` (5 ms)
after the edge. The cue-time fallback used when MIO0 is not recorded was always
correct, so sessions without a recorded strobe are unaffected.

**What was affected.** Anything that took position from `SessionEvents`
(`spout_position`, `position_of`) in a session with a recorded strobe, produced
before this fix: per-position traces and overlays, per-position behavior, and
the December 2026 decoding runs (`decode_spout_position.py`,
`decode_lick_regressed.py`, `decode_relative_pooled.py`,
`replicate_grant_decoder.py`, if they used these labels; the last one did).
Mislabelling blurs position differences, so those results understate position
effects; decoding accuracies rose by 0.03-0.10 when re-run with correct labels.
Re-run rather than reuse them. Do not "re-discover" this by comparing strobe
and cue labels: they are supposed to agree, and after this fix they do.

**Before 2026-12-08: treat position-split results as possibly confounded.** The
before-the-edge read was in `events.py` from its first commit (`12c21e1`,
September 2026), so every earlier output that splits by spout position in a
session with a recorded strobe carries it: the September per-session and pooled
figures and decks, the 9 September grant figures in `Photometry/grant_figs`
(made at commit `08b6c5b`; the panels split by position), and the December
per-session figures, decks and decoding. Outputs that do not split by position
(cue-aligned lick vs miss, all-lick and first-of-bout averages, timelines, QC)
are unaffected and reproduce exactly. The grant feature tables in
`Photometry/regen_20260930` were built by a different script: the one table
checked (PS113 2026-09-15) agrees with the correct labels on 97 % of trials;
the remaining 3 % is unexplained.

**What was done on 2026-12-08.** All per-position session figures (19 sessions),
the December position overlays, the pooled and retraction figures and the
standing decks were regenerated with the fixed reader
(`scripts/archive/regen_fixed_labels_20261208/`, formerly under `scripts/reporting/`; outputs in
`Photometry/sessions_fixed_labels_20261208/`,
`Photometry/pooled_fixed_labels_20261208/` and `*_fixed_labels_20261208.pptx`).
The old per-position outputs, the December LDA decoding outputs and the
original decks were deleted (list:
`Photometry/sessions_fixed_labels_20261208/DELETED_incorrect_outputs_20261208.md`).
Corrected decoding: `scripts/archive/2026-12_investigations/grant_decoder/grant_decoder_position.py`. Not redone:
PS113 2026-09-18 (no H5 on the share), the nine-session December summary traces
and the lick-regressed/LDA decoding (their scripts are only on the rig; rerun
them there after pulling this fix), and the 9 September grant figures.

### The H5 is the ground truth for events and positions (2026-12-23)

Every analysis reads cues, rewards, licks, trial stops, strobes and spout
positions from the H5 digital lines through `events.extract_events`. Nothing
reads the behavior GUI's logs (`Behavior_logs/GB219/<animal>_<stamp>/trials.csv`
and `events.csv`); they are a cross-check only.

**Cross-check against the behavior logs (all 31 full December sessions, behavior
GUI `..._Teensy_v50.py`).** Each log was aligned to its H5 by the sync pulses
(the log records every sync with `device_t_ms`; residual about 0.1 ms after a
linear clock fit). Every log cue then matches an H5 cue, and the log's `pos_idx`
equals the H5 position bits at that cue for 100 % of trials. There is no
position offset in v50 logs. Earlier behavior-GUI versions were not checked.

**Do not pair log rows with H5 cues by row number.** Every H5 begins with a
one-sample glitch (see below) about 0.03 s in, before the behavior GUI starts a
trial. `EDGE_GUARD_S` already ignores it, but a row-by-row pairing that keeps it
shifts every trial by one: positions then agree on only about 83 % of trials,
wrong exactly at the first trial of each block. That looks like a position
off-by-one but is only a pairing error. Align by time (sync) instead.

**Phantom rows in `trials.csv`.** PS136 2026-12-22 has two zero-length rows
(start = end, neither hit nor miss) that reuse trial IDs 78 and 79. The real
trials appear once in `events.csv` and the H5. If a log is ever used, drop rows
with `device_trial_start_ms == device_trial_end_ms` and `hit == miss == 0`.

### Digital glitches: one-sample all-high scans (found 2026-12-23)

**What.** Rarely, one scan (0.2 ms) reads every digital line high at once: Sync,
the three position bits, lick, cue, reward, trial stop and strobe. Real pulses are
much longer: cue, strobe and trial stop about 8–10 ms, reward ≥ 40 ms, licks ≥
1.8 ms (9 samples). Each glitch therefore looked like a cue, reward, trial stop
and strobe at the same instant, with position code 7.

**Where.** Present at the start of every recording, and mid-session in PS135
2026-12-14 (1), 2026-12-16 (1), 2026-12-22 (3) and PS137 2026-12-17 (1). On
2026-12-22 every mid-session glitch fell within 1.4 ms of an electrical spike
on the left detector inputs (next section), so both come from the same
transient. The H5 records what the LabJack read; the acquisition GUI is not at
fault and was not changed.

**Analog side, and two more (2026-12-24).** PS136 2026-12-24 at 1128.47 s
(18.8 min) and PS137 2026-12-24 at 4988.54 s (83.1 min) each had one, seen live
by the experimenter as a spike "across all channels". In the same single scan
all six analog inputs read 10.117 V, the top of the ±10 V input range,
including the two LED drive readbacks (`470_freq_mod_out`,
`565_freq_mod_out`), which carry only the LabJack's own DAC output. The samples
on either side are normal. Every channel reading exactly full scale for exactly
one scan points to a corrupted or placeholder scan in the stream (all raw words
at their maximum) rather than a voltage at the rig; neither 12/24 glitch had any
other detector spike nearby. The 12/22 coincidence with left-detector spikes
suggests a strong rig transient can trigger such a scan, so the two causes are
not exclusive. A lick line that is already high shows no change, which is why
the live lick trace looked unaffected at PS137 minute 83. The acquisition code
discards the device and LJM backlog counts returned by `eStreamRead`
(`hardware/labjack_t7.py`); logging them, and flagging all-maximum scans as
they arrive, would be the next step if the cause needs pinning down. Analysis is
unaffected: the pulse rule below drops the digital side, and despiking (0.1.5)
replaces the analog sample with the mean of its neighbours.

**Effect before the fix.** Each mid-session glitch added a fake trial (1–3 per
affected session out of 300–530). For example, PS135 2026-12-22 had 530 cues
instead of the log's 527.

**Rule.** `extract_events` ignores event pulses shorter than `MIN_PULSE_S` =
1 ms (5 samples), on every event line and the strobe. After the fix, the cue,
strobe and reward counts equal the behavior log's in the affected sessions.
Tested in `tests/test_events_glitch.py`.

### Left-detector electrical spikes (found 2026-12-22)

**What.** Single-sample spikes of 0.3–1 V on the raw `L_470_detect` input,
often in 5–15 s trains with spikes 10–20 ms apart that also hit `L_565_detect`.
The steady light level, the LED drive monitors (`470/565_freq_mod_out`) and the
right detectors are unaffected, so they are electrical pickup, not light. After
demodulation each one is a ±10–30 % blip lasting about 50 ms.

**When.** Counted with `scripts/reporting/helpers/burst_check.py`
(|robust z| > 8 on the 470 envelope): 1–9 per session on the left (and 1–6 on
the right) in every session from 12/4 to 12/21, then 34 (PS135), 13 (PS136) and
24 (PS137) on 2026-12-22, left only. That was the day the behavior cameras were
moved and a USB hub was installed.

**Not related to:** commanded spout moves (position-bit changes), cue, reward,
trial stop, strobe or camera sync (all at chance), or a consistent spout
position. Licks: at chance in two of three animals. Uncommanded SMC02 spout
moves are not ruled out; the H5 does not record them.

**Effect.** About 2–3 brief blips per 10 min, mostly early in a session: small
for trial averages and decoding, but up to ±44 % in a single 4 Hz envelope
sample.

**Rule (2026-12-23, version 0.1.5): despike the raw trace before
demodulation.** `demodulate.despike` compares each raw sample with the mean of
its two neighbours and replaces samples beyond `DemodulationConfig.despike_z` =
10 robust SD by linear interpolation. On these carriers the clean difference is
a few mV (99.999th percentile about 4.5 robust SD), while the spikes are
100–1000 robust SD, so the cut-off has a wide margin on both sides. Applied in
`pipeline.demodulate_cached` (all session figures and decoding) and in
`quality.channel_signal` (signal QC). Measured effect:

| Session, channel | Samples replaced | Envelope change: median / 99.9th pct / max |
|---|---|---|
| PS137 2026-12-21, all four (clean) | 4–24 | 0 % / ≤ 0.01 % / ≤ 3 % |
| PS136 2026-12-22, L_470 (noisy) | 4,708 (0.014 %) | 0 % / 6.0 % / 44 % |
| PS136 2026-12-22, L_565 (noisy) | 1,133 | 0 % / 0.6 % / 4.3 % |

Because `despike_z` is part of the demodulation config, it is part of the cache
key, so every cached envelope is recomputed after this change and all sessions
must be rerun. Set `despike_z = 0` to reproduce earlier outputs. Tested in
`tests/test_despike.py`.

#### Strobe missing or stuck (2026-12-23)

PS135 2026-12-23: `Position_strobe` (MIO0) was high for the entire recording, with no edges,
while the position bits changed normally (73 blocks, all six positions). A floating LabJack
input reads high, so the likeliest cause is a loose strobe wire. `extract_events` now uses
the bits at each cue whenever the strobe has no valid pulses. Validation: the cue-time bits
equal the strobe-latched position on 527/527, 460/460, 533/533 and 446/446 trials (PS135,
PS136, PS137 12/22; PS135 12/16), and the nearest bit change to any cue is 2.1 s. Trial-start
times are not available for such a session; `trial_start_s` holds the cue times.

PS136 2026-12-23 had the same fault (strobe high all session). Cause found by the
experimenter: a Thorlabs clamp placed on the LabJack breakout board near the strobe
connections that day; moving it back fixed the strobe before PS137.

Trial starts from the behavior log (0.1.7): `photometry trial-starts <h5 stem>:<log folder>`
(same as `scripts/qc/trial_starts_from_log.py`; code in `analysis/behavior_log.py`) aligns the behavior log to the H5 by the sync pulses and writes
`<stem>_trial_starts_from_log.csv` in the session folder (per H5 cue: the log's
`trial_start`, spout starts moving, and `position`, spout arrived, on the H5 clock). On
PS137 12/23, whose strobe worked, the strobe coincides with the log's `position` event
(median difference 0 ms; trial_start precedes it by about 2.3 s). When the strobe is
unusable and this file exists and covers every cue (within 20 ms, arrival before cue),
`extract_events` uses the arrival times as `trial_start_s`; positions and all event times
still come from the H5. Log alignment for PS135-137 12/23: every sync pulse matched
(residual median 0.06 ms), every real H5 cue matched a log cue, positions agreed on 100 %.

### Analysis window: first to last sync pulse (2026-12-23)

From 0.1.7, `extract_events` keeps cues, rewards, licks, trial stops and strobes only
between the first Sync onset and the end of the last Sync pulse
(`SessionEvents.sync_window_s`). The behavior session is defined by the sync train;
anything before it (setup, manual water flushes) or after it is not part of the session.
Recordings without at least two Sync pulses use the whole file. Effect on the 34
December sessions (PS135-137, 12/04-12/23): no cue or reward was outside the window in any
session; 0-25 lick onsets per session were dropped, almost all after the session ended.
Cue and reward counts are unchanged (PS135 12/22: 527 cues, 450 rewards, matching the
behavior log). Signal-QC measures (light level, within-session drop) still use the whole
recording.

**Restarted behavior sessions (0.1.8, 2026-12-24).** When the behavior program is stopped and
restarted while photometry keeps recording, the H5 holds several sync runs. The Sync train is
split at gaps longer than `SYNC_GAP_S` = 5 s (normal spacing 0.25-0.5 s) into
`SessionEvents.sync_segments_s`; events are kept only inside a segment, so the runs are
concatenated and the sync-free gap is spliced out. Trial numbering simply continues across
runs, since trials come from the H5. First case: PS135 2026-12-24 (behavior logs
`PS135_...` and `PS135_2_...`), runs 9.5-349.7 s and 404.0-6356.5 s, 54.5 s gap with no
cues or rewards (43 licks dropped). Run 1 had the mouth mispositioned (experiment notes).

## Checkout consolidation

`C:\Users\SabatiniLab\Documents\Codex\RigSoftware\labjack_photometry_gui`
is the authoritative checkout. All future edits, commits, analysis-config
references, and launcher setup should use this no-suffix directory. Directories
named `labjack_photometry_gui_git` or `labjack_photometry_gui_legacy_20260810`
are fallback/archive copies, not alternate places to edit or run the code.
This prevents analysis behavior from depending on which similarly named
directory happened to be first on `PYTHONPATH`.

## Minimum validation before changing the pipeline

Run `python -m pytest` and `python -m ruff check src tests`. The regression
suite includes synthetic amplitude-modulated carrier recovery, rejection of a
neighboring carrier, recovery of a known 10% ΔF/F step, explicit separation of
rollingF and ΔF/F, configuration parsing, behavior scoring, synchronization,
H5 recording, and LabJack stream parsing. Add a synthetic ground-truth test
whenever a scientific transform or event definition changes.

## 2026-09-16 PS113 data-quality and pooling decisions

The PS113 2026-09-16 session used approximately 100 uW of 470-nm excitation.
Carrier recovery remained strong at 211 Hz and 331 Hz, and the bulk detector
voltage distributions stayed away from the acquisition rails. Sparse extrema
near 0 and 10.1 V occupied less than 1e-7 of samples and were treated as
isolated acquisition glitches rather than sustained clipping.

The demodulated 470-nm envelope declined during the first 20 minutes. Median
L470 fluorescence decreased by 30.9% from the first to the twentieth one-minute
bin; R470 decreased by 27.5%. Most of the decline occurred during the first
several minutes, consistent with photobleaching or early optical settling.
Rolling z-scoring after demodulation compensates for much of this slow drift,
so the early-session analysis used the same 200-Hz NTA spectrogram, rolling
z-score, event baseline, and 6-Hz display low-pass as the full-session analysis.

Restricting the analysis to the first 20 minutes did not recover a clearly
stronger 470-nm lick response. The interval contained 1,497 licks and 432 first
licks of bouts. Mean 0-100 ms responses were 0.017 +/- 0.016 z (L470 all
licks), 0.035 +/- 0.016 z (R470 all licks), 0.065 +/- 0.028 z (L470 first
lick of bout), and 0.064 +/- 0.028 z (R470 first lick of bout). Small positive
deflections remained embedded in lick-locked oscillatory structure, and the
first-bout peaks were essentially unchanged from the full-session estimates.
Therefore, photobleaching reduced absolute photon signal but does not explain
the weak event-aligned 470 result by itself.

The selected 470 pool excludes only the 2026-09-16 470 channels. It otherwise
retains the prior selection: PS111 R470 on 2026-09-11, PS113 L470 on
2026-09-14, and PS113 L470 on 2026-09-15. The 2026-09-16 470 data remain in
the standardized per-session deck as an auditable excluded session.

The selected 565 pool is unchanged: PS113-2 L565 and R565 on 2026-09-11 plus
PS113 L565 and R565 on 2026-09-14, 2026-09-15, and 2026-09-16. Pooled
reporting includes both reward alignment and first lick after reward. Dedicated
first-lick slides show all positions pooled and the six hemisphere-relative
position groups. Session-duration weighting, channel inclusion, demodulation,
normalization, and display smoothing are identical to the prior 565 pool.

Canonical reporting uses two decks: a standardized per-session audit deck and
a selected pooled deck. The pooled deck records the channel-selection rule and
contains the dedicated first-lick-after-reward dopamine analyses. Incremental
or superseded deck variants should not be treated as analysis outputs.

## 2026-09-17 reporting and pooling update

The selected 565 pool now includes both L565 and R565 from the 2026-09-17
PS113 session. The 2026-09-17 470 channels remain excluded from the selected
470 pool and appear only in the per-session audit deck. This is an explicit
channel-quality decision; it does not alter the earlier 470 inclusion set.

Position reporting now has two complementary pooled views. The
hemisphere-relative view recodes physical left/right as ipsi/contra separately
for each detector hemisphere. The physical-position view retains near/far L,
center, and R columns and shows L and R detector hemispheres in separate rows.
Never recode once at the session level: the same physical-left trial is ipsi
for L565 and contra for R565.

Corresponding L/R rows use identical y-axis limits within each event
definition. Reward and first-lick-after-reward may use different limits. The
565 reporting window is -1 to +3.5 s; fast 470 lick views remain -1 to +1 s.
These are display windows and do not modify the underlying demodulated trace.

The September reporting implementation is preserved under `scripts/archive/2026-09_reporting`
(the December daily reporting is the `labjack_photometry_gui.reporting` package). Those
scripts create session figures, the duration-weighted selected pools,
trial-stop sensitivity figures, and the two canonical decks. Generated PNG,
JSON, cache, H5, and PPTX outputs remain outside Git.

## Interpretation boundaries for the September data

The repeated 565-nm responses are empirically robust but are not, by
themselves, proof of dopamine specificity. Reward, cue, consummatory licking,
movement, and spout motion are temporally coupled in this task. The persistence
of a smaller cue response on no-lick trials supports a cue/outcome component,
while the trial-stop response motivates explicit spout-retraction controls.
Both observations must remain visible rather than collapsing the result into a
single "dopamine transient" claim.

Likewise, a lick-aligned 470-nm deflection is not automatically a GCaMP8m
response. The unsmoothed event means contain structured lick-locked
oscillations, and the response varies by channel and session. The 6-Hz
zero-phase low-pass is a display/sensitivity view; it suppresses oscillatory
noise but does not create temporal resolution or establish biological origin.
Primary reporting therefore retains the uncorrected rolling-z result alongside
nuisance-control and session-selection information.

The 50-Hz and 200-Hz products answer different display questions. Fifty hertz
is adequate for slower reward-scale summaries but does not selectively remove
60-Hz electrical contamination and is coarse for fast GCaMP8m lick responses.
The standardized fast analyses use a 200-Hz envelope followed by stated
smoothing/filtering. Demodulation always precedes rolling normalization and
downsampling.

Detector labels denote optical/detector paths, not fluorophore identity. Strong
signal on a nominal 565 detector can reflect its own 565 carrier, 470-light
leakthrough, shared motion, or optical coupling. Command loopbacks verify that
DAC0/AIN2 carries the 470 command and DAC1/AIN3 carries the 565 command, but
they do not prove wavelength isolation after light passes through the animal,
fiber paths, cube, and detectors.

## Longitudinal no-lick 565 response (2026-09-18)

To test whether the cue-aligned 565 response is transiently elevated just
after the animal stops licking, quantify every no-lick cue using the mean
baseline-corrected rolling z-score from 0.05 to 0.75 s after cue. The baseline
is -1.0 to -0.5 s. Plot amplitude both against absolute session minute and
minutes since the last detected lick. Distinguish intermittent misses from the
terminal contiguous no-lick block.

Pooling for this question differs from the duration-weighted trace pool. L565
and R565 are first averaged within session and elapsed time is divided into
two-minute bins; sessions then receive equal weight. This avoids treating the
two hemispheres or a session with more miss trials as independent animals.
Sessions need at least ten terminal no-lick trials and both 331-Hz carrier
amplitudes must exceed 0.03 V.

The valid terminal blocks were 9/15, 9/16, and 9/17. Their L/R-averaged linear
slopes were -0.004, +0.045, and -0.066 z/min. The mean slope was -0.008 z/min
(descriptive one-sample t test, p=0.82, n=3 sessions). The pooled two-minute
means were 0.140 z at 0-2 min and 0.130 z at 2-4 min. The 4-6 min estimate was
0.303 z but contained only two sessions. Thus there is no evidence that the
response is highest immediately after licking stops or that it progressively
decays; later estimates are too sparse for a strong claim.

The 9/18 recording is displayed only as a failed-QC diagnostic and excluded
from this pool. Its 331-Hz carrier amplitudes were 0.015 V (L565) and 0.003 V
(R565), compared with 0.083-0.117 V in the included sessions; its detector
baselines were also abnormally negative. Normal DAC loopbacks show that the
command waveforms were generated, but cannot rescue absent detector signal.

## 2026-09-21 lick-trial pooling rule

The selected pooled 565 reward figures now include only trials containing a
lick before the recorded `Trial_stop`. A 3-s post-cue window is used only if
`Trial_stop` is missing. This rule applies to the all-position pool, the
hemisphere-relative position pool, and the physical-position-by-hemisphere
pool. Reward alignment uses the recorded reward TTL for qualifying trials.
First-lick-after-reward alignment is restricted to the same qualifying reward
indices, rather than allowing a late lick from a behavioral miss to enter.

This restriction makes the pooled reward and first-lick figures describe the
same behavioral trial population. Miss trials remain available in explicit
lick-versus-miss and no-lick analyses; they do not silently dilute the default
565 pool. Both 9/21 565 channels pass carrier QC and join this pool. The 9/18
channels remain excluded. On 2026-09-21, both 9/21 470 channels were added to
the all-lick pool after direct review. They remain excluded from the first-
lick-of-bout pool. The 470 selection is therefore event-specific rather than a
single channel list shared across both lick definitions.

## Daily photometry/behavior ingest and camera QC (2026-09-21)

The daily pipeline now treats the Bonsai Blackfly CSV as the camera timing
ground truth. Frame-ID discontinuities count dropped frames, while hardware
timestamp intervals report the achieved acquisition rate and long gaps. The
9/21 cameras had zero frame-ID gaps on all four streams and each ran at
196.049 fps (5.1008 ms median interval), despite the nominal 200-fps setting.

`photometry-daily` generates the behavior table and position raster, writes a
camera-QC CSV/text summary, and optionally archives the H5, AVI, camera CSV,
and QC files. Local deletion remains opt-in and occurs only after destination
size and SHA-256 match, archived H5 datasets open, and AVI RIFF headers pass.
Camera archives use
`Behavior_cameras/GB219/<YYYYMMDD>/<animal>`; H5 files use
`Photometry/data`. Use the UNC root when a mapped drive is invisible to the
Codex process.

Explicit first-10 versus last-10 terminal-miss comparisons were added to the
longitudinal 565 analysis. The change was +0.10 z on 9/15, +0.21 z on 9/16,
and -0.10 z on 9/17, so prior sessions do not show a consistent early-to-late
direction. The 9/21 terminal contiguous block has only nine complete windows;
its prespecified middle-versus-end epoch plot remains the appropriate within-
session comparison.

## 2026-09-22 pooled inclusion and deck update

Both 9/22 565 channels pass carrier and operating-point QC and enter the
lick-trial-only reward and first-lick-after-reward pools. Miss trials remain in
explicit miss analyses and do not enter the default or position-specific 565
pools.

Both 9/22 470 channels enter the descriptive all-lick and first-lick-of-bout
pools at the user's direction. This overrides the initial conservative
recommendation to restrict 9/22 pooling to L470 all-lick. The pooled deck
retains the reasons for caution: structured 5-13-Hz oscillation persists around
licks, R470 peaks at or near time zero, and L470 response size varies strongly
with spout position. Inclusion supports direct cross-session comparison; it
does not establish that either 9/22 470 trace is fluorophore-specific.

The longitudinal no-lick analysis includes 9/22 because both 565 channels pass
QC and the terminal block has 75 complete windows. Neither channel shows a
significant negative slope with minutes since the last lick. The L/R-averaged
last 10 terminal misses are 0.306 z higher than the first 10. The absolute
9/22 no-lick response is lower than the strongest earlier sessions, while the
within-session trajectory argues against progressive attenuation after licking
stops.

The trial-stop/spout-retraction analysis now includes 9/21 and 9/22 in both
565 channels and in the simultaneous 470 artifact-control comparison. R565
retains an upward post-stop rebound on both days (+0.116 z on 9/21 and +0.135 z
on 9/22 relative to the immediately preceding 200 ms). L565 is essentially
flat at stop on both days (+0.007 and 0.000 z). The 470 channels do not show a
comparably consistent cross-session rebound, but structured noise and optical
coupling remain reasons to describe the R565 feature as a candidate response.

## 2026-09-24 pooled displays and terminal-miss metric correction

The descriptive 470 pool now includes L470 and R470 from 9/23 and 9/24 at the
user's direction. This inclusion is for visual sensitivity analysis rather
than a claim that every added channel contains a biological GCaMP response.
The 9/24 acquisition passes carrier and voltage-range QC, but its L470
all-lick mean is essentially flat and its small R470 response peaks at lick
onset while retaining structured oscillation. Keep those caveats with pooled
interpretation and retain all session traces behind the duration-weighted
mean.

Pooled hemisphere-relative position figures now have an overlay form in
addition to the six-panel grid. The overlay uses saturated colorblind-safe
colors for near/far ipsilateral, middle, and contralateral traces, faint SEM
bands, and a legend outside the axes. All pooled-figure legends should remain
outside the plotting region so they cannot obscure data. The overlay figures
are generated for both the 470 lick events and the 565 reward/first-lick-after-
reward events.

The broad 0.05-0.75-s mean is retained as a descriptive measure of sustained
post-cue activity, but it must not be called the cue peak. It can increase
when later activity grows even if the sharp cue-locked feature diminishes.
The terminal-miss cue-peak analysis therefore uses the mean from 0.05 to
0.30 s after cue, preserves L565 and R565 separately, and compares normalized
progress through each terminal no-lick block. A complementary first-five
versus last-five comparison avoids unequal block durations. Valid sessions in
this analysis are 9/15, 9/16, 9/17, 9/22, and 9/24. The session-equal L565
mean falls from approximately +0.28 z to -0.13 z, whereas R565 remains near
+0.38 z. Thus attenuation is supported for L565 but is not consistent across
hemispheres or sessions. The older broad-window slides were removed from the
standing pooled deck and replaced by these narrow-window figures.

The standard pooled 470 display uses 80-ms Gaussian smoothing after 200-Hz
demodulation. Display smoothing does not alter the cached envelope, event
alignment, or normalization. For explicit sensitivity views,
`PHOTOMETRY_470_SMOOTH_MS` controls the 470 display smoothing and
`PHOTOMETRY_POSITION_OVERLAY_LW` controls overlay line width. The exploratory
server deck generated on 9/24 uses 150-ms smoothing, a -0.5 to +1.0-s display
window, and 1.6-point position-overlay lines. These settings are labeled as
exploratory and should not silently become inferential defaults.

`cross_session_relative_pooling.py` also exports compact, grant-ready versions
of both pooled relative-position overlays to `grant_figs`. The data,
duration-weighting, smoothing, and SEM calculations are unchanged; only the
presentation differs. The grant layout is 6.3 x 4.2 inches with enlarged
titles, labels, and ticks, 0.8-point traces at 0.78 alpha, lightly shaded
0.08-alpha SEM bands,
minimal spines, and a compact two-row legend. Each figure is saved as a 600-dpi PNG
plus editable PDF and SVG. The 470-nm view spans -0.5 to +1.0 s, while the
565-nm view spans -1.0 to +3.0 s to retain the slower response evolution while
remaining compact enough for grant-page placement.
Both grant subplots retain independent y-axis ticks, numeric tick labels, and
axis labels. A 0.52 inter-panel spacing leaves the right-panel label clear of
the left panel while preserving compact, near-square axes.
Grant-only 565-nm display smoothing is 80 ms and is configurable with
`PHOTOMETRY_GRANT_565_SMOOTH_MS`; this does not alter the underlying aligned
traces, normalization, or summary statistics.
Grant-only 470-nm display smoothing is 100 ms and is configurable with
`PHOTOMETRY_GRANT_470_SMOOTH_MS`.

Production presentations now use standing filenames and are overwritten only
after local validation and server checksum verification:
`photometry_per_session.pptx`, `photometry_pooled_selected.pptx`, and
`behavior_summary_deck.pptx`. Dated deck copies were removed from the server
to prevent users from opening stale analyses. Generated figures, caches, and
PowerPoint files remain outside Git; the scripts and scientific decisions are
version controlled.

### Selected-detector 470 pool through 2026-09-25

The main hemisphere-relative 470 pool uses PS111 R470 and PS113 L470 rather
than averaging both detectors from recent PS113 sessions. This preserves the
usable PS111 hemisphere while avoiding dilution by the weaker, more
oscillatory PS113 R470 traces. Laterality is recoded per detector before
pooling: ipsilateral is right for PS111 R470 and left for PS113 L470. Bilateral
results remain audit/sensitivity analyses. The 9/25 session passed carrier and
voltage QC, so L470 enters the primary descriptive pool and both 565 channels
enter the lick-trial reward pool. Miss trials remain excluded from the default
565 pool and are analyzed separately.

### Canonical spout-position colors

All photometry and behavior plots use the same spout-position palette as
`widefield_pipeline/wfield_local/spout_behavior.py`. Side determines hue and
distance determines lightness: near L/ipsilateral `#005ab1`, near center
`#5c0083`, near R/contralateral `#880c25`, far L/ipsilateral `#7dbfff`, far
center `#cb52ff`, and far R/contralateral `#f26f8a`. Physical-position plots
retain L/center/R labels; hemisphere-relative plots remap L/R to
ipsilateral/contralateral before assigning these same colors. The mapping is
centralized in `analysis/position_style.py` so session, pooled, behavior,
retraction, grant, and deck figures cannot silently diverge.
