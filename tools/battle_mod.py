"""Win every card battle without playing it, or play with maximum stats. The two can be combined.

Usage:  python battle_mod.py <dump folder> <mod folder> [--skip-battle] [--max-stats]

The dump folder holds the game's exefs/main and romfs/allscr.mrg; the mod folder gets the changed files.
Checked on Hana Awase New Moon -Himeutsugi- (Switch, v0). The code is searched for by its instructions, so
another volume may work too; the tool stops with an error when it does not find what it expects.

--skip-battle  -> exefs/<build ID>.ips
    A battle is a state machine that runs once per frame. When the board has been set up and the opening
    countdown is over, it now goes to the branch taken when the enemy runs out of HP, instead of dealing
    the cards. From there on everything is the game's own: win screen, points, rank, what the win
    unlocks, the screen that spends the points on stats, the scenes after the battle. This covers the story battles and
    the ranking room. An .ips is applied on top of whatever exefs/main is in use, so it works together
    with the one made by vi_exe.py.
    On all four volumes it can be turned off in the game: Config > OPTION gets a row "Auto-win Battles"
    (SWITCHES). It is on until turned off there. On a build without an entry in SWITCHES it is always on.

--max-stats    -> romfs/allscr.mrg
    Sets the EXP of the six stats to the cap just before each story battle. The code goes into __WAZA_OPEN,
    a block of the debug menu that the retail game never reaches. Every script keeps its length, so the
    label tables and existing saves stay valid. The stats are saved, so the ranking room has them too after
    the first story battle.
"""
import argparse
import os
import re
import struct
import sys

from a64 import assemble
from mrg import join, split
from mzx0 import mzx0_compress, mzx0_decompress
from vi_exe import read_nso

# ---- --skip-battle: (instruction, mask); the mask leaves out addresses, which differ between volumes

ADRP, LOAD, BRANCH, SAME = 0x9F00001F, 0xFFC003FF, 0xFF00001F, 0xFFFFFFFF

# End of the countdown before the first turn: "still counting -> next frame", then the opening animation.
BOARD_READY = [
    (0xB900012A, SAME),    # str  w10, [x9]
    (0x7100011F, SAME),    # cmp  w8, #0
    (0x5400000C, BRANCH),  # b.gt <next frame>
    (0x90000013, ADRP),    # adrp x19, ...           <- changed into the jump
    (0xF9400273, LOAD),    # ldr  x19, [x19, ...]
    (0xB9400268, SAME),    # ldr  w8, [x19]
    (0x7100051F, SAME),    # cmp  w8, #1
    (0x5400000B, BRANCH),  # b.lt <next frame>
    (0x90000016, ADRP),    # adrp x22, ...
    (0x2A1F03F4, SAME),    # mov  w20, wzr
]
JUMP_AT = 3
# The enemy is out of HP. Reads everything it needs from memory, so it can be entered from elsewhere.
ENEMY_BEATEN = [
    (0x90000008, ADRP),    # adrp x8, ...
    (0x52800029, SAME),    # mov  w9, #1
    (0x39000109, LOAD),    # strb w9, [x8, ...]
    (0x90000013, ADRP),    # adrp x19, ...
    (0xF9400273, LOAD),    # ldr  x19, [x19, ...]
    (0xF9400268, SAME),    # ldr  x8, [x19]          the battle
    (0xF9401509, SAME),    # ldr  x9, [x8, #40]      the player
    (0xB9401929, SAME),    # ldr  w9, [x9, #24]      HP
    (0x7100053F, SAME),    # cmp  w9, #1
    (0x5400000B, BRANCH),  # b.lt <lost>
]
NSO_HEADER = 0x100         # .ips offsets count from the start of the uncompressed file

# ---- --skip-battle: the switch in Config > OPTION
#
# That screen is drawn and operated from tables: a tab has up to six rows, a row has a type, sprites and
# their positions. OPTION has three rows and "Return to Default Settings"; the new row goes between them,
# as a push button that shows ON or OFF. It sits under the picture of the button layout, left of the
# default button, the only place with room. The ON and OFF pictures are the game's. The names of the other
# rows are pictures too, so the new one is put together from letters of those pictures (LETTERS). They are
# only loaded when the game's language is English, which includes Vietnamese; in the other languages the
# name is drawn as text.

OFF_FLAG = 0x194           # s16 in the settings block, unused by the game and 0 in existing saves: 1 = off
SPRITE = 177               # sprite number the game leaves out in this tab
TEXT_SLOT = 159            # of the 170 text slots that can be drawn, one no screen uses
ROW, DEFAULT_ROW = 3, 4    # numbers of the new row and of the default button, which was 3
LABEL = b'Auto-win Battles\0'
F_ONE, F_ALL = 0x3F80, 0x447A                   # upper halves of 1.0 and 1000.0 ("all letters")
LABEL_X, LABEL_Y = 0x4299, 0x43C3               # 76.5, 390.0 on a 640x448 screen
LABEL_SX, LABEL_SY = 0x3F40, 0x3F58             # letter size: 0.75, 0.84
BUTTON_POS = struct.pack('<2f', 242.667, 387.5)

LANG_FIELD, ENGLISH = 0x44, 1                   # s16 in the settings block; vi_exe.py stores English too
# The names in the pictures of the tabs, 128 pixels per row. One pixel is 1/3 x 7/17 on the 640x448 screen.
TEXT_TAB, MODE_TAB, OPTION_TAB = 339, 340, 341
ROW_HEIGHT, LETTER_TOP, LETTER_BOTTOM = 128, 12, 76
NAME_X, NAME_Y = 208 / 3, 384.8                 # where the corner of such a picture row would be
SCALE_X, SCALE_Y_UPPER = 2 / 3, 0x3F53           # 0x3F53: 0.824
# (picture, row, left, right, moved right by[, top, bottom]), all but the move even. They join without gaps.
# Letters are cut where the shadow of the letter before them in the picture does not show.
W = [                                           # w        of "Text Shadow", cut along its slanted side
    (TEXT_TAB, 3, 274, 322, -125, 12, 38),
    (TEXT_TAB, 3, 278, 322, -125, 38, 42),
    (TEXT_TAB, 3, 280, 322, -125, 42, 76),
]
LETTERS = [
    (OPTION_TAB, 1, 16, 140, 0),                # Auto     of "Auto Scroll"
    *W,
    (MODE_TAB, 1, 150, 182, 42, 12, 38),        # in       of "Skipping", without the right edge of the n
    (MODE_TAB, 1, 152, 182, 42, 38, 54),
    (MODE_TAB, 1, 150, 182, 42, 54, 76),
    (OPTION_TAB, 2, 160, 182, 63),              # that edge, of "Button Layout"
    (OPTION_TAB, 2, 18, 54, 228),               # B
    (OPTION_TAB, 2, 220, 246, 62),              # a
    (OPTION_TAB, 2, 84, 118, 224),              # tt
    (OPTION_TAB, 1, 262, 278, 80),              # l        of "Auto Scroll"
    (MODE_TAB, 2, 258, 306, 100),               # es       of "Skip Choices"
]
# No picture has a hyphen: a white spot inside the u of "Auto", 2 pixels wide, is stretched to boxes of
# (left, top, width, height), the height even and at most 16. Black ones make the shadow. The w, whose
# picture has a paler shadow, gets a darker one from black copies: (right, down).
WHITE_SPOT = (OPTION_TAB, 82, 164)
HYPHEN = (136, 45, 12, 4)
HYPHEN_SHADOW = [(135, 43, 15, 10), (136, 43, 16, 10), (136, 45, 17, 8)]
W_SHADOW = [(1, 1), (-1, -1), (2, -1), (0, 0)]
SHADOW_UPPER = 0x3ECD                           # opacity of the black pieces, 0.4
PIECE = '<4h3f2H'                               # part of the picture, x, y, width scale, picture, black

SWITCHES = {
    # Hana Awase New Moon -Himeutsugi- v0. "spare" is one of several copies of the same library function:
    # its first instruction becomes a jump to "twin", the rest is free. vi_exe.py uses another copy.
    '5DA368CCAD8C1AC9CBDD6D42EC89AE2A3E55E5C5': dict(
        spare=0x11854C, twin=0x12BFC4, size=1712,
        settings=0x406D68,         # holds the address of the settings block
        art_off=0x2A1BF8, art_on=0x2A1C48, hot_spot=0x29DA74, hint=0x29C5F2,      # of "Auto Scroll"
        option_tab=0x2A0838,       # table of the OPTION tab
        load_sprites=0x0C4930, add_sprite=0x0C4A40, set_art=0x0C4B10, set_flags=0x0C4B90,
        draw_picture=0x0D5E30, set_colour=0x0CACD0, set_scale=0x0CAD90,
        set_text=0x0C1480, draw_text=0x0C1520,
        set_layout=0x0C3D10, sample_text=0x0365F0,
        rows=0x037728, ask_default=0x037940, row_done=0x036EE0, tab_loaded=0x03547C,
        # (address, original word, what goes there)
        hooks=[
            (0x0354E0, 0x94023D14, 'bl', 'open'),       # bl load_sprites
            (0x036898, 0x97FFFF56, 'bl', 'name'),       # bl sample_text, Config opened
            (0x037BBC, 0x97FFFA8D, 'bl', 'name'),       # bl sample_text, language changed
            (0x035478, 0xA9464FF4, 'b', 'loaded'),      # ldp x20, x19, [sp, #96]: tab read from the settings
            (0x036184, 0x94027F2B, 'bl', 'draw'),       # bl draw_picture, last one of the tab
            (0x037724, 0x54FFBDE8, 'b', 'chosen'),      # b.hi row_done: a row of the tab was pressed
            (0x036E40, 0x940233B4, 'bl', 'reset'),      # bl set_layout, "Return to Default Settings"
        ]),
    # The other three volumes: the same program, found by matching its instructions with Vol. 2's.
    # Hana Awase New Moon -Mizuchi- v0
    'D41C6CD3AD183291C16E180B1935AF70A058B535': dict(
        spare=0x11844C, twin=0x12BEC4, size=1712,
        settings=0x382D68,
        art_off=0x26FFB0, art_on=0x270000, hot_spot=0x26BE2C, hint=0x26A9AA,
        option_tab=0x26EBF0,
        load_sprites=0x0C4830, add_sprite=0x0C4940, set_art=0x0C4A10, set_flags=0x0C4A90,
        draw_picture=0x0D5D30, set_colour=0x0CABD0, set_scale=0x0CAC90,
        set_text=0x0C1380, draw_text=0x0C1420,
        set_layout=0x0C3C10, sample_text=0x036470,
        rows=0x0375A8, ask_default=0x0377C0, row_done=0x036D60, tab_loaded=0x0352FC,
        hooks=[
            (0x035360, 0x94023D34, 'bl', 'open'),
            (0x036718, 0x97FFFF56, 'bl', 'name'),
            (0x037A3C, 0x97FFFA8D, 'bl', 'name'),
            (0x0352F8, 0xA9464FF4, 'b', 'loaded'),
            (0x036004, 0x94027F4B, 'bl', 'draw'),
            (0x0375A4, 0x54FFBDE8, 'b', 'chosen'),
            (0x036CC0, 0x940233D4, 'bl', 'reset'),
        ]),
    # Hana Awase New Moon -Karakurenai Utsutsu- v0
    'BC3D991826A886EAE170A3CEA60990E2FCE73AF3': dict(
        spare=0x11829C, twin=0x12BD14, size=1712,
        settings=0x438D68,
        art_off=0x2B35A0, art_on=0x2B35F0, hot_spot=0x2AF41C, hint=0x2ADF9A,
        option_tab=0x2B21E0,
        load_sprites=0x0C4680, add_sprite=0x0C4790, set_art=0x0C4860, set_flags=0x0C48E0,
        draw_picture=0x0D5B80, set_colour=0x0CAA20, set_scale=0x0CAAE0,
        set_text=0x0C11D0, draw_text=0x0C1270,
        set_layout=0x0C3A60, sample_text=0x036290,
        rows=0x0373C8, ask_default=0x0375E0, row_done=0x036B80, tab_loaded=0x035124,
        hooks=[
            (0x035180, 0x94023D40, 'bl', 'open'),
            (0x036538, 0x97FFFF56, 'bl', 'name'),
            (0x03785C, 0x97FFFA8D, 'bl', 'name'),
            (0x035120, 0xA9464FF4, 'b', 'loaded'),
            (0x035E24, 0x94027F57, 'bl', 'draw'),
            (0x0373C4, 0x54FFBDE8, 'b', 'chosen'),
            (0x036AE0, 0x940233E0, 'bl', 'reset'),
        ]),
    # Hana Awase New Moon -Iroha- v0
    'B18807D5298360F768D739BF6B4112B4EE29A43C': dict(
        spare=0x1176BC, twin=0x12B134, size=1712,
        settings=0x361D68,
        art_off=0x25D538, art_on=0x25D588, hot_spot=0x2593B4, hint=0x257F32,
        option_tab=0x25C178,
        load_sprites=0x0C3AA0, add_sprite=0x0C3BB0, set_art=0x0C3C80, set_flags=0x0C3D00,
        draw_picture=0x0D4FA0, set_colour=0x0C9E40, set_scale=0x0C9F00,
        set_text=0x0C05F0, draw_text=0x0C0690,
        set_layout=0x0C2E80, sample_text=0x036240,
        rows=0x037378, ask_default=0x037590, row_done=0x036B30, tab_loaded=0x0350D4,
        hooks=[
            (0x035130, 0x94023A5C, 'bl', 'open'),
            (0x0364E8, 0x97FFFF56, 'bl', 'name'),
            (0x03780C, 0x97FFFA8D, 'bl', 'name'),
            (0x0350D0, 0xA9464FF4, 'b', 'loaded'),
            (0x035DD4, 0x94027C73, 'bl', 'draw'),
            (0x037374, 0x54FFBDE8, 'b', 'chosen'),
            (0x036A90, 0x940230FC, 'bl', 'reset'),
        ]),
}


def name_pieces():
    """-> the table that 'draw' works through: PIECE entries, ended by one with picture 0."""
    def piece(picture, left, top, right, bottom, x, y, stretch=1, black=0):
        assert not (left | top | right | bottom) % 2
        return struct.pack(PIECE, left // 2, top // 2, right // 2, bottom // 2,
                           NAME_X + x / 3, NAME_Y + y * 7 / 17, SCALE_X * stretch, picture, black)

    def letter(picture, row, left, right, move, top=LETTER_TOP, bottom=LETTER_BOTTOM, dx=0, dy=0, black=0):
        return piece(picture, left, row * ROW_HEIGHT + top, right, row * ROW_HEIGHT + bottom,
                     left + move + dx, top + dy, 1, black)

    def box(left, top, width, height, black=0):
        picture, x, y = WHITE_SPOT
        return piece(picture, x, y, x + 2, y + height, left, top, width / 2, black)

    shadows = [box(*b, black=1) for b in HYPHEN_SHADOW]
    shadows += [letter(*part, dx=dx, dy=dy, black=1) for dx, dy in W_SHADOW for part in W]
    return b''.join(shadows + [box(*HYPHEN)] + [letter(*part) for part in LETTERS]) + bytes(struct.calcsize(PIECE))


def switch_source(s, battle_go_on, battle_won):
    """The new code. battle_go_on / battle_won: where the end of the battle countdown continues."""
    def settings(reg):
        return [('adrp', reg, s['settings']), ('ldr', reg, reg, s['settings'] & 0xFFF)]

    def number(to, upper):
        return [('movz', 'w8', upper, 16), ('fmov', to, 'w8')]

    enter, leave = ('stp!', 'x29', 'x30', 'sp', -0x10), ('ldp.post', 'x29', 'x30', 'sp', 0x10)
    return [
        # ---- battle: the board is ready; x19 and w8 are set again right after this
        'battle:',
        *settings('x19'),
        ('ldrh', 'w8', 'x19', OFF_FLAG),
        ('cbz', 'w8', 'won'),
        ('adrp', 'x19', s['settings']),             # the instruction the jump replaced (same page)
        ('b', battle_go_on),
        'won:',
        ('b', battle_won),

        # ---- open: load the sprites of Config (x0 = list), then add the button
        'open:',
        enter,
        ('bl', s['load_sprites']),
        *number('s0', 0), *number('s1', 0), *number('s2', 0),
        ('movz', 'w0', SPRITE),
        ('movz', 'w1', 9),                          # group: tab OPTION
        ('movz', 'w2', 32),
        ('adrp', 'x3', s['hot_spot']), ('addlo', 'x3', 'x3', s['hot_spot']),
        ('adrp', 'x4', s['art_off']), ('addlo', 'x4', 'x4', s['art_off']),
        ('adrp', 'x5', s['hint']), ('addlo', 'x5', 'x5', s['hint']),
        ('bl', s['add_sprite']),
        leave,
        ('ret',),

        # ---- name: put the name of the row into its text slot
        'name:',
        enter,
        *number('s0', LABEL_SX), *number('s1', LABEL_SY),
        ('movz', 'w0', TEXT_SLOT),
        ('adrp', 'x1', 'label'), ('addlo', 'x1', 'x1', 'label'),
        ('movz', 'w2', 400), ('movz', 'w3', 80),    # box
        ('mov', 'w4', 'wzr'), ('mov', 'w5', 'wzr'),
        ('movz', 'w6', 0xFFFF),                     # white
        ('mov', 'w7', 'wzr'),
        ('bl', s['set_text']),
        leave,
        ('b', s['sample_text']),

        # ---- draw: the last picture of the tab (arguments already set), then the name
        'draw:',
        enter,
        ('bl', s['draw_picture']),
        *settings('x8'),
        ('ldrh', 'w8', 'x8', LANG_FIELD),
        ('cmp', 'w8', ENGLISH),
        ('b.eq', 'draw_pieces'),
        *number('s0', LABEL_X), *number('s1', LABEL_Y), *number('s2', F_ONE),
        *number('s3', F_ALL), ('fmov', 's4', 'w8'),
        ('movz', 'w0', TEXT_SLOT),
        ('movz', 'w1', 48),                         # as the sample text of the TEXT tab
        ('bl', s['draw_text']),
        leave,
        ('ret',),
        'draw_pieces:',
        ('stp!', 'x19', 'x20', 'sp', -0x10),
        ('adrp', 'x19', 'pieces'), ('addlo', 'x19', 'x19', 'pieces'),
        'piece:',
        ('ldrh', 'w10', 'x19', 22),
        ('movz', 'w8', F_ONE, 16), ('mov', 'w9', 'w8'),     # white
        ('cbz', 'w10', 'colour'),
        ('movz', 'w8', SHADOW_UPPER, 16), ('mov', 'w9', 'wzr'),
        'colour:',
        ('fmov', 's0', 'w8'), ('fmov', 's1', 'w9'), ('fmov', 's2', 'w9'), ('fmov', 's3', 'w9'),
        ('bl', s['set_colour']),                    # opacity, red, green, blue
        ('ldr', 'w8', 'x19', 16), ('fmov', 's0', 'w8'), *number('s1', SCALE_Y_UPPER),
        ('bl', s['set_scale']),
        ('ldr', 'w8', 'x19', 8), ('fmov', 's0', 'w8'),
        ('ldr', 'w8', 'x19', 12), ('fmov', 's1', 'w8'),
        ('ldrh', 'w0', 'x19', 20),
        ('movz', 'w1', 16), ('mov', 'w2', 'wzr'), ('mov', 'x3', 'x19'),
        ('bl', s['draw_picture']),
        ('add', 'x19', 'x19', struct.calcsize(PIECE)),
        ('ldrh', 'w8', 'x19', 20),
        ('cbnz', 'w8', 'piece'),                    # the last piece was white and not stretched
        ('ldp.post', 'x19', 'x20', 'sp', 0x10),
        leave,
        ('ret',),

        # ---- show: button = ON lit or OFF dark
        'show:',
        enter,
        *settings('x8'),
        ('ldrh', 'w8', 'x8', OFF_FLAG),
        ('adrp', 'x1', s['art_on']), ('addlo', 'x1', 'x1', s['art_on']),
        ('cbz', 'w8', 'show_art'),
        ('adrp', 'x1', s['art_off']), ('addlo', 'x1', 'x1', s['art_off']),
        'show_art:',
        ('movz', 'w0', SPRITE),
        ('bl', s['set_art']),
        *settings('x8'),
        ('ldrh', 'w8', 'x8', OFF_FLAG),
        ('movz', 'w0', SPRITE),
        ('movz', 'w1', 2), ('mov', 'w2', 'wzr'),    # flag 2 = lit: set, clear
        ('cbz', 'w8', 'show_flag'),
        ('mov', 'w1', 'wzr'), ('movz', 'w2', 2),
        'show_flag:',
        ('bl', s['set_flags']),
        leave,
        ('ret',),

        # ---- loaded: end of the function that reads a tab from the settings
        'loaded:',
        ('bl', 'show'),
        ('ldp', 'x20', 'x19', 'sp', 96),
        ('b', s['tab_loaded']),

        # ---- chosen: row w23 (or -1) was pressed; x9 = settings
        'chosen:',
        ('cmp', 'w23', ROW),
        ('b.eq', 'toggle'),
        ('b.hi', 'chosen_other'),
        ('b', s['rows']),
        'chosen_other:',
        ('cmp', 'w23', DEFAULT_ROW),
        ('b.ne', 'chosen_done'),
        ('b', s['ask_default']),
        'toggle:',
        ('ldrh', 'w8', 'x9', OFF_FLAG),
        ('cmp', 'w8', 0),
        ('movz', 'w8', 1),
        ('b.eq', 'store'),
        ('mov', 'w8', 'wzr'),
        'store:',
        ('strh', 'w8', 'x9', OFF_FLAG),
        ('bl', 'show'),
        'chosen_done:',
        ('b', s['row_done']),

        # ---- reset: x8 = settings, w0 = argument of set_layout; the tab is read again after this
        'reset:',
        ('strh', 'wzr', 'x8', OFF_FLAG),
        ('b', s['set_layout']),
    ]


def switch_table(s, image):
    """-> changes to the table of the OPTION tab: the default button moves from row 3 to 4."""
    tab = s['option_tab']
    count, options, sprites, places = tab + 8, tab + 12, tab + 60, tab + 276
    old = image[tab:tab + 780]
    if struct.unpack_from('<i', old, 8)[0] != 4 or struct.unpack_from('<i', old, 60 + 36 * 3)[0] != 183:
        raise ValueError('the OPTION tab is not as expected')
    return [
        (count, struct.pack('<i', 5)),
        (options + 4 * DEFAULT_ROW, struct.pack('<i', 1)),
        (sprites + 36 * ROW, struct.pack('<i', SPRITE)),
        (sprites + 36 * DEFAULT_ROW, struct.pack('<i', 183)),
        (places + 72 * ROW, BUTTON_POS),
        (places + 72 * DEFAULT_ROW, old[276 + 72 * 3:276 + 72 * 3 + 8]),
    ]


def find_code(text, pattern, what):
    words = struct.unpack('<%dI' % (len(text) // 4), text[:len(text) // 4 * 4])
    first, mask = pattern[0]
    hits = [i for i in range(len(words) - len(pattern)) if words[i] & mask == first
            and all(words[i + k] & m == w for k, (w, m) in enumerate(pattern))]
    if len(hits) != 1:
        raise ValueError('%s: found %d times, expected once' % (what, len(hits)))
    return 4 * hits[0]


def win_patch(raw):
    """-> (build ID, [(address, bytes)], has a switch in Config)"""
    if raw[:4] != b'NSO0' or len(raw) < NSO_HEADER:
        raise ValueError('not a Switch executable (NSO)')
    segments = read_nso(raw)
    base, text = segments[0]
    site = base + find_code(text, BOARD_READY, 'end of the battle countdown') + 4 * JUMP_AT
    won = base + find_code(text, ENEMY_BEATEN, 'the "enemy beaten" branch')
    build = raw[0x40:0x60].hex().upper()[:40]
    if build not in SWITCHES:
        return build, [(site, assemble([('b', won)], site, {})[0])], False

    s = SWITCHES[build]
    image = bytearray(max(a + len(b) for a, b in segments))
    for a, b in segments:
        image[a:a + len(b)] = b
    label = s['spare'] + 4
    pieces = label + (len(LABEL) + 3 & ~3)
    data = LABEL.ljust(pieces - label, b'\0') + name_pieces()
    code, labels = assemble(switch_source(s, site + 4, won), label + len(data), {'label': label, 'pieces': pieces})
    cave = assemble([('b', s['twin'])], s['spare'], {})[0] + data + code
    if len(cave) > s['size']:
        raise ValueError('the new code does not fit')
    changes = [(site, assemble([('b', labels['battle'])], site, {})[0]), (s['spare'], cave)]
    for addr, word, op, name in s['hooks']:
        if struct.unpack_from('<I', image, addr)[0] != word:
            raise ValueError('0x%X: not the expected instruction' % addr)
        changes.append((addr, assemble([(op, labels[name])], addr, {})[0]))
    return build, sorted(changes + switch_table(s, image)), True


def make_ips(changes):
    out = b'PATCH'
    for addr, data in changes:
        offset = NSO_HEADER + addr
        assert 0 < len(data) < 1 << 16 and offset < 1 << 24 and offset != int.from_bytes(b'EOF', 'big')
        out += offset.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data
    return out + b'EOF'


# ---- --max-stats

STATS = ['F100', 'F102', 'F103', 'F104', 'F105', 'F106']
STAT_CAP = 12832        # the game itself never lets a stat's EXP go above this
DEBUG_SCRIPT = 'START'  # its battle calls belong to the debug menu
SPARE_BLOCK = '__WAZA_OPEN'

# A story battle, followed by the branch on its result (F990 = _D990, 0 = won).
BATTLE = re.compile(rb'(_FEXT\([^;]*;)_GOTS\(_D990,(\w+),(\w+);')
FILLER = '_WKST(F990,%s;'    # the battle sets F990 again
CALL_STATS = '_FCBL(`237:%s,`245:0;' % SPARE_BLOCK


def fill(before, after, size):
    """before + after, brought to exactly this many bytes with harmless statements in between."""
    gap = size - len(before) - len(after)
    count = gap // len(FILLER % '0')
    if gap < 0 or (gap and not count):
        raise ValueError('%d bytes do not fit into %d' % (len(before) + len(after), size))
    pad = [FILLER % '0'] * count
    if count:
        pad[0] = FILLER % ('0' * (1 + gap % len(FILLER % '0')))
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


def patch_spare_block(text):
    m = re.search(rb'_ZZ\w{5}01\(' + SPARE_BLOCK.encode() + rb';(.*?)(?=_ZZ\w{5}01\()', text, re.S)
    if not m:
        raise ValueError('%s not found in %s' % (SPARE_BLOCK, DEBUG_SCRIPT))
    code = ''.join('_WKST(%s,%d;' % (f, STAT_CAP) for f in STATS)
    return text[:m.start(1)] + fill(code, '_FRET(;', len(m[1])) + text[m.end(1):]


def max_stats(data):
    """-> (the patched allscr.mrg, number of story battles)"""
    parts = split(data)
    if join(parts) != data:
        raise ValueError('container layout not reproduced')
    names = [parts[0][i:i + 64].split(b'\0')[0].decode('latin1') for i in range(0, len(parts[0]) - 63, 64)]
    battles = spare = 0

    def one(m):
        nonlocal battles
        if b'`026:1' not in m[1]:
            return m[0]
        battles += 1
        number = int(re.search(rb'`237:(\d+)', m[1])[1])
        return fill(CALL_STATS, '_FEXT(`237:%d,`026:1;' % number, len(m[1])) + m[0][len(m[1]):]

    for k in range(3, len(parts)):
        name, old = names[k - 3], unpack(parts[k])
        if name == DEBUG_SCRIPT:
            new = patch_spare_block(old)
            spare += 1
        else:
            before = battles
            new = BATTLE.sub(one, old)
            calls = [c for c in re.findall(rb'_FEXT\([^;]*;', old) if b'`026:1' in c]
            if len(calls) != battles - before:
                raise ValueError('%s: a battle call is not in the expected form' % name)
        assert len(new) == len(old)
        if new != old:
            parts[k] = pack(new)
    if not battles or spare != 1:
        raise ValueError('no story battles found: not a Hana Awase New Moon allscr.mrg?')
    return join(parts), battles


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dump')
    ap.add_argument('mod')
    ap.add_argument('--skip-battle', action='store_true')
    ap.add_argument('--max-stats', action='store_true')
    a = ap.parse_args(argv)
    if not (a.skip_battle or a.max_stats):
        ap.error('nothing to do: give --skip-battle, --max-stats or both')
    files = []
    src = ''
    try:
        if a.skip_battle:
            src = os.path.join(a.dump, 'exefs', 'main')
            with open(src, 'rb') as f:
                build, changes, switch = win_patch(f.read())
            files.append((os.path.join(a.mod, 'exefs', build + '.ips'), make_ips(changes),
                          'battles are won at once; ' + ('to turn it off: Config > OPTION > Auto-win Battles'
                                                         if switch else 'always on, no switch for this volume')))
        if a.max_stats:
            src = os.path.join(a.dump, 'romfs', 'allscr.mrg')
            with open(src, 'rb') as f:
                out, battles = max_stats(f.read())
            files.append((os.path.join(a.mod, 'romfs', 'allscr.mrg'), out,
                          'maximum stats before %d story battles' % battles))
    except (OSError, ValueError) as e:
        sys.exit('%s: %s' % (src, e))
    for path, data, what in files:             # nothing is written unless every part worked
        save(path, data)
        print('%s: %s' % (path, what))


if __name__ == '__main__':
    main(sys.argv[1:])
