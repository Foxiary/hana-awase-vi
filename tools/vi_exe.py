"""Patch exefs/main of Hana Awase New Moon for Vietnamese text.

Usage:  python vi_exe.py <original main> <output main> <vn_font.ttf>
        The Vietnamese speaker names are also written to the end of vn_font.ttf, where the game reads
        them: ship the font as this command leaves it.

Works on the v0 executable of the four games, told apart by their build ID (GAMES):
  Vol. 1 -Mizuchi-      0100378019CCC000
  Vol. 2 -Himeutsugi-   01008D8019CCE000
  Vol. 3 -Karakurenai-  0100380019CD0000
  Vol. 4 -Iroha-        010031A019CD2000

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
7. Speaker names (the name plates) are text in the executable, one table per language. The
   Traditional Chinese table is free: at start its pointers are moved to the names at the end of
   vn_font.ttf (NAMES_CSV), and the places that read a name use that table when Vietnamese is chosen.
8. The poems of the Poems gallery are pictures, picked by language the same way: it uses the
   Traditional Chinese ones, which vi_pac replaces with Vietnamese ones (vi_poems.py).

The new data sits in the unused bytes after .rodata, or in front of the new code where those are too
few (Vol. 4). The new code sits in the unused bytes after .text (Vol. 4) or, where those are too few, in
a function that the executable holds several times (Vol. 1 to 3: its first instruction becomes a jump
to a twin, the rest is free). The segment sizes are enlarged to cover the additions. Ryujinx only loads
bytes inside the segment sizes, so this has to be a whole main, not an IPS.
"""
import csv
import hashlib
import os
import struct
import sys

import lz4.block
from fontTools.ttLib import TTFont

from a64 import assemble
from vi_buttons import FILES

# Measured on screenshots of the dialogue box, in pixels of a 1920x1080 screen: a letter moves the pen
# by its advance x X_EM plus the SPACING the game adds, and a line wraps at about WRAP_UNITS of the
# table. LINE_PX is how wide such a line may be: lower it for a wider right margin.
X_EM, SPACING, WRAP_UNITS, LINE_PX = 28.0, 4.32, 2952, 1420
FONT_PATH = b'rom:/vn_font.ttf\0'
LANG_FIELD = 0x44                       # s16 in the settings block: the language, same numbers
VI_FLAG = 0x196                         # s16 in the settings block, unused by the game: Vietnamese
ENGLISH, VI_SLOT = 1, 2                 # VI_SLOT = script_text language and button of Vietnamese
PACK_SLOT = 12                          # free archive slot; a file of it is (slot - 6) << 16 | entry
PACK_NAMES = (b'vi_pac.hed\0', b'vi_pac.mrg\0')
NAMES_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hanaawase_speaker_vi.csv')
NAME_COUNT = 336                        # names per language table, numbered like the script's name plates
NAME_BYTES = 128                        # the game copies this many bytes of a name
# The instructions that read the language to pick a name table: "ldrsh dst, [base, #LANG_FIELD]".
# The same registers in all four games; the addresses are in GAMES, in this order.
NAME_READS = (('x9', 'x9'), ('x10', 'x10'), ('x19', 'x10'), ('x10', 'x10'), ('x21', 'x10'), ('x8', 'x8'), ('x9', 'x9'))

# What each hook replaces: (label of the routine to call, original word, comment). The addresses are in
# GAMES, in this order.
HOOKS = [
    ('font',   0x52800020, 'mov w0, #1        -> bl font (returns w0 = 1)'),
    ('brk',    0x7101FEFF, 'cmp w23, #0x7f    -> bl brk, first wrap pass'),
    ('width',  0x510082E8, 'sub w8, w23, #0x20 -> bl width, first wrap pass'),
    ('brk',    0x7101FEFF, 'cmp w23, #0x7f, second wrap pass'),
    ('width',  0x510082E8, 'sub w8, w23, #0x20, second wrap pass'),
    ('width',  0x510082E8, 'sub w8, w23, #0x20, ruby text'),
    ('lang',   0x52800A08, 'mov w8, #0x50     -> bl lang, entering the language screen'),
    ('first',  0x7900892A, 'strh w10, [x9, #0x44], language screen confirmed'),
    ('config', 0x79008A68, 'strh w8, [x19, #0x44], language button of Config'),
    ('shown',  0x79C08A69, 'ldrsh w9, [x19, #0x44], button Config highlights'),
    ('text',   0x79C08AA2, 'ldrsh w2, [x21, #0x44], language of a script_text line'),
    ('pack',   0x9400332A, 'bl open_archive(allpac) -> bl pack'),
    ('file',   0xA9BC7BFD, 'first instruction of load_file -> b file'),
]
ENTRY_HOOKS = {'file'}                  # reached with b, not bl


class Game:
    """Addresses in one executable. text_new and ro_new are the enlarged segment sizes."""

    def __init__(self, name, text_end, text_new, ro_base, ro_size, ro_new, widths, lang_cursor,
                 open_file, get_file_size, read_file, close_file, get_allocator, open_archive, load_file,
                 hooks, name_list, name_reads, poem_read, twins=None, data_in_text=False):
        self.name = name
        self.text_end, self.text_new = text_end, text_new
        self.ro_base, self.ro_size, self.ro_new = ro_base, ro_size, ro_new
        self.widths = widths                    # float[95], ASCII 0x20..0x7E, 72 units = 1 em
        self.lang_cursor = lang_cursor          # int in .bss: 0 Japanese, 1 English, 2/3 Chinese
        self.open_file, self.get_file_size = open_file, get_file_size
        self.read_file, self.close_file = read_file, close_file
        self.get_allocator = get_allocator
        self.open_archive, self.load_file = open_archive, load_file
        self.hooks = hooks                      # addresses, in the order of HOOKS
        self.twins = twins                      # (function to overwrite, identical function, size)
        self.data_in_text = data_in_text        # the new data goes after .text, before the new code
        self.name_list = name_list              # pointers to the four name tables, by language
        self.name_reads = name_reads            # addresses, in the order of NAME_READS
        self.poem_read = poem_read              # the Poems gallery picking its pictures by language
        assert len(hooks) == len(HOOKS) and len(name_reads) == len(NAME_READS)

    def code_space(self):
        """-> (start, end) of the bytes the new code may use."""
        if self.twins:
            spare, _, size = self.twins
            return spare + 4, spare + size
        return self.text_end, self.text_new


GAMES = {
    'd41c6cd3ad183291c16e180b1935af70a058b535': Game(
        'Vol. 1 -Mizuchi- 0100378019CCC000 v0',
        text_end=0x160E60, text_new=0x160E60, ro_base=0x161000, ro_size=0xFE938, ro_new=0xFF000,
        widths=0x228A60, lang_cursor=0x803E00,
        open_file=0x15F920, get_file_size=0x15FC60, read_file=0x15FF20, close_file=0x15F870,
        get_allocator=0x10EBE0, open_archive=0xD2120, load_file=0xC0120,
        hooks=(0x0DF3A4, 0x0DB318, 0x0DB348, 0x0DB780, 0x0DB7B0, 0x0DC434, 0x0BA574, 0x0BA5FC,
               0x0379CC, 0x034FD4, 0x0666D0, 0x0C5478, 0x0C0120),
        name_list=0x35ACC0, name_reads=(0x065E9C, 0x070704, 0x070DA0, 0x0710E4, 0x071C84, 0x0A01E8, 0x0A378C),
        poem_read=0x05F380,
        twins=(0x13EE0C, 0x12BEC4, 1712)),
    '5da368ccad8c1ac9cbdd6d42ec89ae2a3e55e5c5': Game(
        'Vol. 2 -Himeutsugi- 01008D8019CCE000 v0',
        text_end=0x160F60, text_new=0x160F60, ro_base=0x161000, ro_size=0x12F2F8, ro_new=0x130000,
        widths=0x259418, lang_cursor=0x886AF0,
        open_file=0x15FA20, get_file_size=0x15FD60, read_file=0x160020, close_file=0x15F970,
        get_allocator=0x10ECE0, open_archive=0xD2220, load_file=0xC0220,
        hooks=(0x0DF4A4, 0x0DB418, 0x0DB448, 0x0DB880, 0x0DB8B0, 0x0DC534, 0x0BA684, 0x0BA70C,
               0x037B4C, 0x03513C, 0x0667C0, 0x0C5578, 0x0C0220),
        name_list=0x3DED80, name_reads=(0x065F8C, 0x0707D4, 0x070E70, 0x0711B4, 0x071D54, 0x0A0320, 0x0A38C4),
        poem_read=0x05F480,
        twins=(0x13EF0C, 0x12BFC4, 1712)),
    'bc3d991826a886eae170a3cea60990e2fce73af3': Game(
        'Vol. 3 -Karakurenai- 0100380019CD0000 v0',
        text_end=0x160CB0, text_new=0x160CB0, ro_base=0x161000, ro_size=0x140578, ro_new=0x141000,
        widths=0x26A698, lang_cursor=0x8B9E00,
        open_file=0x15F770, get_file_size=0x15FAB0, read_file=0x15FD70, close_file=0x15F6C0,
        get_allocator=0x10EA30, open_archive=0xD1F70, load_file=0xBFF70,
        hooks=(0x0DF1F4, 0x0DB168, 0x0DB198, 0x0DB5D0, 0x0DB600, 0x0DC284, 0x0BA3F4, 0x0BA47C,
               0x0377EC, 0x034F88, 0x0665B0, 0x0C52C8, 0x0BFF70),
        name_list=0x410950, name_reads=(0x065D7C, 0x0705C4, 0x070C60, 0x070FA4, 0x071B44, 0x0A0060, 0x0A3604),
        poem_read=0x05F2A0,
        twins=(0x13EC5C, 0x12BD14, 1712)),
    'b18807d5298360f768d739bf6b4112b4ee29a43c': Game(
        'Vol. 4 -Iroha- 010031A019CD2000 v0',
        text_end=0x1600D0, text_new=0x161000, ro_base=0x161000, ro_size=0xEEF40, ro_new=0xEEF40,
        widths=0x219070, lang_cursor=0x7DF498,
        open_file=0x15EB90, get_file_size=0x15EED0, read_file=0x15F190, close_file=0x15EAE0,
        get_allocator=0x10DE50, open_archive=0xD1390, load_file=0xBF390,
        hooks=(0x0DE614, 0x0DA588, 0x0DA5B8, 0x0DA9F0, 0x0DAA20, 0x0DB6A4, 0x0B9804, 0x0B988C,
               0x03779C, 0x034F38, 0x0658E0, 0x0C46E8, 0x0BF390),
        name_list=0x3398E0, name_reads=(0x0650AC, 0x06F914, 0x06FFB0, 0x0702F4, 0x070E94, 0x09F3F8, 0x0A299C),
        poem_read=0x05EA80,
        data_in_text=True),
}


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


def cave_source(game):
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
        ('bl', game.open_file),
        ('cbnz', 'w0', 'done'),
        ('ldr', 'x1', 'sp', 0x20),
        ('add', 'x0', 'sp', 0x28),                  # file size
        ('bl', game.get_file_size),
        ('cbnz', 'w0', 'close'),
        ('movz', 'w0', 1),
        ('bl', game.get_allocator),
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
        ('bl', game.read_file),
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
        # names: the file ends with NAME_COUNT offsets into it, where they start, and NAME_COUNT
        ('add', 'x9', 'x23', 'x11'),
        ('sub', 'x9', 'x9', 4),
        ('ldr', 'w10', 'x9'),
        ('cmp', 'w10', NAME_COUNT),
        ('b.ne', 'close'),
        ('sub', 'x9', 'x9', NAME_COUNT * 4 + 4),
        ('adrp', 'x12', game.name_list),
        ('addlo', 'x12', 'x12', game.name_list),
        ('ldr', 'x12', 'x12', VI_SLOT * 8),         # the Traditional Chinese table
        'name:',
        ('ldr', 'w11', 'x9'),
        ('add', 'x9', 'x9', 4),
        ('add', 'x11', 'x23', 'x11'),
        ('str', 'x11', 'x12'),
        ('add', 'x12', 'x12', 8),
        ('sub', 'w10', 'w10', 1),
        ('cbnz', 'w10', 'name'),
        'close:',
        ('ldr', 'x0', 'sp', 0x20),
        ('bl', game.close_file),
        'done:',
        ('ldp', 'x23', 'x24', 'sp', 0x10),
        ('ldp.post', 'x29', 'x30', 'sp', 0x40),
        ('movz', 'w0', 1),                          # the instruction the hook replaced
        ('ret',),

        # ---- lang: language screen cursor on Vietnamese; w8 = the screen state the hook replaced
        'lang:',
        ('adrp', 'x9', game.lang_cursor),
        ('addlo', 'x9', 'x9', game.lang_cursor),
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
        ('bl', game.open_archive),
        ('adrp', 'x0', 'hed'),
        ('addlo', 'x0', 'x0', 'hed'),
        ('adrp', 'x1', 'mrg'),
        ('addlo', 'x1', 'x1', 'mrg'),
        ('movz', 'w2', PACK_SLOT),
        ('bl', game.open_archive),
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
        ('b', game.load_file + 4),

        # ---- names, poems: language of the table to read. Reached with b: some readers are leaf functions.
        *[line for label, base, out, address in language_reads(game)
          for line in table_language(label, 'w' + out[1:], base, address + 4)],
    ]


def language_reads(game):
    """-> (label, settings register, destination register, address) of the "ldrsh dst, [settings,
    #LANG_FIELD]" instructions that pick a table of the Vietnamese slot instead."""
    reads = [('name%d' % i, base, out, game.name_reads[i]) for i, (base, out) in enumerate(NAME_READS)]
    return reads + [('poems', 'x8', 'x8', game.poem_read)]


def table_language(label, out, settings, back):
    """Routine replacing "ldrsh out, [settings, #LANG_FIELD]" where a table is picked."""
    return [
        label + ':',
        ('stp!', 'x16', 'x17', 'sp', -0x10),
        ('ldrh', 'w16', settings, VI_FLAG),
        ('ldrh', out, settings, LANG_FIELD),
        ('cbz', 'w16', label + '_done'),
        ('movz', out, VI_SLOT),
        label + '_done:',
        ('ldp.post', 'x16', 'x17', 'sp', 0x10),
        ('b', back),
    ]


def speaker_names(segs, game, csv_path=NAMES_CSV):
    """-> the NAME_COUNT Vietnamese names: the game's English table, translated by the CSV."""
    image = bytearray(segs[2][0] + len(segs[2][1]))
    for offset, data in segs:
        image[offset:offset + len(data)] = data
    mod0 = struct.unpack_from('<I', image, 4)[0]
    assert image[mod0:mod0 + 4] == b'MOD0'
    at, tags = mod0 + struct.unpack_from('<i', image, mod0 + 4)[0], {}
    while struct.unpack_from('<Q', image, at)[0]:
        tag, value = struct.unpack_from('<QQ', image, at)
        tags[tag] = value
        at += 16
    pointers = {}                                    # R_AARCH64_RELATIVE: where -> what it will hold
    for k in range(tags[8] // 24):
        where, info, value = struct.unpack_from('<QQq', image, tags[7] + 24 * k)
        if info & 0xFFFFFFFF == 1027:
            pointers[where] = value

    def text(address):
        if address >= len(image):                    # an empty string of .bss
            return ''
        return image[address:image.index(0, address)].decode('utf-8')

    english, chinese = pointers[game.name_list + 8 * ENGLISH], pointers[game.name_list + 8 * VI_SLOT]
    assert chinese - english == NAME_COUNT * 8
    with open(csv_path, encoding='utf-8-sig', newline='') as f:
        vietnamese = {r['Speaker'].strip(): r['speaker_vi'].strip() for r in csv.DictReader(f)}
    names = []
    for i in range(NAME_COUNT):
        name = text(pointers[english + 8 * i]) if english + 8 * i in pointers else ''
        assert chinese + 8 * i in pointers or not name, i
        names.append(vietnamese.get(name.strip()) or name)
    return names


def add_names(font, names):
    """The font file with the names behind it (read by the font hook), replacing any there already."""
    tail = NAME_COUNT * 4 + 8
    if len(font) > tail and struct.unpack_from('<I', font, len(font) - 4)[0] == NAME_COUNT:
        font = font[:struct.unpack_from('<I', font, len(font) - 8)[0]]
    start = len(font)
    body, offsets = bytearray(), []
    for name in names:
        raw = name.encode('utf-8')
        assert len(raw) < NAME_BYTES, name
        offsets.append(start + len(body))
        body += raw + b'\0'
    body += bytes(NAME_BYTES)                        # the last name is read NAME_BYTES long too
    body += bytes(-(start + len(body)) % 8)
    return font + bytes(body) + struct.pack('<%dI' % NAME_COUNT, *offsets) + struct.pack('<II', start, NAME_COUNT)


def build_cave(game):
    start, end = game.code_space()
    path = start if game.data_in_text else game.ro_base + game.ro_size
    table = (path + len(FONT_PATH) + 7) & ~7
    data = FONT_PATH + bytes(table - path - len(FONT_PATH)) + table_bytes()
    hed = path + len(data)
    mrg = hed + len(PACK_NAMES[0])
    data += b''.join(PACK_NAMES) + bytes(32)         # open_archive reads 32 bytes of the .mrg name
    if game.data_in_text:
        data += bytes(-len(data) % 16)
        start += len(data)
    code, labels = assemble(cave_source(game), start, {'path': path, 'table': table, 'hed': hed, 'mrg': mrg})
    assert start + len(code) <= end, len(code)
    assert game.data_in_text or path + len(data) <= game.ro_base + game.ro_new, len(data)
    return start, code, labels, path, data


def widths(font_path):
    f = TTFont(font_path)
    cmap, hmtx, upm = f.getBestCmap(), f['hmtx'], f['head'].unitsPerEm
    return [(hmtx[cmap[c]][0] / upm * X_EM + SPACING) * WRAP_UNITS / LINE_PX for c in range(0x20, 0x7F)]


def read_nso(raw):
    assert raw[:4] == b'NSO0'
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


def branch_words(text, start, size):
    """The instructions of a function, with the target of every bl made absolute."""
    words = struct.unpack_from('<%dI' % (size // 4), text, start)
    return [(w >> 26, (start + 4 * i + ((w & 0x3FFFFFF) << 2)) & 0xFFFFFFF) if w >> 26 == 0x25 else w
            for i, w in enumerate(words)]


def patch(raw, font_path):
    game = GAMES.get(raw[0x40:0x54].hex())
    assert game, 'not a v0 executable this patch was made for'
    segs = read_nso(raw)
    text, ro = segs[0][1], segs[1][1]
    assert len(text) == game.text_end and len(ro) == game.ro_size and segs[1][0] == game.ro_base
    start, code, labels, path, data = build_cave(game)
    text += bytes(game.text_new - game.text_end)
    if game.twins:
        spare, twin, size = game.twins
        assert branch_words(text, spare, size) == branch_words(text, twin, size), 'not the same function'
        text[spare:spare + 4] = assemble([('b', twin)], spare, {})[0]
    text[start:start + len(code)] = code
    if game.data_in_text:
        text[path:path + len(data)] = data
    else:
        ro += data + bytes(game.ro_new - game.ro_size - len(data))
    for addr, (target, original, _) in zip(game.hooks, HOOKS):
        assert struct.unpack_from('<I', text, addr)[0] == original, ('unexpected instruction', hex(addr))
        branch, _ = assemble([('b' if target in ENTRY_HOOKS else 'bl', labels[target])], addr, {})
        text[addr:addr + 4] = branch
    for label, base, out, addr in language_reads(game):
        original = 0x79800000 | (LANG_FIELD // 2) << 10 | int(base[1:]) << 5 | int(out[1:])
        assert struct.unpack_from('<I', text, addr)[0] == original, ('unexpected instruction', hex(addr))
        text[addr:addr + 4] = assemble([('b', labels[label])], addr, {})[0]
    struct.pack_into('<95f', ro, game.widths - game.ro_base, *widths(font_path))
    print(game.name)
    return write_nso(raw, segs)


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    src, dst, font = sys.argv[1:]
    raw = open(src, 'rb').read()
    out = patch(raw, font)
    names = speaker_names(read_nso(raw), GAMES[raw[0x40:0x54].hex()])
    with open(font, 'rb') as f:
        data = add_names(f.read(), names)
    open(dst, 'wb').write(out)
    with open(font, 'wb') as f:
        f.write(data)
    print('%s: %d bytes' % (dst, len(out)))
    print('%s: speaker names added, %d bytes' % (font, len(data)))
