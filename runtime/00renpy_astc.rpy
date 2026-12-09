# Starts renpy-astc. Place this folder in the game directory.
python early hide:
    import os
    import sys

    _path = os.path.join(renpy.config.gamedir, "renpy-astc")
    if _path not in sys.path:
        sys.path.insert(0, _path)

    import renpy_astc
    renpy_astc.install()
