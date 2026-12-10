# Checks the scripts that work without converted files. The language changes twice. Before
# Ren'Py 8.3 each change ends the game with status 85 and the next launch continues here.
define config.name = "Script test"
define config.save_directory = "script-test"
define config.screen_width = 640
define config.screen_height = 360
define config.thumbnail_width = 256
define config.thumbnail_height = 144
define config.developer = False
define config.autosave_on_quit = False
define config.has_autosave = False

default first_launch = None
default persistent.selected = None

init python:
    import gc
    import os
    import shutil
    import sys
    import time
    import traceback

    LANGUAGES = [ None, "spanish", "french" ]
    CAPTIONS = [ "Hello.", "Hola.", "Bonjour." ]
    QUESTIONS = [ "Ready?", "¿Listo?", "Prêt ?" ]

    def check(name, ok, detail=""):
        print("%s %s %s" % ("ok  " if ok else "FAIL", name, detail))

    def stop(*args):
        traceback.print_exc()
        os._exit(1)

    config.exception_handler = stop

    def loaded(language):
        return ("greeting", language) in renpy.game.script.translator.language_translates

    def check_startup():
        import pygame_sdl2
        check("the script is left out of garbage collection", gc.isenabled() and script_objects > 10000)
        check("and the prepared screens", gc.get_freeze_count() > script_objects)
        check("once", not any(i.__name__ == "freeze_screens" for i in config.start_interact_callbacks))
        check("thread switch interval", sys.getswitchinterval() < 0.001)
        check("sensor event constant", pygame_sdl2.CONTROLLERSENSORUPDATE < 0)
        with open(os.path.join(config.basedir, "log.txt")) as f:
            check("the buffer for effects fits the screen", "Maximum texture size: 2048x2048" in f.read())
        check("the Menu button does nothing in the game", not config.pad_bindings["pad_guide_press"])

    def check_saves():
        first, second = renpy.loadsave.location.active_locations()[:2]

        renpy.save("1-1", "new")
        check("a save goes to one folder", first.mtime("1-1") and not second.mtime("1-1"))

        shutil.move(first.filename("1-1"), second.filename("1-1"))
        renpy.loadsave.location.scan()
        check("saves in the other folder are found", renpy.list_saved_games("1-1"))

        renpy.unlink_save("1-1")
        check("and can be deleted", not os.path.exists(second.filename("1-1")))

        for i in ("3", "2", "1"):
            renpy.save("auto-" + i, "save " + i)
        renpy.loadsave.cycle_saves("auto-", 3)

        saves = { i[0] : i[1] for i in renpy.list_saved_games("auto-") }
        check("autosaves rotate", saves == { "auto-2" : "save 1", "auto-3" : "save 2" }, saves)

        for i in saves:
            renpy.unlink_save(i)

    def check_autosave():
        renpy.config.has_autosave = True
        renpy.loadsave.force_autosave()
        renpy.config.has_autosave = False

        check("an autosave lets the choice appear first", not renpy.list_saved_games("auto-"))
        renpy.loadsave.autosave_not_running.wait(5)
        saves = renpy.list_saved_games("auto-")
        check("then it saves", [ i[0] for i in saves ] == [ "auto-1" ], saves)
        renpy.unlink_save("auto-1")

    def check_autosave_picture():
        interface, draw = renpy.game.interface, renpy.display.draw
        fields = "physical_size", "physical_box", "drawable_size", "drawable_viewport", "draw_per_virt"
        former = [ getattr(draw, i) for i in fields ]

        def points(surf):
            w, h = surf.get_size()
            return [ surf.get_at((int(w * x), int(h * y)))[:3] for x in (.25, .75) for y in (.25, .75) ]

        expected = points(draw.screenshot(interface.surftree))

        interface.bgscreenshot_needed = True
        interface.check_background_screenshot()
        surf, interface.bgscreenshot_surface = interface.bgscreenshot_surface, None

        check("an autosave's picture is drawn small", surf.get_size() == (256, 144), surf.get_size())
        check("and shows the same", points(surf) == expected and len(set(expected)) == 4, (points(surf), expected))
        check("the screen keeps its size", [ getattr(draw, i) for i in fields ] == former)

    def check_persistent():
        path = renpy.loadsave.location.active_locations()[0].persistent

        def saved():
            return renpy.persistent.load(path).counter

        persistent.counter = 1
        renpy.persistent.update(True)
        check("the engine's own saves are written at once", saved() == 1)

        with renpy.savelocation.disk_lock:
            for persistent.counter in (2, 3):
                renpy.save_persistent()
            check("a game does not wait for the card", saved() == 1)

        for i in range(100):
            if saved() == 3:
                break
            time.sleep(.05)
        check("then its data is written", saved() == 3, saved())

        persistent.counter = 4
        renpy.save_persistent()
        persistent.counter = 5
        renpy.persistent.update(True)
        check("the newest data wins", saved() == 5, saved())
        time.sleep(1)
        check("and stays", saved() == 5, saved())

    def check_persistent_copy():
        import copy, builtins

        slow = [ ]
        stock = copy.deepcopy
        seen = { "label" : True, ("script.rpy", 12.5, 3) : True }
        simple = [ seen, set([ "a", "b" ]), builtins.dict(seen), builtins.set([ "a", "b" ]) ]
        samples = simple + [ { "list" : [ 1 ] }, { ("a", (1, 2)) : 1 }, 3, None ]

        for data in samples:
            result = renpy.persistent.safe_deepcopy(data)
            check("a copy equals %r" % (data,), result == data and type(result) is type(data))
            check("and is separate", data is None or data == 3 or result is not data)

        copy.deepcopy = lambda *args: slow.append(args) or stock(*args)
        for data in simple:
            renpy.persistent.safe_deepcopy(data)
        copy.deepcopy = stock
        check("simple collections are copied at once", not slow, slow)

        nested = { "list" : [ 1 ] }
        result = renpy.persistent.safe_deepcopy(nested)
        nested["list"].append(2)
        check("a nested list is copied too", result == { "list" : [ 1 ] }, result)

    def check_rollback():
        items = [ "item %d" % i for i in range(120) ]
        former = renpy.revertable.RevertableList(items[:100])

        for name, current in [ ("moved", items[20:]), ("changed", items[:50] + [ "new" ] + items[51:]), ("other", [ "x", "y" ] * 40) ]:
            current = renpy.revertable.RevertableList(current)

            lookups = [ ]
            stock = renpy.revertable.RevertableList.__getitem__
            renpy.revertable.RevertableList.__getitem__ = lambda self, index: lookups.append(index) or stock(self, index)
            compressed = current._compress(former)
            renpy.revertable.RevertableList.__getitem__ = stock
            check("a list is compared without the engine's lookups", not lookups, len(lookups))
            check("a %s list is compressed" % name, isinstance(compressed, renpy.revertable.CompressedList))
            current._rollback(compressed)
            check("and rolls back", list(current) == items[:100], len(current))

    def next_language():
        current = LANGUAGES.index(_preferences.language)
        caption = "".join(renpy.get_widget("say", "what").text)
        choosing = renpy.get_screen("choice") is not None

        check("line above a choice" if choosing else "caption", caption == (QUESTIONS if choosing else CAPTIONS)[current], caption)
        check("the game continues from the first launch", first_launch == "1", first_launch)
        check("no language is loaded early", not any(loaded(i) for i in LANGUAGES[current + 1:]))
        check("this language is loaded", current == 0 or loaded(LANGUAGES[current]))
        check("no save is left over", not renpy.list_saved_games("_reload"))

        if current + 1 == len(LANGUAGES):
            renpy.hide_screen("driver")
            renpy.show_screen("first_language")
            renpy.run([ Language(None), Function(renpy.restart_interaction) ])
            return

        # The second change happens while a choice is open.
        if current == 1 and not choosing:
            renpy.end_interaction(True)
            return

        change = Language(LANGUAGES[current + 1])
        check("the next language can be selected", change.get_sensitive())
        check("the actions after a language change ran", persistent.selected == _preferences.language)
        renpy.run([ change, SetField(persistent, "selected", LANGUAGES[current + 1]) ])

    def check_first_language():
        caption = "".join(renpy.get_widget("say", "what").text)
        check("the first language needs no restart", caption == QUESTIONS[0], caption)

        path = os.environ["RENPY_HANDHELD_LANGUAGE"]
        if os.path.exists(path):
            check("the next launch loads the first language only", open(path).read() == "")

        print("RESULT OK")
        renpy.quit()

init 1999 python:
    script_objects = gc.get_freeze_count()

screen quarters():
    add Solid("#f00")
    add Solid("#0f0") xpos .5
    add Solid("#00f") ypos .5
    add Solid("#fff") pos (.5, .5)
    timer .2 action [ Function(check_autosave_picture), Return() ]

screen say(who, what):
    text what id "what"

screen choice(items):
    vbox:
        for i in items:
            textbutton i.caption action i.action

screen driver():
    timer 0.5 repeat True action Function(next_language)

screen first_language():
    timer 0.5 action Function(check_first_language)

label main_menu:
    return

label start:
    $ first_launch = os.environ["LAUNCH"]
    $ renpy.pause(0)
    $ check_startup()
    $ check_saves()
    $ check_autosave()
    call screen quarters
    $ check_persistent()
    $ check_persistent_copy()
    $ check_rollback()

    # A loaded game repeats everything since the last checkpoint.
    $ renpy.checkpoint()
    show screen driver
    "Hello." id greeting
    "Ready?" nointeract id question
    menu:
        "Yes":
            pass
    "The end."
