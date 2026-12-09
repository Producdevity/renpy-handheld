import os
import pickle
import tempfile
import unittest
import zlib

import support # noqa: F401
import rpa


class ArchiveTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def contents(self):
        rv = { }
        for i in sorted(os.listdir(self.dir)):
            self.assertTrue(i.endswith(".rpa"), i)
            rv.update((k, v.read()) for k, v in rpa.read_index(os.path.join(self.dir, i)).items())
        return rv

    def test_split_and_round_trip(self):
        files = { "f%d" % i : bytes([ i ]) * 300 for i in range(10) }
        a = rpa.ArchiveSet(self.dir, "x", 1000, "fp")
        for k, v in files.items():
            a.add(k, v)
        a.finish()
        self.assertEqual(len(os.listdir(self.dir)), 4)
        self.assertEqual(self.contents(), files)

    def test_resume_drops_what_was_not_checkpointed(self):
        a = rpa.ArchiveSet(self.dir, "x", 1000, "fp")
        for i in range(5):
            a.add("f%d" % i, bytes([ i ]) * 300)
        a.checkpoint()
        a.add("lost", b"lost" * 10)
        a.file.flush()

        b = rpa.ArchiveSet(self.dir, "x", 1000, "fp")
        self.assertEqual(b.names(), { "f%d" % i for i in range(5) })
        b.add("f5", b"\5" * 300)
        b.finish()
        self.assertEqual(self.contents(), { "f%d" % i : bytes([ i ]) * 300 for i in range(6) })

    def test_resume_at_every_step(self):
        files = { "f%d" % i : bytes([ i ]) * 300 for i in range(10) }
        for k, v in files.items():
            a = rpa.ArchiveSet(self.dir, "x", 1000, "fp")
            self.assertNotIn(k, a.names())
            a.add(k, v)
            a.suspend()
        rpa.ArchiveSet(self.dir, "x", 1000, "fp").finish()
        self.assertEqual(self.contents(), files)

    def test_torn_journal_line(self):
        a = rpa.ArchiveSet(self.dir, "x", 1000, "fp")
        a.add("f0", b"0" * 100)
        a.suspend()
        with open(a.journal_path, "a") as f:
            f.write('[0, "f1", 1')
        b = rpa.ArchiveSet(self.dir, "x", 1000, "fp")
        self.assertEqual(b.names(), { "f0" })
        b.suspend()

    def test_other_settings_start_again(self):
        a = rpa.ArchiveSet(self.dir, "x", 1000, "fp")
        a.add("f0", b"0" * 100)
        a.suspend()
        b = rpa.ArchiveSet(self.dir, "x", 1000, "other")
        self.assertEqual(b.names(), set())
        b.suspend()

    def test_unrelated_files_survive(self):
        support.write(os.path.join(self.dir, "x-extra.rpa"), b"keep")
        rpa.ArchiveSet(self.dir, "x", 1000, "fp").finish()
        self.assertEqual(os.listdir(self.dir), [ "x-extra.rpa" ])

    def test_index_cannot_run_code(self):
        index = zlib.compress(pickle.dumps(os.getcwd))
        path = os.path.join(self.dir, "evil.rpa")
        support.write(path, b"RPA-3.0 %016x %08x\n" % (34, 0) + index)
        with self.assertRaises(pickle.UnpicklingError):
            rpa.read_index(path)


if __name__ == "__main__":
    unittest.main()
