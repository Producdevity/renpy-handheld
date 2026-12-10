# For each line of dialogue the engine looks for the part of its lists that did not change, item by
# item. Its own list class answers each lookup in Python, a plain list natively.

init 1998 python hide:

    import builtins
    import renpy.revertable
    from renpy_handheld.patch import wrap

    def compress(self, old, new):
        stock_compress(self, builtins.list(old), builtins.list(new))

    stock_compress = wrap(renpy.revertable.CompressedList, [ "__init__" ], compress)
