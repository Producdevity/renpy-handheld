# The compiled part of PortMaster's Ren'Py 8.3.4 is from a later release and reads this setting, which
# its Python files do not have. True is what 8.3.4 does.
python early hide:

    if not hasattr(renpy.config, "mipmap"):
        renpy.config.mipmap = True

define config.gl_enable = True

# The engine's buffer for effects is 4096x4096 with depth and takes 128 MB. Effects are drawn at the scale
# of the screen, so a small screen needs only a small buffer.
init 1999 python hide:

    from renpy.display import get_info

    info = get_info()
    scale = min(1.0, 1.0 * info.current_w / config.screen_width, 1.0 * info.current_h / config.screen_height)

    for name in ("fbo_size", "max_texture_size"):
        if hasattr(renpy.config, name):
            setattr(renpy.config, name, tuple(int(i * scale) for i in getattr(renpy.config, name)))
