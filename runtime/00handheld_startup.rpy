# Keeps the garbage collector away from the loaded script. In a long game it has over a million
# objects that are never freed, and every full collection visits them all.

python early hide:

    import gc
    gc.disable()

init 1998 python hide:

    import gc
    gc.freeze()
    gc.enable()

    # The engine prepares the screens between this script and the first interaction.
    def freeze_screens():
        gc.freeze()
        renpy.config.start_interact_callbacks = [ i for i in renpy.config.start_interact_callbacks if i is not freeze_screens ]

    renpy.config.start_interact_callbacks.append(freeze_screens)

    # Every file access hands the interpreter lock to the background threads, and getting it back
    # takes up to this long. The default of 5 ms drops frames during autosaves and image loading.
    import sys
    sys.setswitchinterval(0.0005)
