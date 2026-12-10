# Draws every case from the PNG and from the converted image and compares the pixels.
define config.screen_width = 640
define config.screen_height = 360
define config.default_fullscreen = False
define config.quit_action = Quit(confirm=False)
define config.developer = False
define config.optimize_texture_bounds = True

init python:
    import ctypes
    import os
    import pygame_sdl2 as pygame
    import threading
    import time

    renpy.register_shader("test.invert", variables="""
        uniform sampler2D tex0;
        attribute vec2 a_tex_coord;
        varying vec2 v_tex_coord;
        """, vertex_300="""
        v_tex_coord = a_tex_coord;
        """, fragment_300="""
        vec4 c = texture2D(tex0, v_tex_coord.xy);
        gl_FragColor = vec4(c.aaa - c.rgb, c.a);
        """)

    class Dynamic(renpy.Displayable):
        """Renders an image inside a render target, next to a texture made at run time."""

        def __init__(self, image):
            super(Dynamic, self).__init__()
            self.image = renpy.displayable(image)

        def render(self, w, h, st, at):
            rv = renpy.Render(640, 360)
            child = renpy.render(self.image, w, h, st, at)
            target = renpy.Render(400, 300)
            target.blit(child, (0, 0))
            target.mesh = True
            target.add_shader("renpy.texture")
            rv.blit(target, (30, 20))
            surf = pygame.Surface((64, 64), pygame.SRCALPHA)
            surf.fill((10, 200, 90, 255))
            rv.blit(renpy.display.draw.load_texture(surf), (500, 100))
            return rv

    def movable(**kwargs):
        return lambda image: Transform(image, **kwargs)

    # name, image, displayable, largest mean difference per channel
    CASES = [
        ("opaque", "opaque.png", movable(), 2),
        ("alpha", "alpha.png", movable(xpos=20, ypos=10), 2),
        ("subpixel", "alpha.png", movable(xpos=absolute(20.5), ypos=absolute(10.25), subpixel=True), 2),
        ("oversample", "half@2.png", movable(xpos=40, ypos=10), 2),
        ("minified", "opaque.png", movable(zoom=0.3), 2),
        ("magnified", "alpha.png", movable(zoom=1.7, xpos=-100), 2),
        ("rotated", "alpha.png", movable(rotate=30), 2),
        ("crop", "opaque.png", movable(crop=(100, 50, 200, 200)), 2),
        ("half alpha", "alpha.png", movable(alpha=0.5), 2),
        ("shader", "alpha.png", movable(mesh=True, shader="test.invert"), 2),
        ("matrixcolor", "alpha.png", movable(matrixcolor=SaturationMatrix(0.0)), 2),
        ("blur", "alpha.png", movable(blur=4), 2),
        ("tiled", "large.png", movable(zoom=0.58), 2),
        ("tiled 1:1", "large.png", movable(xpos=-230, ypos=-70), 2),
        ("image manipulator", "alpha.png", lambda i: im.Flip(i, horizontal=True), 2),
        ("no bounds", "alpha.png", lambda i: Image(i, optimize_bounds=False), 2),
        ("render target", "alpha.png", Dynamic, 2),
        ("frame", "opaque.png", lambda i: Frame(i, 20, 20, xysize=(600, 200)), 2),
    ]

    evaluated = [ ]

    def later(name):
        evaluated.append(name)
        return name

    class FirstFrame(renpy.Displayable):
        """Records whether `image` is loaded when the first frame is drawn."""

        loaded = None

        def __init__(self, image):
            super(FirstFrame, self).__init__()
            self.image = renpy.displayable(image)

        def render(self, w, h, st, at):
            if self.loaded is None:
                self.loaded = self.image in renpy.display.im.cache.cache
            return renpy.Render(w, h)

    failures = [ ]

    def check(name, ok, detail=""):
        print("%s %s %s" % ("ok  " if ok else "FAIL", name, detail))
        if not ok:
            failures.append(name)

    def capture(what):
        renpy.scene()
        renpy.show("bg", what=Solid("#357"), tag="bg")
        renpy.show("case", what=what, tag="case", at_list=[ Transform(anchor=(0, 0)) ])
        renpy.pause(0.05, hard=True)
        surf = renpy.display.draw.screenshot(renpy.display.interface.surftree)
        return surf.get_size(), ctypes.string_at(surf._pixels_address, surf.get_pitch() * surf.get_height())

    def check_movie_start():
        from renpy_handheld import audio

        stock = audio._stock_unpause_all_at_start
        if stock is None:
            return

        renpy.music.play("astc/mask.webm", channel="movie")
        renpy.audio.audio.interact()

        locked = threading.Event()

        # The order on a device: drawing asks what is playing just before the movie starts.
        def start_movie():
            with renpy.audio.audio.lock:
                locked.set()
                time.sleep(.1)
                audio._unpause_all_at_start()

        audio._stock_unpause_all_at_start = lambda: time.sleep(1)
        thread = threading.Thread(target=start_movie)
        thread.start()
        locked.wait()

        start = time.time()
        name = renpy.music.get_playing("movie")
        duration = time.time() - start

        thread.join()
        audio._stock_unpause_all_at_start = stock
        renpy.music.stop(channel="movie")

        check("drawing does not wait for a movie to start", name == "astc/mask.webm" and duration < .5, "%s %.2f" % (name, duration))

    renpy.music.register_channel("mask", "movie", loop=True, stop_on_mute=False, movie=True)

    def check_first_frame():
        Channel = renpy.audio.audio.Channel
        ready, read = Channel.video_ready, Channel.read_video
        started, reads = { "movie" }, [ ]

        Channel.video_ready = lambda self: self.name in started
        Channel.read_video = lambda self: reads.append(self.name)
        renpy.music.play("astc/mask.webm", channel="movie")

        try:
            renpy.display.video.get_movie_texture("movie", "mask")
            waited = list(reads)
            started.add("mask")
            renpy.display.video.get_movie_texture("movie", "mask")
        finally:
            Channel.video_ready, Channel.read_video = ready, read
            renpy.music.stop(channel="movie")

        check("a movie is read once it and its mask have started", waited == [ ] and sorted(reads) == [ "mask", "movie" ], "%s %s" % (waited, reads))

    def check_prediction():
        renpy.free_memory()
        cache = renpy.display.im.cache
        image = renpy.displayable("astc/opaque.png")
        first = FirstFrame("astc/opaque.png")

        renpy.scene()
        renpy.show("animation")
        renpy.show("first", what=first)
        renpy.pause(.5, hard=True)
        check("the first frame loads only what it draws", first.loaded is False)
        check("the rest is loaded after it", image in cache.cache)

        count = len(evaluated)
        renpy.pause(.2, hard=True)
        check("an animation is predicted once", count > 0 and len(evaluated) == count, "%d %d" % (count, len(evaluated)))
        check("and its images stay in the cache", cache.cache[image].time == cache.time)

        renpy.free_memory()
        cache.get(renpy.displayable("astc/opaque.png"), predict=True, texture=True)
        cache.get(renpy.displayable("astc/kept.png"), texture=True)
        check("drawing an image does not upload the others", renpy.display.draw.ready_one_texture())

    def run_tests():
        from renpy_handheld import gpu, textures

        hardware = os.environ.get("RENPY_HANDHELD_GPU") != "0"
        capture(Null())

        for name, image, make, limit in CASES:
            uploaded, decoded = textures.stats["gpu"], textures.stats["decoded"]
            size, expected = capture(make("png/" + image))
            check(name + ": reference is not converted", (uploaded, decoded) == (textures.stats["gpu"], textures.stats["decoded"]))

            renpy.free_memory()
            size2, actual = capture(make("astc/" + image))
            difference = sum(abs(a - b) for a, b in zip(expected, actual)) / float(len(expected))
            worst = max(abs(a - b) for a, b in zip(expected, actual))
            check(name, size == size2 and difference <= limit, "mean %.2f worst %d" % (difference, worst))

            uses_gpu = hardware and name not in ("image manipulator", "no bounds")
            check(name + ": path", (textures.stats["gpu"] > uploaded) == uses_gpu and (textures.stats["decoded"] > decoded) != uses_gpu)
            renpy.free_memory()

        check("image left as PNG", capture(Image("png/kept.png")) == capture(Image("astc/kept.png")) != capture(Null()))

        movies = [ ]
        native = gpu.module
        for i in ("images/png", "astc"):
            gpu.module = native if i == "astc" else None
            renpy.scene()
            renpy.show("bg", what=Solid("#357"), tag="bg")
            renpy.show("movie", what=Movie(play=i + "/mask.webm", side_mask=True), tag="movie", at_list=[ Transform(anchor=(0, 0), pos=(10, 10)) ])
            renpy.pause(1.0, hard=True)
            surf = renpy.display.draw.screenshot(renpy.display.interface.surftree)
            movies.append(ctypes.string_at(surf._pixels_address, surf.get_pitch() * surf.get_height()))
        difference = sum(abs(a - b) for a, b in zip(*movies)) / float(len(movies[0]))
        check("movie", difference <= 0.5 and all(len(set(i[::4])) > 20 for i in movies), "mean %.2f" % difference)

        check_movie_start()
        check_first_frame()
        check_prediction()

        check("image size", renpy.image_size("astc/alpha.png") == (400, 300) == renpy.image_size("png/alpha.png"))

        # Memory is counted in compressed bytes, and all of it is released.
        renpy.free_memory()
        renpy.display.draw.texture_loader.cleanup()
        before = renpy.get_texture_size() if hasattr(renpy, "get_texture_size") else None
        if before is not None:
            cache = renpy.display.im.cache
            image = renpy.displayable("astc/opaque.png")
            cache.get(image, texture=True)
            while renpy.display.draw.ready_one_texture():
                pass
            used = renpy.get_texture_size()[0] - before[0]
            expected = cache.cache[image].size() * 4
            check("texture accounting", abs(used - expected) <= 4 and (used < 400 * 300 * 2) == hardware, "%d bytes" % used)
            del image
            renpy.free_memory()
            renpy.display.draw.texture_loader.cleanup()
            after = renpy.get_texture_size()
            check("textures are released", after[0] <= before[0], "%s to %s" % (before, after))

        check("the GPU renderer is used", renpy.get_renderer_info()["renderer"] == os.environ["RENPY_RENDERER"])
        print("renderer: %s, gpu images: %d, decoded: %d" % (renpy.get_renderer_info()["renderer"], textures.stats["gpu"], textures.stats["decoded"]))
        print("RESULT %s" % ("FAIL " + ", ".join(failures) if failures else "OK"))

image animation:
    "astc/alpha.png"
    pause 60
    later("astc/opaque.png")

label main_menu:
    return

label start:
    python:
        try:
            run_tests()
        except Exception:
            import traceback
            traceback.print_exc()
            failures.append("exception")
        renpy.quit(status=1 if failures else 0)
