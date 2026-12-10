# PortMaster's runtime for Ren'Py 8.3.4 has the GPU renderer turned off. With it on, the engine stops:
# its compiled part reads a setting of a later release that its Python files do not have. True is what
# 8.3.4 does.
python early hide:

    if not hasattr(renpy.config, "mipmap"):
        renpy.config.mipmap = True

define config.gl_enable = True

# The engine draws effects in a buffer of 4096x4096 with depth, which takes 128 MB on every screen. Effects
# are drawn at the scale of the screen, so a smaller buffer keeps the same detail on a smaller screen. The
# engine itself never makes it smaller than the game or the screen.
init 1999 python hide:

    from renpy.display import get_info

    info = get_info()
    scale = min(1.0, 1.0 * info.current_w / config.screen_width, 1.0 * info.current_h / config.screen_height)

    for name in ("fbo_size", "max_texture_size"):
        if hasattr(renpy.config, name):
            setattr(renpy.config, name, tuple(int(i * scale) for i in getattr(renpy.config, name)))
