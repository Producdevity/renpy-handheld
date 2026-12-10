"""
Keeps drawing while a movie starts. In Ren'Py 8.0 and 8.1 the audio thread holds its lock until the
movie's first frame is decoded, and drawing waits for that lock to ask what is playing.
"""

import renpy
import renpy.audio.renpysound as renpysound

from renpy_handheld.patch import wrap

_stock_get_playing = None
_stock_unpause_all_at_start = None

_starting = False


def _unpause_all_at_start():
    global _starting

    _starting = True
    try:
        _stock_unpause_all_at_start()
    finally:
        _starting = False


def _get_playing(self):
    lock = renpy.audio.audio.lock

    while not lock.acquire(timeout=.001):
        if _starting:
            return _get_playing_unlocked(self)

    try:
        return _stock_get_playing(self)
    finally:
        lock.release()


# Safe while a movie starts: the audio thread only waits, and all others need its lock for changes.
def _get_playing_unlocked(self):
    playing = renpysound.playing_name(self.number) if self._number is not None else None
    waiting = [ i.filename for i in self.queue[:1] ] + self.loop[:1]
    return playing or (waiting[0] if waiting else None)


def install():
    global _stock_get_playing, _stock_unpause_all_at_start

    if not hasattr(renpysound, "unpause_all_at_start"):
        return

    _stock_unpause_all_at_start = wrap(renpysound, [ "unpause_all_at_start" ], _unpause_all_at_start)
    _stock_get_playing = wrap(renpy.audio.audio.Channel, [ "get_playing" ], _get_playing)
