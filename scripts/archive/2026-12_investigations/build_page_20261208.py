import json
from pathlib import Path

from PIL import Image

OUT = Path(r"C:\Users\SabatiniLab\AppData\Local\Temp\claude\179e1046909c5be2\75562561-0650-44ac-a1f6-4ea8ae924b78\scratchpad\page_20261208")
OUT.mkdir(exist_ok=True)
ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry")
STEMS = {"PS135": "PS135_20261208_105659", "PS136": "PS136_20261208_123455", "PS137": "PS137_20261208_141423"}
SUM = ROOT / "summary" / "20261208"


def jpg(src, name, width=2000):
    im = Image.open(src).convert("RGB")
    if im.width > width:
        im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    im.save(OUT / name, quality=85)
    return name


rows, sections = [], []
for an, stem in STEMS.items():
    sd = ROOT / "sessions" / an / "20261208" / stem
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
    fh = "".join(f'<figure><figcaption><b>{t}</b> {c}</figcaption><a href="{jpg(src, n)}"><img src="{n}" alt="{an} 12/8 {t}" '
                 f'loading="lazy"></a></figure>' for n, src, t, c in figs)
    meta = (f"{m['duration_s'] / 60:.0f} min · {m['n_cues']} cues · {m['n_cue_lick']} hits, {m['n_cue_no_lick']} misses"
            + (f" · terminal no-lick block from trial {term}" if term else ""))
    sections.append(f'<section class=band id="{an.lower()}"><h2>{an}</h2><p class=meta>{meta}</p>{fh}</section>')

summ = [("summary_470.jpg", SUM / "summary_470_position_traces_20261208.png", "GCaMP across 12 sessions",
         "Hit trials only, cue- and first-lick-aligned; positions relative to the recorded hemisphere, L and R pooled; right: mean ± SEM across animals."),
        ("summary_565.jpg", SUM / "summary_565_position_traces_20261208.png", "rdLight across 12 sessions", "Same layout."),
        ("summary_decoding.jpg", SUM / "summary_decoding_20261208.png", "Decoding across full-length sessions (12/4, 12/7, 12/8)",
         "Raw (◆) vs lick-regressed (●) photometry and licks only (×); filled = p<0.05; bars = mean over sessions.")]
sfig = "".join(f'<figure><figcaption><b>{t}</b> {c}</figcaption><a href="{jpg(src, n)}"><img src="{n}" alt="{t}" loading="lazy"></a></figure>'
               for n, src, t, c in summ)

style = Path(OUT.parent / "page_style.css").read_text(encoding="utf-8")
html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Photometry responses 12/8</title>
<style>{style}</style></head><body>
<header class=band>
<h1>With corrected spout labels, distance decoding is the strongest yet</h1>
<p class=lede>PS135–PS137, 8 December 2026. All position-split results use the fixed position reader (commit 654c957: bits read after the strobe; labels match the bits at the cue in 100 % of trials). The 12/4 and 12/7 decoding and the cross-session summary were regenerated with the fix. LED power not logged; rdLight light is about a third lower than on 12/7.</p>
<ul class=k>
<li><b>Near vs far:</b> cue-window decoding 0.82 (PS135) and 0.83 (PS136), essentially unchanged after lick regression and above licks alone (0.74, 0.75). PS137 0.65, below licks alone (0.71).</li>
<li><b>Six positions:</b> 0.30, 0.40, 0.23 (chance 0.17); PS136's 0.40 is the highest so far.</li>
<li><b>Left vs right:</b> rdLight hemisphere difference decodes side in PS137 on every full day (0.71–0.78); weak in PS135 and PS136. GCaMP's 12/7 left/right result did not repeat on 12/8 (0.46–0.53) or exist on 12/4, so it is not reliable.</li>
<li><b>Signal:</b> rdLight bleached 33–49 % today, less than earlier days, and its starting light keeps falling day to day (PS135 L 0.52 V on 12/3, 0.16 V today). GCaMP light is steady.</li>
<li><b>Behavior and cameras:</b> 266, 234 and 312 hits (11, 53, 12 misses). No dropped frames on any of the 12 camera recordings; all H5 and camera files archived and SHA-256 verified.</li>
</ul><div class=scroll><table><thead><tr><th>Animal</th><th>Length</th><th>Cues</th><th>Hits / misses</th><th>GCaMP reward peak, % dF/F (L / R)</th><th>rdLight reward peak, % dF/F (L / R)</th><th>GCaMP change, %</th><th>rdLight change, %</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<p class=note>Hits = lick before Trial_stop. Change = median of the last vs first minute of the 4-Hz envelope. Click a figure to open it full size.</p>
</header>
<nav><a href="#summary">All sessions</a><a href="#ps135">PS135</a><a href="#ps136">PS136</a><a href="#ps137">PS137</a></nav>
<section class=band id="summary"><h2>All sessions so far</h2><p class=meta>12 sessions (12/3 short, 12/4, 12/7, 12/8), 3 animals. The 20-minute 12/3 sessions are in the traces but not in decoding (too few blocks).</p>{sfig}</section>
{''.join(sections)}
</body></html>"""
(OUT / "index.html").write_text(html, encoding="utf-8")
print(sorted(p.name for p in OUT.iterdir()))

