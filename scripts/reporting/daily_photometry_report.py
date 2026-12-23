"""Daily photometry reporting for the PS135+ cohort (bilateral GCaMP 470/211 Hz + rdLight 565/331 Hz).

Two subcommands:

  session  Analyse recordings into N:\\...\\Photometry\\sessions\\<animal>\\<YYYYMMDD>\\<stem>\\
           1. standardized per-session figures (scripts/reporting/analyze_ps113_20260915.py, unchanged)
           2. signal-quality overview: 4-Hz lock-in envelopes, reward-aligned dF/F, noise budget
              -> <stem>_qc.png, <stem>_signal_qc.json
           3. position overlays: all six spout positions overlaid, L hemisphere / R hemisphere /
              hemispheres pooled, for GCaMP and rdLight -> <stem>_{470,565}_position_overlay.png
           4. <stem>_session_info.json (excitation note etc.) for the deck

  deck     Build a standing per-session deck from the session folders that exist, grouped by
           animal then date.  Deck membership = which session folders exist (batch_analysis.md).

Examples:
  python scripts/reporting/daily_photometry_report.py session N:\\...\\data\\PS135_20261204_121330.h5 \\
      --power-note "470 ~70 uW; 470 detector gain 10"
  python scripts/reporting/daily_photometry_report.py deck --animals PS135 PS136 PS137 \\
      --output N:\\MICROSCOPE\\Priya\\Photometry\\photometry_PS135-137_per_session.pptx

Pooled-hemisphere convention: spout positions are recoded relative to each fibre
(near/far x ipsi/mid/contra).  For each relative position the pooled trace is the mean of the
L- and R-hemisphere mean traces (equal hemisphere weight); the shaded band combines the two
SEMs as sqrt(semL^2 + semR^2) / 2.  The same trial can enter different relative positions in the
two hemispheres; mid positions use the same trials in both, so the pooled band is approximate.
Units are baseline-corrected rolling z-scores, matching the per-session deck.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy.signal import butter, sosfiltfilt  # noqa: E402

from labjack_photometry_gui.analysis.align import align_to_events  # noqa: E402
from labjack_photometry_gui.analysis.config import load_analysis_config  # noqa: E402
from labjack_photometry_gui.analysis.events import extract_events  # noqa: E402
from labjack_photometry_gui.analysis.geometry import CHANNEL_HEMISPHERE, relative_labels  # noqa: E402
from labjack_photometry_gui.analysis.pipeline import process_channel  # noqa: E402
from labjack_photometry_gui.analysis.quality import channel_signal  # noqa: E402
from labjack_photometry_gui.analysis.session import PhotometrySession  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / "config" / "analysis.yaml"
PHOTOMETRY_ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry")
CAMERA_ROOT = Path(r"N:\MICROSCOPE\Priya\Behavior_cameras\photometry")

_spec = importlib.util.spec_from_file_location("std_report", REPO / "scripts" / "reporting" / "analyze_ps113_20260915.py")
STD = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(STD)

CARRIER = {"L_470_detect": 211.0, "R_470_detect": 211.0, "L_565_detect": 331.0, "R_565_detect": 331.0}
SENSOR = {"470": "GCaMP", "565": "rdLight"}
GROUPS, COLORS = STD.POSITION_GROUPS, STD.POSITION_COLORS


def session_dir(stem: str) -> Path:
    animal, date = stem.split("_")[0], stem.split("_")[1]
    return PHOTOMETRY_ROOT / "sessions" / animal / date / stem


# --------------------------------------------------------------------------- signal QC
def _hp(x, fc, fs):
    return sosfiltfilt(butter(2, fc, btype="high", fs=fs, output="sos"), x)


def _noise_budget(raw, t, carrier, fs, seconds=600.0):
    """Envelope fluctuation (0.5-4 Hz) vs additive noise measured far from both carriers."""
    n = min(raw.size, int(seconds * fs))
    x = raw[:n].astype(float) - raw[:n].mean()
    t = t[:n] - t[0]
    lp = butter(4, 4.0, fs=fs, output="sos")
    bp = butter(2, [0.5, 3.9], btype="band", fs=fs / 25, output="sos")

    def comp(f, ref):
        return sosfiltfilt(lp, 2 * x * ref(2 * np.pi * f * t))[::25]

    amp = np.hypot(comp(carrier, np.cos), comp(carrier, np.sin))
    env = sosfiltfilt(bp, amp)[400:-400].std()
    far = np.mean([sosfiltfilt(bp, comp(f, np.cos))[400:-400].std() for f in (155.0, 165.0, 265.0, 285.0)])
    return {"envelope_fluct_pct": float(100 * env / amp.mean()), "additive_pct": float(100 * far / amp.mean()),
            "additive_share_pct": float(100 * (far / env) ** 2)}


def signal_qc(path: Path, out: Path, title: str) -> dict:
    with PhotometrySession(path) as s:
        ev = extract_events(s)
        fs = s.sample_rate_hz
        t_full = s.time(0, s.n_samples)
        sigs = {ch: channel_signal(s, ch, carrier_hz=c) for ch, c in CARRIER.items()}
        budgets = {ch: _noise_budget(s.analog(ch), t_full, c, fs) for ch, c in CARRIER.items()}
    first = sigs["L_470_detect"]
    rate = first.rate_hz
    t = t_full[:: first.decimation][: first.trace.size]
    metrics = {"duration_s": float(t[-1]), "n_rewards": int(ev.reward_s.size), "channels": {}}
    fig, axes = plt.subplots(4, 2, figsize=(14, 11), gridspec_kw={"width_ratios": [3, 1]})
    envs = {}
    for row, (ch, sig) in enumerate(sigs.items()):
        x = sig.trace.astype(float)
        good = np.isfinite(x)
        xi = np.interp(np.arange(x.size), np.flatnonzero(good), x[good])
        envs[ch] = xi
        n60, n5 = int(60 * rate), int(5 * rate)
        bleach = 100 * (np.median(xi[-n5 - n60:-n5]) - np.median(xi[n5:n5 + n60])) / np.median(xi[n5:n5 + n60])
        fast = _hp(xi, 0.5, rate)[n5:-n5]
        noise = 100 * 1.4826 * np.median(np.abs(fast - np.median(fast))) / np.mean(xi)
        al = align_to_events(xi, t, ev.reward_s, 2.0, 4.0)
        color = "tab:green" if "470" in ch else "tab:red"
        rec = {"light_v": float(sig.light_v), "bleach_pct": float(bleach), "noise_pct_dff": float(noise),
               "oscillation_hz": float(sig.oscillation_hz), "oscillation_prominence": float(sig.oscillation_prominence),
               "passes_quality_gate": bool(sig.passes()), **budgets[ch]}
        if al.values.shape[0]:
            base = al.values[:, al.time_s < 0].mean(axis=1, keepdims=True)
            dff = 100 * (al.values - base) / base
            m, sem = dff.mean(0), dff.std(0, ddof=1) / np.sqrt(dff.shape[0])
            win = (al.time_s > 0) & (al.time_s < 1.5)
            k = int(np.argmax(np.abs(m[win])))
            rec.update(reward_n=int(dff.shape[0]), reward_peak_dff_pct=float(m[win][k]),
                       reward_peak_t_s=float(al.time_s[win][k]), reward_peak_over_sem=float(m[win][k] / sem[win][k]))
            ax2 = axes[row, 1]
            ax2.plot(al.time_s, dff.T, color="0.85", lw=0.3)
            ax2.plot(al.time_s, m, color=color, lw=1.5)
            ax2.fill_between(al.time_s, m - sem, m + sem, alpha=0.3, color=color)
            lim = np.nanpercentile(np.abs(dff), 99)
            ax2.set_ylim(-lim, lim)
            ax2.axvline(0, color="k", lw=0.5)
            ax2.set_ylabel("dF/F % (reward)")
        metrics["channels"][ch] = rec
        ax = axes[row, 0]
        ax.plot(t / 60, xi, lw=0.4, color=color)
        ax.set_ylabel(f"{ch.split('_')[0]} {SENSOR[ch.split('_')[1]]}\nenvelope V")
        for r in ev.reward_s:
            ax.axvline(r / 60, color="k", lw=0.2, alpha=0.25)
    axes[-1, 0].set_xlabel("time (min)")
    axes[-1, 1].set_xlabel("time from reward (s)")
    fig.suptitle(f"{title}: GCaMP 211 Hz / rdLight 331 Hz, 4-Hz lock-in envelopes")
    fig.tight_layout()
    fig.savefig(out / f"{path.stem}_qc.png", dpi=110)
    plt.close(fig)

    def corr(a, b):
        fa, fb = _hp(envs[a], 0.1, rate), _hp(envs[b], 0.1, rate)
        return float(np.corrcoef(fa[500:-500], fb[500:-500])[0, 1])

    metrics["envelope_r"] = {"LR_470": corr("L_470_detect", "R_470_detect"),
                             "LR_565": corr("L_565_detect", "R_565_detect"),
                             "L_470_565": corr("L_470_detect", "L_565_detect"),
                             "R_470_565": corr("R_470_detect", "R_565_detect")}
    (out / f"{path.stem}_signal_qc.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


# --------------------------------------------------------------------------- position overlays
def _group_traces(session, events, config, channel, event_s, window_s, cache):
    trace = process_channel(session, channel, CARRIER[channel], "zscore", config, cache)
    pre, post = abs(window_s[0]) + 0.05, window_s[1] + 0.05
    al = align_to_events(trace.values, trace.time_s, event_s, pre, post).baseline_corrected((-1, -0.5))
    show = (al.time_s >= window_s[0]) & (al.time_s <= window_s[1])
    labels = np.asarray(relative_labels(events.position_of(al.event_s), CHANNEL_HEMISPHERE[channel]), dtype=object)
    out = {}
    for g in GROUPS:
        sel = labels == g
        if sel.sum() >= 2:
            v = al.values[sel][:, show]
            m, s = STD.mean_sem(v)
            out[g] = (STD.lowpass(m), STD.lowpass(s), int(sel.sum()))
    return al.time_s[show], out


def position_overlays(path: Path, out: Path, title: str, config) -> dict:
    cache = out / "derived_cache_200Hz"
    summary = {}
    with PhotometrySession(path) as session:
        events = extract_events(session)
        bouts = STD.first_bout_licks(events.lick_s)
        specs = {
            "470": [("all licks", events.lick_s, (-1.0, 1.0)), ("first lick of bout", bouts, (-1.0, 1.0)),
                    ("first lick after reward", events.first_lick_after_reward_s, (-1.0, 1.0))],
            "565": [("reward", events.reward_s, (-1.0, 3.5)),
                    ("first lick after reward", events.first_lick_after_reward_s, (-1.0, 3.5))],
        }
        for fam, rows in specs.items():
            chans = (f"L_{fam}_detect", f"R_{fam}_detect")
            fig, axes = plt.subplots(len(rows), 3, figsize=(17, 4.2 * len(rows)), sharex=True, squeeze=False)
            summary[fam] = {}
            for r, (ev_name, ev_s, win) in enumerate(rows):
                t, left = _group_traces(session, events, config, chans[0], ev_s, win, cache)
                _, right = _group_traces(session, events, config, chans[1], ev_s, win, cache)
                pooled = {g: ((left[g][0] + right[g][0]) / 2, np.sqrt(left[g][1] ** 2 + right[g][1] ** 2) / 2,
                              left[g][2] + right[g][2]) for g in GROUPS if g in left and g in right}
                summary[fam][ev_name] = {}
                for c, (label, data) in enumerate((("L hemisphere", left), ("R hemisphere", right),
                                                   ("hemispheres pooled", pooled))):
                    ax = axes[r, c]
                    for g, col in zip(GROUPS, COLORS):
                        if g not in data:
                            continue
                        m, s, n = data[g]
                        ax.plot(t * 1000, m, color=col, lw=2.0, label=f"{g} (n={n})")
                        ax.fill_between(t * 1000, m - s, m + s, color=col, alpha=0.12, lw=0)
                        mask = (t >= 0) & (t <= 0.5)
                        k = int(np.argmax(m[mask]))
                        summary[fam][ev_name].setdefault(label, {})[g] = {
                            "peak_z": float(m[mask][k]), "latency_s": float(t[mask][k]), "n": n}
                    STD.style(ax)
                    ax.legend(frameon=False, fontsize=7.5, loc="upper right")
                    if r == 0:
                        ax.set_title(label, fontsize=13)
                    if c == 0:
                        ax.set_ylabel(f"{ev_name}\nbaseline-corrected rolling z")
                    if r == len(rows) - 1:
                        ax.set_xlabel("time from event (ms)")
                lo = min(a.get_ylim()[0] for a in axes[r]); hi = max(a.get_ylim()[1] for a in axes[r])
                for a in axes[r]:
                    a.set_ylim(lo, hi)
            fig.suptitle(f"{title}: {SENSOR[fam]} ({fam} nm) responses, all six spout positions overlaid\n"
                         "positions relative to recorded hemisphere; pooled = mean of L and R hemisphere means; "
                         f"200 Hz NTA spectrogram, {STD.LOWPASS_HZ:g} Hz display low-pass; rows share y-scale")
            fig.tight_layout()
            fig.savefig(out / f"{path.stem}_{fam}_position_overlay.png", dpi=170, bbox_inches="tight")
            plt.close(fig)
    (out / f"{path.stem}_position_overlay_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


# --------------------------------------------------------------------------- session command
def run_session(path: Path, power_note: str, skip_standard: bool) -> None:
    stem = path.stem
    animal, date = stem.split("_")[0], stem.split("_")[1]
    day = f"{int(date[4:6])}/{int(date[6:8])}"
    out = session_dir(stem)
    out.mkdir(parents=True, exist_ok=True)
    print(f"=== {path.name} -> {out}", flush=True)
    if not skip_standard:
        STD.SOURCE, STD.SUBJECT, STD.SESSION_DAY = path, animal, day
        STD.OUTPUT_STEM, STD.POWER_NOTE, STD.OUTPUT = stem, power_note, out
        STD.main()
    config = load_analysis_config(CONFIG)
    config = replace(config, demodulation=replace(config.demodulation, target_rate_hz=STD.RATE))
    signal_qc(path, out, f"{animal} {day}")
    position_overlays(path, out, f"{animal} {day}", config)
    (out / f"{stem}_session_info.json").write_text(json.dumps(
        {"source": str(path), "animal": animal, "date": date, "excitation_note": power_note}, indent=2), encoding="utf-8")


# --------------------------------------------------------------------------- deck command
def build_deck(animals: list[str], output: Path, title: str, mode: str = "all") -> None:
    """Build a deck. mode: "all" (everything, legacy), "animal" (one animal: its notes, QC, camera QC,
    per-session figures and its decoding tables) or "cohort" (cross-animal: all notes, QC table,
    cross-session summaries, confusion matrices, per-day decoding findings and figures, stability)."""
    per_animal = mode in ("all", "animal")
    cohort = mode in ("all", "cohort")
    from PIL import Image
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Emu, Pt

    navy, muted, pale, white = (RGBColor.from_string(c) for c in ("19354D", "5B6770", "EAF0F4", "FFFFFF"))
    px = 9525
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(1280 * px), Emu(720 * px)
    blank = prs.slide_layouts[6]

    def text(slide, s, left, top, width, height, size, color, bold=False):
        tf = slide.shapes.add_textbox(Emu(left * px), Emu(top * px), Emu(width * px), Emu(height * px)).text_frame
        tf.word_wrap = True
        for i, line in enumerate(s.split("\n")):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            run = p.add_run()
            run.text = line
            run.font.name, run.font.size, run.font.bold, run.font.color.rgb = "Arial", Pt(size), bold, color
            if i:
                p.space_before = Pt(6)

    def bg(slide, color):
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = color

    def section(t, sub, notes=""):
        sl = prs.slides.add_slide(blank)
        bg(sl, pale)
        bar = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Emu(26 * px), prs.slide_height)
        bar.fill.solid(); bar.fill.fore_color.rgb = navy; bar.line.fill.background()
        text(sl, t, 100, 200, 1080, 75, 34, navy, bold=True)
        text(sl, sub, 102, 290, 1060, 380, 17, muted)
        if notes:
            sl.notes_slide.notes_text_frame.text = notes

    def figure(t, sub, image: Path, notes=""):
        if not image.exists():
            return
        sl = prs.slides.add_slide(blank)
        bg(sl, white)
        text(sl, t, 44, 18, 1190, 46, 25, navy, bold=True)
        text(sl, sub, 44, 64, 1190, 28, 13, muted)
        bx, by, bw, bh = 35, 94, 1210, 598
        w, h = Image.open(image).size
        sc = min(bw / w, bh / h)
        pic = sl.shapes.add_picture(str(image), Emu(int((bx + (bw - w * sc) / 2) * px)), Emu(int((by + (bh - h * sc) / 2) * px)),
                                    Emu(int(w * sc * px)), Emu(int(h * sc * px)))
        pic._element.nvPicPr.cNvPr.set("descr", t)
        if notes:
            sl.notes_slide.notes_text_frame.text = notes

    def table(t, sub, header, rows, footer="", font=12):
        sl = prs.slides.add_slide(blank)
        bg(sl, white)
        text(sl, t, 44, 18, 1190, 46, 25, navy, bold=True)
        text(sl, sub, 44, 64, 1190, 28, 13, muted)
        row_h = 34
        tbl = sl.shapes.add_table(len(rows) + 1, len(header), Emu(44 * px), Emu(110 * px), Emu(1192 * px),
                                  Emu(row_h * px * (len(rows) + 1))).table
        for r in range(len(rows) + 1):
            for c in range(len(header)):
                cell = tbl.cell(r, c)
                cell.fill.solid()
                cell.fill.fore_color.rgb = navy if r == 0 else (pale if r % 2 else white)
                cell.text = header[c] if r == 0 else rows[r - 1][c]
                for p in cell.text_frame.paragraphs:
                    for run in p.runs:
                        run.font.name, run.font.size = "Arial", Pt(font)
                        run.font.bold = r == 0 or c < 2
                        run.font.color.rgb = white if r == 0 else navy
        if footer:
            text(sl, footer, 44, 150 + row_h * (len(rows) + 1) + 40, 1192, 200, 14, navy)

    sessions = []
    for animal in animals:
        for date_dir in sorted((PHOTOMETRY_ROOT / "sessions" / animal).glob("[0-9]" * 8)):
            for sdir in sorted(p for p in date_dir.iterdir() if p.is_dir() and p.name.startswith(animal)):
                if (sdir / f"{sdir.name}_metrics.json").exists():
                    sessions.append((animal, date_dir.name, sdir))
    if not sessions:
        raise SystemExit("no analysed sessions found")

    def load(p):
        return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else {}

    dates = sorted({d for _, d, _ in sessions})
    fmt_day = lambda d: f"{int(d[4:6])}/{int(d[6:8])}"  # noqa: E731
    section(title, f"Bilateral GCaMP (470 nm, 211 Hz) and rdLight (565 nm, 331 Hz)\n"
                   f"Sessions {', '.join(fmt_day(d) for d in dates)}; grouped by animal, then date\n"
                   "Standardized 200-Hz NTA demodulation; rolling z-score for position comparisons")

    notes_path = PHOTOMETRY_ROOT / "experiment_notes.md"
    if notes_path.exists():
        entries = [ln[2:].strip() for ln in notes_path.read_text(encoding="utf-8").splitlines() if ln.startswith("- ")]
        if mode == "animal":
            # keep this animal's entries plus rig/cohort-wide ones ("all", "rig", "cohort", "PS135–PS137" ranges)
            def _applies(e):
                who = e.split("|")[1] if e.count("|") >= 2 else ""
                return any(an in who for an in animals) or "–" in who or not re.search(r"PS\d+", who)
            entries = [e for e in entries if _applies(e)]
        # paginate: ~165 characters per rendered line at 13 pt, ~23 lines per slide
        pages, cur, used = [], [], 0.0
        for e in entries:
            need = -(-len(e) // 165) + 0.4
            if cur and used + need > 23:
                pages.append(cur); cur, used = [], 0.0
            cur.append(e); used += need
        if cur:
            pages.append(cur)
        for k, page in enumerate(pages, 1):
            sl = prs.slides.add_slide(blank)
            bg(sl, white)
            suffix = f" ({k}/{len(pages)})" if len(pages) > 1 else ""
            text(sl, "Experiment notes and errors" + suffix, 44, 18, 1190, 46, 25, navy, bold=True)
            text(sl, f"From {notes_path}; newest first", 44, 64, 1190, 28, 13, muted)
            text(sl, "\n".join(f"• {e}" for e in page), 44, 100, 1190, 600, 13, navy)
            sl.notes_slide.notes_text_frame.text = "\n".join(page)

    rows = []
    for animal, date, sdir in sessions:
        q = load(sdir / f"{sdir.name}_signal_qc.json").get("channels", {})
        m = load(sdir / f"{sdir.name}_metrics.json")

        def lr(key, fam, f="{:.2f}"):
            vals = [q.get(f"{s}_{fam}_detect", {}).get(key) for s in "LR"]
            return " / ".join("–" if v is None else f.format(v) for v in vals)
        rows.append([animal, fmt_day(date), f"{m.get('duration_s', 0) / 60:.0f} min, {m.get('n_cues', '?')} cues",
                     lr("light_v", "470", "{:.3f}"), lr("noise_pct_dff", "470"), lr("reward_peak_dff_pct", "470", "{:.1f}"),
                     lr("light_v", "565"), lr("reward_peak_dff_pct", "565", "{:.1f}"), lr("bleach_pct", "565", "{:+.0f}")])
    table("Signal quality by animal and session", "L / R; light = detector carrier amplitude; reward peak = mean dF/F "
          "0–1.5 s; change = last vs first minute",
          ["Animal", "Date", "Session", "GCaMP light (V)", "GCaMP noise (% dF/F)", "GCaMP reward peak (%)",
           "rdLight light (V)", "rdLight reward peak (%)", "rdLight change (%)"], rows)

    for date in dates if per_animal else []:
        cam_csv = CAMERA_ROOT / date / f"dropped_frames_summary_{date}.csv"
        if cam_csv.exists():
            import csv as _csv
            with open(cam_csv) as fh:
                recs = [r for r in _csv.DictReader(fh) if mode != "animal" or r["session"] in animals]
            if not recs:
                continue
            crow = [[r["session"], r["cam"], r["rows"], r["dropped"], r["max_dt_ms"], r["fps"], r["dur_s"], r.get("sync_pulses", "")]
                    for r in recs]
            table(f"Camera QC {fmt_day(date)}: dropped frames", f"Bonsai frame-id continuity; {cam_csv}",
                  ["Session", "Camera", "Frames", "Dropped", "Max interval (ms)", "fps", "Duration (s)", "Sync pulses"],
                  crow, font=11)

    # ---- cross-session summary (summary_position_traces.py, summary_decoding.py); newest summary/<date> only
    sum_dirs = sorted((PHOTOMETRY_ROOT / "summary").glob("[0-9]" * 8))
    if sum_dirs and cohort:
        sdir_sum = sum_dirs[-1]
        tag = sdir_sum.name
        tr_meta = load(sdir_sum / f"summary_position_traces_{tag}.json").get("sessions", {})
        tr_meta = {a: v for a, v in tr_meta.items() if a in animals}
        n_sess = sum(len(v) for v in tr_meta.values())
        sess_txt = "; ".join(f"{a}: " + ", ".join(f"{fmt_day(s.split('_')[1])} ({n} hits)" for s, n in v)
                             for a, v in sorted(tr_meta.items()))
        method = ("Hit trials only (lick before Trial_stop). 200-Hz rolling z, per-trial baseline −1 to −0.5 s before the cue. "
                  "Positions relative to the recorded hemisphere; L and R fibres pooled. Per animal: all sessions pooled; "
                  "right column: mean ± SEM across animals.\nDecoding: logistic regression on 6 time bins, leave-blocks-out CV, "
                  "100 block permutations; lick-regressed = after subtracting the GLM lick component. Short (~20 min) "
                  "sessions are excluded from decoding (too few blocks for leave-blocks-out CV).")
        section(f"Summary across sessions · through {fmt_day(tag)}",
                f"{n_sess} sessions, {len(tr_meta)} animals\n{sess_txt}\n\n{method}", method)
        figure(f"GCaMP by spout position · {n_sess} sessions", "Hit trials; cue- and first-lick-aligned; positions relative "
               "to recorded hemisphere; L and R pooled", sdir_sum / f"summary_470_position_traces_{tag}.png", method)
        figure(f"rdLight by spout position · {n_sess} sessions", "Hit trials; cue- and first-lick-aligned; positions relative "
               "to recorded hemisphere; L and R pooled", sdir_sum / f"summary_565_position_traces_{tag}.png", method)
        dec = load(sdir_sum / f"summary_decoding_{tag}.json")
        if dec:
            figure("Decoding across sessions: raw vs lick-regressed",
                   "◆ raw, ● lick-regressed, × licks only; filled = p<0.05; bars = mean of full-length sessions",
                   sdir_sum / f"summary_decoding_{tag}.png", method)
            tab = {(t["animal"], t["align"], t["task"], t["features"], t["kind"]): t for t in dec["table"]
                   if t["animal"] in animals}
            drows = []
            for an in sorted({k[0] for k in tab}):
                for task, lab, fs in (("near/far", "near vs far", "all 4"), ("left/right", "left vs right", "rdLight L-R"),
                                      ("left/right", "left vs right", "GCaMP L+R"),
                                      ("azimuth", "azimuth L/C/R", "all 4"), ("six", "6 positions", "all 4")):
                    cells = []
                    for al in ("cue", "cue_engaged", "lick"):
                        for kind in ("raw", "lick-regressed", "licks"):
                            t = tab.get((an, al, task, "licks" if kind == "licks" else fs, kind))
                            cells.append("–" if not t else f"{t['mean_full']:.2f}")
                    n = tab.get((an, "cue", task, fs, "raw"), {}).get("n_full", 0)
                    drows.append([an, f"{lab}: {fs} (n={n})"] + cells)
            per_tab = 8  # rows per slide; 12 rows (3 animals x 4 tasks) overflow one slide
            for k in range(0, len(drows), per_tab):
                part = f" ({k // per_tab + 1}/{-(-len(drows) // per_tab)})" if len(drows) > per_tab else ""
                table("Mean decoding accuracy over full-length sessions" + part,
                      "Balanced accuracy; chance 0.5 (binary), 0.33 (azimuth) or 0.17 (6 positions); Cue/Lick = hit trials; Engaged = cue-aligned, "
                      "every trial through the last detected lick; per-session values and p in the figure",
                      ["Animal", "Task: features", "Cue raw", "Cue lick-regr.", "Cue licks only", "Engaged raw",
                       "Engaged lick-regr.", "Engaged licks only", "Lick raw", "Lick lick-regr.", "Lick licks only"],
                      drows[k:k + per_tab], font=10)
            wfig = sdir_sum / f"summary_decoding_windows_{tag}.png"
            if wfig.exists():
                figure("Decoding: full 3-s response window and pre-cue lick-free",
                       "Reward arrives at the cue and the median first lick is ~0.13 s, so no post-cue window is lick-free; "
                       "pre-cue −2–0 s with no detected lick is the lick-independent readout", wfig, method)
                wrows = []
                for an in sorted({k[0] for k in tab}):
                    for task, lab, fs in (("near/far", "near vs far", "all 4"), ("left/right", "left vs right", "rdLight L-R"),
                                          ("left/right", "left vs right", "GCaMP L+R"),
                                      ("azimuth", "azimuth L/C/R", "all 4"), ("six", "6 positions", "all 4")):
                        cells = []
                        for al, kinds_ in (("cue3", ("raw", "lick-regressed", "licks")),
                                           ("cue3_engaged", ("raw", "lick-regressed", "licks")),
                                           ("precue_nolick", ("raw", "lick-regressed"))):
                            for kind in kinds_:
                                t = tab.get((an, al, task, "licks" if kind == "licks" else fs, kind))
                                cells.append("–" if not t else f"{t['mean_full']:.2f}")
                        n = tab.get((an, "precue_nolick", task, fs, "raw"), {}).get("n_full", 0)
                        wrows.append([an, f"{lab}: {fs} (n={n})"] + cells)
                for k in range(0, len(wrows), per_tab):
                    part = f" ({k // per_tab + 1}/{-(-len(wrows) // per_tab)})" if len(wrows) > per_tab else ""
                    table("Mean decoding accuracy: 0–3 s and pre-cue windows" + part,
                          "Balanced accuracy over full-length sessions; chance 0.5 (binary), 0.33 (azimuth) or 0.17 (6 positions); "
                          "Engaged = every trial through the last detected lick; pre-cue = engaged trials with no detected lick −2–0 s",
                          ["Animal", "Task: features", "0–3 s raw", "0–3 s lick-regr.", "0–3 s licks only", "Engaged 0–3 s raw",
                           "Engaged 0–3 s lick-regr.", "Engaged 0–3 s licks only", "Pre-cue raw", "Pre-cue lick-regr."],
                          wrows[k:k + per_tab], font=10)
        # confusion matrices (summary_confusion.py): engaged cue window first, then pre-cue, then hit trials
        conf_method = ("Cross-validated predictions (leave-blocks-out) summed over each animal's full-length sessions; "
                       "rows = true physical position, normalised to 1; cohort = mean of the animals' matrices. "
                       "Rows of panels: photometry (all 4 channels), photometry after lick regression, licks alone.")
        conf = sorted(sdir_sum.glob(f"confusion_*_{tag}.png"))
        if conf:
            section("Decoder confusion matrices", conf_method, conf_method)
            for win, wlab in (("cue_engaged", "cue 0–1.2 s, engaged window"), ("precue_nolick", "pre-cue −2–0 s, lick-free"),
                              ("cue", "cue 0–1.2 s, hit trials")):
                for task, tlab in (("six", "6 positions"), ("near-far", "distance"), ("azimuth", "azimuth L/C/R")):
                    figure(f"Confusion: {tlab} · {wlab}", "Row-normalised; diagonal mean = balanced accuracy; physical positions",
                           sdir_sum / f"confusion_{win}_{task}_{tag}.png", conf_method)

    for animal, date, sdir in sessions if per_animal else []:
        stem, day = sdir.name, fmt_day(date)
        m = load(sdir / f"{stem}_metrics.json")
        info = load(sdir / f"{stem}_session_info.json")
        q = load(sdir / f"{stem}_signal_qc.json")
        pos = m.get("position_565", {}).get("L_565_detect", {}).get("reward", {})
        counts = ", ".join(f"{g} {pos[g]['n_events']}" for g in GROUPS if g in pos)
        term = m.get("terminal_no_lick_start_trial_1based")
        note = (f"{m['duration_s']:.1f} s; {m['n_cues']} cues; {m['n_cue_lick']} lick trials; {m['n_cue_no_lick']} misses"
                + (f" (terminal no-lick block from trial {term}, {m['n_terminal_no_lick']} trials)" if term else "")
                + f". {info.get('excitation_note', '')}")
        qc_line = ""
        if q:
            ch = q["channels"]
            qc_line = ("\nGCaMP light {:.3f}/{:.3f} V, noise {:.2f}/{:.2f}% dF/F (additive share {:.0f}/{:.0f}%); "
                       "rdLight reward peak {:.1f}/{:.1f}% dF/F.").format(
                ch["L_470_detect"]["light_v"], ch["R_470_detect"]["light_v"], ch["L_470_detect"]["noise_pct_dff"],
                ch["R_470_detect"]["noise_pct_dff"], ch["L_470_detect"]["additive_share_pct"],
                ch["R_470_detect"]["additive_share_pct"], ch["L_565_detect"].get("reward_peak_dff_pct", float("nan")),
                ch["R_565_detect"].get("reward_peak_dff_pct", float("nan")))
        section(f"{animal} · {day}", f"{note}{qc_line}\nRewards per position group (L-hemisphere labels): {counts}.", note)
        f = lambda suffix: sdir / f"{stem}_{suffix}"  # noqa: E731
        figure(f"{animal} {day}: signal overview", "Full-session 4-Hz envelopes (gray = rewards) and reward-aligned dF/F", f("qc.png"), note)
        figure(f"{animal} {day}: GCaMP position overlay", "All six spout positions; L, R and hemispheres pooled; rolling z",
               f("470_position_overlay.png"), note)
        figure(f"{animal} {day}: rdLight position overlay", "All six spout positions; L, R and hemispheres pooled; rolling z",
               f("565_position_overlay.png"), note)
        figure(f"{animal} {day}: fast 470-nm lick responses", "All licks versus first lick of bout; 200 Hz, 6-Hz display low-pass",
               f("470_all_vs_first_bout_200Hz.png"), note)
        figure(f"{animal} {day}: 470-nm responses by spout position", "Near/far ipsi, middle and contra; all licks and first lick of bout",
               f("470_by_position.png"), note)
        figure(f"{animal} {day}: 470-nm reward-consumption lick response", "First lick after reward; one event per rewarded consumption bout",
               f("470_first_lick_after_reward_200Hz.png"), note)
        figure(f"{animal} {day}: 470-nm reward-consumption lick by position", "First lick after reward; near/far ipsi, middle and contra",
               f("470_first_lick_after_reward_by_position.png"), note)
        figure(f"{animal} {day}: 565-nm cue response—lick versus miss",
               f"Cue-aligned traces within hemisphere; {m['n_cue_no_lick']} misses in session, legend n counts complete windows only",
               f("565_cue_lick_vs_miss_overlay.png"), note)
        figure(f"{animal} {day}: 565-nm responses by spout position", "Reward and first lick after reward; near/far ipsi, middle and contra",
               f("565_by_position.png"), note)
        if term:
            figure(f"{animal} {day}: terminal no-lick cue response", f"Terminal miss block begins at trial {term}",
                   f("565_terminal_no_lick_overlay.png"), note)
            figure(f"{animal} {day}: cue outcome timeline", "Lick and no-lick trials across the session",
                   f("cue_outcome_timeline.png"), note)

    # ---- spout-position decoding after lick regression (scripts/reporting/decode_lick_regressed.py)
    for gdir in sorted((PHOTOMETRY_ROOT / "decoding").glob("[0-9]" * 8 + "/lick_regressed")):
        res_path = gdir / "lick_regressed_decoding.json"
        if not res_path.exists():
            continue
        day = fmt_day(gdir.parent.name)
        res = load(res_path)["results"]
        res = {s: v for s, v in res.items() if s.split("_")[0] in animals}
        if not res:
            continue
        findings = (gdir / "findings.txt").read_text(encoding="utf-8").strip() if (gdir / "findings.txt").exists() else ""
        method = ("Event-kernel GLM per channel (lick, cue, reward kernels; 200 Hz rolling z; whole session; no position "
                  "labels). Only the lick-predicted part is subtracted, then the residual is decoded: logistic regression, "
                  "6 time bins, hit trials, leave-blocks-out CV, 100 block permutations.")
        if mode != "animal":
            section(f"Decoding after lick regression · {day}", method, method)
        if findings and cohort:
            sl = prs.slides.add_slide(blank)
            bg(sl, white)
            text(sl, f"Key findings · {day}", 44, 18, 1190, 46, 25, navy, bold=True)
            text(sl, "\n".join(f"• {line}" for line in findings.splitlines() if line.strip()), 44, 90, 1190, 600, 15, navy)
            sl.notes_slide.notes_text_frame.text = findings

        def cell(s, key):
            r = res[s]["decoding"].get(key)
            if not r:
                return "–"
            return f"{r['acc']:.2f}" + ("**" if r["p_perm"] < 0.01 else "*" if r["p_perm"] < 0.05 else "")

        rows = []
        for s in sorted(res):
            for task, label, sets in (("near/far", "near vs far", ("all 4", "GCaMP L+R")),
                                      ("left/right", "left vs right", ("rdLight L-R", "GCaMP L+R")),
                                      ("azimuth", "azimuth L/C/R", ("all 4",)),
                                      ("six", "6 positions", ("all 4",))):
                for fs in sets:
                    rows.append([s.split("_")[0], f"{label}: {fs}",
                                 cell(s, f"cue|{task}|raw {fs}"), cell(s, f"cue|{task}|lick-regressed {fs}"),
                                 cell(s, f"cue_engaged|{task}|raw {fs}"), cell(s, f"cue_engaged|{task}|lick-regressed {fs}"),
                                 cell(s, f"lick|{task}|raw {fs}"), cell(s, f"lick|{task}|lick-regressed {fs}"),
                                 cell(s, f"cue|{task}|lick behaviour"), cell(s, f"cue_engaged|{task}|lick behaviour")])
        per = 9
        for k in range(0, len(rows), per):
            table(f"Decoding before vs after lick regression · {day}" + (f" ({k // per + 1})" if len(rows) > per else ""),
                  "Balanced accuracy; chance 0.5 (binary), 0.33 (azimuth) or 0.17 (6 positions); * p<0.05, ** p<0.01 vs block-permutation null",
                  ["Animal", "Task: features", "Cue raw", "Cue lick-regr.", "Engaged raw", "Engaged lick-regr.",
                   "First lick raw", "First lick lick-regr.", "Licks only (cue)", "Licks only (engaged)"], rows[k:k + per], font=10)
        if cohort:
            figure(f"Decoding before vs after lick regression · {day}",
                   "◆ raw, ● lick-regressed; filled = p<0.05; gray = null 95%; rdL L−R = rdLight hemisphere difference",
                   gdir / "decoding_raw_vs_lick_regressed.png", method)
            figure(f"GLM lick kernels · {day}", "Per-lick response of each channel, fit jointly with cue and reward kernels",
                   gdir / "glm_lick_kernels.png", method)

    # ---- signal stability across the session, bleaching, power (scratch analysis response_vs_time.py / test_retest.py)
    import csv as _csv
    for qdir in sorted((PHOTOMETRY_ROOT / "qc").glob("response_vs_time_" + "[0-9]" * 8)) if cohort else []:
        binned = qdir / "binned_relative.csv"
        if not binned.exists():
            continue
        with open(binned, encoding="utf-8") as fh:
            recs = [r for r in _csv.DictReader(fh) if r["animal"] in animals]
        if not recs:
            continue
        day = fmt_day(qdir.name.rsplit("_", 1)[1])
        method = ("Raw demodulated envelope (no z-scoring), hit trials. Baseline F = mean −1–0 s before cue; reward "
                  "response = mean 0–1 s after first lick − F; cue response = 0–0.5 s after cue − F; dF/F = response / F. "
                  "Each session split into five equal-time fifths; values are last fifth relative to first fifth.\n"
                  "Sensor bleaching: F and raw response fall together, dF/F constant. Background (cord/tissue) bleaching: "
                  "F falls, raw response constant, dF/F rises.")
        section(f"Signal stability, bleaching and power · {day}", method, method)
        fpath = qdir / "findings.txt"
        if fpath.exists():
            findings = fpath.read_text(encoding="utf-8").strip()
            sl = prs.slides.add_slide(blank)
            bg(sl, white)
            text(sl, f"Bleaching, power and stroke-study power · {day}", 44, 18, 1190, 46, 25, navy, bold=True)
            text(sl, "\n".join(f"• {line}" for line in findings.splitlines() if line.strip()), 44, 84, 1190, 610, 14, navy)
            sl.notes_slide.notes_text_frame.text = findings
        last = {}
        for r in recs:
            if int(r["tbin"]) == max(int(x["tbin"]) for x in recs):
                last[(r["animal"], r["date"], r["fibre"])] = r
        rows = []
        for an in animals:
            for date in sorted({k[1] for k in last if k[0] == an}):
                for sensor, fam in (("GCaMP", "470"), ("rdLight", "565")):
                    pair = [last.get((an, date, f"{s}_{fam}")) for s in "LR"]
                    if not all(pair):
                        continue
                    f2 = lambda key: " / ".join(f"{float(p[key]):.2f}" for p in pair)  # noqa: E731
                    rows.append([an, f"{fmt_day(date)} {sensor}", pair[0]["n"], f2("F_rel"), f2("rew_raw_rel"),
                                 f2("rew_dff_rel"), f2("cue_dff_rel"), f"{float(pair[0]['nlick_rel']):.2f}"])
        per = 12
        for k in range(0, len(rows), per):
            table(f"Last fifth vs first fifth of session · {day}" + (f" ({k // per + 1})" if len(rows) > per else ""),
                  "L / R fibre; 1.00 = unchanged; n = hit trials in last fifth; licks = licks 0–1 s after first lick",
                  ["Animal", "Session · sensor", "n", "Baseline F", "Raw reward resp.", "Reward dF/F", "Cue dF/F",
                   "Licks"], rows[k:k + per], font=11)
        figure(f"Does the signal shrink over the session? · {day}",
               "Relative to first fifth; top = baseline F, bottom = reward dF/F; solid 12/4 (≈90 min), dashed 12/3 (≈20 min)",
               qdir / "response_vs_time.png", method)
        tr_csv = qdir / "test_retest_20min.csv"
        if tr_csv.exists():
            with open(tr_csv, encoding="utf-8") as fh:
                tr = [r for r in _csv.DictReader(fh) if r["animal"] in animals]
            idx = {(r["animal"], r["fibre"], r["measure"]): float(r["ratio"]) for r in tr}
            trows = []
            for an in animals:
                for sensor, fam in (("GCaMP", "470"), ("rdLight", "565")):
                    vals = []
                    for meas in ("cue_dff", "rew_dff"):
                        lv, rv = idx.get((an, f"L_{fam}", meas)), idx.get((an, f"R_{fam}", meas))
                        vals += ["–", "–"] if lv is None or rv is None else [f"{lv:.2f} / {rv:.2f}", f"{lv / rv:.2f}"]
                    trows.append([an, sensor] + vals)
            table(f"Day-to-day reliability · 12/3 vs first 20 min of {day}",
                  "Evoked dF/F on the later day ÷ earlier day (L / R), and L÷R hemisphere ratio of those ratios (1.00 = stable)",
                  ["Animal", "Sensor", "Cue dF/F ratio", "Cue L÷R", "Reward dF/F ratio", "Reward L÷R"], trows,
                  footer="Raw ratios swing 0.48–1.60× and move together across fibres within an animal (session-wide factor); "
                         "normalizing by the other hemisphere narrows this to 0.68–1.26 (about ±20–30%). Two days only, one of them 20 min.")
    prs.save(output)
    print(output, len(prs.slides), "slides")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("session")
    s.add_argument("h5", nargs="+", type=Path)
    s.add_argument("--power-note", required=True, help="excitation/gain note recorded with the session")
    s.add_argument("--skip-standard", action="store_true", help="skip the standardized per-session figures")
    d = sub.add_parser("deck")
    d.add_argument("--animals", nargs="+", required=True)
    d.add_argument("--output", type=Path, required=True)
    d.add_argument("--title", default="Photometry: per-session analyses")
    # split decks (2026-12-23, after widefield): one per animal + one cross-animal
    ds = sub.add_parser("decks", help="photometry_<animal>_sessions.pptx per animal + photometry_cohort_analysis.pptx")
    ds.add_argument("--animals", nargs="+", required=True)
    ds.add_argument("--outdir", type=Path, default=PHOTOMETRY_ROOT)
    args = ap.parse_args()
    if args.cmd == "session":
        for h5 in args.h5:
            run_session(h5, args.power_note, args.skip_standard)
    elif args.cmd == "decks":
        for an in args.animals:
            build_deck([an], args.outdir / f"photometry_{an}_sessions.pptx",
                       f"{an}: photometry QC and per-session analyses", mode="animal")
        build_deck(args.animals, args.outdir / "photometry_cohort_analysis.pptx",
                   f"Photometry cohort analysis: {', '.join(args.animals)}", mode="cohort")
    else:
        build_deck(args.animals, args.output, args.title)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
