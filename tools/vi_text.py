"""Write the Vietnamese column of the sheet export into the Traditional Chinese slot of
romfs/script_text.mrg.

Usage:  python vi_text.py <original script_text.mrg> <sheet export .csv> <output script_text.mrg>

The other three languages are copied byte for byte. In the game, pick the "Tiếng Việt" button
(vi_buttons.py and vi_exe.py make the third language button that).
"""
import csv
import re
import sys
import unicodedata

from scripttext import LANGS, parse, replace_language

SLOT = 'cht'


def vi_lines(csv_path, en_lines):
    with open(csv_path, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.reader(f))
    head, rows = rows[0], rows[1:]
    col_id, col_en, col_vi = head.index('ID'), head.index('English'), head.index('Tiếng Việt')
    assert len(rows) == len(en_lines), (len(rows), len(en_lines))
    out = []
    for i, r in enumerate(rows):
        assert int(r[col_id]) == i, ('row order', i, r[col_id])
        assert r[col_en].replace('\r\n', '\n') == en_lines[i], ('English differs, wrong export?', i)
        s = unicodedata.normalize('NFC', r[col_vi].replace('\r\n', '\n'))
        # the English layout code has no <base|reading> ruby, it would show the brackets as text
        s = re.sub(r'<([^<>|]*)\|([^<>|]*)>', r'\1 (\2)', s)
        assert '\r' not in s
        out.append(s or en_lines[i])
    return out


def build(src, csv_path, dst):
    with open(src, 'rb') as f:
        original = f.read()
    before = parse(original)
    lines = vi_lines(csv_path, before['en'])
    data = replace_language(original, SLOT, lines)
    with open(dst, 'wb') as f:
        f.write(data)
    after = parse(data)
    assert after[SLOT] == lines
    assert all(after[k] == before[k] for k in LANGS if k != SLOT)
    translated = sum(a != b for a, b in zip(lines, before['en']))
    print('%s: %d bytes, %d of %d lines differ from English' % (dst, len(data), translated, len(lines)))


if __name__ == '__main__':
    build(*sys.argv[1:4])
