"""HuneX script_text.mrg: every on-screen string, one block per language.

A mrgd00 file (mrg.py) whose entries come in pairs per language:
  offset table  big-endian u32 offsets into the text blob, then 0xFFFFFFFF
  text blob     UTF-8 lines, each ending CRLF; the last 2 "lines" are a Ctrl-Z trailer, not text
Line N of every language is the same line. Checked on Hana Awase New Moon -Karakurenai- (Switch),
which holds jp, en, cht, chs.

Usage:
  python scripttext.py export <script_text.mrg> <out.csv>
  python scripttext.py apply <script_text.mrg> <sheet.csv> <out.mrg>
                             [--slot cht] [--column "Tiếng Việt"] [--fallback en]

'apply' writes one CSV column into one language. The CSV holds every line, in order, with an ID
column 0, 1, 2...; an empty cell takes the line of the --fallback language. The other languages are
copied byte for byte.
"""
import argparse
import csv
import struct
import sys
import unicodedata

from mrg import join, split

LANGS = ['jp', 'en', 'cht', 'chs']
TRAILER = 2  # trailing non-text "lines" (0x1A + garbage, then empty)


def _offsets(table):
    offs = struct.unpack('>%dI' % (len(table) // 4), table)
    assert offs[-1] == 0xFFFFFFFF, 'not an offset table'
    return offs


def parse(data):
    """-> {language: [lines]}"""
    parts = split(data)
    assert len(parts) == 2 * len(LANGS), 'expected %d languages' % len(LANGS)
    out = {}
    for g, lang in enumerate(LANGS):
        offs, blob = _offsets(parts[2 * g]), parts[2 * g + 1]
        lines = []
        for j in range(len(offs) - 1 - TRAILER):
            s = blob[offs[j]:offs[j + 1]].decode('utf-8')
            assert s.endswith('\r\n'), (lang, j)
            lines.append(s[:-2])
        out[lang] = lines
    return out


def read(path):
    with open(path, 'rb') as f:
        return parse(f.read())


def replace_language(data, lang, lines):
    """-> the file with the lines of one language replaced."""
    parts = split(data)
    assert join(parts) == data, 'container layout not reproduced'
    g = LANGS.index(lang)
    offs, blob = _offsets(parts[2 * g]), parts[2 * g + 1]
    assert len(offs) - 1 - TRAILER == len(lines), 'line count differs'
    trailer = blob[offs[len(lines)]:offs[len(lines) + 1]]
    new_blob, new_offs = bytearray(), []
    for s in lines:
        assert '\r' not in s
        new_offs.append(len(new_blob))
        new_blob += s.encode('utf-8') + b'\r\n'
    new_offs.append(len(new_blob))
    new_blob += trailer
    new_offs.append(len(new_blob))
    assert len(new_offs) == len(offs) - 1
    parts[2 * g] = struct.pack('>%dI' % len(offs), *new_offs, 0xFFFFFFFF)
    parts[2 * g + 1] = bytes(new_blob)
    return join(parts)


def export(src, dst):
    t = read(src)
    with open(dst, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['ID'] + LANGS)
        for i, row in enumerate(zip(*(t[lang] for lang in LANGS))):
            w.writerow([i, *row])
    print('%s: %d lines' % (dst, len(t[LANGS[0]])))


def apply(src, sheet, dst, slot, column, fallback):
    with open(src, 'rb') as f:
        data = f.read()
    before = parse(data)
    with open(sheet, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(before[fallback]), ('rows', len(rows), 'lines', len(before[fallback]))
    lines = []
    for i, r in enumerate(rows):
        assert int(r['ID']) == i, ('row order', i, r['ID'])
        s = unicodedata.normalize('NFC', r[column].replace('\r\n', '\n'))
        lines.append(s or before[fallback][i])
    out = replace_language(data, slot, lines)
    assert parse(out)[slot] == lines
    with open(dst, 'wb') as f:
        f.write(out)
    print('%s: %d of %d lines differ from %s' % (dst, sum(a != b for a, b in zip(lines, before[fallback])),
                                                 len(lines), fallback))


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('export')
    p.add_argument('src')
    p.add_argument('dst')
    p = sub.add_parser('apply')
    p.add_argument('src')
    p.add_argument('sheet')
    p.add_argument('dst')
    p.add_argument('--slot', default='cht', choices=LANGS)
    p.add_argument('--column', default='Tiếng Việt')
    p.add_argument('--fallback', default='en', choices=LANGS)
    a = ap.parse_args(argv)
    if a.cmd == 'export':
        export(a.src, a.dst)
    else:
        apply(a.src, a.sheet, a.dst, a.slot, a.column, a.fallback)


if __name__ == '__main__':
    main(sys.argv[1:])
