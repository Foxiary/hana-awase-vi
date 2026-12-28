"""The pictures of the Vietnamese mod of Hana Awase New Moon: the Traditional Chinese language button
relabelled "Tiếng Việt", and the Poems gallery in Vietnamese (vi_poems.py).

Usage:  python vi_buttons.py <original romfs dir> <output romfs dir> <sheet export> [preview dir]
        -> vi_pac.hed, vi_pac.mrg (and PNG previews of the pictures)

The buttons are pictures inside romfs/allpac.mrg (2.2 GB): LANG_SEL.MRG (the first-boot screen) and
CONF_PARTS.MRG (Vol. 1) or CONF_PARTS_<volume>.MRG (Vol. 2 to 4), Config > TEXT; the poems are
POEM_PARTS_EN.MRG, drawn anew for the Traditional Chinese POEM_PARTS_ZT.MRG. A mod replaces whole files,
so instead of allpac this writes a second archive holding only those; vi_exe.py makes the game read them
from there (FILES order).

The formats are in mrg.py, mzx0.py and picture.py.
"""
import fnmatch
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from mrg import archive_build, archive_names, archive_read, join, split
from picture import Picture
from vi_poems import SOURCE as POEMS_SOURCE, build_poems

LABEL = 'Tiếng Việt'
# Times New Roman, on Windows and on macOS
FONTS = (r'C:\Windows\Fonts\times.ttf', '/System/Library/Fonts/Supplemental/Times New Roman.ttf')
# (name, number in allpac), the same numbers in all four games; the position here is the entry number in
# vi_pac (vi_exe.py uses both)
FILES = (('LANG_SEL.MRG', 17), ('CONF_PARTS*.MRG', 7), ('POEM_PARTS_ZT.MRG', 20))


def background(cells, rect, clear=None):
    """The button without its label. The art is an 8-pixel grid shared by all buttons of one state:
    take, for each place in the grid, the colour found most often across those buttons. 'clear' lists
    rows the labels do not reach, for buttons whose labels cover too much of a row to vote in it
    (then the art must repeat vertically as well)."""
    x0, y0, x1, y1 = rect
    out = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    for y in range(y0, y1):
        rows = [y] if clear is None else [r for r in clear if r % 8 == y % 8]
        for phase in range(8):
            columns = [x for x in range(x0, x1) if x % 8 == phase]
            samples = np.concatenate([c[np.ix_(rows, columns)].reshape(-1, 4) for c in cells])
            colours, count = np.unique(samples, axis=0, return_counts=True)
            out[y - y0, [x - x0 for x in columns]] = colours[count.argmax()]
    return out


def lettering(size, baseline, centre, px, widest, outline, drop):
    """White serif text with the game's dark outline and drop shadow, on a transparent layer."""
    s = 4                                            # supersampling
    font = ImageFont.truetype(next(f for f in FONTS if os.path.exists(f)), px * s)
    left, _, right, _ = font.getbbox(LABEL, anchor='ls')
    squeeze = min(1.0, widest * s / (right - left))
    wide = Image.new('L', (int(size[0] * s / squeeze), size[1] * s), 0)
    edge = wide.copy()
    at = (centre * s / squeeze - (left + right) / 2, baseline * s)
    ImageDraw.Draw(wide).text(at, LABEL, font=font, fill=255, anchor='ls', stroke_width=s // 3, stroke_fill=255)
    ImageDraw.Draw(edge).text(at, LABEL, font=font, fill=255, anchor='ls', stroke_width=outline * s, stroke_fill=255)
    full = (size[0] * s, size[1] * s)
    fill, edge = wide.resize(full, Image.LANCZOS), edge.resize(full, Image.LANCZOS)
    shadow = Image.new('L', full, 0)
    shadow.paste(edge, (0, drop * s))
    shadow = shadow.filter(ImageFilter.GaussianBlur(s))
    layer = Image.new('RGBA', full, (0, 0, 0, 0))
    for mask, colour, opacity in ((shadow, (0, 0, 0), 0.8), (edge, (6, 14, 30), 0.9), (fill, (255, 255, 255), 1.0)):
        ink = Image.new('RGBA', full, colour + (0,))
        ink.putalpha(mask.point(lambda v: int(v * opacity)))
        layer.alpha_composite(ink)
    return layer.resize(size, Image.LANCZOS)


def relabel(picture, cell, groups, **style):
    """groups = [(target cell (col, row), all cells of the same state, rect to redraw inside the
    button's border, clear rows or None, baseline)]"""
    cw, ch = cell
    art = picture.rgba()
    for (col, row), same_state, (x0, y0, x1, y1), clear, baseline in groups:
        cells = [art[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw] for c, r in same_state]
        clean = art[row * ch:(row + 1) * ch, col * cw:(col + 1) * cw].copy()
        clean[y0:y1, x0:x1] = background(cells, (x0, y0, x1, y1), clear)
        button = Image.fromarray(clean, 'RGBA')
        button.alpha_composite(lettering((cw, ch), baseline, **style))
        picture.put(row * ch + y0, col * cw + x0, np.array(button)[y0:y1, x0:x1])


def build_lang_sel(blob):
    """752x544: four languages (rows) x normal/selected (columns), 376x136 each."""
    screen, buttons = split(blob)
    pic = Picture(buttons)
    relabel(pic, (376, 136), [((c, 2), [(c, r) for r in range(4)], (40, 12, 330, 122), None, 81) for c in (0, 1)],
            centre=184, px=60, widest=252, outline=2, drop=3)
    return join([screen, pic.blob()]), pic


def build_conf(blob):
    """Entry 38, 920x152: four languages (columns) x normal/selected (rows), 230x76 each.
    The selected state sits 4 pixels higher, text and border alike."""
    entries = split(blob)
    pic = Picture(entries[38])
    groups = [((2, r), [(c, r) for c in range(4)], (22, 11 - 4 * r, 204, 69 - 4 * r),
               range(11 - 4 * r, 19 - 4 * r), 53 - 4 * r) for r in (0, 1)]
    relabel(pic, (230, 76), groups, centre=113, px=43, widest=172, outline=1, drop=2)
    entries[38] = pic.blob()
    return join(entries), pic


def main(romfs, out, sheet, preview=None):
    build = {17: build_lang_sel, 7: build_conf, 20: lambda blob: build_poems(blob, sheet)}
    source = {20: POEMS_SOURCE}                      # made from another language's file
    hed = os.path.join(romfs, 'allpac.hed')
    names = archive_names(hed)
    files = []
    for pattern, number in FILES:
        name = names[number].upper()
        assert fnmatch.fnmatch(name, pattern), (number, name)
        index, blob = archive_read(hed, source.get(number, number))
        assert join(split(blob)) == blob[:len(join(split(blob)))], name + ': cannot rebuild'
        new, pic = build[number](blob)
        files.append(new)
        if preview:
            os.makedirs(preview, exist_ok=True)
            stem = name.split('.')[0]
            for tag, p in (pic.items() if isinstance(pic, dict) else [('', pic)]):
                Image.fromarray(p.rgba(), 'RGBA').save(os.path.join(preview, f'{stem}{tag}_vi.png'))
        print(f'{name}: from allpac file {index}, {len(blob)} -> {len(new)} bytes')
    hed, mrg = archive_build(files)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'vi_pac.hed'), 'wb') as f:
        f.write(hed)
    with open(os.path.join(out, 'vi_pac.mrg'), 'wb') as f:
        f.write(mrg)


if __name__ == '__main__':
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    main(*sys.argv[1:])
