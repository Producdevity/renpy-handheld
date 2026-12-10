# Makes autosaves cheaper. The engine writes each save to several folders, and reads them again after
# each of the renames that make room for the new one. It also starts saving before it draws the
# choice it is about to show, so that both compete for the interpreter. A game that saves its
# persistent data meanwhile would stand still until the autosave is on the card.

init 1998 python hide:

    import os
    import threading
    import time
    import renpy.savelocation

    MultiLocation = renpy.savelocation.MultiLocation

    # The other folders are still read, because older saves may exist only there.
    def write_to_one_folder(name):
        stock = getattr(MultiLocation, name)

        def write(self, *args):
            first = MultiLocation()
            first.locations = self.active_locations()[:1]
            stock(first, *args)

        setattr(MultiLocation, name, write)

    write_to_one_folder("save")
    write_to_one_folder("save_persistent")

    class PersistentWriter(object):
        """
        Writes the newest persistent data, in the background when the game asks for it. All other
        writes, such as the one at the end of the game, finish before they return.
        """

        def __init__(self):
            self.lock = threading.Lock()
            self.data = None
            self.background = False
            self.stock_write = MultiLocation.save_persistent
            self.stock_unlink = MultiLocation.unlink_persistent
            self.stock_save = renpy.exports.save_persistent

        def save(self):
            self.background = True
            try:
                self.stock_save()
            finally:
                self.background = False

        def write(self, location, data):
            self.data = data
            if self.background:
                threading.Thread(target=self.write_newest, args=(location,)).start()
            else:
                self.write_newest(location)

        def write_newest(self, location):
            with self.lock:
                data, self.data = self.data, None
                if data is None:
                    return

                self.stock_write(location, data)

                # The engine would otherwise load the file as if another game had written it.
                for mtime, _ in location.load_persistent():
                    renpy.persistent.persistent_mtime = max(renpy.persistent.persistent_mtime, mtime)

        def unlink(self, location):
            with self.lock:
                self.data = None
                self.stock_unlink(location)

    writer = PersistentWriter()
    MultiLocation.save_persistent = lambda self, data: writer.write(self, data)
    MultiLocation.unlink_persistent = lambda self: writer.unlink(self)
    renpy.exports.save_persistent = lambda: writer.save()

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

    stock_autosave = renpy.loadsave.autosave_thread_function

    def autosave_thread_function(take_screenshot):
        time.sleep(0.5)
        stock_autosave(take_screenshot)

    renpy.loadsave.autosave_thread_function = autosave_thread_function
