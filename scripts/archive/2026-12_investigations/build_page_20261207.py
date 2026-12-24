import json
from pathlib import Path

from PIL import Image

OUT = Path(r"C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad\page_20261207")
OUT.mkdir(exist_ok=True)
ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry")
STEMS = {"PS135": "PS135_20261207_110620", "PS136": "PS136_20261207_130735", "PS137": "PS137_20261207_145432"}
SUM = ROOT / "summary" / "20261207"


def jpg(src, name, width=2000):
    im = Image.open(src).convert("RGB")
    if im.width > width:
        im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    im.save(OUT / name, quality=85)
    return name


rows, sections = [], []
for an, stem in STEMS.items():
    sd = ROOT / "sessions" / an / "20261207" / stem
    m = json.loads((sd / f"{stem}_metrics.json").read_text())
    q = json.loads((sd / f"{stem}_signal_qc.json").read_text())["channels"]
    lr = lambda key, fam, f: " / ".join(f.format(q[f"{s}_{fam}_detect"][key]) for s in "LR")  # noqa: E731
    term = m.get("terminal_no_lick_start_trial_1based")
    rows.append(f"<tr><td>{an}</td><td class=n>{m['duration_s'] / 60:.0f} min</td><td class=n>{m['n_cues']}</td>"
                f"<td class=n>{m['n_cue_lick']} / {m['n_cue_no_lick']}</td><td class=n>{lr('reward_peak_dff_pct', '470', '{:.1f}')}</td>"
                f"<td class=n>{lr('reward_peak_dff_pct', '565', '{:.1f}')}</td><td class=n>{lr('bleach_pct', '470', '{:+.0f}')}</td>"
                f"<td class='n warn'>{lr('bleach_pct', '565', '{:+.0f}')}</td></tr>")
    figs = [(f"{an}_565_position_overlay.jpg", sd / f"{stem}_565_position_overlay.png", "rdLight, all six spout positions",
             "Reward and first lick after reward. L hemisphere, R hemisphere, and hemispheres pooled."),
            (f"{an}_470_position_overlay.jpg", sd / f"{stem}_470_position_overlay.png", "GCaMP, all six spout positions",
             "All licks, first lick of bout, and first lick after reward. Same layout."),
            (f"{an}_qc.jpg", sd / f"{stem}_qc.png", "Signal overview",
             "Full-session 4-Hz envelopes (gray = rewards) and reward-aligned dF/F.")]
    fh = "".join(f'<figure><figcaption><b>{t}</b> {c}</figcaption><a href="{jpg(src, n)}"><img src="{n}" alt="{an} 12/7 {t}" '
                 f'loading="lazy"></a></figure>' for n, src, t, c in figs)
    meta = (f"{m['duration_s'] / 60:.0f} min · {m['n_cues']} cues · {m['n_cue_lick']} hits, {m['n_cue_no_lick']} misses"
            + (f" · terminal no-lick block from trial {term}" if term else ""))
    sections.append(f'<section class=band id="{an.lower()}"><h2>{an}</h2><p class=meta>{meta}</p>{fh}</section>')

summ = [("summary_470.jpg", SUM / "summary_470_position_traces_20261207.png", "GCaMP across 9 sessions",
         "Hit trials only, cue- and first-lick-aligned; positions relative to the recorded hemisphere, L and R pooled; right: mean ± SEM across animals."),
        ("summary_565.jpg", SUM / "summary_565_position_traces_20261207.png", "rdLight across 9 sessions", "Same layout."),
        ("summary_decoding.jpg", SUM / "summary_decoding_20261207.png", "Decoding across full-length sessions (12/4, 12/7)",
         "Raw (◆) vs lick-regressed (●) photometry and licks only (×); filled = p<0.05; bars = mean over sessions.")]
sfig = "".join(f'<figure><figcaption><b>{t}</b> {c}</figcaption><a href="{jpg(src, n)}"><img src="{n}" alt="{t}" loading="lazy"></a></figure>'
               for n, src, t, c in summ)

style = Path(OUT.parent / "page_style.css").read_text(encoding="utf-8")
html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Photometry responses 12/7</title>
<style>{style}</style></head><body>
<header class=band>
<h1>GCaMP carries left/right information at the cue in all three animals for the first time</h1>
<p class=lede>PS135–PS137, 7 December 2026. 90-minute sessions; LED power not logged (assumed unchanged from 12/4: 470 ≈70 µW, 565 ≈36–40 µW). Figures use baseline-corrected rolling z-scores; spout positions are relative to each recorded hemisphere (blue ipsi, purple mid, red contra; dark near, light far).</p>
<ul class=k>
<li><b>Left/right from GCaMP:</b> both hemispheres' GCaMP together decode spout side at the cue in all three animals (0.56–0.61, p&lt;0.05); after lick regression it stays significant in PS135 and PS137. On 12/4 GCaMP showed none (0.40–0.48), so this needs more sessions before it counts as a finding.</li>
<li><b>Distance and six positions:</b> near/far decodes in PS135 and PS136 and survives lick regression (0.57–0.69); PS135's licks alone no longer decode distance today. PS137 near/far is lick-driven. Six-way decoding works in all three (0.19–0.28, chance 0.17).</li>
<li><b>rdLight still bleaches 45–57 %</b> over the session in every fiber; GCaMP changes much less (see table). PS137 had only 3 misses (290 hits); PS135 had 84.</li>
<li><b>Cameras:</b> no dropped frames on any of the 12 recordings; sync pulses on all four cameras. All data archived and SHA-256 verified.</li>
</ul>
<div class=scroll><table><thead><tr><th>Animal</th><th>Length</th><th>Cues</th><th>Hits / misses</th><th>GCaMP reward peak, % dF/F (L / R)</th><th>rdLight reward peak, % dF/F (L / R)</th><th>GCaMP change, %</th><th>rdLight change, %</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<p class=note>Hits = lick before Trial_stop. Change = median of the last vs first minute of the 4-Hz envelope. Click a figure to open it full size.</p>
</header>
<nav><a href="#summary">All sessions</a><a href="#ps135">PS135</a><a href="#ps136">PS136</a><a href="#ps137">PS137</a></nav>
<section class=band id="summary"><h2>All sessions so far</h2><p class=meta>9 sessions (12/3 short, 12/4, 12/7), 3 animals. The 20-minute 12/3 sessions are in the traces but not in decoding (too few blocks).</p>{sfig}</section>
{''.join(sections)}
</body></html>"""
(OUT / "index.html").write_text(html, encoding="utf-8")
print(sorted(p.name for p in OUT.iterdir()))
