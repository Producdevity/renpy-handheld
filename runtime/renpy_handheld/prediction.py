"""
Moves image prediction out of the time before a scene is drawn.

Before it draws an interaction, the engine visits everything on screen, evaluates every image
expression of every animation and loads all their images, most of them for later. Here the first frame
loads what it draws, and the rest is predicted between the next frames, in short slices. An animation
predicts the same images for as long as it exists, so they are remembered.
"""

import collections
import time
import weakref

import renpy

from renpy_handheld.patch import wrap

# Seconds of prediction between two frames.
SLICE = .003

# The layers of the interaction that is about to start.
_scene = [ ]

# Displayables that are waiting to be predicted.
_queue = collections.deque()

# What was predicted for this interaction, by id. Not every displayable can be hashed.
_predicted = { }

# Animation -> the images it predicted.
_images = weakref.WeakKeyDictionary()

_collecting = False

_stock_reset = None
_stock_prediction_coroutine = None


def _reset():
    global _collecting

    _stock_reset()
    _collecting = True
    _queue.clear()
    _predicted.clear()
    del _scene[:]


def _displayable(d):
    if _collecting:
        _scene.append(d)
    else:
        _queue.append(d)


def _guarded(function):
    """Ignores errors, as the engine does: the same error is reported when the image is shown."""

    renpy.display.predict.predicting = True

    try:
        return function()
    except Exception:
        return None
    finally:
        renpy.display.predict.predicting = False


def _walk(roots, seen):
    """Yields `roots` and everything in them, in drawing order, without what is in `seen`."""

    stack = list(reversed(roots))

    while stack:
        d = stack.pop()

        if d is not None and id(d) not in seen:
            seen[id(d)] = d
            stack.extend(reversed(_guarded(d.visit) or [ ]))
            yield d


def _work_queue(seen):
    while _queue:
        for d in _walk([ _queue.popleft() ], seen):
            _guarded(d.predict_one)
            yield


def _predict_scene(layers):
    preload = renpy.display.im.cache.preload_image
    known = [ ]
    unknown = [ ]

    for d in _walk(layers, _predicted):
        if isinstance(d, renpy.atl.ATLTransformBase) and d in _images:
            known.extend(_images[d])
        else:
            unknown.append(d)
        yield

    # Before any new image, so that the cache does not drop the ones that are still in use.
    for image in known:
        preload(image)

    yield

    for d in unknown:
        images = [ ]

        def record(image):
            images.append(image)
            preload(image)

        renpy.display.predict.image = record
        _guarded(d.predict_one)

        for _ in _work_queue({ }):
            yield

        renpy.display.predict.image = preload

        if isinstance(d, renpy.atl.ATLTransformBase):
            _images[d] = images


def _slices(steps):
    end = time.perf_counter() + SLICE

    for _ in steps:
        if time.perf_counter() > end:
            yield
            end = time.perf_counter() + SLICE


def _prediction_coroutine(root_widget):
    global _collecting

    layers = list(_scene)
    del _scene[:]
    _collecting = False

    expensive = yield True

    for _ in _slices(_predict_scene(layers)):
        yield True

    stock = _stock_prediction_coroutine(root_widget)
    stock.send(None)

    while True:
        result = stock.send(expensive)

        for _ in _slices(_work_queue(_predicted)):
            yield True

        expensive = yield result


def install():
    global _stock_reset, _stock_prediction_coroutine

    predict = renpy.display.predict

    _stock_reset = wrap(predict, [ "reset" ], _reset)
    _stock_prediction_coroutine = wrap(predict, [ "prediction_coroutine" ], _prediction_coroutine)
    wrap(predict, [ "displayable" ], _displayable)
