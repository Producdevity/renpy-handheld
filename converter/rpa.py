"""
Reads RPA-2.0 and RPA-3.0 archives and writes RPA-3.0 archives that can be resumed.
"""

import codecs
import io
import json
import os
import pickle
import zlib

KEY = 0x42424242
HEADER_SIZE = 40


class Entry(object):
    __slots__ = ("path", "offset", "length", "prefix")

    def __init__(self, path, offset, length, prefix=b""):
        self.path = path
        self.offset = offset
        self.length = length
        self.prefix = prefix

    @property
    def size(self):
        return len(self.prefix) + self.length

    def read(self):
        with open(self.path, "rb") as f:
            f.seek(self.offset)
            return self.prefix + f.read(self.length)


class _IndexUnpickler(pickle.Unpickler):
    """An index only holds builtin containers. Protocol 2 spells bytes with these globals."""

    ALLOWED = {("__builtin__", "bytes"): bytes, ("_codecs", "encode"): codecs.encode}

    def find_class(self, module, name):
        if (module, name) in self.ALLOWED:
            return self.ALLOWED[module, name]
        raise pickle.UnpicklingError("The archive index refers to %s.%s." % (module, name))


def read_index(path):
    """Returns a dictionary of name -> Entry."""

    with open(path, "rb") as f:
        fields = f.readline(64).split()

        if fields[:1] == [b"RPA-3.0"]:
            offset, key = int(fields[1], 16), int(fields[2], 16)
        elif fields[:1] == [b"RPA-2.0"]:
            offset, key = int(fields[1], 16), 0
        else:
            raise ValueError("%s is not a supported RPA archive." % path)

        f.seek(offset)
        index = _IndexUnpickler(io.BytesIO(zlib.decompress(f.read())), encoding="bytes").load()

    rv = {}

    for name, segments in index.items():
        if isinstance(name, bytes):
            name = name.decode("utf-8")
        if len(segments) != 1:
            raise ValueError("%s: %s has more than one segment." % (path, name))

        segment = segments[0]
        prefix = segment[2] if len(segment) > 2 else b""
        if not isinstance(prefix, bytes):
            prefix = prefix.encode("latin-1")

        rv[name] = Entry(path, segment[0] ^ key, (segment[1] ^ key) - len(prefix), prefix)

    return rv


class ArchiveSet(object):
    """
    Writes files into <name>-00.rpa, <name>-01.rpa and so on, none larger than `limit` bytes.

    A journal next to the archives records what has reached the disk, so an interrupted
    conversion continues from the last checkpoint.
    """

    CHECKPOINT = 64 * 1024 * 1024

    def __init__(self, directory, name, limit, fingerprint):
        self.directory = directory
        self.name = name
        self.limit = limit
        self.journal_path = os.path.join(directory, name + ".journal")

        self.archives = [{}]
        self.position = HEADER_SIZE
        self.pending = []
        self.pending_bytes = 0

        os.makedirs(directory, exist_ok=True)

        if not self._resume(fingerprint):
            self.discard()
            self.archives = [{}]
            self.position = HEADER_SIZE
            with open(self.journal_path, "w") as f:
                f.write(json.dumps({"fingerprint": fingerprint}) + "\n")

        self.file = None
        self._open()

    def _part(self, number):
        return os.path.join(self.directory, "%s-%02d.part" % (self.name, number))

    def _final(self, number):
        return os.path.join(self.directory, "%s-%02d.rpa" % (self.name, number))

    def discard(self):
        for i in os.listdir(self.directory):
            stem, ext = os.path.splitext(i)
            if i == self.name + ".journal" or (
                ext in (".part", ".rpa") and stem[:-3] == self.name and stem[-3] == "-" and stem[-2:].isdigit()
            ):
                os.unlink(os.path.join(self.directory, i))

    def _resume(self, fingerprint):
        try:
            with open(self.journal_path) as f:
                lines = f.read().split("\n")
            if json.loads(lines[0])["fingerprint"] != fingerprint:
                return False
        except (OSError, ValueError, KeyError):
            return False

        # A line without a newline was being written when the conversion stopped.
        for line in lines[1:-1]:
            try:
                number, name, offset, length = json.loads(line)
            except ValueError:
                break
            while len(self.archives) <= number:
                self.archives.append({})
                self.position = HEADER_SIZE
            self.archives[number][name] = (offset, length)
            self.position = offset + length

        for number in range(len(self.archives)):
            if not (os.path.exists(self._part(number)) or os.path.exists(self._final(number))):
                return number == 0 and not self.archives[0]

        last = len(self.archives) - 1
        if os.path.exists(self._final(last)):
            os.replace(self._final(last), self._part(last))

        return os.path.getsize(self._part(last)) >= self.position or not self.archives[last]

    def _open(self):
        path = self._part(len(self.archives) - 1)
        self.file = open(path, "r+b" if os.path.exists(path) else "w+b")
        self.file.seek(0)
        self.file.write(b" " * HEADER_SIZE)
        self.file.seek(self.position)
        self.file.truncate()

    def names(self):
        rv = set()
        for i in self.archives:
            rv.update(i)
        return rv

    def add(self, name, data):
        if self.archives[-1] and self.position + len(data) > self.limit:
            self.checkpoint()
            self._finish_archive()
            self.archives.append({})
            self.position = HEADER_SIZE
            self._open()

        self.file.write(data)
        self.archives[-1][name] = (self.position, len(data))
        self.pending.append((len(self.archives) - 1, name, self.position, len(data)))
        self.position += len(data)
        self.pending_bytes += len(data)

        if self.pending_bytes >= self.CHECKPOINT:
            self.checkpoint()

    def checkpoint(self):
        if not self.pending:
            return

        self.file.flush()
        os.fsync(self.file.fileno())

        with open(self.journal_path, "a") as f:
            for i in self.pending:
                f.write(json.dumps(i) + "\n")
            f.flush()
            os.fsync(f.fileno())

        self.pending = []
        self.pending_bytes = 0

    def _finish_archive(self):
        number = len(self.archives) - 1
        index = {name: [(offset ^ KEY, length ^ KEY)] for name, (offset, length) in self.archives[number].items()}

        self.file.write(zlib.compress(pickle.dumps(index, 2)))
        self.file.seek(0)
        self.file.write(b"RPA-3.0 %016x %08x\n" % (self.position, KEY))
        self.file.flush()
        os.fsync(self.file.fileno())
        self.file.close()
        os.replace(self._part(number), self._final(number))

    def suspend(self):
        self.checkpoint()
        self.file.close()

    def finish(self):
        self.checkpoint()

        if self.archives[-1]:
            self._finish_archive()
        else:
            self.file.close()
            os.unlink(self._part(len(self.archives) - 1))

        os.unlink(self.journal_path)
