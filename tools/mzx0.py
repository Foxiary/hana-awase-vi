"""HuneX MZX0 compression (16-bit word LZ), ported from the Switch exe of Hana Awase
New Moon -Karakurenai- (main + 0xd31d0).
stream after 'MZX0' + u32 size(bytes): tokens, low 2 bits = tag, val = byte>>2
  tag0: repeat last word (val+1) times
  tag1: copy (val+1) words from (next byte + 1) words back in the output
  tag2: output ring[val] (64-entry ring of recent literal words)
  tag3: (val+1) literal words, each pushed into the ring
the 'last word' is reset to 0 every 0x1000 output words (checked at token start, non-tag2 tokens).
"""
import struct

def mzx0_decompress(buf, off=0):
    if buf[off:off+4] != b'MZX0':
        raise ValueError('not MZX0')
    size = struct.unpack_from('<I', buf, off+4)[0]
    src = off + 8
    out = bytearray()
    ring = [0]*64
    wi = 0          # ring write index
    last = 0
    cnt = 0         # w10
    remaining = size
    n = len(buf)
    while remaining > 0:
        if src >= n: raise ValueError('truncated')
        b = buf[src]; src += 1
        flag = cnt < 1
        if flag: cnt = 0x1000
        tag = b & 3; val = b >> 2
        if tag == 2:
            last = ring[val]
            out += struct.pack('<H', last)
            words = 1
        else:
            if flag: last = 0
            if tag == 0:
                words = val + 1
                out += struct.pack('<H', last) * words
            elif tag == 1:
                dist = buf[src] + 1; src += 1
                words = val + 1
                for _ in range(words):
                    p = len(out) - 2*dist
                    if p < 0: raise ValueError('bad dist')
                    out += out[p:p+2]
                last = struct.unpack_from('<H', out, len(out)-2)[0]
            else:
                words = val + 1
                for _ in range(words):
                    w = struct.unpack_from('<H', buf, src)[0]; src += 2
                    out += struct.pack('<H', w)
                    ring[wi] = w; wi = (wi + 1) & 0x3f
                    last = w
        cnt -= words
        remaining -= 2*words
    return bytes(out[:size])


def mzx0_compress(data):
    """Inverse of mzx0_decompress: same state (64-word ring, 'last' cleared every 0x1000 words)."""
    assert len(data) % 2 == 0
    words = list(struct.unpack('<%dH' % (len(data) // 2), data))
    n, out, ring = len(words), bytearray(), [None] * 64
    i = wi = cnt = 0
    last = 0
    seen = {}                                        # word -> recent positions

    def match(i):
        best, dist = 0, 0
        for p in reversed(seen.get(words[i], ())):
            if i - p > 256:
                break
            k = 1
            while k < 64 and i + k < n and words[p + k] == words[i + k]:
                k += 1
            if k > best:
                best, dist = k, i - p
                if k == 64:
                    break
        return best, dist

    def remember(a, b):
        for p in range(a, b):
            q = seen.setdefault(words[p], [])
            q.append(p)
            if len(q) > 32:
                del q[0]

    while i < n:
        flag = cnt < 1
        if flag:
            cnt = 0x1000
        prev = 0 if flag else last
        run = 0
        while run < 64 and i + run < n and words[i + run] == prev:
            run += 1
        length, dist = match(i)
        if run and run >= length - 1:
            out.append((run - 1) << 2)
            used, last = run, prev
        elif length >= 2:
            out += bytes([(length - 1) << 2 | 1, dist - 1])
            used, last = length, words[i + length - 1]
        elif words[i] in ring:
            out.append(ring.index(words[i]) << 2 | 2)
            used, last = 1, words[i]
        else:
            used = 1
            while used < 64 and i + used < n and words[i + used] != words[i + used - 1] \
                    and match(i + used)[0] < 2:
                used += 1
            out.append((used - 1) << 2 | 3)
            for w in words[i:i + used]:
                out += struct.pack('<H', w)
                ring[wi] = w
                wi = (wi + 1) & 0x3F
            last = words[i + used - 1]
        remember(i, i + used)
        i += used
        cnt -= used
    packed = b'MZX0' + struct.pack('<I', len(data)) + bytes(out)
    assert mzx0_decompress(packed) == data, 'compressor does not round-trip'
    return packed
