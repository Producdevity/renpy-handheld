python early hide:

    import os
    import sys

    path = os.path.join(renpy.config.gamedir, "renpy-handheld")
    if path not in sys.path:
        sys.path.insert(0, path)

    import renpy_handheld
    renpy_handheld.install()
