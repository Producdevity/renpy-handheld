"""
Shows movies that were converted to a lower resolution at their original size, and uploads the
frames of every movie with less work.
"""

import renpy

_stock_get_movie_texture = None

# The GPU module, or None to leave uploads to the engine.
native = None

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


def _read_frame(channel, side_mask):
    """
    The stock function without a mask channel and mipmaps.
    """

    if not renpy.audio.music.get_playing(channel):
        return None, False

    surf = renpy.audio.music.get_channel(channel).read_video()
    if surf is None:
        return renpy.display.video.texture.get(channel, None), False

    tex = native.MovieTexture(surf, renpy.display.draw, side_mask)
    renpy.display.video.texture[channel] = tex
    return tex, True


def _get_movie_texture(channel, mask_channel=None, side_mask=False, mipmap=None):
    if mipmap is None:
        mipmap = renpy.config.mipmap_movies

    if native and (side_mask or not mask_channel) and not mipmap and hasattr(renpy.display.draw, "texture_loader"):
        tex, new = _read_frame(channel, side_mask)
    else:
        tex, new = _stock_get_movie_texture(channel, mask_channel, side_mask, mipmap)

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


def install(wrap, gpu_module):
    global _stock_get_movie_texture, native
    native = gpu_module
    _sizes.clear()
    _stock_get_movie_texture = wrap(renpy.display.video, [ "get_movie_texture" ], _get_movie_texture)
