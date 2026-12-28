"""
Software decoding, used when the GPU cannot sample ASTC or the engine needs an image's pixels.
"""

import ctypes
import os

_library = None


def library():
    global _library

    if _library is None:
        here = os.path.dirname(os.path.abspath(__file__))
        _library = ctypes.CDLL(os.environ.get("RENPY_HANDHELD_CODEC", os.path.join(here, "native", "librastcdec.so")))
        _library.rastc_decode.argtypes = [
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_void_p,
        ]
        _library.rastc_decode.restype = ctypes.c_int

    return _library


def decode_tile(c, tile):
    """Returns the largest mipmap level of a tile as straight-alpha RGBA bytes."""

    w, h = tile.size
    block_w, block_h = c.block
    length = -(-w // block_w) * -(-h // block_h) * 16

    if length > len(tile.data):
        raise ValueError("ASTC data is truncated.")

    pixels = ctypes.create_string_buffer(w * h * 4)
    error = library().rastc_decode(bytes(tile.data[:length]), length, block_w, block_h, w, h, pixels)

    if error:
        raise ValueError("ASTC decoding failed with error %d." % error)

    return pixels.raw


def _fill(surf, pixels):
    """Surface.from_data, which Ren'Py 8.0 does not have."""

    row = surf.get_width() * 4
    pitch = surf.get_pitch()

    for y in range(surf.get_height()):
        ctypes.memmove(surf._pixels_address + y * pitch, pixels[y * row : (y + 1) * row], row)


def decode_surface(c):
    """Returns a surface with the image's logical size."""

    import pygame_sdl2 as pygame

    rv = pygame.Surface(c.size, pygame.SRCALPHA, 32, (0x000000FF, 0x0000FF00, 0x00FF0000, 0xFF000000))

    for tile in c.tiles:
        surf = pygame.Surface(tile.size, pygame.SRCALPHA, 32, (0x000000FF, 0x0000FF00, 0x00FF0000, 0xFF000000))
        _fill(surf, decode_tile(c, tile))

        # The part of the texture that covers the tile, without its border.
        tw, th = tile.size
        u0, v0, u1, v1 = tile.uv
        x0, y0 = int(round(u0 * tw)), int(round(v0 * th))
        x1, y1 = int(round(u1 * tw)), int(round(v1 * th))
        surf = surf.subsurface((x0, y0, max(x1 - x0, 1), max(y1 - y0, 1)))

        x, y, w, h = tile.rect
        if surf.get_size() != (w, h):
            surf = pygame.transform.smoothscale(surf, (w, h))

        # Blitting onto transparent pixels copies colour and alpha unchanged.
        rv.blit(surf, (c.bounds[0] + x, c.bounds[1] + y))

    return rv
