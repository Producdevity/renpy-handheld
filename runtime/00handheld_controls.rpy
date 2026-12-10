# Games with motion controls compare events with this constant in console mode. Desktop builds of
# the engine do not have it. No event has a negative type.

python early hide:

    import pygame_sdl2

    if not hasattr(pygame_sdl2, "CONTROLLERSENSORUPDATE"):
        pygame_sdl2.CONTROLLERSENSORUPDATE = -1

# The firmware and overlays use the Menu button. Start opens the game menu.
init python hide:

    config.pad_bindings["pad_guide_press"] = [ ]
