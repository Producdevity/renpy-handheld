# Checks the scripts that work without converted files. The language changes twice. Before
# Ren'Py 8.3 each change ends the game with status 85 and the next launch continues here.
define config.name = "Script test"
define config.save_directory = "script-test"
define config.screen_width = 640
define config.screen_height = 360
define config.developer = False
define config.autosave_on_quit = False
define config.has_autosave = False

default first_launch = None
default persistent.selected = None

init python:
    import gc
    import os
    import sys

    LANGUAGES = [ None, "spanish", "french" ]
    CAPTIONS = [ "Hello.", "Hola.", "Bonjour." ]

    def check(name, ok, detail=""):
        print("%s %s %s" % ("ok  " if ok else "FAIL", name, detail))

    def loaded(language):
        return ("greeting", language) in renpy.game.script.translator.language_translates

    def check_startup():
        import pygame_sdl2
        check("the script is left out of garbage collection", gc.isenabled() and gc.get_freeze_count() > 10000)
        check("thread switch interval", sys.getswitchinterval() < 0.001)
        check("sensor event constant", pygame_sdl2.CONTROLLERSENSORUPDATE < 0)
        check("the Menu button does nothing in the game", not config.pad_bindings["pad_guide_press"])

    def check_saves():
        check("saves use one folder", len(renpy.loadsave.location.active_locations()) == 1)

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

    def next_language():
        current = LANGUAGES.index(_preferences.language)
        caption = "".join(renpy.get_widget("say", "what").text)

        check("caption", caption == CAPTIONS[current], caption)
        check("the game continues from the first launch", first_launch == "1", first_launch)
        check("no language is loaded early", not any(loaded(i) for i in LANGUAGES[current + 1:]))
        check("this language is loaded", current == 0 or loaded(LANGUAGES[current]))
        check("no save is left over", not renpy.list_saved_games("_reload"))

        if current + 1 == len(LANGUAGES):
            renpy.hide_screen("driver")
            renpy.show_screen("first_language")
            renpy.run([ Language(None), Function(renpy.restart_interaction) ])
            return

        change = Language(LANGUAGES[current + 1])
        check("the next language can be selected", change.get_sensitive())
        check("the actions after a language change ran", persistent.selected == _preferences.language)
        renpy.run([ change, SetField(persistent, "selected", LANGUAGES[current + 1]) ])

    def check_first_language():
        caption = "".join(renpy.get_widget("say", "what").text)
        check("the first language needs no restart", caption == CAPTIONS[0], caption)

        path = os.environ["RENPY_HANDHELD_LANGUAGE"]
        if os.path.exists(path):
            check("the next launch loads the first language only", open(path).read() == "")

        print("RESULT OK")
        renpy.quit()

screen say(who, what):
    text what id "what"

screen driver():
    timer 0.5 repeat True action Function(next_language)

screen first_language():
    timer 0.5 action Function(check_first_language)

label main_menu:
    return

label start:
    $ first_launch = os.environ["LAUNCH"]
    $ check_startup()
    $ check_saves()
    $ check_autosave()

    # A loaded game repeats everything since the last checkpoint.
    $ renpy.checkpoint()
    show screen driver
    "Hello." id greeting
    "The end."
