# GPU side of renpy-astc: a GLTexture whose pixels are ASTC blocks.
# Built once per Ren'Py release, because it extends the engine's extension types.

from renpy.uguu.gl cimport *
from renpy.gl2.gl2draw cimport GL2Draw
from renpy.gl2.gl2mesh2 cimport Mesh2
from renpy.gl2.gl2texture cimport GLTexture, TextureLoader

import renpy

cdef GLenum NUM_COMPRESSED_TEXTURE_FORMATS = 0x86A2
cdef GLenum COMPRESSED_TEXTURE_FORMATS = 0x86A3
cdef GLenum TEXTURE_MAX_ANISOTROPY = 0x84FE

# GL_COMPRESSED_RGBA_ASTC_*_KHR values are consecutive in this order.
cdef GLenum ASTC_BASE = 0x93B0
BLOCKS = (
    (4, 4), (5, 4), (5, 5), (6, 5), (6, 6), (8, 5), (8, 6), (8, 8),
    (10, 5), (10, 6), (10, 8), (10, 10), (12, 10), (12, 12))


def supported_blocks():
    """Returns the ASTC LDR block sizes the current context can sample."""

    cdef GLint formats[512]
    cdef GLint count = 0
    cdef int i
    cdef const char *extensions

    glGetIntegerv(NUM_COMPRESSED_TEXTURE_FORMATS, &count)
    if 0 < count <= 512:
        glGetIntegerv(COMPRESSED_TEXTURE_FORMATS, formats)
        found = { formats[i] for i in range(count) }
        rv = { b for n, b in enumerate(BLOCKS) if (ASTC_BASE + n) in found }
        if rv:
            return rv

    extensions = <const char *> glGetString(GL_EXTENSIONS)
    if extensions != NULL and b"GL_KHR_texture_compression_astc_ldr" in (<bytes> extensions).split():
        return set(BLOCKS)

    while glGetError():
        pass

    return set()


def max_texture_size():
    cdef GLint size = 0
    glGetIntegerv(GL_MAX_TEXTURE_SIZE, &size)
    return size


cdef class CompressedGLTexture(GLTexture):

    cdef object blocks
    cdef GLenum internal_format
    cdef int block_width
    cdef int block_height
    cdef int levels
    cdef int accounted

    def __init__(self, size, GL2Draw draw, blocks, texture_size, block, int levels, uv):
        """
        `size` is the logical size, `texture_size` the size of level 0 in texels, `blocks` a
        bytes-like object with every level in order, and `uv` the texture rectangle that covers
        `size`.
        """

        cdef TextureLoader loader = draw.texture_loader

        # Ren'Py 8.0 counts uncompressed bytes here.
        total = loader.total_texture_size
        GLTexture.__init__(self, size, loader)
        loader.total_texture_size = total

        self.blocks = blocks
        self.internal_format = ASTC_BASE + BLOCKS.index(block)
        self.block_width, self.block_height = block
        self.texture_width, self.texture_height = texture_size
        self.levels = levels
        self.accounted = 0
        self.properties = { "mipmap" : levels > 1 }

        u0, v0, u1, v1 = uv
        self.mesh = Mesh2.texture_rectangle(0.0, 0.0, size[0], size[1], u0, v0, u1, v1)

        loader.texture_load_queue.add(self)

    def load_gltexture(self):

        cdef GLuint tex
        cdef GLenum error
        cdef const unsigned char[::1] data
        cdef int level, length, last
        cdef int w = self.texture_width
        cdef int h = self.texture_height
        cdef Py_ssize_t offset = 0
        cdef TextureLoader loader = self.loader

        if self.loaded:
            return

        data = self.blocks

        while glGetError():
            pass

        glGenTextures(1, &tex)
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, tex)

        last = min(self.levels - 1, renpy.config.max_mipmap_level)

        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, last)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_NEAREST if last else GL_LINEAR)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)

        if (not loader.draw.gles) and loader.max_anisotropy > 1.0:
            glTexParameterf(GL_TEXTURE_2D, TEXTURE_MAX_ANISOTROPY, loader.max_anisotropy)

        for level in range(last + 1):
            length = ((w + self.block_width - 1) // self.block_width) * ((h + self.block_height - 1) // self.block_height) * 16

            if offset + length > data.shape[0]:
                glDeleteTextures(1, &tex)
                raise ValueError("ASTC data is truncated at mipmap level %d." % level)

            glCompressedTexImage2D(GL_TEXTURE_2D, level, self.internal_format, w, h, 0, length, &data[offset])

            offset += length
            w = max(w >> 1, 1)
            h = max(h >> 1, 1)

        error = glGetError()
        if error:
            glDeleteTextures(1, &tex)
            raise RuntimeError("glCompressedTexImage2D failed with error 0x%x." % error)

        self.accounted = offset
        loader.total_texture_size += self.accounted
        loader.allocated.add(tex)

        self.number = tex
        self.loaded = True
        self.blocks = None

    def release(self):
        cdef TextureLoader loader = self.loader

        if self.loaded:
            loader.free_list.append(self.number)
            loader.total_texture_size -= self.accounted


class CompressedTexture(CompressedGLTexture):
    """
    A Python class, because extension types do not run __del__.
    """

    def __del__(self):
        try:
            self.release()
        except (TypeError, AttributeError):
            pass
