"""Hana Awase New Moon -Karakurenai Utsutsu Volume- (Nintendo Switch, Nexton 'mrgd00' archives).

romfs/script_text.mrg holds every on-screen string in 4 languages (scripttext.py);
here 24278 lines each.

The speaker column comes from romfs/allscr.mrg, see hanaawase_speakers.py (and allscr.py).

Usage:  python hanaawase_text.py <romfs dir> <out_dir>      -> hanaawase_vol3_text.xlsx, hanaawase_speaker_map.csv
"""
import os
import sys

from scripttext import read as read_script_text


def write_xlsx(t, speakers, path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = 'script_text'
    ws.append(['ID', 'Japanese', 'Chinese (Simplified)', 'English', 'Speaker', 'Tiếng Việt', 'Note'])
    n = len(t['jp'])
    for i in range(n):
        ws.append([i, t['jp'][i], t['chs'][i], t['en'][i], speakers[i] or None, None, None])
    # keep everything as text, never as a formula (e.g. a line starting with "-")
    for row in ws.iter_rows(min_row=2, min_col=2, max_col=5):
        for c in row:
            c.data_type = 's'
    head = PatternFill('solid', fgColor='DDDDDD')
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = head
    for col, w in zip('ABCDEFG', (8, 60, 60, 60, 22, 60, 30)):
        ws.column_dimensions[col].width = w
    wrap = Alignment(wrap_text=True, vertical='top')
    for row in ws.iter_rows(min_row=2, min_col=2, max_col=7):
        for c in row:
            c.alignment = wrap
    ws.freeze_panes = 'B2'
    wb.save(path)


def main():
    import hanaawase_speakers as hs
    romfs, out = sys.argv[1], sys.argv[2]
    t, refs, speakers, plate_voice = hs.build(romfs)
    assert len({len(v) for v in t.values()}) == 1 == len({len(speakers) // len(t['jp'])})
    os.makedirs(out, exist_ok=True)
    write_xlsx(t, speakers, os.path.join(out, 'hanaawase_vol3_text.xlsx'))
    hs.write_map(refs, plate_voice, t['en'], os.path.join(out, 'hanaawase_speaker_map.csv'))
    print('lines', len(t['jp']), 'with speaker', sum(1 for s in speakers if s))


if __name__ == '__main__':
    main()
