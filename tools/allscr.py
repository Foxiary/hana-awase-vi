"""HuneX allscr.mrg: the event scripts, plain text once unpacked.

A mrgd00 file (mrg.py): entry 0 = script names, 64 bytes each; entries 1, 2 = label tables;
entry 3.. = one MZX0 block per name (mzx0.py), stored inverted (byte ^ 0xFF). Statements end with ';'.

Usage:  python allscr.py <allscr.mrg> <out dir>      one .txt per script
"""
import os
import sys

from mrg import split
from mzx0 import mzx0_decompress


def load(path):
    """-> [(name, text)] of every script."""
    with open(path, 'rb') as f:
        parts = split(f.read())
    table = parts[0]
    names = [table[i:i + 64].split(b'\0')[0].decode('latin1') for i in range(0, len(table) - 63, 64)]
    out = []
    for k in range(3, len(parts)):
        raw = mzx0_decompress(parts[k])
        out.append((names[k - 3], bytes(c ^ 0xFF for c in raw).decode('utf-8', 'replace')))
    return out


def main(args):
    if len(args) != 2:
        sys.exit(__doc__)
    scripts = load(args[0])
    os.makedirs(args[1], exist_ok=True)
    for i, (name, text) in enumerate(scripts):
        name = os.path.basename(name) or '%04d' % i
        with open(os.path.join(args[1], name + '.txt'), 'w', encoding='utf-8', newline='') as f:
            f.write(text)
    print('%d scripts -> %s' % (len(scripts), args[1]))


if __name__ == '__main__':
    main(sys.argv[1:])
