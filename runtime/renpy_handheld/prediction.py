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

PREDICTION_SECONDS_PER_FRAME = .003

_next_layers = [ ]

_prediction_queue = collections.deque()

# What was predicted for this interaction, by id. Not every displayable can be hashed.
_predicted = { }

_images_of_animation = weakref.WeakKeyDictionary()

_collecting = False

_stock_reset = None
_stock_prediction_coroutine = None


def _reset():
    global _collecting

    _stock_reset()
    _collecting = True
    _prediction_queue.clear()
    _predicted.clear()
    del _next_layers[:]


def _displayable(d):
    if _collecting:
        _next_layers.append(d)
    else:
        _prediction_queue.append(d)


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
    while _prediction_queue:
        for d in _walk([ _prediction_queue.popleft() ], seen):
            _guarded(d.predict_one)
            yield


def _predict_scene(layers):
    preload = renpy.display.im.cache.preload_image
    known = [ ]
    unknown = [ ]

    for d in _walk(layers, _predicted):
        if isinstance(d, renpy.atl.ATLTransformBase) and d in _images_of_animation:
            known.extend(_images_of_animation[d])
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
            images.append(image) # noqa: B023 - replaced before the next iteration
            preload(image)

        renpy.display.predict.image = record
        _guarded(d.predict_one)

        for _ in _work_queue({ }):
            yield

        renpy.display.predict.image = preload

        if isinstance(d, renpy.atl.ATLTransformBase):
            _images_of_animation[d] = images


def _slices(steps):
    end = time.perf_counter() + PREDICTION_SECONDS_PER_FRAME

    for _ in steps:
        if time.perf_counter() > end:
            yield
            end = time.perf_counter() + PREDICTION_SECONDS_PER_FRAME


def _prediction_coroutine(root_widget):
    global _collecting

    layers = list(_next_layers)
    del _next_layers[:]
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
