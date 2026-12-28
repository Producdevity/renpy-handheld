#!/usr/bin/env python3
"""
Converts the images of a Ren'Py game to ASTC, and its movies to a lower resolution, and packs
the result into new RPA archives.

Sources are .rpa files and game directories; when a name occurs twice the later source wins.
Archives inside a directory are skipped: name each one as a source.
Images keep their names, so game scripts do not change. Files that no rule drops are packed
unchanged. The conversion can be interrupted: running the same command again continues it.

A profile is a JSON file:

    { "defaults": { "block": "6x6" },
      "rules": [ { "match": ["gui/*"], "block": "4x4" },
                 { "match": ["*.psd"], "action": "drop" } ] }

Every rule whose pattern matches applies, in order. "*" also matches "/". Settings:

    action    "convert" images (default), "keep" the original file, "drop" it, or "movie" to
              re-encode a movie as VP8 at its "scale", which needs ffmpeg with libvpx
    block     ASTC block size, 4x4 to 12x12
    quality   "fastest", "fast", "medium", "thorough" or a number from 0 to 100
    scale     texture size relative to the image; the image keeps its logical size
    mipmaps   store mipmaps
    bounds    "crop" to the visible area like Ren'Py does, or "full" for images that the
              game loads with optimize_bounds=False

Exit status: 0 if everything was converted, 3 if the archives are complete but contain the
original of files that could not be converted, 130 if interrupted, anything else on an error.
"""

import argparse
import fnmatch
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import movies  # noqa: E402
import rpa  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

IMAGES = (".png", ".jpg", ".jpeg", ".webp")
QUALITY = {"fastest": 0, "fast": 10, "medium": 60, "thorough": 98}
BLOCKS = ("4x4", "5x4", "5x5", "6x5", "6x6", "8x5", "8x6", "8x8", "10x5", "10x6", "10x8", "10x10", "12x10", "12x12")

DEFAULTS = {
    "action": "convert",
    "block": "6x6",
    "quality": "fast",
    "scale": 1.0,
    "mipmaps": True,
    "bounds": "crop",
    "margin": 8,
    "max_texture": 4096,
    "min_pixels": 4096,
}


# Results of rastc-encode.
ENCODED = 0
ENCODER_FAILED = 2

MARGIN_THAT_DISABLES_CROPPING = 1 << 20

EXIT_SOME_KEPT = 3


class ProfileError(Exception):
    pass


def check_settings(settings, where):
    for k in settings:
        if k not in DEFAULTS:
            raise ProfileError("%s: unknown setting %r." % (where, k))

    s = dict(DEFAULTS, **settings)

    if s["action"] not in ("convert", "keep", "drop", "movie"):
        raise ProfileError("%s: unknown action %r." % (where, s["action"]))
    if s["block"] not in BLOCKS:
        raise ProfileError("%s: unknown block size %r." % (where, s["block"]))
    if s["bounds"] not in ("crop", "full"):
        raise ProfileError("%s: unknown bounds %r." % (where, s["bounds"]))
    if not (
        QUALITY.get(s["quality"], s["quality"]) in QUALITY.values()
        or isinstance(s["quality"], (int, float))
        and 0 <= s["quality"] <= 100
    ):
        raise ProfileError("%s: unknown quality %r." % (where, s["quality"]))
    if not 0 < s["scale"] <= 1:
        raise ProfileError("%s: scale must be above 0 and at most 1." % where)


class Profile(object):
    def __init__(self, data):
        self.defaults = data.get("defaults", {})
        self.rules = []

        check_settings(self.defaults, "defaults")

        for n, rule in enumerate(data.get("rules", []), 1):
            rule = dict(rule)
            patterns = rule.pop("match")
            check_settings(rule, "rule %d" % n)
            match = re.compile("|".join(fnmatch.translate(p.lower()) for p in patterns)).match
            self.rules.append((match, rule))

    def settings(self, name):
        rv = dict(DEFAULTS, **self.defaults)
        for match, rule in self.rules:
            if match(name.lower()):
                rv.update(rule)
        if not name.lower().endswith(IMAGES) and rv["action"] == "convert":
            rv["action"] = "keep"
        return rv


def collect(sources):
    entries = {}

    for source in sources:
        if os.path.isdir(source):
            for root, dirs, files in os.walk(source):
                dirs.sort()
                for i in sorted(files):
                    if i.lower().endswith(".rpa"):
                        continue
                    path = os.path.join(root, i)
                    name = os.path.relpath(path, source).replace(os.sep, "/")
                    entries[name] = rpa.Entry(path, 0, os.path.getsize(path))
        else:
            entries.update(rpa.read_index(source))

    return entries


def oversample_divisor(name):
    """The bounds of image@2.png have to be even, as Ren'Py divides them by two."""

    for i in os.path.splitext(name)[0].partition("@")[2].split(","):
        try:
            return max(int(math.ceil(float(i))), 1)
        except ValueError:
            pass
    return 1


def job_line(number, entry, name, s):
    margin = s["margin"] if s["bounds"] == "crop" else MARGIN_THAT_DISABLES_CROPPING

    return "\t".join(
        str(i)
        for i in (
            number,
            entry.path,
            entry.offset,
            entry.length,
            s["block"],
            float(QUALITY.get(s["quality"], s["quality"])),
            s["scale"],
            int(s["mipmaps"]),
            margin,
            oversample_divisor(name),
            s["max_texture"],
            s["min_pixels"],
        )
    )


class Encoder(object):
    """Runs rastc-encode and yields (name, status, payload) in completion order."""

    def __init__(self, program, threads, jobs):
        self.jobs = jobs
        self.process = None
        if not jobs:
            return
        self.process = subprocess.Popen([program, str(threads)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.feeder = threading.Thread(target=self._feed, daemon=True)
        self.feeder.start()

    def _feed(self):
        try:
            with self.process.stdin as f:
                for n, (name, entry, settings) in enumerate(self.jobs):
                    f.write((job_line(n, entry, name, settings) + "\n").encode("utf-8"))
        except (BrokenPipeError, ValueError):
            pass

    def __iter__(self):
        if self.process is None:
            return
        out = self.process.stdout

        for _ in self.jobs:
            head = out.read(12)
            if len(head) != 12:
                raise RuntimeError("The encoder stopped with status %s." % self.process.wait())
            number, status, length = struct.unpack("<III", head)
            payload = out.read(length)
            if len(payload) != length:
                raise RuntimeError("The encoder stopped with status %s." % self.process.wait())
            yield self.jobs[number], status, payload

        self.process.wait()

    def stop(self):
        if self.process is not None:
            self.process.kill()
            self.process.wait()


def fingerprint(args, profile, entries):
    h = hashlib.sha256()
    h.update(json.dumps([profile, args.images_only, args.archive_size], sort_keys=True).encode())
    for name in sorted(entries):
        h.update(("%s\0%d\n" % (name, entries[name].size)).encode("utf-8"))
    return h.hexdigest()


def megabytes(n):
    return "%.1f MB" % (n / 1e6)


class Progress(object):
    """Prints how much is done: "text" for people, "lines" for another program, or "none"."""

    def __init__(self, style, total):
        self.style = style
        self.total = total
        self.done = 0
        self.start = self.last = time.time()

    def add(self, size):
        self.done += size
        now = time.time()

        if self.style == "none" or (now - self.last < 1 and self.done < self.total):
            return

        self.last = now

        if self.style == "lines":
            print(self.done, self.total, flush=True)
            return

        left = (now - self.start) / max(self.done, 1) * (self.total - self.done)
        print(
            "\r%5.1f%%  %s of %s, %d:%02d left   "
            % (
                100.0 * self.done / max(self.total, 1),
                megabytes(self.done),
                megabytes(self.total),
                left // 60,
                left % 60,
            ),
            end="",
            flush=True,
        )


class Plan(object):
    """Sorts files by what the profile says about them."""

    def __init__(self, profile, entries, finished, images_only):
        self.images = []
        self.movies = []
        self.keep = []
        self.dropped = 0

        for name in sorted(entries):
            entry = entries[name]
            settings = profile.settings(name)
            action = settings["action"]

            if action == "drop":
                self.dropped += 1
            elif name in finished:
                pass
            elif action == "movie":
                self.movies.append((name, entry, settings))
            elif action == "convert" and not entry.prefix:
                self.images.append((name, entry, settings))
            elif not images_only:
                self.keep.append((name, entry))

    def size(self):
        return sum(i[1].size for i in self.images + self.movies + self.keep)


class Conversion(object):
    """Writes the files of a plan to the new archives and counts the results."""

    def __init__(self, out, progress, images_only):
        self.out = out
        self.progress = progress
        self.images_only = images_only
        self.converted = self.kept = self.failed = 0
        self.before = self.after = 0

    def _converted(self, name, entry, payload):
        self.converted += 1
        self.before += entry.size
        self.after += len(payload)
        self.out.add(name, payload)

    def _keep(self, name, entry):
        if not self.images_only:
            self.out.add(name, entry.read())

    def _failed(self, name, entry, error):
        self.failed += 1
        print("\n%s: %s" % (name, error), file=sys.stderr)
        self._keep(name, entry)

    def run_images(self, encoder):
        for (name, entry, _settings), status, payload in encoder:
            if status == ENCODED:
                self._converted(name, entry, payload)
            elif status == ENCODER_FAILED:
                self._failed(name, entry, payload.decode("utf-8", "replace"))
            else:
                self.kept += 1
                self._keep(name, entry)
            self.progress.add(entry.size)

    def run_movies(self, results):
        for (name, entry, _settings), payload, size, error in results:
            if error is None:
                self.out.add(name + movies.SIZE_SUFFIX, b"%d %d" % size)
                self._converted(name, entry, payload)
            else:
                self._failed(name, entry, error)
            self.progress.add(entry.size)

    def run_kept(self, files):
        for name, entry in files:
            self.kept += 1
            self._keep(name, entry)
            self.progress.add(entry.size)


def parse_arguments():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sources", nargs="+", help=".rpa files and game directories")
    ap.add_argument("--output", required=True, help="directory for the new archives")
    ap.add_argument("--profile", help="JSON profile")
    ap.add_argument(
        "--repack", action="store_true", help="convert nothing, for example to split an archive for a FAT32 card"
    )
    ap.add_argument("--name", default="astc", help="archive name prefix (default: astc)")
    ap.add_argument(
        "--archive-size",
        type=int,
        default=2000,
        metavar="MB",
        help="largest archive (default: 2000, FAT32 allows 4095)",
    )
    ap.add_argument("--images-only", action="store_true", help="pack only the images that were converted")
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--encoder", default=os.environ.get("RASTC_ENCODE", os.path.join(HERE, "rastc-encode")))
    bundled = os.path.join(HERE, "ffmpeg")
    ap.add_argument("--ffmpeg", default=bundled if os.path.exists(bundled) else "ffmpeg", help="used for movies")
    ap.add_argument(
        "--progress",
        choices=("text", "lines", "none"),
        default="text",
        help="'lines' prints 'done total' pairs for another program",
    )
    args = ap.parse_args()

    if not 1 <= args.archive_size <= 4095:
        ap.error("--archive-size must be between 1 and 4095.")

    return args


def read_profile(args):
    if args.repack:
        return {"defaults": {"action": "keep"}}
    if not args.profile:
        return {}
    with open(args.profile) as f:
        return json.load(f)


def main():
    args = parse_arguments()
    data = read_profile(args)
    profile = Profile(data)

    entries = collect(args.sources)
    out = rpa.ArchiveSet(args.output, args.name, args.archive_size * 1000 * 1000, fingerprint(args, data, entries))
    finished = out.names()
    if finished:
        print("Continuing: %d files are already done." % len(finished))

    plan = Plan(profile, entries, finished, args.images_only)
    ffmpeg = movies.find_ffmpeg(args.ffmpeg) if plan.movies else None
    progress = Progress(args.progress, plan.size())
    conversion = Conversion(out, progress, args.images_only)
    encoder = Encoder(args.encoder, args.threads, plan.images)

    try:
        conversion.run_images(encoder)
        conversion.run_movies(movies.convert_all(ffmpeg, plan.movies, args.threads, args.output))
        conversion.run_kept(plan.keep)
    except BaseException:
        encoder.stop()
        out.suspend()
        raise

    out.finish()

    print(
        "\n%d converted (%s to %s), %d kept, %d dropped, %d failed, %.0f s"
        % (
            conversion.converted,
            megabytes(conversion.before),
            megabytes(conversion.after),
            conversion.kept,
            plan.dropped,
            conversion.failed,
            time.time() - progress.start,
        )
    )

    return EXIT_SOME_KEPT if conversion.failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nInterrupted. Run the same command to continue.", file=sys.stderr)
        sys.exit(130)
    except (ProfileError, movies.MovieError, ValueError, OSError, RuntimeError) as e:
        print("\nrastc-convert: %s" % e, file=sys.stderr)
        sys.exit(2)
