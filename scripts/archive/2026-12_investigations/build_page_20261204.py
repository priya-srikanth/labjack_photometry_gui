"""Build the 12/4 responses page (index.html + JPEG figures) from the session folders."""
import json
from pathlib import Path

from PIL import Image

OUT = Path(__file__).parent / "page_20261204"
OUT.mkdir(exist_ok=True)
ROOT = Path(r"N:\MICROSCOPE\Priya\Photometry\sessions")
SESS = [("PS135", "PS135_20261204_121330"), ("PS136", "PS136_20261204_140552"), ("PS137", "PS137_20261204_155116")]
FIGS = [("565_position_overlay", "rdLight, all six spout positions",
         "Reward and first lick after reward. L hemisphere, R hemisphere, and hemispheres pooled (mean of the two hemisphere means)."),
        ("470_position_overlay", "GCaMP, all six spout positions",
         "All licks, first lick of bout, and first lick after reward. Same layout."),
        ("qc", "Signal overview",
         "Full-session 4-Hz envelopes (gray = rewards) and reward-aligned dF/F.")]


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


rows, sections, nav = [], [], []
for animal, stem in SESS:
    d = ROOT / animal / "20261204" / stem
    m = json.loads((d / f"{stem}_metrics.json").read_text())
    q = json.loads((d / f"{stem}_signal_qc.json").read_text())["channels"]
    c = lambda ch, k, f: f.format(q[ch][k])  # noqa: E731
    rows.append(f"<tr><td>{animal}</td><td class=n>{m['duration_s']/60:.0f} min</td><td class=n>{m['n_cues']}</td>"
                f"<td class=n>{m['n_cue_lick']} / {m['n_cue_no_lick']}</td>"
                f"<td class=n>{c('L_470_detect','reward_peak_dff_pct','{:.1f}')} / {c('R_470_detect','reward_peak_dff_pct','{:.1f}')}</td>"
                f"<td class=n>{c('L_565_detect','reward_peak_dff_pct','{:.1f}')} / {c('R_565_detect','reward_peak_dff_pct','{:.1f}')}</td>"
                f"<td class=n>{c('L_470_detect','bleach_pct','{:+.0f}')} / {c('R_470_detect','bleach_pct','{:+.0f}')}</td>"
                f"<td class=n warn>{c('L_565_detect','bleach_pct','{:+.0f}')} / {c('R_565_detect','bleach_pct','{:+.0f}')}</td></tr>")
    figs = []
    for key, title, cap in FIGS:
        src = d / f"{stem}_{key}.png"
        name = f"{animal}_{key}.jpg"
        im = Image.open(src).convert("RGB")
        if im.width > 2400:
            im = im.resize((2400, round(im.height * 2400 / im.width)), Image.LANCZOS)
        im.save(OUT / name, quality=86, optimize=True)
        figs.append(f'<figure><figcaption><b>{esc(title)}</b> {esc(cap)}</figcaption>'
                    f'<a href="{name}"><img src="{name}" alt="{animal} 12/4 {esc(title)}" loading="lazy"></a></figure>')
    term = m.get("terminal_no_lick_start_trial_1based")
    meta = (f"{m['duration_s']/60:.0f} min · {m['n_cues']} cues · {m['n_cue_lick']} hits, {m['n_cue_no_lick']} misses"
            + (f" · terminal no-lick block from trial {term}" if term else ""))
    nav.append(f'<a href="#{animal.lower()}">{animal}</a>')
    sections.append(f'<section class=band id="{animal.lower()}"><h2>{animal}</h2><p class=meta>{esc(meta)}</p>{"".join(figs)}</section>')

html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Photometry responses 12/4</title>
<style>
/* VOICE clinical lab report. IDEA a figure binder for one recording day. PICTURE the overlay figures themselves.
   COLOUR white/ink with the rig's spout palette as accent. TYPE IBM Plex Sans. LAYOUT finding, table, then one band per animal. */
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600;700&display=swap');
:root{{color-scheme:light dark;--bg:light-dark(#ffffff,#10151c);--ink:light-dark(#18212b,#e6ebf0);--mut:light-dark(#5b6770,#9aa7b2);
--line:light-dark(#dde3e8,#2a3440);--card:light-dark(#f4f7f9,#17202a);--blue:light-dark(#005ab1,#7dbfff);--warn:light-dark(#880c25,#f26f8a)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "IBM Plex Sans",system-ui,sans-serif;overflow-x:clip}}
.band{{padding:clamp(24px,4vw,56px) max(5vw,16px);max-width:1340px;margin:0 auto}}
h1{{font-size:clamp(28px,4vw,44px);line-height:1.08;margin:0 0 14px;text-wrap:balance;max-width:24ch}}
h2{{font-size:30px;margin:0 0 4px}}
.lede{{max-width:72ch;margin:0 0 8px}} .meta{{color:var(--mut);margin:0 0 18px}}
ul.k{{max-width:80ch;padding-left:1.1em;margin:14px 0 0}} ul.k li{{margin:6px 0}}
.scroll{{overflow-x:auto}} table{{border-collapse:collapse;width:100%;font-size:15px;margin-top:22px}}
th,td{{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}}
th{{font-weight:600;color:var(--mut);font-size:13px}} td.n{{text-align:right;font-variant-numeric:tabular-nums}} td.warn{{color:var(--warn);font-weight:600}}
nav{{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line);display:flex;gap:6px;padding:8px max(5vw,16px);overflow-x:auto}}
nav a{{flex:none;color:var(--blue);text-decoration:none;font-weight:600;padding:10px 14px;border-radius:8px}} nav a:hover,nav a:focus-visible{{background:var(--card)}}
figure{{margin:0 0 30px;background:var(--card);border-radius:12px;padding:14px}}
figcaption{{margin:0 0 10px;color:var(--mut)}} figcaption b{{color:var(--ink)}}
img{{display:block;width:100%;height:auto;border-radius:6px;background:#fff}}
.note{{color:var(--mut);font-size:14px;max-width:80ch}}
</style></head><body>
<header class=band>
<h1>Every channel responds to licks and rewards; rdLight dims by more than half over 90 minutes</h1>
<p class=lede>PS135–PS137, 4 December 2026. 90-minute sessions, 470 nm raised to about 70 µW. Figures use baseline-corrected rolling z-scores; spout positions are relative to each recorded hemisphere (blue ipsi, purple mid, red contra; dark near, light far).</p>
<ul class=k>
<li><b>rdLight:</b> large reward-locked transients in all six fibers, peaking 0.22–0.26 s after reward (1.6–5.0 z by position). Present at every spout position; position differences reach about 2× within a fiber but are not yet consistent across animals.</li>
<li><b>GCaMP:</b> lick-locked response in all six fibers: 0.8–1.8 z at the first lick after reward, 0.4–1.5 z at the first lick of a bout. One fiber is weaker in PS135 (L) and PS136 (R). Small in dF/F (0.4–1.2 %).</li>
<li><b>rdLight baseline fell 53–57 % in every channel</b>, both hemispheres and all three animals at the same rate, while GCaMP stayed within ±6 %. The uniform rate points to something shared (565 LED output or the optical path) as much as to sensor bleaching; a power-meter reading at the fiber tip before and after a session would separate them. Rolling z-scoring absorbs the drift, and responses stay clear to the end.</li>
</ul>
<div class=scroll><table><thead><tr><th>Animal</th><th>Length</th><th>Cues</th><th>Hits / misses</th><th>GCaMP reward peak, % dF/F (L / R)</th><th>rdLight reward peak, % dF/F (L / R)</th><th>GCaMP change, %</th><th>rdLight change, %</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<p class=note>Hits = lick before Trial_stop (canonical repo definition). Change = median of the last vs first minute of the 4-Hz envelope. Click a figure to open it full size.</p>
</header>
<nav>{''.join(nav)}</nav>
{''.join(sections)}
</body></html>"""
(OUT / "index.html").write_text(html, encoding="utf-8")
print(OUT, sorted(p.name for p in OUT.iterdir()))
