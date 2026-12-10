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

        def restart_for_language(language):
            on_splashscreen = "_call_splashscreen_1" in renpy.game.contexts[0].return_stack

            if renpy.store.main_menu or renpy.store._in_replay or on_splashscreen:
                write(language)
            else:
                renpy.exports.save("_reload-1", "language change")
                write(language, "resume")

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

            stock_check_language()

        renpy.translation.check_language = check_language

init python hide:

    # The engine keeps the save it resumed from in this slot, where it is the newest save.
    if renpy.session.get("_reload_slot"):
        config.after_load_callbacks.append(lambda : renpy.unlink_save("_reload-2"))
