"""PowerPoint decks built from the analysed session, decoding and summary folders.

Deck membership = which session folders exist (docs/batch_analysis.md). Modes:

* ``animal``: one deck per animal (``photometry_<animal>_sessions.pptx``): that animal's
  experiment notes plus rig-wide ones, signal QC, camera QC, per-session figures and its
  per-day decoding tables.
* ``cohort``: one cross-animal summary deck (``photometry_cohort_analysis.pptx``): QC table,
  cross-session traces, decoding summaries and confusion matrices only. No experiment notes,
  per-day decoding pages or the 12/4 stability/bleaching investigation (2026-12-24, at the
  experimenter's request); those stay in the per-animal decks or the "all" deck.
* ``all``: everything in one deck (the original single per-session deck).

Everything is read from ``settings().output`` (photometry_root and camera_root).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from labjack_photometry_gui.analysis.config import settings
from labjack_photometry_gui.reporting.standard_figures import POSITION_GROUPS as GROUPS

PHOTOMETRY_ROOT = Path(settings().output.photometry_root)
CAMERA_ROOT = Path(settings().output.camera_root)


def camera_qc_rows(date: str) -> list[dict]:
    """Rows of every dropped-frame summary CSV for ``date`` (one per archive run), de-duplicated."""
    import csv

    rows, seen = [], set()
    folder = CAMERA_ROOT / date
    for path in sorted(folder.glob(f"dropped_frames_summary_{date}*.csv")):
        with open(path) as fh:
            for r in csv.DictReader(fh):
                key = (r.get("session"), r.get("cam"), r.get("recording"))
                if key not in seen:
                    seen.add(key)
                    rows.append(r)
    return rows

# --------------------------------------------------------------------------- deck command
def build_deck(animals: list[str], output: Path, title: str, mode: str = "all") -> None:
    """Build a deck. mode: "all" (everything, legacy), "animal" (one animal: its notes, QC, camera QC,
    per-session figures and its decoding tables) or "cohort" (cross-animal summary: QC table,
    cross-session summaries and confusion matrices only)."""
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
    fmt_day = lambda d: f"{int(d[4:6])}/{int(d[6:8])}"
    section(title, f"Bilateral GCaMP (470 nm, 211 Hz) and rdLight (565 nm, 331 Hz)\n"
                   f"Sessions {', '.join(fmt_day(d) for d in dates)}; grouped by animal, then date\n"
                   "Standardized 200-Hz NTA demodulation; rolling z-score for position comparisons")

    notes_path = PHOTOMETRY_ROOT / "experiment_notes.md"
    if notes_path.exists() and mode != "cohort":  # notes live in the per-animal decks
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
        # all dropped-frame summaries of the day (dropped_frames_summary_<date>.csv and the
        # _<animal> copies written when a second animal is archived the same day)
        all_recs = camera_qc_rows(date)
        cam_csv = CAMERA_ROOT / date / f"dropped_frames_summary_{date}*.csv"
        if all_recs:
            recs = [r for r in all_recs if mode != "animal" or r["session"] in animals]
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
        f = lambda suffix: sdir / f"{stem}_{suffix}"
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
    # per-day pages: per-animal decks (tables) and the legacy "all" deck; the cohort deck keeps
    # only the cross-session summaries
    day_dirs = sorted((PHOTOMETRY_ROOT / "decoding").glob("[0-9]" * 8 + "/lick_regressed"))
    for gdir in (day_dirs if mode != "cohort" else []):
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
    for qdir in sorted((PHOTOMETRY_ROOT / "qc").glob("response_vs_time_" + "[0-9]" * 8)) if mode == "all" else []:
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
                    f2 = lambda key: " / ".join(f"{float(p[key]):.2f}" for p in pair)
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


def build_split_decks(animals: list[str], outdir: Path | None = None) -> None:
    """One deck per animal plus the cross-animal cohort deck (the daily ``decks`` command)."""
    outdir = Path(outdir) if outdir else PHOTOMETRY_ROOT
    for an in animals:
        build_deck([an], outdir / f"photometry_{an}_sessions.pptx",
                   f"{an}: photometry QC and per-session analyses", mode="animal")
    build_deck(list(animals), outdir / "photometry_cohort_analysis.pptx",
               f"Photometry cohort analysis: {', '.join(animals)}", mode="cohort")
