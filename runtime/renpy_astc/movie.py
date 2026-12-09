"""
Shows movies that were converted to a lower resolution at their original size.
"""

import renpy

_stock_get_movie_texture = None

# Maps a movie's filename to its original size, or None for an ordinary movie.
_sizes = { }


def original_size(filename):
    filename = filename.rpartition(">")[2] if filename.startswith("<") else filename

    if filename not in _sizes:
        size = None
        if renpy.loader.loadable(filename + ".size"):
            with renpy.loader.load(filename + ".size") as f:
                size = tuple(int(i) for i in f.read().split())
        _sizes[filename] = size

    return _sizes[filename]


def _get_movie_texture(channel, mask_channel=None, side_mask=False, *args, **kwargs):
    tex, new = _stock_get_movie_texture(channel, mask_channel, side_mask, *args, **kwargs)
    filename = renpy.audio.music.get_playing(channel)

    if tex is None or not filename:
        return tex, new

    size = original_size(filename)
    if size is None:
        return tex, new

    width, height = size
    if side_mask:
        width //= 2

    w, h = tex.get_size()
    if (w, h) == (width, height):
        return tex, new

    rv = renpy.display.render.Render(width, height)
    rv.forward = renpy.display.matrix.Matrix2D(1.0 * w / width, 0.0, 0.0, 1.0 * h / height)
    rv.reverse = renpy.display.matrix.Matrix2D(1.0 * width / w, 0.0, 0.0, 1.0 * height / h)
    rv.blit(tex, (0, 0))
    return rv, new


def install(wrap):
    global _stock_get_movie_texture
    _sizes.clear()
    _stock_get_movie_texture = wrap(renpy.display.video, [ "get_movie_texture" ], _get_movie_texture)
