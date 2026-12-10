# PortMaster's runtime for Ren'Py 8.3.4 has the GPU renderer turned off. With it on, the engine stops:
# its compiled part reads a setting of a later release that its Python files do not have. True is what
# 8.3.4 does.
python early hide:

    if not hasattr(renpy.config, "mipmap"):
        renpy.config.mipmap = True

define config.gl_enable = True
