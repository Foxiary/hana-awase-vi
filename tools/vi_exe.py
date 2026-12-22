"""Patch exefs/main of Hana Awase New Moon -Karakurenai- (0100380019CD0000, v0) for Vietnamese text.

Usage:  python vi_exe.py <original main> <output main>

The game draws text with the Switch's shared system fonts, which have no glyph for most Vietnamese
letters. Vietnamese takes the Traditional Chinese slot; Japanese, English and Simplified Chinese
stay as they were. Changes:

1. Font: after GetSharedFont, read romfs/vn_font.ttf and put it in front of the six system fonts of
   the same nn::font face, so it draws every letter it has and the system fonts draw the rest.
2. Word wrap: the game treats any non-ASCII letter as a Japanese character (may break before it,
   one em wide). Vietnamese letters are now handled as the ASCII letter they are built on.
3. Width table: the 95 ASCII widths are those of the new font as drawn, letter spacing included,
   scaled so that a line wraps before the right side of the text box.
4. Choosing Vietnamese (the third language button) stores English as the game's language, so that
   menus, the default name and Latin text layout are the English ones, plus a flag in an unused
   halfword of the saved settings. Only the text lookup (Traditional Chinese slot) and the Config
   highlight look at the flag.
5. The language screen of the first boot starts with its cursor on Vietnamese.
6. The relabelled button pictures come from a second archive, romfs/vi_pac.hed + .mrg
   (vi_buttons.py), registered next to allpac.

The new code sits in the unused bytes after .text, its data in the unused bytes after .rodata, and
both segment sizes are enlarged to cover them. Ryujinx only loads bytes inside the segment sizes, so
this has to be a whole main, not an IPS.
"""
import hashlib
import struct
import sys

import lz4.block
from fontTools.ttLib import TTFont

from a64 import assemble
from vi_buttons import FILES

BUILD_ID = 'bc3d991826a886eae170a3cea60990e2fce73af3'
TEXT_END, TEXT_NEW = 0x160CB0, 0x161000
RO_BASE, RO_SIZE, RO_NEW = 0x161000, 0x140578, 0x141000
WIDTHS = 0x26A698                       # float[95], ASCII 0x20..0x7E, 72 units = 1 em

# Measured on screenshots of the dialogue box, in pixels of a 1920x1080 screen: a letter moves the pen
# by its advance x X_EM plus the SPACING the game adds, and a line wraps at about WRAP_UNITS of the
# table. LINE_PX is how wide such a line may be: lower it for a wider right margin.
X_EM, SPACING, WRAP_UNITS, LINE_PX = 28.0, 4.32, 2952, 1420
FONT_PATH = b'rom:/vn_font.ttf\0'
LANG_CURSOR = 0x8B9E00                  # int in .bss: 0 Japanese, 1 English, 2/3 Chinese
LANG_FIELD = 0x44                       # s16 in the settings block: the language, same numbers
VI_FLAG = 0x196                         # s16 in the settings block, unused by the game: Vietnamese
ENGLISH, VI_SLOT = 1, 2                 # VI_SLOT = script_text language and button of Vietnamese
PACK_SLOT = 12                          # free archive slot; a file of it is (slot - 6) << 16 | entry
PACK_NAMES = (b'vi_pac.hed\0', b'vi_pac.mrg\0')

# imports and functions of the game
OPEN_FILE, GET_FILE_SIZE, READ_FILE, CLOSE_FILE = 0x15F770, 0x15FAB0, 0x15FD70, 0x15F6C0
GET_ALLOCATOR = 0x10EA30
OPEN_ARCHIVE, LOAD_FILE = 0xD1F70, 0xBFF70

# (address, original word, label of the routine to call, comment)
HOOKS = [
    (0x0DF1F4, 0x52800020, 'font',  'mov w0, #1        -> bl font (returns w0 = 1)'),
    (0x0DB168, 0x7101FEFF, 'brk',   'cmp w23, #0x7f    -> bl brk, first wrap pass'),
    (0x0DB198, 0x510082E8, 'width', 'sub w8, w23, #0x20 -> bl width, first wrap pass'),
    (0x0DB5D0, 0x7101FEFF, 'brk',   'cmp w23, #0x7f, second wrap pass'),
    (0x0DB600, 0x510082E8, 'width', 'sub w8, w23, #0x20, second wrap pass'),
    (0x0DC284, 0x510082E8, 'width', 'sub w8, w23, #0x20, ruby text'),
    (0x0BA3F4, 0x52800A08, 'lang',  'mov w8, #0x50     -> bl lang, entering the language screen'),
    (0x0BA47C, 0x7900892A, 'first', 'strh w10, [x9, #0x44], language screen confirmed'),
    (0x0377EC, 0x79008A68, 'config', 'strh w8, [x19, #0x44], language button of Config'),
    (0x034F88, 0x79C08A69, 'shown', 'ldrsh w9, [x19, #0x44], button Config highlights'),
    (0x0665B0, 0x79C08AA2, 'text',  'ldrsh w2, [x21, #0x44], language of a script_text line'),
    (0x0C52C8, 0x9400332A, 'pack',  'bl open_archive(allpac) -> bl pack'),
    (0x0BFF70, 0xA9BC7BFD, 'file',  'first instruction of load_file -> b file'),
]
ENTRY_HOOKS = {'file'}                  # reached with b, not bl


def set_language(label, settings, chosen):
    """Routine replacing "strh chosen, [settings, #LANG_FIELD]"."""
    return [
        label + ':',
        ('cmp', chosen, VI_SLOT),
        ('b.ne', label + '_other'),
        ('movz', 'w16', ENGLISH),
        ('strh', 'w16', settings, LANG_FIELD),
        ('strh', 'w16', settings, VI_FLAG),          # any non-zero value
        ('ret',),
        label + '_other:',
        ('strh', chosen, settings, LANG_FIELD),
        ('strh', 'wzr', settings, VI_FLAG),
        ('ret',),
    ]


def get_language(label, out, settings):
    """Routine replacing "ldrsh out, [settings, #LANG_FIELD]": VI_SLOT when Vietnamese is chosen."""
    return [
        label + ':',
        ('ldrh', out, settings, LANG_FIELD),
        ('ldrh', 'w16', settings, VI_FLAG),
        ('cbz', 'w16', label + '_done'),
        ('movz', out, VI_SLOT),
        label + '_done:',
        ('ret',),
    ]


def fold_table():
    """(first, last, base letter for even code points, base letter for odd code points)"""
    t = []

    def add(first, last, even, odd=None):
        t.append((first, last, even, odd or even))

    for first, last, ch in ((0xC0, 0xC5, 'A'), (0xC7, 0xC7, 'C'), (0xC8, 0xCB, 'E'), (0xCC, 0xCF, 'I'),
                            (0xD0, 0xD0, 'D'), (0xD1, 0xD1, 'N'), (0xD2, 0xD6, 'O'), (0xD9, 0xDC, 'U'),
                            (0xDD, 0xDD, 'Y'), (0xE0, 0xE5, 'a'), (0xE7, 0xE7, 'c'), (0xE8, 0xEB, 'e'),
                            (0xEC, 0xEF, 'i'), (0xF0, 0xF0, 'd'), (0xF1, 0xF1, 'n'), (0xF2, 0xF6, 'o'),
                            (0xF9, 0xFC, 'u'), (0xFD, 0xFD, 'y')):
        add(first, last, ch)
    # Vietnamese block: upper case on even code points, lower case on odd ones
    for first, last, ch in ((0x1EA0, 0x1EB7, 'A'), (0x1EB8, 0x1EC7, 'E'), (0x1EC8, 0x1ECB, 'I'),
                            (0x1ECC, 0x1EE3, 'O'), (0x1EE4, 0x1EF1, 'U'), (0x1EF2, 0x1EF9, 'Y'),
                            (0x102, 0x103, 'A'), (0x110, 0x111, 'D'), (0x128, 0x129, 'I'),
                            (0x168, 0x169, 'U'), (0x1A0, 0x1A1, 'O')):
        add(first, last, ch, ch.lower())
    add(0x1AF, 0x1AF, 'U')
    add(0x1B0, 0x1B0, 'u')
    # punctuation: the ASCII character closest in width
    add(0xB7, 0xB7, '.')
    add(0x2013, 0x2013, 'E')
    add(0x2014, 0x2014, 'w')
    add(0x2018, 0x2019, "'")
    add(0x201C, 0x201D, '"')
    add(0x2026, 0x2026, 'N')
    return t


def table_bytes():
    out = b''.join(struct.pack('<HHBBH', a, b, ord(e), ord(o), 0) for a, b, e, o in fold_table())
    return out + bytes(8)


def cave_source():
    return [
        # ---- font: load vn_font.ttf as font 0 of face 0.  x19 = font manager, x22 = &faceCount
        'font:',
        ('stp!', 'x29', 'x30', 'sp', -0x40),
        ('add', 'x29', 'sp', 0),
        ('stp', 'x23', 'x24', 'sp', 0x10),
        ('str', 'xzr', 'sp', 0x20),                 # file handle
        ('adrp', 'x1', 'path'),
        ('addlo', 'x1', 'x1', 'path'),
        ('add', 'x0', 'sp', 0x20),
        ('movz', 'w2', 1),                          # OpenMode_Read
        ('bl', OPEN_FILE),
        ('cbnz', 'w0', 'done'),
        ('ldr', 'x1', 'sp', 0x20),
        ('add', 'x0', 'sp', 0x28),                  # file size
        ('bl', GET_FILE_SIZE),
        ('cbnz', 'w0', 'close'),
        ('movz', 'w0', 1),
        ('bl', GET_ALLOCATOR),
        ('ldr', 'x8', 'x0'),
        ('ldr', 'x1', 'sp', 0x28),
        ('movz', 'w2', 0x100),                      # alignment
        ('mov', 'x3', 'xzr'),
        ('ldr', 'x8', 'x8', 0x10),
        ('blr', 'x8'),
        ('cbz', 'x0', 'close'),
        ('mov', 'x23', 'x0'),
        ('ldr', 'x0', 'sp', 0x20),
        ('mov', 'x1', 'xzr'),
        ('mov', 'x2', 'x23'),
        ('ldr', 'x3', 'sp', 0x28),
        ('bl', READ_FILE),
        ('cbnz', 'w0', 'close'),
        ('ldr', 'w8', 'x22', 4),                    # fonts in face 0 (a face holds 16)
        ('cmp', 'w8', 15),
        ('b.hi', 'close'),
        ('add', 'w12', 'w8', 1),
        ('str', 'w12', 'x22', 4),
        ('add', 'x9', 'x19', 0x218),                # font data pointers
        ('add', 'x10', 'x9', 1, 12),                # font data sizes, 0x1000 further
        'shift:',
        ('cbz', 'x8', 'store'),
        ('sub', 'x8', 'x8', 1),
        ('ldr', 'x11', 'x9', 'x8'),
        ('add', 'x12', 'x9', 8),
        ('str', 'x11', 'x12', 'x8'),
        ('ldr', 'x11', 'x10', 'x8'),
        ('add', 'x12', 'x10', 8),
        ('str', 'x11', 'x12', 'x8'),
        ('b', 'shift'),
        'store:',
        ('str', 'x23', 'x9'),
        ('ldr', 'x11', 'sp', 0x28),
        ('str', 'x11', 'x10'),
        'close:',
        ('ldr', 'x0', 'sp', 0x20),
        ('bl', CLOSE_FILE),
        'done:',
        ('ldp', 'x23', 'x24', 'sp', 0x10),
        ('ldp.post', 'x29', 'x30', 'sp', 0x40),
        ('movz', 'w0', 1),                          # the instruction the hook replaced
        ('ret',),

        # ---- lang: language screen cursor on Vietnamese; w8 = the screen state the hook replaced
        'lang:',
        ('adrp', 'x9', LANG_CURSOR),
        ('addlo', 'x9', 'x9', LANG_CURSOR),
        ('movz', 'w8', VI_SLOT),
        ('str', 'w8', 'x9'),
        ('movz', 'w8', 0x50),
        ('ret',),

        # ---- brk: flags of "cmp base_letter(w23), #0x7f"
        'brk:',
        ('mov', 'x17', 'x30'),
        ('bl', 'fold'),
        ('cmp', 'w16', 0x7F),
        ('ret', 'x17'),

        # ---- width: w8 = base_letter(w23) - 0x20
        'width:',
        ('mov', 'x17', 'x30'),
        ('bl', 'fold'),
        ('sub', 'w8', 'w16', 0x20),
        ('ret', 'x17'),

        # ---- fold: w16 = ASCII base letter of code point w23, or w23 itself
        'fold:',
        ('mov', 'w16', 'w23'),
        ('cmp', 'w16', 0x7F),
        ('b.ls', 'fold_ret'),
        ('stp!', 'x9', 'x10', 'sp', -0x10),
        ('adrp', 'x9', 'table'),
        ('addlo', 'x9', 'x9', 'table'),
        'entry:',
        ('ldrh', 'w10', 'x9'),
        ('cbz', 'w10', 'fold_end'),
        ('cmp', 'w16', 'w10'),
        ('b.lo', 'next'),
        ('ldrh', 'w10', 'x9', 2),
        ('cmp', 'w16', 'w10'),
        ('b.hi', 'next'),
        ('tbnz', 'w16', 0, 'odd'),
        ('ldrb', 'w16', 'x9', 4),
        ('b', 'fold_end'),
        'odd:',
        ('ldrb', 'w16', 'x9', 5),
        ('b', 'fold_end'),
        'next:',
        ('add', 'x9', 'x9', 8),
        ('b', 'entry'),
        'fold_end:',
        ('ldp.post', 'x9', 'x10', 'sp', 0x10),
        'fold_ret:',
        ('ret',),

        # ---- language choice
        *set_language('first', 'x9', 'w10'),
        *set_language('config', 'x19', 'w8'),
        *get_language('shown', 'w9', 'x19'),
        *get_language('text', 'w2', 'x21'),

        # ---- pack: open allpac (arguments already set), then vi_pac in PACK_SLOT
        'pack:',
        ('stp!', 'x29', 'x30', 'sp', -0x10),
        ('bl', OPEN_ARCHIVE),
        ('adrp', 'x0', 'hed'),
        ('addlo', 'x0', 'x0', 'hed'),
        ('adrp', 'x1', 'mrg'),
        ('addlo', 'x1', 'x1', 'mrg'),
        ('movz', 'w2', PACK_SLOT),
        ('bl', OPEN_ARCHIVE),
        ('ldp.post', 'x29', 'x30', 'sp', 0x10),
        ('ret',),

        # ---- file: w0 = file to load; take the relabelled pictures from vi_pac instead of allpac
        'file:',
        *[line for entry, (_, number) in enumerate(FILES) for line in (
            ('cmp', 'w0', number),
            ('b.ne', 'file_%d' % entry),
            ('movz', 'w0', PACK_SLOT - 6, 16),
            ('add', 'w0', 'w0', entry),
            ('b', 'file_go'),
            'file_%d:' % entry)],
        'file_go:',
        ('stp!', 'x29', 'x30', 'sp', -0x40),        # the instruction the hook replaced
        ('b', LOAD_FILE + 4),
    ]


def build_cave():
    path = RO_BASE + RO_SIZE
    table = (path + len(FONT_PATH) + 7) & ~7
    data = FONT_PATH + bytes(table - path - len(FONT_PATH)) + table_bytes()
    hed = path + len(data)
    mrg = hed + len(PACK_NAMES[0])
    data += b''.join(PACK_NAMES) + bytes(32)         # open_archive reads 32 bytes of the .mrg name
    code, labels = assemble(cave_source(), TEXT_END, {'path': path, 'table': table, 'hed': hed, 'mrg': mrg})
    assert TEXT_END + len(code) <= TEXT_NEW, len(code)
    assert path + len(data) <= RO_BASE + RO_NEW, len(data)
    return code, labels, path, data


def widths(font_path):
    f = TTFont(font_path)
    cmap, hmtx, upm = f.getBestCmap(), f['hmtx'], f['head'].unitsPerEm
    return [(hmtx[cmap[c]][0] / upm * X_EM + SPACING) * WRAP_UNITS / LINE_PX for c in range(0x20, 0x7F)]


def read_nso(raw):
    assert raw[:4] == b'NSO0'
    assert raw[0x40:0x54].hex() == BUILD_ID, 'not the v0 executable this patch was made for'
    flags = struct.unpack_from('<I', raw, 0xC)[0]
    csizes = struct.unpack_from('<III', raw, 0x60)
    segs = []
    for i in range(3):
        file_off, mem_off, size = struct.unpack_from('<III', raw, 0x10 + 16 * i)
        blob = raw[file_off:file_off + csizes[i]]
        if flags & (1 << i):
            blob = lz4.block.decompress(blob, uncompressed_size=size)
        assert hashlib.sha256(blob).digest() == raw[0xA0 + 32 * i:0xC0 + 32 * i] or not flags & (8 << i)
        segs.append([mem_off, bytearray(blob[:size])])
    return segs


def write_nso(raw, segs):
    """Same header as the original, new segment data."""
    first = struct.unpack_from('<I', raw, 0x10)[0]
    head = bytearray(raw[:first])                    # header + module name
    body = bytearray()
    for i, (mem_off, data) in enumerate(segs):
        packed = lz4.block.compress(bytes(data), mode='high_compression', store_size=False)
        struct.pack_into('<III', head, 0x10 + 16 * i, first + len(body), mem_off, len(data))
        struct.pack_into('<I', head, 0x60 + 4 * i, len(packed))
        head[0xA0 + 32 * i:0xC0 + 32 * i] = hashlib.sha256(bytes(data)).digest()
        body += packed
    return bytes(head + body)


def patch(raw, font_path):
    segs = read_nso(raw)
    text, ro = segs[0][1], segs[1][1]
    assert len(text) == TEXT_END and len(ro) == RO_SIZE and segs[1][0] == RO_BASE
    code, labels, path, data = build_cave()
    text += code + bytes(TEXT_NEW - TEXT_END - len(code))
    ro += data + bytes(RO_NEW - RO_SIZE - len(data))
    for addr, original, target, _ in HOOKS:
        assert struct.unpack_from('<I', text, addr)[0] == original, ('unexpected instruction', hex(addr))
        branch, _ = assemble([('b' if target in ENTRY_HOOKS else 'bl', labels[target])], addr, {})
        text[addr:addr + 4] = branch
    struct.pack_into('<95f', ro, WIDTHS - RO_BASE, *widths(font_path))
    return write_nso(raw, segs)


if __name__ == '__main__':
    src, dst, font = sys.argv[1], sys.argv[2], sys.argv[3]
    out = patch(open(src, 'rb').read(), font)
    open(dst, 'wb').write(out)
    print('%s: %d bytes' % (dst, len(out)))
