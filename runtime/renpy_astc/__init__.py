"""
ASTC textures for Ren'Py. `container` and `codec` work without the engine; `engine` needs it.
"""

__version__ = "0.1.0"


def install():
    from renpy_astc import engine
    engine.install()
