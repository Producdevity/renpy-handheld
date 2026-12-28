import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CODEC = os.environ.get("RASTC_BUILD", os.path.join(ROOT, "build", "codec", "host"))

sys.path[:0] = [os.path.join(ROOT, "converter"), os.path.join(ROOT, "runtime")]
os.environ["RENPY_HANDHELD_CODEC"] = os.path.join(CODEC, "librastcdec.so")

ENCODER = os.path.join(CODEC, "rastc-encode")
CONVERTER = os.path.join(ROOT, "converter", "rastc-convert.py")


PNG_COLOR_TYPE = {1: 0, 2: 4, 3: 2, 4: 6}


def png(w, h, pixel):
    """Encodes a PNG from a function of x and y that returns 1 to 4 channels."""

    color_type = PNG_COLOR_TYPE[len(pixel(0, 0))]

    rows = b"".join(b"\0" + b"".join(bytes(pixel(x, y)) for x in range(w)) for y in range(h))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, color_type, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
