"""
The container that replaces an image file's contents.

Little-endian. A header, a table of tiles, then each tile's ASTC blocks with all mipmap levels
in order. Images larger than the maximum texture size have more than one tile.
"""

import io
import struct

MAGIC = b"RPYASTC1"

# magic, logical width and height, bounds x, y, w, h, block width and height, flags, tile count
HEADER = struct.Struct("<8sIIIIIIBBHI")

# Logical x, y, w, h inside the bounds; u0, v0, u1, v1; texture width and height, levels, bytes
TILE = struct.Struct("<IIIIffffIIII")

PREMULTIPLIED = 1
OPAQUE = 2


class Tile(object):

    __slots__ = ("rect", "uv", "size", "levels", "data")

    def __init__(self, rect, uv, size, levels, data):
        self.rect = rect
        self.uv = uv
        self.size = size
        self.levels = levels
        self.data = data


class Container(object):

    __slots__ = ("size", "bounds", "block", "flags", "tiles")

    def __init__(self, size, bounds, block, flags, tiles):
        self.size = size
        self.bounds = bounds
        self.block = block
        self.flags = flags
        self.tiles = tiles

    @property
    def data_size(self):
        return sum(len(t.data) for t in self.tiles)


def read_size(data):
    """Returns the logical size from at least HEADER.size bytes."""

    fields = HEADER.unpack_from(data)
    if fields[0] != MAGIC:
        raise ValueError("Not an ASTC container.")
    return fields[1], fields[2]


def parse(data):
    view = memoryview(data)

    if len(view) < HEADER.size:
        raise ValueError("ASTC container is truncated.")

    magic, w, h, bx, by, bw, bh, block_w, block_h, flags, count = HEADER.unpack_from(view)

    if magic != MAGIC:
        raise ValueError("Not an ASTC container.")

    offset = HEADER.size + count * TILE.size
    if len(view) < offset:
        raise ValueError("ASTC container is truncated.")

    tiles = [ ]

    for i in range(count):
        x, y, tw, th, u0, v0, u1, v1, tex_w, tex_h, levels, length = TILE.unpack_from(view, HEADER.size + i * TILE.size)

        if offset + length > len(view):
            raise ValueError("ASTC container is truncated.")

        tiles.append(Tile((x, y, tw, th), (u0, v0, u1, v1), (tex_w, tex_h), levels, view[offset:offset + length]))
        offset += length

    return Container((w, h), (bx, by, bw, bh), (block_w, block_h), flags, tiles)


def is_container(f):
    """
    Checks a seekable file object, and leaves its position unchanged. The engine takes the raw
    file out of a buffered one, so the check has to leave that one unchanged too.
    """

    if isinstance(f, io.BufferedReader):
        f = f.raw

    position = f.tell()
    try:
        return f.read(len(MAGIC)) == MAGIC
    finally:
        f.seek(position)
