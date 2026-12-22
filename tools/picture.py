"""HuneX pictures.

A picture is a mrgd00 (mrg.py) of [header, tile, tile, ...]:
header = u16 width, height, tile w, tile h, columns, rows, type, u8 depth, crop, 256 x RGBA
(alpha 0..128), one byte per tile; a tile is MZX0 (mzx0.py) of 8-bit palette indices.
Only type 1 without cropped borders is handled.

Usage:  python picture.py <picture file> <out.png>
"""
import struct
import sys

import numpy as np
from PIL import Image

from mrg import join, split
from mzx0 import mzx0_compress, mzx0_decompress


class Picture:
    def __init__(self, blob):
        self.parts = split(blob)
        head = self.parts[0]
        (self.w, self.h, self.tw, self.th, self.cols, self.rows, kind, _, crop) = \
            struct.unpack_from('<6HHBB', head)
        assert kind == 1 and crop == 0
        self.palette = np.frombuffer(head[16:16 + 1024], np.uint8).reshape(256, 4).astype(int)
        canvas = np.zeros((self.rows * self.th, self.cols * self.tw), np.uint8)
        for k in range(self.cols * self.rows):
            y, x = k // self.cols * self.th, k % self.cols * self.tw
            raw = mzx0_decompress(self.parts[1 + k])[:self.tw * self.th]
            canvas[y:y + self.th, x:x + self.tw] = np.frombuffer(raw, np.uint8).reshape(self.th, self.tw)
        self.index, self.before = canvas, canvas.copy()

    def rgba(self):
        a = self.palette[self.index].copy()
        a[..., 3] = np.minimum(255, a[..., 3] * 2)
        return a.astype(np.uint8)

    def put(self, y, x, rgba):
        """Store an RGBA patch using the nearest colours of the picture's own palette."""
        want = rgba.astype(int)
        have = self.palette.copy()
        have[:, 3] = np.minimum(255, have[:, 3] * 2)

        def premultiplied(c):
            return np.concatenate([c[..., :3] * c[..., 3:] // 255, c[..., 3:]], axis=-1)

        flat = premultiplied(want).reshape(-1, 4)
        colours, inverse = np.unique(flat, axis=0, return_inverse=True)
        nearest = ((colours[:, None, :] - premultiplied(have)[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)
        h, w = rgba.shape[:2]
        self.index[y:y + h, x:x + w] = nearest[inverse.reshape(-1)].reshape(h, w)

    def blob(self):
        parts = list(self.parts)
        for k in range(self.cols * self.rows):
            y, x = k // self.cols * self.th, k % self.cols * self.tw
            new = self.index[y:y + self.th, x:x + self.tw]
            if not np.array_equal(new, self.before[y:y + self.th, x:x + self.tw]):
                parts[1 + k] = mzx0_compress(new.tobytes())
        return join(parts)


def main(args):
    if len(args) != 2:
        sys.exit(__doc__)
    with open(args[0], 'rb') as f:
        pic = Picture(f.read())
    Image.fromarray(pic.rgba(), 'RGBA').save(args[1])
    print('%s: %d x %d, %d tiles -> %s' % (args[0], pic.w, pic.h, pic.cols * pic.rows, args[1]))


if __name__ == '__main__':
    main(sys.argv[1:])
