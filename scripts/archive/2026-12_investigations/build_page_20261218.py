import json
from pathlib import Path

from PIL import Image

SP = Path(r"C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad")
OUT = SP / "page_20261218"
OUT.mkdir(exist_ok=True)
ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry")
SUM = ROOT / "summary" / "20261218"
BV = ROOT / "qc" / "bleach_vs_activity_20261218"
DATES = ["20261209", "20261210", "20261211", "20261214", "20261216", "20261217", "20261218"]


def jpg(src, name, width=2000):
    im = Image.open(src).convert("RGB")
    if im.width > width:
        im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    im.save(OUT / name, quality=82)
    return name


def fig(name, src, title, cap, alt):
    return (f'<figure><figcaption><b>{title}</b> {cap}</figcaption><a href="{jpg(src, name)}">'
            f'<img src="{name}" alt="{alt}" loading="lazy"></a></figure>')


rows, sections = [], {}
for d in DATES:
    for an in ["PS135", "PS136", "PS137"]:
        for sd in sorted((ROOT / "sessions" / an / d).glob(f"{an}_{d}_*")):
            stem = sd.name
            m = json.loads((sd / f"{stem}_metrics.json").read_text())
            q = json.loads((sd / f"{stem}_signal_qc.json").read_text())["channels"]
            lr = lambda key, fam, f: " / ".join(f.format(q[f"{s}_{fam}_detect"][key]) for s in "LR")  # noqa: E731
            flag = " *" if an == "PS136" and d >= "20261217" else ""
            miss = m["n_cue_no_lick"] / max(m["n_cues"], 1)
            rows.append(f"<tr><td>{an}{flag}</td><td>{d[4:6]}/{d[6:]}</td><td class=n>{m['duration_s'] / 60:.0f}</td>"
                        f"<td class=n>{m['n_cue_lick']} / <span{' class=warn' if miss > 0.3 else ''}>{m['n_cue_no_lick']}</span></td>"
                        f"<td class=n>{lr('reward_peak_dff_pct', '470', '{:.1f}')}</td>"
                        f"<td class=n>{lr('reward_peak_dff_pct', '565', '{:.1f}')}</td>"
                        f"<td class=n>{lr('bleach_pct', '470', '{:+.0f}')}</td><td class=n>{lr('bleach_pct', '565', '{:+.0f}')}</td></tr>")
            figs = fig(f"{stem}_565.jpg", sd / f"{stem}_565_position_overlay.png", "rdLight, six positions", "", f"{an} {d} rdLight") + \
                fig(f"{stem}_470.jpg", sd / f"{stem}_470_position_overlay.png", "GCaMP, six positions", "", f"{an} {d} GCaMP")
            sections.setdefault(an, []).append(
                f"<details><summary>{an} {d[4:6]}/{d[6:]} · {m['duration_s'] / 60:.0f} min · {m['n_cue_lick']} hits, "
                f"{m['n_cue_no_lick']} misses</summary>{figs}</details>")

summ = fig("summary_470.jpg", SUM / "summary_470_position_traces_20261218.png", "GCaMP, all 28 sessions",
           "Hit trials, cue- and first-lick-aligned; positions relative to the recorded hemisphere, L and R pooled; right: mean ± SEM across animals.",
           "GCaMP summary traces") + \
    fig("summary_565.jpg", SUM / "summary_565_position_traces_20261218.png", "rdLight, all 28 sessions", "Same layout.", "rdLight summary traces") + \
    fig("summary_decoding.jpg", SUM / "summary_decoding_20261218.png", "Decoding, full-length sessions 12/4–12/18",
        "Raw (◆) vs lick-regressed (●) photometry and licks only (×); filled = p&lt;0.05; bars = mean over sessions.", "Decoding summary") + \
    fig("bleach_vs_activity.jpg", BV / "bleach_vs_activity.png", "Bleaching vs activity",
        "Top: within-session fall in raw light vs fall in lick rate, one point per session. Bottom: light change per lick/s after removing the time trend (≈0).",
        "Bleaching vs activity")

style = (SP / "page_style.css").read_text(encoding="utf-8")
html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Photometry responses 12/9–12/18</title>
<meta name="claude:search" content="Lab results page for fibre photometry sessions recorded 9 to 18 December 2026 in three mice. A key-findings summary, a per-session table of trial counts, reward responses and signal decline, cross-session trace and decoding figures, a bleaching analysis, and expandable per-session figures.">
<style>{style}</style></head><body>
<header class=band>
<h1>Distance still decodes; the light is fading, and it is bleaching, not behaviour</h1>
<p class=lede>PS135–PS137, 16 sessions from 9 to 18 December 2026 (28 sessions in total since 12/3). All position labels use the corrected reader (commit 654c957). LED power was not logged. PS136 had no sessions from 12/10 to 12/16 because its R VLS fibre broke on 12/10; a new fibre was put in on 12/16, so PS136 R from 12/17 (*) is not comparable with earlier sessions.</p>
<ul class=k>
<li><b>Near vs far</b> (cue window, mean of full sessions 12/4–12/18): PS135 0.70 (licks alone 0.72), PS136 0.78 (0.70), PS137 0.68 (0.75). Only PS136 beats licks alone.</li>
<li><b>Left vs right:</b> the rdLight hemisphere difference decodes side in PS137 (0.70); PS135 0.58, at chance from 12/16; PS136 0.55. GCaMP is at chance.</li>
<li><b>Six positions:</b> 0.27–0.31 (chance 0.17); PS135 and PS137 do no better than licks alone.</li>
<li><b>Signal:</b> GCaMP light falls 15–32 % within every session from 12/9 on (about 0 on 12/4), and rdLight light 50–80 %. rdLight starting light is now about 10 % of 12/4. The fall follows time on the light, not licking (minute-to-minute r ≈ 0; misses no dimmer than hits). PS136's week off restored part of its rdLight light, which is the signature of bleaching. GCaMP reward response is about half of early December.</li>
<li><b>Behaviour:</b> more misses late in the period; PS136 missed 54 % on 12/17 and 51 % on 12/18.</li>
<li><b>Data:</b> 16 H5 files and 64 camera recordings (128 files) archived and SHA-256 verified; no dropped frames in any recording.</li>
<li><b>Suggested:</b> lower rdLight to about 20–25 µW and GCaMP to about 35 µW, measure power at the fibre tip before and after each session, and run the patch cord alone into a black cap for 30 min to test for patch-cord bleaching.</li>
</ul>
<div class=scroll><table><thead><tr><th>Animal</th><th>Date</th><th>Min</th><th>Hits / misses</th><th>GCaMP reward peak, % dF/F (L / R)</th><th>rdLight reward peak, % dF/F (L / R)</th><th>GCaMP change, % (L / R)</th><th>rdLight change, % (L / R)</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<p class=note>Hits = lick before Trial_stop; misses over 30 % are highlighted. Change = last vs first minute of the 4-Hz envelope. * new R fibre. Click a figure to open it full size.</p>
</header>
<nav><a href="#summary">All sessions</a><a href="#ps135">PS135</a><a href="#ps136">PS136</a><a href="#ps137">PS137</a></nav>
<section class=band id="summary"><h2>All sessions so far</h2><p class=meta>28 sessions, 3 animals. The 20-minute 12/3 sessions are in the traces but not in decoding (too few blocks).</p>{summ}</section>
{''.join(f'<section class=band id="{an.lower()}"><h2>{an}</h2>{"".join(v)}</section>' for an, v in sections.items())}
</body></html>"""
(OUT / "index.html").write_text(html, encoding="utf-8")
print(len(rows), "rows;", sorted(p.name for p in OUT.iterdir()))
