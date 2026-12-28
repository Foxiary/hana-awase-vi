"""Write the Vietnamese column of the sheet export into the Traditional Chinese slot of
romfs/script_text.mrg.

Usage:  python vi_text.py <original script_text.mrg> <sheet export> [...] <output script_text.mrg>

A sheet export is the whole workbook as .xlsx (every visible tab with the columns below is read,
hidden tabs are skipped) or one or more .csv files. Rows are matched to lines by ID, so the order
of tabs and files does not matter, but every line must be there exactly once. Rows whose ID is
not a number are not game lines (the "Poems" tab, whose text is pictures) and are left out.

The one exception is the special stories: a volume's sheet keeps only its own (Vol. 3 keeps two),
and the lines of the others stay English. A story is either there in full or left out in full.

{,text} is the game's code for italics, in the Vietnamese as in the English; vi_italic.py writes it
the way the game can lay out.

The other three languages are copied byte for byte. In the game, pick the "Tiếng Việt" button
(vi_buttons.py and vi_exe.py make the third language button that).
"""
import csv
import re
import sys
import unicodedata

import vi_italic
from scripttext import LANGS, parse, replace_language

SLOT = 'cht'
COLUMNS = ('ID', 'English', 'Tiếng Việt')
# first and last line of the special stories of Himeutsugi, Iroha, Karakurenai, Mizuchi and Utsutsu;
# every game holds all five, its EXTRA > Special Story only has the ones of its own volume
SPECIAL_STORIES = ((27, 188), (189, 332), (333, 491), (492, 663), (664, 821))


def cell(v):
    """An .xlsx cell as the text a CSV export would hold."""
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v)


def tables(path):
    """-> (name, rows) for every table in an export; the first row is the header."""
    if not path.lower().endswith('.xlsx'):
        with open(path, encoding='utf-8-sig', newline='') as f:
            yield path, list(csv.reader(f))
        return
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            if ws.sheet_state == 'visible':
                yield ws.title, [[cell(v) for v in r] for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def read_rows(paths):
    """-> {ID: (English, Tiếng Việt, table name)} from all the exports."""
    out = {}
    for path in paths:
        for name, rows in tables(path):
            head = rows[0] if rows else []
            if not all(c in head for c in COLUMNS):
                print('skipped %s: no %s columns' % (name, ', '.join(COLUMNS)))
                continue
            col_id, col_en, col_vi = (head.index(c) for c in COLUMNS)
            other = 0
            for r in rows[1:]:
                if not any(r):
                    continue
                r = r + [''] * (len(head) - len(r))
                if not r[col_id].isdigit():
                    other += 1
                    continue
                i = int(r[col_id])
                assert i not in out, ('line twice', i, out[i][2], name)
                out[i] = r[col_en], r[col_vi], name
            if other:
                print('%s: left out %d rows without a line number' % (name, other))
    return out


def left_out_stories(rows):
    """-> the IDs of the special stories the export has no line of."""
    out = [set(range(a, z + 1)) for a, z in SPECIAL_STORIES]
    out = [story for story in out if not story & rows.keys()]
    assert len(out) < len(SPECIAL_STORIES), 'no special story in the export'
    return set().union(*out)


def vi_lines(paths, en_lines):
    rows = read_rows(paths)
    left_out = left_out_stories(rows)
    missing = [i for i in range(len(en_lines)) if i not in rows and i not in left_out]
    assert not missing, ('lines missing from the export', len(missing), missing[:10])
    unknown = sorted(set(rows) - set(range(len(en_lines))))
    assert not unknown, ('unknown IDs', unknown[:10])
    if left_out:
        print('%d lines of other volumes\' special stories stay English' % len(left_out))
    out = []
    for i in range(len(en_lines)):
        if i in left_out:
            out.append(en_lines[i])
            continue
        en, vi, name = rows[i]
        assert en.replace('\r\n', '\n') == en_lines[i], ('English differs, wrong export?', i, name)
        s = unicodedata.normalize('NFC', vi.replace('\r\n', '\n'))
        # the English layout code has no <base|reading> ruby, it would show the brackets as text
        s = re.sub(r'<([^<>|]*)\|([^<>|]*)>', r'\1 (\2)', s)
        assert '\r' not in s
        out.append(s or en_lines[i])
    return out


def with_italics(lines, en_lines):
    out, bad, upright = list(lines), [], []
    for i, line in enumerate(lines):
        if line == en_lines[i]:
            continue                    # not translated
        if '{,' in en_lines[i] and '{,' not in line:
            upright.append(i)
        try:
            out[i], too_long = vi_italic.safe(line)
        except vi_italic.BadCode:
            bad.append((i, line))
            continue
        for part in too_long:
            print('line %d: left upright, too long for italics inside a line: %s' % (i, part))
    assert not bad, ('{,...} not written right', bad)
    if upright:
        print('%d lines have italics in English but not in Vietnamese: %s%s'
              % (len(upright), ', '.join(map(str, upright[:10])), ', ...' * (len(upright) > 10)))
    return out


def build(src, sheets, dst):
    with open(src, 'rb') as f:
        original = f.read()
    before = parse(original)
    lines = with_italics(vi_lines(sheets, before['en']), before['en'])
    data = replace_language(original, SLOT, lines)
    with open(dst, 'wb') as f:
        f.write(data)
    after = parse(data)
    assert after[SLOT] == lines
    assert all(after[k] == before[k] for k in LANGS if k != SLOT)
    translated = sum(a != b for a, b in zip(lines, before['en']))
    print('%s: %d bytes, %d of %d lines differ from English' % (dst, len(data), translated, len(lines)))


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    build(sys.argv[1], sys.argv[2:-1], sys.argv[-1])
