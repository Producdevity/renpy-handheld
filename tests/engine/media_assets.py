"""
Writes the test images. Usage: media_assets.py OUTPUT_DIR
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "unit"))

from support import png, write


def disc(w, h, x, y):
    """A soft-edged disc away from the corners, with hidden white where it is transparent."""
    d = ((x - w * 0.6) ** 2 + (y - h * 0.4) ** 2) ** 0.5
    a = max(0, min(255, int((h * 0.3 - d) * 12)))
    return (x * 255 // w, y * 255 // h, 160, a) if a else (255, 255, 255, 0)


def main(out):
    images = {
        "opaque.png": png(400, 300, lambda x, y: (x * 255 // 400, y * 255 // 300, (x + y) % 256, 255)),
        "kept.png": png(100, 80, lambda x, y: (x * 2, y * 3, 40, 255)),
        "alpha.png": png(400, 300, lambda x, y: disc(400, 300, x, y)),
        "half@2.png": png(400, 300, lambda x, y: disc(400, 300, x, y)),
        "large.png": png(
            1100,
            500,
            lambda x, y: (
                x * 255 // 1100,
                y * 255 // 500,
                90,
                255 if (x - 550) ** 2 / 4 + (y - 250) ** 2 < 55000 else 0,
            ),
        ),
    }
    for name, data in images.items():
        write(os.path.join(out, name), data)


if __name__ == "__main__":
    main(sys.argv[1])
