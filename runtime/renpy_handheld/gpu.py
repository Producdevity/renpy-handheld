"""
The native module, which is built for one Ren'Py release.
"""

import importlib.machinery
import importlib.util
import os

import renpy

from renpy_handheld.patch import log

# None if it is switched off or there is no module for this release.
module = None


def load():
    global module

    if os.environ.get("RENPY_HANDHELD_GPU") == "0":
        return

    version = ".".join(str(i) for i in renpy.version_tuple[:3])
    filename = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native", version, "_renpy_handheld.so")

    if not os.path.exists(filename):
        log("no GPU module for Ren'Py", version)
        return

    try:
        loader = importlib.machinery.ExtensionFileLoader("_renpy_handheld", filename)
        spec = importlib.util.spec_from_file_location("_renpy_handheld", filename, loader=loader)
        native = importlib.util.module_from_spec(spec)
        loader.exec_module(native)
        module = native
    except Exception as e:
        log("the GPU module did not load:", repr(e))
