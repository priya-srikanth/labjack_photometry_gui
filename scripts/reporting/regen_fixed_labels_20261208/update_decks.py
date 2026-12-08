"""Make corrected copies of the four standing decks: swap every per-position picture for its regenerated version.

Originals are not modified. Output: Photometry/<deck>_fixed_labels_20261208.pptx plus deck_update_log.csv here.
A picture is identified (1) by md5 against the PNGs under sessions/ and pooled/ (same relative name is then taken from
sessions_fixed_labels_20261208/), else (2) by the slide title (session + figure kind). Only figures split by spout
position are swapped; everything else is left exactly as it was. A slide whose per-position figure could not be
regenerated (no h5 on the server, e.g. PS113 9/18) gets a red note instead.
"""
import csv
import glob
import hashlib
import io
import os
import re
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Pt

ROOT = Path('/Volumes/MICROSCOPE/Priya/Photometry')
NEW = ROOT / 'sessions_fixed_labels_20261208'
POOL = ROOT / 'pooled_fixed_labels_20261208'
DECKS = ['photometry_PS135-137_20261203_test_sessions.pptx', 'photometry_PS135-137_per_session.pptx',
         'photometry_per_session.pptx', 'photometry_pooled_selected.pptx']
KINDS = [  # (title pattern, file suffix); order matters
    (r'reward-consumption lick by position', '_470_first_lick_after_reward_by_position.png'),
    (r'470.*responses by spout position', '_470_by_position.png'),
    (r'565.*responses by spout position', '_565_by_position.png'),
    (r'(470|GCaMP).*(overlaid|overlay)', '_470_position_overlay.png'),
    (r'(565|rdLight).*(overlaid|overlay)', '_565_position_overlay.png'),
]
POOLED = {  # pooled deck, by slide number (checked against the old pictures: same figure type on each slide)
    3: 'combined_470_relative_positions.png',
    4: 'combined_565_physical_positions_by_hemisphere.png',
    5: 'combined_565_relative_positions_overlay.png',
    7: 'combined_470_relative_positions_overlay.png',
    9: 'combined_565_relative_positions_overlay.png',
}
AFFECTED = ('by_position', 'position_overlay', 'relative_positions', 'physical_positions', 'all_positions',
            'by_relative_position')

new_by_stemkind = {}
for p in glob.glob(str(NEW / '*/*/*/*.png')):
    new_by_stemkind[os.path.basename(p)] = p
old_md5 = {}
for p in glob.glob(str(ROOT / 'sessions/**/*.png'), recursive=True) + glob.glob(str(ROOT / 'pooled/**/*.png'), recursive=True):
    old_md5[hashlib.md5(open(p, 'rb').read()).hexdigest()] = p


def stem_for(title):
    m = re.search(r'(PS\d+(?:-2)?)\s*[·]?\s*(\d+)/(\d+)', title)
    if not m:
        return None
    animal, mo, day = m.group(1), int(m.group(2)), int(m.group(3))
    date = '2026%02d%02d' % (mo, day)
    pre = 'PS113_2_' if animal == 'PS113-2' else animal + '_'
    hits = sorted({os.path.basename(p).split('_470')[0].split('_565')[0].split('_cue')[0]
                   for p in new_by_stemkind.values() if os.path.basename(p).startswith(pre + date)})
    return hits[0] if hits else ''


def swap(slide, pic, path):
    part, rid = slide.part.get_or_add_image_part(str(path))
    pic._element.blipFill.blip.rEmbed = rid
    w, h = Image.open(path).size
    bw, bh, cx, cy = pic.width, pic.height, pic.left + pic.width // 2, pic.top + pic.height // 2
    crop = pic.crop_left + pic.crop_right + pic.crop_top + pic.crop_bottom
    pic.crop_left = pic.crop_right = pic.crop_top = pic.crop_bottom = 0
    s = min(bw / w, bh / h)
    pic.width, pic.height = int(w * s), int(h * s)
    pic.left, pic.top = int(cx - pic.width / 2), int(cy - pic.height / 2)
    return crop


def note(slide, prs, text):
    tb = slide.shapes.add_textbox(int(prs.slide_width * .02), int(prs.slide_height * .93), int(prs.slide_width * .96), Pt(22))
    r = tb.text_frame.paragraphs[0].add_run()
    r.text = text
    r.font.size = Pt(12); r.font.bold = True; r.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)


rows = []
for deck in DECKS:
    prs = Presentation(str(ROOT / deck))
    for i, slide in enumerate(prs.slides, 1):
        texts = [sh.text_frame.text.strip() for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
        title = texts[0] if texts else ''
        sub = texts[1] if len(texts) > 1 else ''
        if re.search(r'by spout position · 9 sessions|Decoding|Key findings ·|Mean decoding', title):
            # cross-session summary traces and LDA decoding: made with the wrong labels, scripts not available here
            note(slide, prs, 'Made with WRONG position labels (pre-2026-12-08 strobe bug); not regenerated. '
                             'Corrected decoding: Photometry/decoding/20261208_azimuth_grant_decoder/')
            rows.append((deck, i, title, 'FLAGGED ON SLIDE', 'summary/decoding slide: script not available', ''))
            continue
        for pic in [sh for sh in slide.shapes if sh.shape_type == 13]:
            md5 = hashlib.md5(pic.image.blob).hexdigest()
            old = old_md5.get(md5)
            target, how = None, ''
            if old and 'sessions/' in old:
                base = os.path.basename(old)
                if any(a in base for a in AFFECTED):
                    target, how = new_by_stemkind.get(base), 'md5'
                    if target is None:
                        how = 'md5: NO REGENERATED FILE'
                else:
                    how = 'not position-split'
            if target is None and not how:
                if 'pooled' in deck:
                    if i in POOLED:
                        target, how = POOL / POOLED[i], 'pooled slide number'
                else:
                    for pat, suf in KINDS:
                        if re.search(pat, title, re.I):
                            stem = stem_for(title)
                            target = new_by_stemkind.get((stem or '') + suf)
                            how = 'title' if target else 'title: NO REGENERATED FILE (%s)' % (stem or 'no h5 on server')
                            break
            if target is not None and Path(target).exists():
                swap(slide, pic, target)
                rows.append((deck, i, title, 'REPLACED', how, str(target)))
            elif 'NO REGENERATED' in how or (target is not None):
                note(slide, prs, 'Position labels on this slide are WRONG (pre-2026-12-08 strobe bug); not regenerated: raw file not on server.')
                rows.append((deck, i, title, 'FLAGGED ON SLIDE', how, ''))
            else:
                rows.append((deck, i, title, 'kept', how or 'not position-split (by title)', old or ''))
    out = ROOT / deck.replace('.pptx', '_fixed_labels_20261208.pptx')
    prs.save(str(out))
    print(out.name, sum(r[0] == deck and r[3] == 'REPLACED' for r in rows), 'replaced,',
          sum(r[0] == deck and r[3].startswith('FLAG') for r in rows), 'flagged,',
          sum(r[0] == deck and r[3] == 'kept' for r in rows), 'kept')
with open(NEW / 'deck_update_log.csv', 'w', newline='') as f:
    csv.writer(f).writerows([('deck', 'slide', 'title', 'action', 'matched_by', 'new_image')] + rows)
