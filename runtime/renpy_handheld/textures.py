"""
Uploads ASTC containers straight to the GPU.

install() wraps two engine entry points. im.Cache.get creates the cache entry for a converted
image without decoding it, and pgrender.load_image decodes a container wherever the engine needs
pixels. Every other image takes the stock path.
"""

import threading

import renpy

from renpy_handheld import codec, container, gpu
from renpy_handheld.patch import log, log_image, wrap

_draw = None
_blocks = frozenset()
_max_size = 0

# Files that are known to hold an ordinary image.
_ordinary = set()

_stock_get = None
_stock_load_image = None
_stock_image_size = None

stats = { "gpu" : 0, "gpu_bytes" : 0, "decoded" : 0 }


def _open(filename):
    if renpy.version_tuple >= (8, 1):
        return renpy.loader.load(filename, directory="images")
    return renpy.loader.load(filename)


def _capabilities_known():
    """
    Reads the GPU capabilities, again whenever the engine creates another renderer. Only the
    main thread owns the GL context, so other threads report False until it has been here.
    """

    global _draw, _blocks, _max_size

    draw = renpy.display.draw

    if draw is not _draw:
        if threading.current_thread() is not threading.main_thread():
            return False

        _blocks = frozenset()

        if gpu.module and hasattr(draw, "texture_loader"):
            _blocks = frozenset(gpu.module.supported_blocks())
            _max_size = gpu.module.max_texture_size()

        log("GPU formats:", " ".join("%dx%d" % b for b in sorted(_blocks)) or "none, decoding in software")
        _draw = draw

    return True


def supported(block, tiles):
    return (block in _blocks) and all(max(t.size) <= _max_size for t in tiles)


class CompressedCacheEntry(object):
    """
    Stands in for im.CacheEntry. size() is in pixels of four bytes, as the engine expects.
    """

    surf = None

    def __init__(self, what, c, texture, time):
        self.what = what
        self.width, self.height = c.size
        self.bounds = c.bounds
        self.texture = texture
        self.time = time
        self.pixels = max(c.data_size // 4, 1)

    def size(self):
        return self.pixels


def _make_texture(c):
    draw = renpy.display.draw
    _x, _y, w, h = c.bounds

    textures = [ gpu.module.CompressedTexture(t.rect[2:], draw, t.data, t.size, c.block, t.levels, t.uv) for t in c.tiles ]

    if len(textures) == 1:
        return textures[0]

    rv = renpy.display.render.Render(w, h)
    for t, texture in zip(c.tiles, textures):
        rv.blit(texture, t.rect[:2])
    return rv


def _load_entry(cache, image):
    filename = image.filename

    if filename in _ordinary:
        return None

    with _open(filename) as f:
        if not container.is_container(f):
            _ordinary.add(filename)
            return None
        data = f.read()

    c = container.parse(data)

    if not supported(c.block, c.tiles):
        return None

    # The image was cropped when it was converted. Honour a request for its full area.
    optimize = renpy.config.optimize_texture_bounds and image.optimize_bounds
    if not optimize and c.bounds != (0, 0) + c.size:
        return None

    entry = CompressedCacheEntry(image, c, _make_texture(c), cache.time)

    stats["gpu"] += 1
    stats["gpu_bytes"] += c.data_size
    log_image("gpu", filename, c.size, c.bounds, "%dx%d" % c.block, c.data_size)

    return entry


def _store_entry(cache, entry):
    with cache.lock:
        old = cache.cache.get(entry.what, None)
        cache.cache[entry.what] = entry

        # Ren'Py 8.2 and later keep a running total.
        if hasattr(cache, "cache_size"):
            cache.cache_size += entry.size() - (old.size() if old is not None else 0)


def _load_alone(cache, image):
    """
    Loads an ordinary image as a prediction, because Ren'Py 8.1 and later otherwise upload every
    texture that is waiting, with all that the preload thread has ready, before the frame is drawn.
    """

    try:
        _stock_get(cache, image, predict=True, texture=True)
    except Exception:
        # The stock path loads it again and reports the error.
        pass


def _cache_get(self, image, predict=False, texture=False, render=False):
    if (texture or render) and type(image) is renpy.display.im.Image and image.cache and renpy.display.draw:
        if not _capabilities_known():
            # Prediction only: the image is loaded when it is needed.
            return None

        entry = self.cache.get(image, None)

        if entry is None or (entry.texture is None and entry.surf is None):
            try:
                entry = _load_entry(self, image)
            except Exception as e:
                # The stock path reports missing and damaged files in the engine's own way.
                entry = None
                log_image("falling back for", image.filename, repr(e))

            if entry is not None:
                _store_entry(self, entry)
            elif not predict and threading.current_thread() is threading.main_thread():
                _load_alone(self, image)

    return _stock_get(self, image, predict=predict, texture=texture, render=render)


def _load_image(f, filename, *args, **kwargs):
    if not container.is_container(f):
        return _stock_load_image(f, filename, *args, **kwargs)

    stats["decoded"] += 1
    log_image("decoded", filename)

    return codec.decode_surface(container.parse(f.read()))


def _image_size(im):
    im = renpy.easy.displayable(im)

    if type(im) is renpy.display.im.Image:
        renpy.loader.index_archives()
        with _open(im.filename) as f:
            head = f.read(container.HEADER.size)
        if head.startswith(container.MAGIC):
            return container.read_size(head)

    return _stock_image_size(im)


def install():
    global _stock_get, _stock_load_image, _stock_image_size

    _stock_get = wrap(renpy.display.im.Cache, [ "get" ], _cache_get)
    _stock_load_image = wrap(renpy.display.pgrender, [ "load_image", "load_image_unscaled" ], _load_image)
    _stock_image_size = wrap(renpy.exports, [ "image_size" ], _image_size)
