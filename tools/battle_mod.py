"""Skip the card battles, or play them with maximum stats: patches allscr.mrg (allscr.py).

Checked on Hana Awase New Moon -Himeutsugi- (Switch). The other volumes should use the same scripts;
the tool stops with an error when it does not find what it expects.

A story battle is one statement, followed by the branch on its result:
  _FEXT(`026:1,`237:<battle>,parameter:{...};_GOTS(_D990,<label if won>,<label if lost>;
F990 (= _D990) holds the result, 0 = won. `026:2 opens the ranking room, which the story also sends you to.

--skip-battle  the battle becomes "result = won". A battle whose lost branch is a scene of its own, not
               __GameOver, decides which ending you get, so it stays playable unless --skip-all is given.
               The ranking room is left at once, the way its menu's "Close" does, so its side scenes are
               not shown; --keep-ranking leaves it playable.
--max-stats    sets the EXP of the six stats to the cap just before each story battle. The code goes into
               __WAZA_OPEN, a block of the debug menu that the retail game never reaches. The stats are
               saved, so the ranking room has them too after the first story battle.

Every script keeps its length, so the label tables and existing saves stay valid.

Usage:  python battle_mod.py <allscr.mrg> <out allscr.mrg> [--skip-battle | --skip-all] [--keep-ranking]
                                                                [--max-stats]
"""
import argparse
import re
import struct
import sys

from mrg import join, split
from mzx0 import mzx0_compress, mzx0_decompress

STATS = ['F100', 'F102', 'F103', 'F104', 'F105', 'F106']
STAT_CAP = 12832        # the game itself never lets a stat's EXP go above this
DEBUG_SCRIPT = 'START'  # its battle calls belong to the debug menu
SPARE_BLOCK = '__WAZA_OPEN'

BATTLE = re.compile(rb'(_FEXT\([^;]*;)_GOTS\(_D990,(\w+),(\w+);')
# The statement after it is the first test of the room's result, not reached any more: room for the jump.
RANKING = re.compile(rb'_FEXT\(`026:2,[^;]*;_IF__\(F873,[^;]*;')
LEAVE_RANKING = '_GOTO(__RankingFinal;'
WON = '_WKST(F990,%s;'
# What the battle would have cleared: particles (any id of that group stops them all), then layer effects.
CLEAR = '_KEF1(`237:0140,`246:0;_KEF1(`246:0;'
CALL_STATS = '_FCBL(`237:%s,`245:0;' % SPARE_BLOCK


def fill(before, after, size):
    """before + after, brought to exactly this many bytes with 'result = won' statements in between."""
    gap = size - len(before) - len(after)
    count = gap // len(WON % '0')
    if gap < 0 or (gap and not count):
        raise ValueError('%d bytes do not fit into %d' % (len(before) + len(after), size))
    pad = [WON % '0'] * count
    if count:
        pad[0] = WON % ('0' * (1 + gap % len(WON % '0')))
    out = (before + ''.join(pad) + after).encode('ascii')
    assert len(out) == size
    return out


def unpack(block):
    return bytes(c ^ 0xFF for c in mzx0_decompress(block))


def pack(text):
    """The compressor works on whole 16-bit words; an odd length goes into the header, as in the game's files."""
    raw = bytes(c ^ 0xFF for c in text)
    block = bytearray(mzx0_compress(raw + b'\0' * (len(raw) % 2)))
    struct.pack_into('<I', block, 4, len(raw))
    assert unpack(bytes(block)) == text
    return bytes(block)


def patch_battles(name, text, skip, skip_all, stats, log):
    def one(m):
        call, won, lost = m[1], m[2].decode(), m[3].decode()
        if b'`026:1' not in call:
            return m[0]
        number = int(re.search(rb'`237:(\d+)', call)[1])
        skipped = skip_all or (skip and lost == '__GameOver')
        before = CALL_STATS if stats else ''
        if skipped:
            new = fill(before + CLEAR, WON % '0', len(call))
        elif stats:
            new = fill(before, '_FEXT(`237:%d,`026:1;' % number, len(call))
        else:
            new = call
        log.append((name, number, 'skipped' if skipped else 'played', won, lost))
        return new + m[0][len(call):]
    return BATTLE.sub(one, text)


def patch_spare_block(text):
    m = re.search(rb'_ZZ\w{5}01\(' + SPARE_BLOCK.encode() + rb';(.*?)(?=_ZZ\w{5}01\()', text, re.S)
    if not m:
        raise ValueError('%s not found in %s' % (SPARE_BLOCK, DEBUG_SCRIPT))
    code = ''.join('_WKST(%s,%d;' % (f, STAT_CAP) for f in STATS)
    return text[:m.start(1)] + fill(code, '_FRET(;', len(m[1])) + text[m.end(1):]


def patch(data, skip=False, skip_all=False, stats=False, skip_ranking=False):
    """-> (the patched allscr.mrg, [(script, battle, 'skipped' or 'played', won label, lost label)])"""
    parts = split(data)
    if join(parts) != data:
        raise ValueError('container layout not reproduced')
    names = [parts[0][i:i + 64].split(b'\0')[0].decode('latin1') for i in range(0, len(parts[0]) - 63, 64)]
    log, spare, rooms = [], 0, 0
    for k in range(3, len(parts)):
        name, old = names[k - 3], unpack(parts[k])
        if name == DEBUG_SCRIPT:
            new = patch_spare_block(old) if stats else old
            spare += 1
        else:
            before = len(log)
            new = patch_battles(name, old, skip, skip_all, stats, log)
            calls = [c for c in re.findall(rb'_FEXT\([^;]*;', old) if b'`026:1' in c]
            if len(calls) != len(log) - before:
                raise ValueError('%s: a battle call is not in the expected form' % name)
            if skip_ranking and RANKING.search(new):
                if b'01(__RankingFinal;' not in new:
                    raise ValueError('%s: __RankingFinal not found' % name)
                new, n = RANKING.subn(lambda m: fill(LEAVE_RANKING, '', len(m[0])), new)
                rooms += n
        assert len(new) == len(old)
        if new != old:
            parts[k] = pack(new)
    if not log or spare != 1:
        raise ValueError('no story battles found: not a Hana Awase New Moon allscr.mrg?')
    if skip_ranking and not rooms:
        raise ValueError('the ranking room is not in the expected form')
    return join(parts), log


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--skip-battle', action='store_true')
    ap.add_argument('--skip-all', action='store_true')
    ap.add_argument('--keep-ranking', action='store_true')
    ap.add_argument('--max-stats', action='store_true')
    a = ap.parse_args(argv)
    skip = a.skip_battle or a.skip_all
    if not (skip or a.max_stats):
        ap.error('nothing to do: give --skip-battle, --skip-all or --max-stats')
    with open(a.src, 'rb') as f:
        data = f.read()
    try:
        out, log = patch(data, a.skip_battle, a.skip_all, a.max_stats, skip and not a.keep_ranking)
    except ValueError as e:
        sys.exit('%s: %s' % (a.src, e))
    with open(a.dst, 'wb') as f:
        f.write(out)
    skipped = [r for r in log if r[2] == 'skipped']
    print('%s: %d story battles, %d skipped%s%s' % (a.dst, len(log), len(skipped),
                                                    ', ranking room skipped' if skip and not a.keep_ranking else '',
                                                    ', maximum stats' if a.max_stats else ''))
    if a.skip_battle and not a.skip_all:
        for name, number, state, won, lost in log:
            if state == 'played':
                print('  still played: battle %d in %s (won -> %s, lost -> %s)' % (number, name, won, lost))


if __name__ == '__main__':
    main(sys.argv[1:])
