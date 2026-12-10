import io
import unittest

import support # noqa: F401
from renpy_handheld import container


def build(tiles=1, length=16):
    header = container.HEADER.pack(container.MAGIC, 8, 4, 1, 2, 6, 2, 4, 4, container.PREMULTIPLIED, tiles)
    table = container.TILE.pack(0, 0, 6, 2, 0.0, 0.0, 1.0, 0.5, 4, 4, 1, length) * tiles
    return header + table + bytes(range(16)) * tiles


class ContainerTest(unittest.TestCase):

    def test_fields(self):
        c = container.parse(build())
        self.assertEqual((c.size, c.bounds, c.block), ((8, 4), (1, 2, 6, 2), (4, 4)))
        self.assertEqual(c.tiles[0].rect, (0, 0, 6, 2))
        self.assertEqual(c.tiles[0].uv, (0.0, 0.0, 1.0, 0.5))
        self.assertEqual(bytes(c.tiles[0].data), bytes(range(16)))
        self.assertEqual(container.read_size(build()), (8, 4))

    def test_every_truncation_is_detected(self):
        data = build(tiles=2)
        for n in range(len(data)):
            with self.assertRaises(ValueError):
                container.parse(data[:n])

    def test_other_data_is_rejected(self):
        with self.assertRaises(ValueError):
            container.parse(b"\x89PNG\r\n\x1a\n" + build()[8:])

    def test_check_leaves_the_raw_file_at_its_start(self):
        for data, expected in ((build(), True), (b"\x89PNG\r\n\x1a\n", False)):
            f = io.BufferedReader(io.BytesIO(data))
            self.assertEqual(container.is_container(f), expected)
            self.assertEqual(f.raw.tell(), 0)
            self.assertEqual(f.read(), data)


if __name__ == "__main__":
    unittest.main()
