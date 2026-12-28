"""Draw the Vietnamese poems of the Poems gallery of Hana Awase New Moon.

The poems are pictures, POEM_PARTS_<language>.MRG in allpac.mrg. Entry 14 to 25 of it hold the text: a
picture of n poems is n blocks of BLOCK pixels, one below the other, and the sheet's "Poems" tab names
block b of entry e "Pee-bb" (b from 1). The other entries are the gallery's art and are kept.

The Vietnamese pictures are made from the English ones (same sizes and palette) and take the place of
the Traditional Chinese ones; vi_buttons.py puts them into vi_pac and vi_exe.py makes the gallery read
them when Vietnamese is chosen. The poems are the same in the four games.
"""
import os
import re
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from mrg import join, split
from picture import Picture
from vi_text import tables

SOURCE = 19                             # POEM_PARTS_EN.MRG in allpac
ENTRIES = range(14, 26)
BLOCK = 196                             # height of one poem; a picture is n * BLOCK - 4 high
LEFT = 34
# Times New Roman Bold Italic, on Windows and on macOS
FONTS = (r'C:\Windows\Fonts\timesbi.ttf', '/System/Library/Fonts/Supplemental/Times New Roman Bold Italic.ttf')
# by number of lines: font size, first baseline, line pitch
STYLES = {1: (46, 62, 53), 2: (46, 62, 53), 3: (46, 58, 53), 4: (41, 47, 45)}


def read_poems(sheet):
    """-> {(entry, block): [lines]} from the Vietnamese column, English where that is empty."""
    out = {}
    for name, rows in tables(sheet):
        head = rows[0] if rows else []
        if not all(c in head for c in ('ID', 'English', 'Tiếng Việt')):
            continue
        col_id, col_en, col_vi = (head.index(c) for c in ('ID', 'English', 'Tiếng Việt'))
        for r in rows[1:]:
            r = r + [''] * (len(head) - len(r))
            m = re.match(r'P(\d\d)-(\d\d)$', r[col_id].strip())
            if not m:
                continue
            key = int(m.group(1)), int(m.group(2)) - 1
            assert key not in out, ('poem twice', r[col_id])
            text = unicodedata.normalize('NFC', (r[col_vi].strip() or r[col_en]).strip())
            out[key] = [line.strip() for line in text.split('\n') if line.strip()]
    assert out, 'no poem rows (ID Pxx-yy) in ' + sheet
    return out


def block(width, lines):
    """One poem, white italic with a dark edge and shadow like the game's, on a transparent layer."""
    s = 3                                            # supersampling
    size, baseline, pitch = STYLES[len(lines)]
    font = ImageFont.truetype(next(f for f in FONTS if os.path.exists(f)), size * s)
    fill = Image.new('L', (width * s, BLOCK * s), 0)
    edge = fill.copy()
    for i, line in enumerate(lines):
        right = font.getbbox(line, anchor='ls', stroke_width=2 * s)[2] / s
        assert LEFT + right < width - 4, ('line too wide', line)
        at = (LEFT * s, (baseline + i * pitch) * s)
        ImageDraw.Draw(fill).text(at, line, font=font, fill=255, anchor='ls')
        ImageDraw.Draw(edge).text(at, line, font=font, fill=255, anchor='ls', stroke_width=2 * s, stroke_fill=255)
    box = edge.getbbox()
    assert box[1] > 0 and box[3] < (BLOCK - 3) * s, ('poem taller than its block', lines)
    shadow = Image.new('L', edge.size, 0)
    shadow.paste(edge, (3 * s, 3 * s))
    layer = Image.new('RGBA', fill.size, (0, 0, 0, 0))
    for mask, colour, opacity in ((shadow, (0, 0, 0), 0.6), (edge, (8, 8, 16), 0.95), (fill, (255, 255, 255), 1.0)):
        ink = Image.new('RGBA', fill.size, colour + (0,))
        ink.putalpha(mask.point(lambda v: int(v * opacity)))
        layer.alpha_composite(ink)
    return np.array(layer.resize((width, BLOCK), Image.LANCZOS))


def build_poems(blob, sheet):
    """-> (POEM_PARTS with the Vietnamese poems, {entry: Picture}) from the English POEM_PARTS."""
    poems = read_poems(sheet)
    parts = split(blob)
    pictures, used = {}, set()
    for entry in ENTRIES:
        pic = Picture(parts[entry])
        count = (pic.h + 4) // BLOCK
        assert count * BLOCK - 4 == pic.h, ('not a poem picture', entry, pic.h)
        art = np.zeros((count * BLOCK, pic.w, 4), np.uint8)
        for b in range(count):
            assert (entry, b) in poems, 'the sheet has no poem P%d-%02d' % (entry, b + 1)
            art[b * BLOCK:(b + 1) * BLOCK] = block(pic.w, poems[entry, b])
            used.add((entry, b))
        pic.put(0, 0, art[:pic.h])
        parts[entry] = pic.blob()
        pictures[entry] = pic
    assert used == set(poems), ('poems with no place', sorted(set(poems) - used))
    return join(parts), pictures
