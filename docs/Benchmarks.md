# Benchmarks

Measured on 2026-12-11 on an RG35XX-SP with muOS 2601: 1 GB of RAM, a 640x480 screen and an Allwinner
H700 (four Cortex-A53 cores, Mali-G31). The baseline is the unmodified game on PortMaster's unmodified
runtime. 16.7 ms per frame is 60 FPS, the rate of the screen.

## Results

Games that PortMaster ships. 180 seconds, average of two runs:

| Game | Setup | Peak memory | Lowest free | Typical frame | Frames over 50 ms | Worst frame | Textures |
|--|--|--|--|--|--|--|--|
| Cute Fame: Halloween Bash (8.1.3) | shipped | 566 MB | 336 MB | 16.1 ms | 0.8% | 205 ms | 137 MB |
| | toolkit | 231 MB | 674 MB | 16.2 ms | 0.4% | 201 ms | 19 MB |
| Just Kiss Him Already (8.3.4) | shipped | 297 MB | 569 MB | 131.5 ms | 100% | 738 ms | software |
| | shipped, GPU on | 541 MB | 381 MB | 19.4 ms | 0.3% | 101 ms | 152 MB |
| | toolkit | 173 MB | 725 MB | 17.6 ms | 0.1% | 65 ms | 16 MB |
| Just Kiss Her Already (8.3.4) | shipped | 239 MB | 626 MB | 172.5 ms | 100% | 623 ms | software |
| | shipped, GPU on | 503 MB | 423 MB | 16.7 ms | 0.1% | 71 ms | 127 MB |
| | toolkit | 166 MB | 734 MB | 16.7 ms | 0.1% | 72 ms | 4 MB |

A large game: Slay the Princess - The Pristine Cut, 7.5 GB, made with 8.0.3, on PortMaster's 8.1.3.
240 seconds, average of three runs:

| Setup | Peak memory | Lowest free | Typical frame | Frames over 50 ms | Worst frame | Textures |
|--|--|--|--|--|--|--|
| original | does not finish loading, see below | | | | | |
| toolkit | 402 MB | 516 MB | 56.7 ms | 52.4% | 156 ms | 30 MB |
| toolkit and the port's own shader | 441 MB | 479 MB | 20.3 ms | 0.5% | 107 ms | 39 MB |

The shader belongs to the port, not to the toolkit. The game redraws most scenes with a noise shader
that this GPU is too slow for.

**The original does not finish loading.** It reads the scripts of every language, and the memory runs
out first. The test stops a game when less than 120 MB is free, and that happened in all seven runs
after 82 to 148 seconds: three with the script cache that comes with the game, three without it, one
with a cache written by this runtime. On an RG35XX-H with muOS 2606, the kernel ran out of memory and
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
compressed, so these games use less memory than they did in software: 124 and 73 MB less.

## Method

- `tools/probe/zz_play_probe.rpy` plays the game by itself. The seed selects the choices, so every setup
  takes the same route. It starts with the same saves and settings each time.
- The games start from the firmware's own menu, through PortMaster's launcher. The order of the setups
  changes between rounds. The runs of the original Slay the Princess are from the day before.
- One run of Just Kiss Him Already as shipped was replaced: the device was in use during it, and it was
  slower (192 ms per frame).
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

- One device.
- Two or three runs each. Peak memory and typical frames differ by less than 10% between the runs of a setup.
- The probe advances every two seconds. A player who reads takes longer, and one who skips is faster.
