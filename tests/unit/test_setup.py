import os
import shutil
import signal
import subprocess
import tempfile
import unittest

import support
import rpa

PORT = "testgame"


class SetupTest(unittest.TestCase):
    """Runs portmaster/setup the way PortMaster's patcher does."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.port = os.path.join(self.tmp.name, PORT)
        shutil.copytree(os.path.join(support.ROOT, "converter"), os.path.join(self.port, "converter"))
        shutil.copy(support.ENCODER, os.path.join(self.port, "converter"))
        shutil.copytree(os.path.join(support.ROOT, "portmaster"), os.path.join(self.port, "portmaster"))
        os.mkdir(os.path.join(self.port, "game"))
        self.write("setup.conf", b"FREE_MB=1\nMOVE_FOLDERS=audio\n")
        self.write("profile.json", b'{ "defaults": { "min_pixels": 0 } }')

    def write(self, name, data):
        support.write(os.path.join(self.port, name), data)

    def exists(self, name):
        return os.path.exists(os.path.join(self.port, name))

    def setup(self):
        p = subprocess.run(
            [os.path.join(self.port, "portmaster", "setup")],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )
        self.assertEqual(p.returncode != 0, "Patching process failed!" in p.stdout, p.stdout)
        self.assertEqual(p.returncode == 0, self.exists("game/.converted"), p.stdout)
        return p.returncode, p.stdout

    def game(self, image):
        self.write("gamefiles/game/script.rpyc", b"script")
        self.write("gamefiles/game/audio/a.ogg", b"sound")
        self.write("gamefiles/game/images/a.png", image)

    def archive(self):
        return {k: v.read() for k, v in rpa.read_index(os.path.join(self.port, "game", "data-00.rpa")).items()}

    def test_loose_files(self):
        self.game(support.png(8, 8, lambda x, y: (x, y, 0, 255)))
        status, output = self.setup()
        self.assertEqual(status, 0, output)
        self.assertIn("Converting 100%", output)
        self.assertEqual(sorted(self.archive()), ["images/a.png", "script.rpyc"])
        self.assertTrue(self.exists("game/audio/a.ogg"))

    def test_archive(self):
        self.write("gamefiles/game/audio/a.ogg", b"sound")
        a = rpa.ArchiveSet(os.path.join(self.port, "gamefiles", "game"), "archive", 1000, "fp")
        a.add("script.rpyc", b"script")
        a.finish()
        status, output = self.setup()
        self.assertEqual(status, 0, output)
        self.assertEqual(self.archive(), {"script.rpyc": b"script"})

    def test_damaged_image_is_kept(self):
        image = support.png(8, 8, lambda x, y: (x, y, 0, 255))[:60]
        self.game(image)
        status, output = self.setup()
        self.assertEqual(status, 0, output)
        self.assertIn("images/a.png", output)
        self.assertIn("could not be converted", output)
        self.assertEqual(self.archive()["images/a.png"], image)

    def test_quitting_the_patcher_stops_the_setup(self):
        self.write("profile.json", b'{ "defaults": { "min_pixels": 0, "quality": 100 } }')
        image = support.png(512, 512, lambda x, y: (x * y % 256, (x ^ y) % 256, y % 256, 255))
        names = ["images/%d.png" % i for i in range(100)]
        self.write("gamefiles/game/audio/a.ogg", b"sound")
        for name in names:
            self.write("gamefiles/game/" + name, image)
        self.write("gamefiles/game/script.rpyc", b"script")

        def block_signals():
            signal.pthread_sigmask(signal.SIG_BLOCK, signal.valid_signals())

        with subprocess.Popen(
            [os.path.join(self.port, "portmaster", "setup")], stdout=subprocess.PIPE, preexec_fn=block_signals
        ) as p:
            p.stdout.readline()
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse(self.exists("game/.converted"))

        status, output = self.setup()
        self.assertEqual(status, 0, output)
        self.assertEqual(sorted(self.archive()), sorted(names + ["script.rpyc"]))

    def test_no_game_files(self):
        os.mkdir(os.path.join(self.port, "gamefiles"))
        self.assertIn("No game files found", self.setup()[1])

    def test_missing_folder(self):
        self.write("gamefiles/script.rpyc", b"script")
        self.assertIn("No audio folder found in testgame/gamefiles.", self.setup()[1])

    def test_not_enough_space(self):
        self.game(b"damaged")
        self.write("setup.conf", b"FREE_MB=999999999\n")
        self.assertIn("MB of free space", self.setup()[1])

    def test_converter_error(self):
        self.game(b"damaged")
        self.write("profile.json", b'{ "defaults": { "blocks": 1 } }')
        self.assertIn("The conversion stopped", self.setup()[1])


if __name__ == "__main__":
    unittest.main()
