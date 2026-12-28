import os
import subprocess
import tempfile
import unittest

import support

SCRIPT = """
mount() { echo "mount $*" >> "$GAMEDIR/calls"; mkdir -p "$renpydir/game"; }
umount() { echo "umount $*" >> "$GAMEDIR/calls"; }
pm_message() { echo "message $*"; }
sleep() { :; }
. "$ROOT/portmaster/renpy-functions"
"""


class LauncherTest(unittest.TestCase):
    """Runs portmaster/renpy-functions with stand-ins for mount and the game."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.port = os.path.join(self.tmp.name, "port")
        support.write(os.path.join(self.port, "calls"), b"")

    def program(self, path, text):
        path = os.path.join(self.tmp.name, path)
        support.write(path, b"#!/bin/bash\n" + text)
        os.chmod(path, 0o755)

    def run_script(self, text):
        env = dict(os.environ, ROOT=support.ROOT, GAMEDIR=self.port, controlfolder=self.tmp.name, ESUDO="")
        return subprocess.run(
            ["bash", "-c", SCRIPT + text],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )

    def calls(self):
        with open(os.path.join(self.port, "calls")) as f:
            return f.read().replace(self.tmp.name, "").splitlines()

    def test_mount(self):
        support.write(os.path.join(self.tmp.name, "libs", "renpy_8.1.3.squashfs"), b"")
        p = self.run_script("renpy_mount renpy_8.1.3; echo $PYTHONHOME")
        self.assertEqual(p.stdout.replace(self.tmp.name, ""), "/port/renpy/\n")
        self.assertEqual(
            self.calls(),
            [
                "umount /port/renpy/game",
                "umount /port/renpy",
                "mount /libs/renpy_8.1.3.squashfs /port/renpy",
                "mount --bind /port/game /port/renpy/game",
            ],
        )

    def test_missing_runtime_is_installed(self):
        self.program("harbourmaster", b'echo "harbourmaster $*"\n')
        p = self.run_script("renpy_mount renpy_8.1.3")
        self.assertIn("runtime_check renpy_8.1.3.squashfs", p.stdout)

    def test_old_portmaster(self):
        p = self.run_script("renpy_mount renpy_8.1.3; echo continued")
        self.assertEqual(p.returncode, 1)
        self.assertIn("requires the latest PortMaster", p.stdout)
        self.assertNotIn("continued", p.stdout)

    def test_status_85_starts_the_game_again(self):
        self.program(
            "port/renpy/startRENPY",
            b'echo run >> "$GAMEDIR/calls"\n[ "$(wc -l < "$GAMEDIR/calls")" -ge 3 ] && exit 7\nexit 85\n',
        )
        p = self.run_script("renpy_run; echo status $?")
        self.assertEqual(p.stdout, "status 7\n")
        self.assertEqual(self.calls(), ["run"] * 3)

    def test_freed_memory_is_returned(self):
        self.program(
            "port/renpy/startRENPY", b'echo "$MALLOC_MMAP_THRESHOLD_ $MALLOC_TRIM_THRESHOLD_ $MALLOC_ARENA_MAX"\n'
        )
        self.assertEqual(self.run_script("renpy_run").stdout, "262144 1048576 2\n")

    def test_library_folder_comes_last(self):
        self.program("port/renpy/startRENPY", b'echo "$LD_LIBRARY_PATH"\n')
        for before, after in (("unset LD_LIBRARY_PATH", ""), ("LD_LIBRARY_PATH=/firmware", "/firmware:")):
            out = self.run_script(before + "; renpy_run").stdout.replace(self.tmp.name, "")
            self.assertEqual(out, after + "/port/portmaster/libs.aarch64\n")


if __name__ == "__main__":
    unittest.main()
