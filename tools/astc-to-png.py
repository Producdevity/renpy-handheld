#!/usr/bin/env python3
"""
Decodes converted images to PNG, one file per tile at texture size.

Usage: astc-to-png.py ARCHIVE.rpa OUTPUT_DIR PATTERN...
"""

import fnmatch
import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "converter"), os.path.join(ROOT, "runtime")]
os.environ.setdefault("RENPY_HANDHELD_CODEC", os.path.join(ROOT, "build", "codec", "host", "librastcdec.so"))

import rpa  # noqa: E402
from renpy_handheld import codec, container  # noqa: E402


def write_png(path, w, h, rgba):
    rows = b"".join(b"\0" + rgba[y * w * 4 : (y + 1) * w * 4] for y in range(h))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    with open(path, "wb") as f:
        f.write(
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 3))
            + chunk(b"IEND", b"")
        )


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__.strip())

    archive, output, patterns = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(output, exist_ok=True)

    for name, entry in sorted(rpa.read_index(archive).items()):
        if not any(fnmatch.fnmatch(name, p) for p in patterns):
            continue
        c = container.parse(entry.read())
        for n, tile in enumerate(c.tiles):
            path = os.path.join(output, "%s.%d.png" % (name.replace("/", "_"), n))
            write_png(path, tile.size[0], tile.size[1], codec.decode_tile(c, tile))
            print(
                "%s: size %s bounds %s block %dx%d tile %s texture %s levels %d, %d bytes"
                % ((name, c.size, c.bounds) + c.block + (tile.rect, tile.size, tile.levels, len(tile.data)))
            )


if __name__ == "__main__":
    main()
