# Shortens autosaves. The engine writes each save to two folders, and reads them again after each
# of the renames that make room for the new one.

init 1998 python hide:

    import os
    import renpy.savelocation

    def use_one_folder():
        locations = renpy.loadsave.location.locations
        if locations[0].active:
            del locations[1:]

    config.start_callbacks.append(use_one_folder)

    def cycle_saves(name, count):
        location = renpy.loadsave.location

        with renpy.savelocation.disk_lock:
            for folder in location.active_locations():
                for i in range(count - 1, 0, -1):
                    old = folder.filename(name + str(i))
                    if os.path.exists(old):
                        os.replace(old, folder.filename(name + str(i + 1)))

            location.scan()

    renpy.loadsave.cycle_saves = cycle_saves
