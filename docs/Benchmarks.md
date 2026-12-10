# Benchmarks

Measured on 2026-12-10 on two handhelds with 1 GB of RAM and a 640x480 screen (Allwinner H700, four
Cortex-A53 cores, Mali-G31). The baseline is the unmodified game on PortMaster's unmodified runtime.

## Results

Games that PortMaster ships. RG35XX-H, muOS 2606, 180 seconds, average of two runs:

| Game | Setup | Peak memory | Lowest free | Typical frame | Frames over 50 ms | Worst frame | Textures |
|--|--|--|--|--|--|--|--|
| Cute Fame: Halloween Bash (8.1.3) | shipped | 577 MB | 357 MB | 9.0 ms | 0.5% | 276 ms | 137 MB |
| | toolkit | 340 MB | 588 MB | 8.8 ms | 0.3% | 209 ms | 19 MB |
| Just Kiss Him Already (8.3.4) | shipped | 289 MB | 601 MB | 108.5 ms | 100% | 637 ms | software |
| | shipped, GPU on | 539 MB | 392 MB | 16.2 ms | 0.1% | 82 ms | 138 MB |
| | toolkit | 283 MB | 648 MB | 13.7 ms | 0.0% | 51 ms | 20 MB |
| Just Kiss Her Already (8.3.4) | shipped | 244 MB | 646 MB | 151.4 ms | 100% | 522 ms | software |
| | shipped, GPU on | 514 MB | 418 MB | 8.7 ms | 0.0% | 57 ms | 115 MB |
| | toolkit | 277 MB | 653 MB | 8.7 ms | 0.0% | 62 ms | 12 MB |

A large game: Slay the Princess - The Pristine Cut, 7.5 GB, made with 8.0.3, on PortMaster's 8.1.3.
RG35XX-SP, muOS 2601, 240 seconds, average of three runs:

| Setup | Peak memory | Lowest free | Typical frame | Frames over 50 ms | Worst frame | Textures |
|--|--|--|--|--|--|--|
| original | does not finish loading, see below | | | | | |
| toolkit | 554 MB | 370 MB | 57.4 ms | 54.1% | 184 ms | 22 MB |
| toolkit and the port's own shader | 573 MB | 352 MB | 20.3 ms | 0.6% | 146 ms | 42 MB |

The shader belongs to the port, not to the toolkit. The game redraws most scenes with a noise shader
that this GPU is too slow for.

**The original does not finish loading.** It reads the scripts of every language, and the memory runs
out first. The test stops a game when less than 120 MB is free, and that happened in all seven runs on
the RG35XX-SP after 82 to 148 seconds: three with the script cache that comes with the game, three
without it, one with a cache written by this runtime. On the RG35XX-H, the kernel ran out of memory and
ended the game after 74 seconds. The toolkit loads one language, in about 15 seconds.

## PortMaster's runtime for Ren'Py 8.3.4

It sets `config.gl_enable = False`, so its games draw in software. With the setting on, the engine stops
with `module 'renpy.config' has no attribute 'mipmap'`: the compiled part comes from a development
version of February or March 2025, the Python files from 8.3.4. Two lines in a game script are enough,
and they gave the rows "GPU on" above:

```renpy
python early hide:
    renpy.config.mipmap = True

define config.gl_enable = True
```

`00handheld_renderer.rpy` does the same. The GPU needs memory for its textures. The toolkit keeps them
compressed, so these games use about as much memory as they did in software.

## Method

- `tools/probe/zz_play_probe.rpy` plays the game by itself. The seed selects the choices, so every setup
  takes the same route. It starts with the same saves and settings each time.
- The games start from the firmware's own menu, through PortMaster's launcher. The order of the setups
  changes between rounds, except for the originals that were added later: the runs of Slay the Princess
  without the cache and with the new one, and the shipped setup of the two 8.3.4 games.
- Memory is `VmRSS` of the game and `MemAvailable`, read every second. "Typical frame" is the median time
  between two frames. "Textures" is the engine's own count at its highest.
- Nothing else ran, the CPU governor was the firmware's default, and no run was slowed by heat.

To repeat a run, copy the probe into the game's `game` folder and add this to the launcher before the
game starts:

```sh
export RENPY_SKIP_SPLASHSCREEN=1 RENPY_SKIP_MAIN_MENU=1
export PLAY_PROBE=/tmp/probe.tsv PLAY_PROBE_SEED=5
```

The PortMaster games used seed 5, Slay the Princess seed 13. `PLAY_PROBE` then holds the frame times.

## Limits

- One kind of processor and one screen size.
- Two or three runs each. Peak memory and typical frames differ by less than 10% between the runs of a setup.
- The probe advances every two seconds. A player who reads takes longer, and one who skips is faster.
