# Smoke test: reports which gl2texture module is loaded, draws, then quits.
init python:
    import sys
    import time

    _astc_module = sys.modules.get("renpy.gl2.gl2texture")
    print("renpy-astc-smoke: gl2texture", getattr(_astc_module, "__file__", "builtin"))

    def _astc_report():
        print("renpy-astc-smoke: renderer", renpy.get_renderer_info().get("renderer"))
        print("renpy-astc-smoke: ok")

label main_menu:
    return

label start:
    scene expression Solid("#334")
    show expression Text("renpy-astc smoke", size=80) at truecenter
    $ renpy.pause(3, hard=True)
    $ _astc_report()
    $ renpy.quit()
