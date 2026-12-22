"""HuneX containers: "mrgd00" files and the .hed/.nam/.mrg archive.

mrgd00 (little endian):
  +0  'mrgd00'
  +6  u16 entry count
  +8  count x 8 bytes: u16 sector, u16 byte-in-sector, u16 sector-count, u16 size & 0xFFFF
      position = sector * 2048 + byte-in-sector, counted from the end of this table; the high bits
      of the size are recovered from sector-count

archive (allpac.hed + allpac.mrg, names in allpac.nam):
  .hed  8 bytes per file: u32 sector, u16 sector-count, u16 size & 0xFFFF; 0xFF bytes at the end
  .nam  records of one fixed size, NUL padded, ending CRLF
  .mrg  the files, each starting on a sector

Usage:
  python mrg.py list <file.mrg | archive.hed>
  python mrg.py split <file.mrg> <out dir>                     every entry of a mrgd00 file
  python mrg.py extract <archive.hed> <name|number> <out file>  one file of an archive
"""
import os
import struct
import sys

SECTOR = 2048
MAGIC = b'mrgd00'


# ---------------------------------------------------------------- mrgd00
def spans(data):
    """-> [(offset, size)] of the entries of a mrgd00 file."""
    if data[:6] != MAGIC:
        raise ValueError('not a mrgd00 file')
    n = struct.unpack_from('<H', data, 6)[0]
    base, out = 8 + 8 * n, []
    for k in range(n):
        sector, intra, count, low = struct.unpack_from('<HHHH', data, 8 + 8 * k)
        at = sector * SECTOR + intra
        for size in range(low, low + 64 * 0x10000, 0x10000):
            if (at + size - 1) // SECTOR - at // SECTOR + 1 == count:
                break
        else:
            raise ValueError('size of entry %d not resolved' % k)
        out.append((base + at, size))
    return out


def split(data):
    """-> the entries of a mrgd00 file."""
    return [data[at:at + size] for at, size in spans(data)]


def join(parts):
    """The inverse of split, laid out as the game's own files are."""
    table, body = b'', bytearray()
    for p in parts:
        at = len(body)
        count = (at + len(p) - 1) // SECTOR - at // SECTOR + 1
        table += struct.pack('<HHHH', at // SECTOR, at % SECTOR, count, len(p) & 0xFFFF)
        body += p + b'\xff' * (8 - len(p) % 8)
    return MAGIC + struct.pack('<H', len(parts)) + table + bytes(body)


# ---------------------------------------------------------------- .hed / .nam / .mrg
def archive_table(hed_path):
    """-> [(sector, sector count, size)] of every file."""
    with open(hed_path, 'rb') as f:
        d = f.read()
    out = []
    for i in range(0, len(d) - 7, 8):
        sector, count, low = struct.unpack_from('<IHH', d, i)
        if sector == 0xFFFFFFFF:
            break
        size = low
        while (size + SECTOR - 1) // SECTOR < count:
            size += 0x10000
        out.append((sector, count, size))
    return out


def archive_names(hed_path):
    """-> the names from the .nam next to the .hed, or [] when there is none."""
    nam = os.path.splitext(hed_path)[0] + '.nam'
    if not os.path.exists(nam):
        return []
    with open(nam, 'rb') as f:
        d = f.read()
    record = d.index(b'\r\n') + 2
    return [d[i:i + record].split(b'\0')[0].rstrip(b'\r\n').decode('cp932')
            for i in range(0, len(d), record)]


def archive_read(hed_path, which):
    """One file of the archive, by name or number -> (number, bytes)."""
    if isinstance(which, str):
        which = [n.upper() for n in archive_names(hed_path)].index(which.upper())
    sector, _, size = archive_table(hed_path)[which]
    with open(os.path.splitext(hed_path)[0] + '.mrg', 'rb') as f:
        f.seek(sector * SECTOR)
        return which, f.read(size)


def archive_build(blobs):
    """-> (.hed bytes, .mrg bytes) of an archive holding these files, in this order."""
    hed, files, sector = b'', [], 0
    for blob in blobs:
        padded = blob + b'\0' * (-len(blob) % SECTOR)
        count = len(padded) // SECTOR
        hed += struct.pack('<IHH', sector, count, len(padded) & 0xFFFF)
        sector += count
        files.append(padded)
    return hed + b'\xff' * 16, b''.join(files)


# ---------------------------------------------------------------- command line
def main(args):
    if len(args) == 2 and args[0] == 'list':
        if args[1].lower().endswith('.hed'):
            names = archive_names(args[1])
            for i, (_, _, size) in enumerate(archive_table(args[1])):
                print('%5d  %10d  %s' % (i, size, names[i] if i < len(names) else ''))
        else:
            with open(args[1], 'rb') as f:
                d = f.read()
            for i, (at, size) in enumerate(spans(d)):
                print('%5d  at %#10x  %10d  %r' % (i, at, size, d[at:at + 8]))
    elif len(args) == 3 and args[0] == 'split':
        with open(args[1], 'rb') as f:
            parts = split(f.read())
        os.makedirs(args[2], exist_ok=True)
        for i, p in enumerate(parts):
            with open(os.path.join(args[2], '%04d.bin' % i), 'wb') as f:
                f.write(p)
        print('%d entries -> %s' % (len(parts), args[2]))
    elif len(args) == 4 and args[0] == 'extract':
        which = int(args[2]) if args[2].isdigit() else args[2]
        number, blob = archive_read(args[1], which)
        with open(args[3], 'wb') as f:
            f.write(blob)
        print('file %d, %d bytes -> %s' % (number, len(blob), args[3]))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
