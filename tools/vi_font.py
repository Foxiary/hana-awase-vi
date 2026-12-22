"""Make romfs/vn_font.ttf from Roboto Regular (Apache License 2.0).

Usage:  python vi_font.py <Roboto-Regular.ttf> <output vn_font.ttf>

Two changes: the line metrics copy the Switch's standard font (ascent 901, descent 123 on a 1024
unit em), so text keeps the size and baseline it had; and the private-use glyphs are unmapped, so
button icons still come from the Nintendo fonts.
"""
import sys

from fontTools.ttLib import TTFont


def build(src, dst):
    f = TTFont(src)
    k = f['head'].unitsPerEm / 1024
    hhea, os2 = f['hhea'], f['OS/2']
    hhea.ascent, hhea.descent, hhea.lineGap = round(901 * k), round(-123 * k), 0
    os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap = round(901 * k), round(-123 * k), round(512 * k)
    os2.usWinAscent, os2.usWinDescent = round(1158 * k), round(378 * k)
    dropped = set()
    for table in f['cmap'].tables:
        for c in [c for c in table.cmap if 0xE000 <= c <= 0xF8FF]:
            del table.cmap[c]
            dropped.add(c)
    f.save(dst)
    print('%s: metrics set, %d private-use characters unmapped' % (dst, len(dropped)))


if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2])
