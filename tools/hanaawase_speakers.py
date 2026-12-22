"""Speaker ("người nói") of every text line of Hana Awase New Moon -Karakurenai Utsutsu Volume-.

Where the speaker lives
-----------------------
romfs/allscr.mrg  (mrgd00 archive, 689 entries)
    entry 0      script names, 687 slots x 64 bytes
    entry 1,2    label tables (not needed here)
    entry 3..    one MZX0-compressed script per name (names[i] <-> entry 3+i)
allscr.py unpacks them (MZX0, then byte ^ 0xFF) into plain text:
  statements separated by ';', e.g.
      _MTLK(1,015,          speaker plate id (015 = Himeutsugi ...)
      _VPLY(003,00075       voice  (bank 003 = HIM, see voice.nam) - great evidence of who really speaks
      _STFC(,1,f01_mikoto_1_...   face icon of the window
      _ZM0043b0a($004578    show text line 4578 (0-based line of script_text.mrg)
  The "name plate" itself is an image, so the plate id has no name in any text table; ids are
  named here from the voice bank / face icon / sprites / the English text (see NAMES below).
  The Switch bonus scripts (HASWITCHCDSS_*) have no plates: they put a name-line (4301..4321) in front
  of the text instead:  _ZM...($004310$002144@n  = Momotose says line 2144.

Usage:  python hanaawase_speakers.py <romfs dir> [map.csv]     -> prints stats, optionally writes the plate map
"""
import collections
import csv
import os
import re
import sys

import allscr
from scripttext import read as read_script_text

NAME_LINES = range(4301, 4322)   # speaker label lines used by the HASWITCH* scripts

# VPLY(bank, n): bank -> character code in romfs/voice.nam (3 letters) -> name
BANK = {'000': 'IRO', '001': 'MIZ', '002': 'QRE', '003': 'HIM', '004': 'UZZ', '005': 'MOM', '006': 'ONO',
        '007': 'IZL', '008': 'MIN', '009': 'KIN', '010': 'AWA', '011': 'KAG', '012': 'MAZ', '013': 'AI',
        '014': 'SHO', '015': 'SZM', '016': 'TMM', '017': 'ARA'}
VOICE_NAMES = {'IRO': 'Iroha', 'MIZ': 'Mizuchi', 'QRE': 'Karakurenai', 'HIM': 'Himeutsugi', 'UZZ': 'Utsutsu',
               'MOM': 'Momotose', 'ONO': 'Onosada', 'IZL': 'Izuru', 'MIN': 'Minamoto', 'KIN': 'Kintokihana',
               'AWA': 'Awahana', 'KAG': 'Kagami', 'MAZ': 'Matsurika', 'AI': 'Ai', 'SHO': 'Shou',
               'SZM': 'Suzumushi', 'TMM': 'Tamamushi', 'ARA': 'Arabuki'}

# MTLK plate id -> name. Decided from voice bank (strongest), window face icon, sprites on screen and the
# English text. A character can own several plates (Onosada 130/064/010 ...).
NAMES = {
    '002': 'Mikoto', '001': '???',
    '007': 'Iroha', '126': 'Utsutsu', '022': 'Karakurenai', '015': 'Himeutsugi', '011': 'Mizuchi',
    '013': 'Momotose', '130': 'Onosada', '064': 'Onosada', '010': 'Onosada', '102': 'Ime',
    '164': 'Izuru', '252': 'Izuru', '014': 'Kintokihana', '012': 'Awahana', '016': 'Kagami',
    '129': 'Matsurika', '004': 'Ai', '006': 'Shou', '057': 'Arabuki', '039': 'Tamamushi',
    '193': 'Tamamushi', '054': 'Suzumushi',
    '103': 'Minamoto', '218': 'Minamoto', '146': 'Minamoto', '250': 'Minamoto', '216': 'Minamoto',
    '217': 'Minamoto', '251': 'Minamoto',
    '038': 'Hiyoko', '185': 'Discipline Committee Chairman', '178': 'Discipline Committee Chairman',
    '050': 'Head Maid', '018': 'Tane & Kasu', '019': 'Tane', '020': 'Kasu', '008': 'Yoshino',
    '166': 'Bonbon', '237': 'Sanuki', '192': 'Obaba', '165': 'Agemura',
}
FACE_HINT = {'kqranker': 'KQ ranker', 'koukoku': 'Team Crane member', '3sisters': 'Three Sisters',
             'irohateam': 'Team Iroha member', 'buin': 'club member', 'mizfan': 'Mizuchi fan',
             'marmaid': 'Mermaid'}


def sprite_key(fn):
    p = fn.lower().split('_')
    if p and re.fullmatch(r'[a-z]?\d+', p[0]):
        p = p[1:]
    if p and re.fullmatch(r'\d+', p[0]):
        p = p[1:]
    return p[0] if p else fn


def scan(scripts, jp):
    """-> one dict per text-line reference: id, script, mt (plate), voice, face, tag (name line), sprites"""
    refs = []
    for name, s in scripts:
        mt = face = voice = None
        slots = {}
        tag = None          # name line currently speaking (bonus scripts)
        balance = 0         # open quotes of that speaker's utterance
        for st in s.split(';'):
            m = re.match(r'_KLD0\(\d,`012:(-?\d+)(?:,`\d+:[^,]*)*?,`005:([^,`]*)', st)
            if m:
                if int(m.group(1)) in (4, 5, 6, 7):
                    slots[int(m.group(1))] = sprite_key(m.group(2))
                continue
            m = re.match(r'_STFC\(,(\d),([^,`]*)', st)
            if m:
                face = sprite_key(m.group(2)) if m.group(1) == '1' and m.group(2) else None
                continue
            m = re.match(r'_MTLK\(1,(\d+)', st)
            if m:
                mt = m.group(1)
                continue
            m = re.match(r'_VPLY\((\w+),', st)
            if m:
                voice = BANK.get(m.group(1))
                continue
            if not (st.startswith('_ZM') or st.startswith('_MSAD')):
                continue
            ids = [int(x) for x in re.findall(r'\$(\d{6})', st)]
            pending = None
            for k, i in enumerate(ids):
                if i in NAME_LINES and k + 1 < len(ids):      # name line in front of a text line
                    pending = i
                    continue
                line = jp[i] if i < len(jp) else ''
                if pending is not None:
                    tag, balance = pending, 0
                    pending = None
                elif tag is not None and balance > 0:
                    pass                                    # 2nd/3rd line of the same utterance
                else:
                    tag = None
                if tag is not None:
                    balance = max(0, balance + sum(line.count(c) for c in '「『（(')
                                  - sum(line.count(c) for c in '」』）)'))
                refs.append(dict(id=i, script=name, mt=None if tag is not None else mt,
                                 voice=voice, face=face, tag=tag, sprites=tuple(sorted(set(slots.values())))))
            if st.startswith('_ZM'):
                voice = None
    return refs


def speaker_of(ref, plate_voice, en):
    if ref['tag'] is not None:
        return en[ref['tag']]
    mt = ref['mt']
    if mt is None:
        return ''
    v = ref['voice'] or plate_voice.get(mt)
    if mt == '001':
        return '???' + (' (%s)' % VOICE_NAMES[v] if v else '')
    if mt in NAMES:
        return NAMES[mt]
    if v:
        return VOICE_NAMES[v]
    face = ref['face']
    hint = FACE_HINT.get(face)
    return 'Unknown #%s%s' % (mt, ' (%s)' % hint if hint else '')


def build(romfs):
    t = read_script_text(os.path.join(romfs, 'script_text.mrg'))
    scripts = allscr.load(os.path.join(romfs, 'allscr.mrg'))
    refs = scan(scripts, t['jp'])
    votes = collections.defaultdict(collections.Counter)
    for r in refs:
        if r['mt'] and r['voice']:
            votes[r['mt']][r['voice']] += 1
    plate_voice = {}
    for mt, c in votes.items():
        v, n = c.most_common(1)[0]
        if n >= 3 and n / sum(c.values()) >= 0.8:
            plate_voice[mt] = v
    per = collections.defaultdict(collections.Counter)
    for r in refs:
        per[r['id']][speaker_of(r, plate_voice, t['en'])] += 1
    speakers = []
    for i in range(len(t['jp'])):
        c = per.get(i)
        c = {k: v for k, v in c.items() if k} if c else {}
        speakers.append(max(c, key=c.get) if c else '')
    return t, refs, speakers, plate_voice


def write_map(refs, plate_voice, en, path):
    by = collections.defaultdict(list)
    for r in refs:
        if r['mt']:
            by[r['mt']].append(r)
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['plate id', 'speaker shown in the sheet', 'lines', 'voice (VPLY bank)', 'window face (STFC)',
                    'main sprites on screen', 'how decided'])
        for mt in sorted(by, key=lambda m: -len(by[m])):
            l = by[mt]
            vo = collections.Counter(r['voice'] for r in l if r['voice'])
            fa = collections.Counter(r['face'] for r in l if r['face'] and r['face'] != 'mikoto')
            sp = collections.Counter(k for r in l for k in r['sprites'])
            how = 'listed in NAMES' if mt in NAMES else ('voice' if (mt in plate_voice) else 'unknown')
            w.writerow([mt, speaker_of(l[0], plate_voice, en), len(l),
                        ' '.join('%s:%d' % x for x in vo.most_common(2)),
                        ' '.join('%s:%d' % x for x in fa.most_common(2)),
                        ' '.join('%s:%d' % x for x in sp.most_common(3)), how])


def main():
    romfs = sys.argv[1]
    t, refs, speakers, plate_voice = build(romfs)
    c = collections.Counter(speakers)
    print('lines', len(speakers), 'with speaker', sum(1 for s in speakers if s))
    for k, v in c.most_common(40):
        print('%6d  %s' % (v, k or '(none)'))
    if len(sys.argv) > 2:
        write_map(refs, plate_voice, t['en'], sys.argv[2])


if __name__ == '__main__':
    main()
