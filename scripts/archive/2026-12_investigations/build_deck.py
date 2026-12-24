"""PS135-137 12/3 short-test-session deck, matching photometry_per_session.pptx styling."""
import json
import shutil
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Emu, Pt

SCRATCH = Path(__file__).parent
ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry")
OUT = ROOT / "photometry_PS135-137_20261203_test_sessions.pptx"
NAVY, MUTED, PALE, WHITE = (RGBColor.from_string(c) for c in ("19354D", "5B6770", "EAF0F4", "FFFFFF"))
PX = 9525  # EMU per px on the 1280x720 canvas used by the earlier decks

SESSIONS = [("PS135", "PS135_20261203_113448"), ("PS136", "PS136_20261203_124754"),
            ("PS137", "PS137_20261203_135548")]
# Signal-quality numbers from qc_today.py (lock-in 4 Hz envelope; reward dF/F baseline -2..0 s)
QC = {
    "PS135": dict(g=("0.126 / 0.125", "0.33 / 0.47", "0.9 / 1.7"), r=("0.52 / 0.48", "1.7 / 1.6", "9.1 / 16.9")),
    "PS136": dict(g=("0.117 / 0.126", "0.53 / 0.35", "2.5 / 1.0"), r=("0.46 / 0.38", "1.5 / 1.7", "15.8 / 10.7")),
    "PS137": dict(g=("0.129 / 0.135", "0.47 / 0.41", "1.7 / 1.1"), r=("0.62 / 0.51", "1.2 / 1.3", "11.1 / 13.8")),
}

prs = Presentation()
prs.slide_width, prs.slide_height = Emu(1280 * PX), Emu(720 * PX)
BLANK = prs.slide_layouts[6]


def text(slide, s, left, top, width, height, size, color, bold=False, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Emu(left * PX), Emu(top * PX), Emu(width * PX), Emu(height * PX))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for i, line in enumerate(s.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        run.font.name, run.font.size, run.font.bold = "Arial", Pt(size), bold
        run.font.color.rgb = color
        if i:
            p.space_before = Pt(6)
    return box


def background(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def section(title, subtitle, notes=""):
    slide = prs.slides.add_slide(BLANK)
    background(slide, PALE)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Emu(26 * PX), prs.slide_height)
    bar.fill.solid(); bar.fill.fore_color.rgb = NAVY; bar.line.fill.background()
    text(slide, title, 100, 235, 1080, 75, 34, NAVY, bold=True)
    text(slide, subtitle, 102, 325, 1040, 200, 19, MUTED)
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


def figure(title, subtitle, image, notes=""):
    slide = prs.slides.add_slide(BLANK)
    background(slide, WHITE)
    text(slide, title, 44, 18, 1190, 46, 25, NAVY, bold=True)
    text(slide, subtitle, 44, 64, 1190, 28, 13, MUTED)
    bx, by, bw, bh = 35, 94, 1210, 598  # fit-contain inside the same image box as the earlier decks
    w, h = Image.open(image).size
    scale = min(bw / w, bh / h)
    pw, ph = w * scale, h * scale
    pic = slide.shapes.add_picture(str(image), Emu(int((bx + (bw - pw) / 2) * PX)),
                                   Emu(int((by + (bh - ph) / 2) * PX)), Emu(int(pw * PX)), Emu(int(ph * PX)))
    pic._element.nvPicPr.cNvPr.set("descr", title)
    if notes:
        slide.notes_slide.notes_text_frame.text = notes


def table_slide(title, subtitle, header, rows, footer):
    slide = prs.slides.add_slide(BLANK)
    background(slide, WHITE)
    text(slide, title, 44, 18, 1190, 46, 25, NAVY, bold=True)
    text(slide, subtitle, 44, 64, 1190, 28, 13, MUTED)
    shape = slide.shapes.add_table(len(rows) + 1, len(header), Emu(44 * PX), Emu(120 * PX),
                                   Emu(1192 * PX), Emu(44 * PX * (len(rows) + 1)))
    tbl = shape.table
    for c, value in enumerate(header):
        cell = tbl.cell(0, c)
        cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
        cell.text = value
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row):
            cell = tbl.cell(r, c)
            cell.fill.solid(); cell.fill.fore_color.rgb = PALE if r % 2 else WHITE
            cell.text = value
    for r in range(len(rows) + 1):
        for c in range(len(header)):
            for p in tbl.cell(r, c).text_frame.paragraphs:
                for run in p.runs:
                    run.font.name, run.font.size = "Arial", Pt(14)
                    run.font.bold = r == 0 or c == 0
                    run.font.color.rgb = WHITE if r == 0 else NAVY
    text(slide, footer, 44, 340, 1192, 300, 15, NAVY)


# ---- Title + summary ----
section("Photometry: PS135–PS137 short test sessions, 12/3",
        "Bilateral GCaMP (470 nm, 211 Hz) and rdLight (565 nm, 331 Hz); ~21 min each; 45–60 cued rewards\n"
        "Standardized 200-Hz NTA demodulation and rolling z-score, as in the PS111–PS113 per-session deck")

rows = []
for animal, _ in SESSIONS:
    q = QC[animal]
    rows.append([animal, *q["g"], *q["r"]])
table_slide("Signal quality: rdLight strong, GCaMP clean but small",
            "Values are L / R. Carrier SNR 60–64 dB on every detector; no saturation; DAC carriers clean",
            ["Animal", "GCaMP light (V)", "GCaMP noise (% dF/F)", "GCaMP reward peak (% dF/F)",
             "rdLight light (V)", "rdLight noise (% dF/F)", "rdLight reward peak (% dF/F)"],
            rows,
            "rdLight: large reward-locked transients (peak 0.24–0.36 s), L–R envelope r = 0.82–0.98.\n"
            "GCaMP: consistent 1–2% reward response at 0.2–0.5 s with low noise, but light is 0.12–0.135 V, "
            "below the 0.15 V pooling gate; steep bleaching over the first 2–5 min.\n"
            "Short test sessions: 6–10 rewards per position group and 2–6 misses per animal — "
            "position and miss comparisons are descriptive only.")

# ---- Per session ----
for animal, stem in SESSIONS:
    d = ROOT / "sessions" / animal / "20261203" / stem
    qc_png = d / f"{stem}_qc.png"
    shutil.copy2(SCRATCH / f"{stem}_qc.png", qc_png)
    m = json.loads((d / f"{stem}_metrics.json").read_text(encoding="utf-8"))
    pos = m["position_565"]["L_565_detect"]["reward"]
    counts = ", ".join(f"{g} {pos[g]['n_events']}" for g in
                       ("near ipsi", "near mid", "near contra", "far ipsi", "far mid", "far contra") if g in pos)
    note = (f"{m['duration_s']:.1f} s; {m['n_cues']} cues; {m['n_cue_lick']} lick trials; "
            f"{m['n_cue_no_lick']} misses; {m['n_first_bout_licks']} first-of-bout licks. "
            f"470 ~60 uW, detector gain 10.")
    section(f"{animal} · 12/3", f"{note}\nRewards per position group (L hemisphere labels): {counts}.", note)
    figure(f"{animal} 12/3: signal overview", "Full-session 4-Hz envelopes (gray lines = rewards) and reward-aligned dF/F",
           qc_png, note)
    figure(f"{animal} 12/3: fast 470-nm lick responses", "All licks versus first lick of bout; 200 Hz, 6-Hz display low-pass",
           d / f"{stem}_470_all_vs_first_bout_200Hz.png", note)
    figure(f"{animal} 12/3: 470-nm responses by spout position", "Near/far ipsi, middle and contra; all licks and first lick of bout",
           d / f"{stem}_470_by_position.png", note)
    figure(f"{animal} 12/3: 470-nm reward-consumption lick response", "First lick after reward; one event per rewarded consumption bout",
           d / f"{stem}_470_first_lick_after_reward_200Hz.png", note)
    figure(f"{animal} 12/3: 470-nm reward-consumption lick by position", "First lick after reward; near/far ipsi, middle and contra",
           d / f"{stem}_470_first_lick_after_reward_by_position.png", note)
    figure(f"{animal} 12/3: 565-nm cue response—lick versus miss",
           f"Cue-aligned traces overlaid within hemisphere; {m['n_cue_no_lick']} misses in session, "
           f"legend n counts complete windows only",
           d / f"{stem}_565_cue_lick_vs_miss_overlay.png", note)
    figure(f"{animal} 12/3: 565-nm responses by spout position", "Reward and first lick after reward; near/far ipsi, middle and contra",
           d / f"{stem}_565_by_position.png", note)

prs.save(OUT)
print(OUT, len(prs.slides), "slides")
