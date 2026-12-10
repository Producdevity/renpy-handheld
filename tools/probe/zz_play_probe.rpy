# Plays a game unattended and reports performance. Copy into game/ to use it.
#
# PLAY_PROBE=<file>    Write the report here. Without it the probe does nothing.
# PLAY_PROBE_STEP=2    Seconds before dialogue, pauses and movies are advanced.
# PLAY_PROBE_LABEL=    Start at this label instead of "start".
# PLAY_PROBE_SEED=1    Selects the menu choices.
# PLAY_PROBE_STACKS=1  Report where the time of slow frames went. <file>.stacks gets the main thread's
#                      samples with line numbers, in the format of flame graph tools.
# PLAY_PROBE_SLOW=100  Milliseconds from which a frame counts as slow.
# PLAY_PROBE_EXEC=     Python to run before the game starts, to change settings.
#
# Use with RENPY_SKIP_SPLASHSCREEN=1 and RENPY_SKIP_MAIN_MENU=1.

init 1999 python hide:

    import os

    path = os.environ.get("PLAY_PROBE")

    if path:

        import collections
        import gc
        import random
        import sys
        import threading
        import time

        step = float(os.environ.get("PLAY_PROBE_STEP", "2"))
        choices = random.Random(int(os.environ.get("PLAY_PROBE_SEED", "1")))
        slow = float(os.environ.get("PLAY_PROBE_SLOW", "100")) / 1000
        first_label = os.environ.get("PLAY_PROBE_LABEL", "")

        core = renpy.display.core
        Interface = core.Interface
        report = open(path, "w")
        clock = time.perf_counter
        began = clock()

        class State(object):
            label = ""
            interaction = 0.0
            menu = False
            advanced = None
            last_frame = None
            intervals = [ ]
            latencies = [ ]
            render = 0.0
            draw = 0.0
            flushed = clock()

        state = State()

        def write(*args):
            report.write("\t".join([ "%.2f" % (clock() - began) ] + [ str(i) for i in args ]) + "\n")
            report.flush()

        def percentile(values, fraction):
            values = sorted(values)
            return values[min(len(values) - 1, int(len(values) * fraction))] * 1000.0 if values else 0.0

        def memory():
            try:
                with open("/proc/self/status") as f:
                    fields = dict(i.split(":", 1) for i in f)
                return int(fields["VmRSS"].split()[0]) // 1024
            except Exception:
                return 0

        samples = collections.deque(maxlen=2000)
        collecting = [ 0.0 ]

        def sample():
            main = threading.main_thread().ident

            while True:
                now = clock()
                for ident, frame in list(sys._current_frames().items()):
                    if ident == sampler.ident:
                        continue
                    names = [ ]
                    lines = [ ]
                    while frame is not None and len(names) < 100:
                        names.append("%s:%s" % (os.path.basename(frame.f_code.co_filename).rpartition(".")[0], frame.f_code.co_name))
                        lines.append(frame.f_lineno)
                        frame = frame.f_back
                    samples.append((now, ident == main, names, lines))
                time.sleep(.003)

        def garbage(phase, info):
            if phase == "start":
                collecting[0] = clock()
            elif clock() - collecting[0] > .01:
                write("gc", "generation=%d" % info["generation"], "%.0f" % ((clock() - collecting[0]) * 1000))

        def explain(kind, start, end):
            """Writes the functions that were running, with the share of samples they were in."""

            recent = [ i for i in list(samples) if start <= i[0] <= end ]
            folded = collections.Counter(
                ";".join("%s:%d" % i for i in zip(reversed(names), reversed(lines)))
                for _when, is_main, names, lines in recent if is_main)

            for stack, n in folded.items():
                stacks.write("%s %s %.2f %.0f ms;%s %d\n" % (kind, state.label, end - began, (end - start) * 1000, stack, n))
            stacks.flush()

            for main in (True, False):
                window = [ names for _when, is_main, names, _lines in recent if is_main == main ]
                counts = collections.Counter(name for names in window for name in set(names))
                idle = ("threading:wait", "selectors:select")
                top = [ "%s %d%%" % (name, 100 * n // len(window)) for name, n in counts.most_common(45) if n * 10 >= len(window) and not name.startswith(idle) ]
                if window:
                    write("stack", "main" if main else "others", len(window), ", ".join(top))

        def flush():
            state.flushed = clock()
            textures = renpy.get_texture_size()

            write("stats", state.label,
                "frames=%d" % len(state.intervals),
                "p50=%.1f" % percentile(state.intervals, .5),
                "p95=%.1f" % percentile(state.intervals, .95),
                "max=%.1f" % percentile(state.intervals, 1),
                "over50=%d" % sum(i > .05 for i in state.intervals),
                "render=%.1f" % (state.render * 1000 / max(1, len(state.intervals) + len(state.latencies))),
                "draw=%.1f" % (state.draw * 1000 / max(1, len(state.intervals) + len(state.latencies))),
                "latency=" + ",".join("%.0f" % (i * 1000) for i in state.latencies),
                "textures_mb=%.1f" % (textures[0] / 1048576.0),
                "cache_mb=%.1f" % (renpy.display.im.cache.get_total_size() * 4 / 1048576.0),
                "rss_mb=%d" % memory())

            state.intervals = [ ]
            state.latencies = [ ]
            state.render = state.draw = 0.0

        stock_draw = Interface.draw_screen
        stock_wait = Interface.event_wait
        stock_menu = renpy.store.menu
        stock_input = renpy.exports.input
        stock_render = renpy.display.render.render_screen

        def render_screen(*args):
            start = clock()
            rv = stock_render(*args)
            state.render += clock() - start
            return rv

        def draw_screen(self, *args, **kwargs):
            start = clock()
            rendered = state.render
            rv = stock_draw(self, *args, **kwargs)
            now = clock()
            state.draw += now - start - (state.render - rendered)

            if state.advanced is not None:
                state.latencies.append(now - state.advanced)
                if sampler and now - state.advanced > slow:
                    write("slow advance", state.label, "%.0f" % ((now - state.advanced) * 1000))
                    explain("advance", state.advanced, now)
                state.advanced = None
            elif state.last_frame is not None:
                state.intervals.append(now - state.last_frame)

                if now - state.last_frame > slow:
                    write("hitch", state.label, "%.0f" % ((now - state.last_frame) * 1000))
                    if sampler:
                        explain("hitch", state.last_frame, now)

            state.last_frame = now
            return rv

        def event_wait(self):
            state.last_frame = None
            return stock_wait(self)

        def display_menu(items, *args, **kwargs):
            state.menu = True
            state.advanced = None

            try:
                rv = stock_menu(items, *args, **kwargs)
            finally:
                state.menu = False

            state.advanced = clock()
            write("choice", state.label, repr(rv), "of %d" % len(items))
            return rv

        def text_input(prompt, default="", *args, **kwargs):
            rv = stock_input(prompt, default, *args, **kwargs)
            return rv if isinstance(rv, str) else default or "Player"

        def start_interact():
            state.interaction = clock()
            state.last_frame = None

        def periodic():
            now = clock()

            if now - state.flushed > 5:
                flush()

            if not state.menu and now - state.interaction > step:
                state.advanced = now
                state.interaction = now
                renpy.end_interaction(True)

        def label(name, abnormal):
            state.label = name
            write("label", name)

        sampler = None

        if os.environ.get("PLAY_PROBE_STACKS") == "1":
            stacks = open(path + ".stacks", "w")
            gc.callbacks.append(garbage)
            sampler = threading.Thread(target=sample, daemon=True)
            sampler.start()

        Interface.draw_screen = draw_screen
        Interface.event_wait = event_wait
        renpy.display.render.render_screen = render_screen
        renpy.store.menu = display_menu
        renpy.exports.input = text_input

        # The engine picks menu choices with renpy.random, which games use as well.
        choices.Random = renpy.exports.random.Random
        renpy.exports.random = choices

        config.auto_choice_delay = step
        config.start_interact_callbacks.append(start_interact)
        config.periodic_callbacks.append(periodic)
        config.label_callback = label

        if first_label:
            config.label_overrides["start"] = first_label

        exec(os.environ.get("PLAY_PROBE_EXEC", ""), renpy.store.__dict__)
        write("start", renpy.version(), os.environ.get("RENPY_HANDHELD_GPU", ""))
