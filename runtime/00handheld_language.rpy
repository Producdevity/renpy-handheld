# Loads the translation scripts of the selected language only. In a game with much text and many
# languages they need hundreds of megabytes.
#
# Ren'Py 8.3 loads another language when it is selected. Older versions have to start again: the
# game ends with status 85, the launcher starts it once more, and it continues where it was.
#
# RENPY_HANDHELD_LANGUAGE    File that keeps the selected language between launches. Older versions
#                            load every language without it.

python early hide:

    import os
    import renpy

    path = os.environ.get("RENPY_HANDHELD_LANGUAGE")

    if hasattr(renpy.config, "defer_tl_scripts"):

        renpy.config.defer_tl_scripts = True

    elif path and renpy.game.args.command == "run":

        try:
            with open(path) as f:
                selected, _, resume = f.read().strip().partition(" ")
        except IOError:
            selected = resume = ""

        def write(*words):
            with open(path, "w") as f:
                f.write(" ".join(words))

        if resume:
            write(selected)
            renpy.session["_reload_slot"] = "_reload-1"

        files = renpy.game.script.script_files
        skipped = set()

        # The engine is iterating over this list, so it has to change in place.
        for i in range(len(files) - 1, -1, -1):
            parts = files[i][0].split("/")

            if parts[0] == "tl" and len(parts) > 2 and parts[1] not in (selected, "None"):
                skipped.add(parts[1])
                del files[i]

        # Keeps the buttons of these languages enabled.
        renpy.game.script.translator.languages.update(skipped)

        # The last picture stays on screen until the game has started again.
        def show_loading():
            height = renpy.config.screen_height
            text = renpy.text.text.Text("Loading...", style="_default", size=height // 16, color="#fff", xalign=0.5, yalign=0.5)
            picture = renpy.display.layout.MultiBox(layout="fixed")
            picture.add(renpy.display.image.Solid("#000"))
            picture.add(text)
            renpy.display.interface.draw_screen(picture, False, True)

        def restart_for_language(language):
            on_splashscreen = "_call_splashscreen_1" in renpy.game.contexts[0].return_stack

            if renpy.store.main_menu or renpy.store._in_replay or on_splashscreen:
                write(language)
            else:
                renpy.exports.save("_reload-1", "language change")
                write(language, "resume")

            show_loading()
            renpy.exports.quit(status=85)

        stock_check_language = renpy.translation.check_language

        # The engine calls this before every interaction, and continues with the new translation of
        # the current line.
        def check_language():
            nonlocal selected
            language = renpy.game.preferences.language or ""

            if language in skipped:
                restart_for_language(language)
            elif language != selected:
                write(language)
                selected = language

            # Before 8.1 the engine forgets the line above an open choice when it translates it.
            context = renpy.game.contexts[-1]
            if context.translate_language != renpy.game.preferences.language:
                context.translate_identifier = context.translate_identifier or context.deferred_translate_identifier

            stock_check_language()

        renpy.translation.check_language = check_language

init python hide:

    from renpy.execution import Context
    from renpy_handheld.patch import wrap

    # The engine finds the line above an open choice with this, but leaves it out of saved games.
    # The line then keeps its old language.
    def rollback_copy(self):
        rv = stock_rollback_copy(self)
        rv.deferred_translate_identifier = self.deferred_translate_identifier
        return rv

    stock_rollback_copy = wrap(Context, [ "rollback_copy" ], rollback_copy)

    # The engine keeps the save it resumed from in this slot, where it is the newest save.
    if renpy.session.get("_reload_slot"):
        config.after_load_callbacks.append(lambda : renpy.unlink_save("_reload-2"))
