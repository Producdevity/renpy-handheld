"""
Loads converted images and movies in Ren'Py. `container` and `codec` work without the engine; the
other modules need it.

Environment: RENPY_HANDHELD_GPU=0 leaves the GPU module out, so images are decoded in software and
movies are uploaded by the engine. RENPY_HANDHELD_LOG=1 logs each image.
"""

__version__ = "0.1.0"


def install():
    from renpy_handheld import audio, gpu, movies, prediction, textures

    if gpu.module is None:
        gpu.load()

    textures.install()
    movies.install()
    audio.install()
    prediction.install()
