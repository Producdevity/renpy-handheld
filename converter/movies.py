"""
Re-encodes movies at a lower resolution with ffmpeg.

The engine shows a movie at the size of its frames, so a file <movie>.size next to a smaller
movie tells the runtime the original size.
"""

import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

SIZE_SUFFIX = ".size"

BITS_PER_PIXEL = 0.15


class MovieError(Exception):
    pass


def find_ffmpeg(path):
    rv = shutil.which(path)
    if rv is None:
        raise MovieError("%s was not found, and the profile converts movies." % path)
    return rv


def probe(ffmpeg, path):
    """Returns the width, height and frame rate of a movie. Needs no ffprobe."""

    text = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", path], stdin=subprocess.DEVNULL, stderr=subprocess.PIPE
    ).stderr.decode("utf-8", "replace")
    size = re.search(r"Video: .*?[ ,](\d{2,5})x(\d{2,5})\b", text)
    rate = re.search(r"([\d.]+) fps", text)

    if not size:
        raise MovieError("there is no video in this file")

    return int(size.group(1)), int(size.group(2)), float(rate.group(1)) if rate else 30.0


def scaled(width, height, scale):
    """A movie with a side-by-side mask is cut in half, and both halves need an even width."""

    return max(int(width * scale / 4 + 0.5), 1) * 4, max(int(height * scale / 2 + 0.5), 1) * 2


def convert(ffmpeg, entry, scale, directory):
    """Returns the movie and its original size."""

    with tempfile.TemporaryDirectory(dir=directory, prefix="movie-") as work:
        source = os.path.join(work, "source")
        result = os.path.join(work, "result")

        with open(source, "wb") as f:
            f.write(entry.read())

        width, height, rate = probe(ffmpeg, source)
        w, h = scaled(width, height, scale)

        # Averaging whole pixels keeps the mask from bleeding into the picture next to it.
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-threads",
            "1",
            "-i",
            source,
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-c:a",
            "copy",
            "-vf",
            "scale=%d:%d:flags=area" % (w, h),
            "-c:v",
            "libvpx",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
            "-threads",
            "1",
            "-crf",
            "12",
            "-b:v",
            str(int(w * h * rate * BITS_PER_PIXEL)),
            "-f",
            "webm",
            result,
        ]
        process = subprocess.run(command, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE)

        if process.returncode:
            raise MovieError(process.stderr.decode("utf-8", "replace").strip().split("\n")[-1])

        with open(result, "rb") as f:
            return f.read(), (width, height)


def convert_all(ffmpeg, jobs, threads, directory):
    """Yields (job, data, size, error) in completion order, the longest movies first."""

    jobs = sorted(jobs, key=lambda i: -i[1].length)

    with ThreadPoolExecutor(threads) as pool:
        futures = {
            pool.submit(convert, ffmpeg, entry, s["scale"], directory): (name, entry, s) for name, entry, s in jobs
        }

        try:
            for i in as_completed(futures):
                try:
                    data, size = i.result()
                    yield futures[i], data, size, None
                except MovieError as e:
                    yield futures[i], None, None, e
        except BaseException:
            for i in futures:
                i.cancel()
            raise
