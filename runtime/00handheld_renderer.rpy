# PortMaster's runtime for Ren'Py 8.3.4 turns the GPU renderer off, because its compiled part reads a
# setting of a later release that its Python files do not have. True is what 8.3.4 does.
python early hide:

    if not hasattr(renpy.config, "mipmap"):
        renpy.config.mipmap = True

define config.gl_enable = True
