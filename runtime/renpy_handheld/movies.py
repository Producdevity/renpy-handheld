"""
Shows movies that were converted to a lower resolution at their original size, uploads the frames
of every movie with less work, and keeps drawing until a movie has its first frame.
"""

import renpy

from renpy_handheld import gpu
from renpy_handheld.patch import wrap

_stock_get_movie_texture = None

# None for an ordinary movie.
_original_sizes = {}


def original_size(filename):
    filename = filename.rpartition(">")[2] if filename.startswith("<") else filename

    if filename not in _original_sizes:
        size = None
        if renpy.loader.loadable(filename + ".size"):
            with renpy.loader.load(filename + ".size") as f:
                size = tuple(int(i) for i in f.read().split())
        _original_sizes[filename] = size

    return _original_sizes[filename]


def _read_frame(channel, side_mask):
    """
    The stock function without a mask channel and mipmaps.
    """

    surf = renpy.audio.music.get_channel(channel).read_video()
    if surf is None:
        return renpy.display.video.texture.get(channel, None), False

    tex = gpu.module.MovieTexture(surf, renpy.display.draw, side_mask)
    renpy.display.video.texture[channel] = tex
    return tex, True


def _has_frame(channel, mask_channel):
    return all(renpy.audio.music.get_channel(i).video_ready() for i in (channel, mask_channel) if i)


def _get_movie_texture(channel, mask_channel=None, side_mask=False, mipmap=None):
    filename = renpy.audio.music.get_playing(channel)
    if not filename:
        return None, False

    if mipmap is None:
        mipmap = renpy.config.mipmap_movies

    # Reading a frame waits until the movie has started.
    if not _has_frame(channel, mask_channel):
        tex, new = renpy.display.video.texture.get(channel, None), False
    elif (
        gpu.module and (side_mask or not mask_channel) and not mipmap and hasattr(renpy.display.draw, "texture_loader")
    ):
        tex, new = _read_frame(channel, side_mask)
    else:
        tex, new = _stock_get_movie_texture(channel, mask_channel, side_mask, mipmap)

    if tex is None:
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


def install():
    global _stock_get_movie_texture
    _original_sizes.clear()
    _stock_get_movie_texture = wrap(renpy.display.video, ["get_movie_texture"], _get_movie_texture)
