"""A very small AArch64 assembler: only the instructions vi_exe.py and battle_mod.py use, with labels."""
import struct

X = {'x%d' % i: i for i in range(31)}
W = {'w%d' % i: i for i in range(31)}
COND = dict(eq=0, ne=1, hs=2, lo=3, mi=4, pl=5, vs=6, vc=7, hi=8, ls=9, ge=10, lt=11, gt=12, le=13)


def reg(r):
    """-> (number, is 64 bit)"""
    if r in ('sp', 'xzr'):
        return 31, True
    if r == 'wzr':
        return 31, False
    if r in X:
        return X[r], True
    return W[r], False


def _rel(target, pc, bits):
    d = target - pc
    assert d % 4 == 0 and -(1 << (bits + 1)) <= d < (1 << (bits + 1)), ('branch out of range', hex(pc), hex(target))
    return (d >> 2) & ((1 << bits) - 1)


def encode(op, args, pc, labels):
    def lab(a):
        return labels[a] if isinstance(a, str) else a

    if op == 'movz':
        d, sf = reg(args[0])
        shift = args[2] if len(args) > 2 else 0
        assert shift in (0, 16)
        return (0xD2800000 if sf else 0x52800000) | ((shift // 16) << 21) | (args[1] << 5) | d
    if op == 'mov':
        d, sf = reg(args[0])
        m, _ = reg(args[1])
        return (0xAA0003E0 if sf else 0x2A0003E0) | (m << 16) | d
    if op in ('add', 'sub'):
        d, sf = reg(args[0])
        n, _ = reg(args[1])
        imm = args[2]
        if isinstance(imm, str):                      # add xd, xn, xm
            assert op == 'add' and len(args) == 3
            return 0x0B000000 | (sf << 31) | (reg(imm)[0] << 16) | (n << 5) | d
        shift = args[3] if len(args) > 3 else 0
        assert 0 <= imm < 4096 and shift in (0, 12)
        base = {'add': 0x11000000, 'sub': 0x51000000}[op]
        return base | (sf << 31) | ((shift == 12) << 22) | (imm << 10) | (n << 5) | d
    if op == 'cmp':
        n, sf = reg(args[0])
        if isinstance(args[1], int):
            assert 0 <= args[1] < 4096
            return 0x7100001F | (sf << 31) | (args[1] << 10) | (n << 5)
        m, _ = reg(args[1])
        return 0x6B00001F | (sf << 31) | (m << 16) | (n << 5)
    if op in ('b', 'bl'):
        return {'b': 0x14000000, 'bl': 0x94000000}[op] | _rel(lab(args[0]), pc, 26)
    if op.startswith('b.'):
        return 0x54000000 | (_rel(lab(args[0]), pc, 19) << 5) | COND[op[2:]]
    if op in ('cbz', 'cbnz'):
        t, sf = reg(args[0])
        return (0x34000000 if op == 'cbz' else 0x35000000) | (sf << 31) | (_rel(lab(args[1]), pc, 19) << 5) | t
    if op == 'tbnz':
        t, _ = reg(args[0])
        bit = args[1]
        return 0x37000000 | ((bit >> 5) << 31) | ((bit & 31) << 19) | (_rel(lab(args[2]), pc, 14) << 5) | t
    if op in ('ret', 'br', 'blr'):
        n = reg(args[0])[0] if args else 30
        return {'ret': 0xD65F0000, 'br': 0xD61F0000, 'blr': 0xD63F0000}[op] | (n << 5)
    if op in ('ldr', 'str', 'ldrb', 'ldrh', 'strh'):
        t, sf = reg(args[0])
        n, _ = reg(args[1])
        off = args[2] if len(args) > 2 else 0
        if isinstance(off, str):                      # register offset, shifted by the access size
            assert sf and op in ('ldr', 'str')
            m, _ = reg(off)
            return (0xF8607800 if op == 'ldr' else 0xF8207800) | (m << 16) | (n << 5) | t
        if op == 'ldrb':
            scale, base = 1, 0x39400000
        elif op == 'ldrh':
            scale, base = 2, 0x79400000
        elif op == 'strh':
            scale, base = 2, 0x79000000
        else:
            scale = 8 if sf else 4
            base = {('ldr', True): 0xF9400000, ('ldr', False): 0xB9400000,
                    ('str', True): 0xF9000000, ('str', False): 0xB9000000}[op, sf]
        assert off % scale == 0 and 0 <= off // scale < 4096
        return base | ((off // scale) << 10) | (n << 5) | t
    if op in ('stp', 'ldp', 'stp!', 'ldp.post'):
        t, sf = reg(args[0])
        t2, _ = reg(args[1])
        n, _ = reg(args[2])
        off = args[3]
        assert sf and off % 8 == 0 and -64 <= off // 8 < 64
        base = {'stp': 0xA9000000, 'ldp': 0xA9400000, 'stp!': 0xA9800000, 'ldp.post': 0xA8C00000}[op]
        return base | (((off // 8) & 0x7F) << 15) | (t2 << 10) | (n << 5) | t
    if op == 'fmov':                                  # fmov sN, wM
        return 0x1E270000 | (reg(args[1])[0] << 5) | int(args[0][1:])
    if op == 'adrp':
        d, _ = reg(args[0])
        imm = (lab(args[1]) >> 12) - (pc >> 12)
        assert -(1 << 20) <= imm < (1 << 20)
        return 0x90000000 | ((imm & 3) << 29) | (((imm >> 2) & 0x7FFFF) << 5) | d
    if op == 'addlo':                                 # add xd, xn, #:lo12:label
        d, _ = reg(args[0])
        n, _ = reg(args[1])
        return 0x91000000 | ((lab(args[2]) & 0xFFF) << 10) | (n << 5) | d
    raise ValueError(op)


def assemble(source, base, symbols):
    """source: list of 'label:' strings and (op, arg, ...) tuples. Returns (bytes, labels)."""
    labels = dict(symbols)
    pc = base
    for item in source:
        if isinstance(item, str):
            labels[item.rstrip(':')] = pc
        else:
            pc += 4
    out = bytearray()
    pc = base
    for item in source:
        if isinstance(item, str):
            continue
        out += struct.pack('<I', encode(item[0], item[1:], pc, labels))
        pc += 4
    return bytes(out), labels
