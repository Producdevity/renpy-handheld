"""
Replaces functions of the engine.
"""

import os
import sys


def log(*args):
    print("renpy-handheld:", *args)
    sys.stdout.flush()


def log_image(*args):
    if os.environ.get("RENPY_HANDHELD_LOG") == "1":
        log(*args)


def wrap(owner, names, replacement):
    """
    Replaces functions and returns the stock one. Ren'Py's reload imports this package again but
    keeps the patched classes, so the stock function is kept on the replacement.
    """

    current = getattr(owner, names[0])
    stock = getattr(current, "_renpy_handheld_stock", current)
    replacement._renpy_handheld_stock = stock

    for i in names:
        setattr(owner, i, replacement)

    return stock
