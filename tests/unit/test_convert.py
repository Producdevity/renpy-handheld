import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

import support
import movies
import rpa
from renpy_handheld import codec, container


def gradient(x, y):
    return (x * 2 % 256, y * 2 % 256, 128, 255)


class ConvertTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = os.path.join(self.tmp.name, "game")
        self.output = os.path.join(self.tmp.name, "out")

    def command(self, profile, *args):
        path = os.path.join(self.tmp.name, "profile.json")
        with open(path, "w") as f:
            json.dump(profile, f)
        return [
            sys.executable,
            support.CONVERTER,
            "--profile",
            path,
            "--encoder",
            support.ENCODER,
            "--progress",
            "none",
            "--output",
            self.output,
            self.source,
        ] + list(args)

    def convert(self, files, profile, *args, status=0):
        for name, data in files.items():
            support.write(os.path.join(self.source, name), data)
        p = subprocess.run(
            self.command(profile, *args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True
        )
        self.assertEqual(p.returncode, status, p.stdout + p.stderr)
        self.stderr = p.stderr
        rv = {}
        if os.path.isdir(self.output):
            for i in os.listdir(self.output):
                if i.endswith(".rpa"):
                    rv.update((k, v.read()) for k, v in rpa.read_index(os.path.join(self.output, i)).items())
        return rv

    def one(self, data, **settings):
        settings.setdefault("block", "4x4")
        settings.setdefault("quality", "thorough")
        settings.setdefault("min_pixels", 0)
        return container.parse(self.convert({"a.png": data}, {"defaults": settings})["a.png"])

    def assertPixel(self, pixels, w, x, y, expected, tolerance=6):
        actual = tuple(pixels[(y * w + x) * 4 : (y * w + x) * 4 + 4])
        for a, e in zip(actual, expected):
            self.assertLessEqual(abs(a - e), tolerance, "%s is not %s at %d, %d" % (actual, expected, x, y))

    def test_opaque(self):
        c = self.one(support.png(128, 64, gradient))
        self.assertEqual((c.size, c.bounds), ((128, 64), (0, 0, 128, 64)))
        self.assertEqual(c.flags, container.PREMULTIPLIED | container.OPAQUE)
        self.assertEqual(c.tiles[0].levels, 8)
        pixels = codec.decode_tile(c, c.tiles[0])
        for x, y in ((0, 0), (127, 0), (0, 63), (127, 63), (50, 30)):
            self.assertPixel(pixels, 128, x, y, gradient(x, y))

    def test_fastest_quality(self):
        c = self.one(support.png(128, 64, gradient), quality="fastest", mipmaps=False)
        self.assertEqual(c.tiles[0].levels, 1)
        pixels = codec.decode_tile(c, c.tiles[0])
        for x, y in ((0, 0), (127, 0), (0, 63), (127, 63), (50, 30)):
            self.assertPixel(pixels, 128, x, y, gradient(x, y))

    def test_crop_matches_the_engine(self):
        # Visible area 40..80 x 30..50, plus the engine's margin of 8.
        c = self.one(support.png(128, 64, lambda x, y: (255, 0, 0, 255 if 40 <= x < 80 and 30 <= y < 50 else 0)))
        self.assertEqual(c.bounds, (32, 22, 56, 36))
        self.assertEqual(c.flags, container.PREMULTIPLIED)

    def test_fully_transparent(self):
        c = self.one(support.png(64, 64, lambda x, y: (255, 255, 255, 0)))
        self.assertEqual(c.size, (64, 64))
        self.assertEqual(set(codec.decode_tile(c, c.tiles[0])[3::4]), {0})

    def test_transparent_colour_does_not_bleed(self):
        # Hidden red next to blue must not appear when the image is minified.
        c = self.one(
            support.png(64, 64, lambda x, y: (0, 0, 255, 255) if x < 32 else (255, 0, 0, 0)), bounds="full", scale=0.5
        )
        pixels = codec.decode_tile(c, c.tiles[0])
        self.assertTrue(all(r < 12 for r, a in zip(pixels[0::4], pixels[3::4]) if a > 16))

    def test_partial_alpha(self):
        c = self.one(support.png(64, 64, lambda x, y: (200, 100, 50, 128)))
        self.assertPixel(codec.decode_tile(c, c.tiles[0]), 64, 32, 32, (200, 100, 50, 128))

    def test_other_channel_counts(self):
        for pixel, expected, opaque in (
            ((200,), (200, 200, 200, 255), True),
            ((200, 128), (200, 200, 200, 128), False),
            ((200, 100, 50), (200, 100, 50, 255), True),
        ):
            c = self.one(support.png(64, 64, lambda x, y, pixel=pixel: pixel), scale=0.5)
            self.assertEqual(bool(c.flags & container.OPAQUE), opaque)
            self.assertPixel(codec.decode_tile(c, c.tiles[0]), 32, 16, 16, expected)
            shutil.rmtree(self.output)

    def test_scale_keeps_the_logical_size(self):
        c = self.one(support.png(128, 64, gradient), scale=0.5)
        self.assertEqual((c.size, c.bounds, c.tiles[0].size), ((128, 64), (0, 0, 128, 64), (64, 32)))
        self.assertEqual(c.tiles[0].rect, (0, 0, 128, 64))

    def test_tiles_cover_the_image(self):
        c = self.one(support.png(200, 100, gradient), max_texture=64)
        self.assertEqual(len(c.tiles), 8)
        self.assertEqual(sum(t.rect[2] * t.rect[3] for t in c.tiles), 200 * 100)
        for t in c.tiles:
            self.assertLessEqual(max(t.size), 64)
            pixels = codec.decode_tile(c, t)
            x0, y0 = round(t.uv[0] * t.size[0]), round(t.uv[1] * t.size[1])
            self.assertPixel(pixels, t.size[0], x0, y0, gradient(*t.rect[:2]))

    def test_oversample_bounds(self):
        data = support.png(128, 64, lambda x, y: (255, 0, 0, 255 if 41 <= x < 80 and 31 <= y < 50 else 0))
        c = container.parse(self.convert({"a@2.png": data}, {"defaults": {"min_pixels": 0}})["a@2.png"])
        self.assertTrue(all(i % 2 == 0 for i in c.bounds), c.bounds)

    def test_rules(self):
        image = support.png(32, 32, gradient)
        files = {"a/x.png": image, "b/x.png": image, "c/x.png": image, "notes.txt": b"text"}
        out = self.convert(
            files,
            {
                "defaults": {"min_pixels": 0},
                "rules": [
                    {"match": ["B/*"], "block": "8x8"},
                    {"match": ["c/*"], "action": "keep"},
                    {"match": ["*.txt"], "action": "drop"},
                ],
            },
        )
        self.assertEqual(sorted(out), ["a/x.png", "b/x.png", "c/x.png"])
        self.assertEqual(container.parse(out["a/x.png"]).block, (6, 6))
        self.assertEqual(container.parse(out["b/x.png"]).block, (8, 8))
        self.assertEqual(out["c/x.png"], image)

    def test_unusual_files_are_kept(self):
        files = {"small.png": support.png(4, 4, gradient), "fake.png": b"not an image", "sound.ogg": b"OggS"}
        self.assertEqual(self.convert(files, {}), files)

    def test_damaged_image_is_reported_and_kept(self):
        data = support.png(128, 128, gradient)[:200]
        out = self.convert({"a.png": data}, {}, status=3)
        self.assertEqual(out["a.png"], data)
        self.assertIn("a.png", self.stderr)

    def test_repack_splits_without_the_encoder(self):
        data = {"a.png": support.png(8, 8, gradient), "b.ogg": os.urandom(700000), "c.ogg": os.urandom(700000)}
        files = self.convert(data, {}, "--repack", "--archive-size", "1", "--encoder", "missing")
        self.assertEqual(files, data)
        self.assertEqual(len([i for i in os.listdir(self.output) if i.endswith(".rpa")]), 2)

    def test_unknown_setting(self):
        self.convert({"a.txt": b""}, {"defaults": {"blocks": "4x4"}}, status=2)

    def test_interrupted_conversion_continues(self):
        for i in range(60):
            support.write(
                os.path.join(self.source, "%02d.png" % i), support.png(64, 64, lambda x, y, i=i: gradient(x + i, y))
            )
        command = self.command({"defaults": {"min_pixels": 0, "quality": "thorough", "block": "4x4"}}, "--threads", "1")
        p = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        part = os.path.join(self.output, "astc-00.part")
        while not (os.path.exists(part) and os.path.getsize(part) > 4000) and p.poll() is None:
            time.sleep(0.01)
        p.send_signal(signal.SIGINT)
        self.assertEqual(p.wait(), 130)

        p = subprocess.run(command, stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(p.returncode, 0)
        self.assertIn("Continuing", p.stdout)
        self.assertEqual(len(rpa.read_index(os.path.join(self.output, "astc-00.rpa"))), 60)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_movie(self):
        path = os.path.join(self.tmp.name, "a.webm")
        subprocess.check_call(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc=size=420x120:rate=10:duration=1",
                "-f",
                "lavfi",
                "-i",
                "sine=duration=1",
                "-c:v",
                "libvpx",
                "-c:a",
                "libopus",
                path,
            ]
        )
        with open(path, "rb") as f:
            data = f.read()

        profile = {"rules": [{"match": ["*.webm"], "action": "movie", "scale": 0.5}]}
        files = self.convert({"a.webm": data, "b.webm": b"damaged"}, profile, status=3)

        self.assertEqual(files["a.webm.size"], b"420 120")
        support.write(path, files["a.webm"])
        self.assertEqual(movies.probe("ffmpeg", path), (212, 60, 10.0))
        self.assertIn(b"OpusHead", files["a.webm"])
        self.assertEqual(files["b.webm"], b"damaged")
        self.assertNotIn("b.webm.size", files)


if __name__ == "__main__":
    unittest.main()
