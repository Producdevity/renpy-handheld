# Makes autosaves cheaper. The engine writes each save to several folders, and reads them again after
# each of the renames that make room for the new one. It also starts saving before it draws the
# choice it is about to show, so that both compete for the interpreter.
#
# A game that saves its persistent data would stand still until that data is copied, compressed,
# signed and on the card, after any autosave that is being written.

init 1998 python hide:

    import builtins
    import itertools
    import os
    import threading
    import time
    import renpy.savelocation
    from renpy_handheld.patch import wrap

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
        Saves the persistent data as it is now, in the background when the game asks for it. All
        other saves, such as the one at the end of the game, finish before they return.
        """

        # The scene that the game shows next is drawn first.
        DELAY = .5

        def __init__(self):
            self.lock = threading.Lock()
            self.pending = None
            self.writing = None
            self.background = False
            self.stock_save = renpy.persistent.save
            self.stock_dumps = renpy.persistent.dumps
            self.stock_unlink = MultiLocation.unlink_persistent
            self.stock_request = renpy.exports.save_persistent

        def request(self):
            self.background = True
            try:
                self.stock_request()
            finally:
                self.background = False

        def save(self):
            if self.background:
                self.pending = self.stock_dumps(renpy.game.persistent)
                threading.Thread(target=self.save_pending).start()
            else:
                with self.lock:
                    self.pending = None
                    self.stock_save()

        def save_pending(self):
            time.sleep(self.DELAY)

            with self.lock:
                self.writing, self.pending = self.pending, None
                if self.writing is None:
                    return
                try:
                    self.stock_save()
                finally:
                    self.writing = None

        def dumps(self, data):
            return self.writing or self.stock_dumps(data)

        def unlink(self, location):
            with self.lock:
                self.pending = None
                self.stock_unlink(location)

    writer = PersistentWriter()
    renpy.persistent.save = writer.save
    renpy.persistent.dumps = writer.dumps
    renpy.exports.save_persistent = writer.request
    MultiLocation.unlink_persistent = lambda self: writer.unlink(self)

    # In a script, dict and set are the engine's own classes.
    ATOMS = frozenset([ str, bytes, int, float, bool, type(None) ])
    COLLECTIONS = frozenset([ builtins.dict, builtins.set, dict, set ])

    def only_atoms(values):
        types = set(map(type, values))
        if tuple in types:
            types.remove(tuple)
            types.update(map(type, itertools.chain.from_iterable(i for i in values if type(i) is tuple)))
        return types <= ATOMS

    stock_safe_deepcopy = renpy.persistent.safe_deepcopy

    # Everything the player has read, seen and heard is in such collections, and each save copies
    # them. A deepcopy visits every entry.
    def safe_deepcopy(data):
        if type(data) in COLLECTIONS and only_atoms(data) and (not isinstance(data, builtins.dict) or only_atoms(data.values())):
            return type(data)(data)
        return stock_safe_deepcopy(data)

    renpy.persistent.safe_deepcopy = safe_deepcopy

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

    Interface = renpy.display.core.Interface

    # The engine draws an autosave's picture as large as the screen, copies it and scales it down.
    def check_background_screenshot(self):
        draw = renpy.display.draw
        screen = renpy.config.screen_width, renpy.config.screen_height
        scale = max(renpy.config.thumbnail_width / screen[0], renpy.config.thumbnail_height / screen[1])

        if not self.bgscreenshot_needed or not draw.info.get("models") or scale >= draw.draw_per_virt:
            return stock_background_screenshot(self)

        size = tuple(round(i * scale) for i in screen)
        smaller = dict(physical_size=size, physical_box=(0, 0) + size, drawable_size=size,
            drawable_viewport=(0, 0) + size, draw_per_virt=scale)
        former = { i : getattr(draw, i) for i in smaller }

        try:
            for name, value in smaller.items():
                setattr(draw, name, value)
            stock_background_screenshot(self)
        finally:
            for name, value in former.items():
                setattr(draw, name, value)

    stock_background_screenshot = wrap(Interface, [ "check_background_screenshot" ], check_background_screenshot)
