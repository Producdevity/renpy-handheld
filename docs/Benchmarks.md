# Benchmarks

Memory use and frame rate of four Ren'Py games on an RG35XX-SP, with and without renpy-handheld.
The RG35XX-SP has 1 GB of RAM and a 640x480 screen at 60 Hz.

## Results

| Game | Memory before | Memory after | Frame rate before | Frame rate after |
|--|--|--|--|--|
| Cute Fame: Halloween Bash | 566 MB | 231 MB | 60 FPS | 60 FPS |
| Just Kiss Him Already | 297 MB | 173 MB | 8 FPS | 57 FPS |
| Just Kiss Her Already | 239 MB | 166 MB | 6 FPS | 60 FPS |
| Slay the Princess - The Pristine Cut | Out of memory | 441 MB | Does not load | 49 FPS |

- Before: the game on PortMaster's Ren'Py runtime, unmodified.
- After: the same game and runtime with renpy-handheld. Slay the Princess also uses a faster shader
  from its [port](https://github.com/Producdevity/slay-the-princess-linux-arm-port). With the game's
  own shader it runs at 18 FPS.
- Memory is the highest value during the test. Frame rate is calculated from the median frame time.

## Slay the Princess without renpy-handheld

The game loads the scripts of all its languages and runs out of memory while loading.

| Device | Tests | Result |
|--|--|--|
| RG35XX-SP, muOS 2601 | 7 | Stopped by the test after 82 to 148 seconds, with less than 120 MB free |
| RG35XX-H, muOS 2606 | 1 | Stopped by the system after 74 seconds, out of memory |

With renpy-handheld, the game loads one language in about 15 seconds.

## Games on Ren'Py 8.3.4

PortMaster's Ren'Py 8.3.4 runtime has GPU rendering turned off. Both Just Kiss games use this runtime,
so they run at 6 and 8 FPS. `00handheld_renderer.rpy` turns GPU rendering on.

GPU rendering alone increases memory use, from 297 to 541 MB in Just Kiss Him Already. With compressed
images, the same game uses 173 MB.

## All measurements

| Game and setup | Peak memory | Lowest free memory | Median frame time | Frames over 50 ms | Slowest frame | Textures |
|--|--|--|--|--|--|--|
| **Cute Fame: Halloween Bash** (Ren'Py 8.1.3) | | | | | | |
| Unmodified | 566 MB | 336 MB | 16.1 ms | 0.8% | 205 ms | 137 MB |
| renpy-handheld | 231 MB | 674 MB | 16.2 ms | 0.4% | 201 ms | 19 MB |
| **Just Kiss Him Already** (Ren'Py 8.3.4) | | | | | | |
| Unmodified | 297 MB | 569 MB | 131.5 ms | 100% | 738 ms | None |
| GPU rendering on | 541 MB | 381 MB | 19.4 ms | 0.3% | 101 ms | 152 MB |
| renpy-handheld | 173 MB | 725 MB | 17.6 ms | 0.1% | 65 ms | 16 MB |
| **Just Kiss Her Already** (Ren'Py 8.3.4) | | | | | | |
| Unmodified | 239 MB | 626 MB | 172.5 ms | 100% | 623 ms | None |
| GPU rendering on | 503 MB | 423 MB | 16.7 ms | 0.1% | 71 ms | 127 MB |
| renpy-handheld | 166 MB | 734 MB | 16.7 ms | 0.1% | 72 ms | 4 MB |
| **Slay the Princess** (Ren'Py 8.1.3) | | | | | | |
| renpy-handheld | 402 MB | 516 MB | 56.7 ms | 52.4% | 156 ms | 30 MB |
| renpy-handheld and the port's shader | 441 MB | 479 MB | 20.3 ms | 0.5% | 107 ms | 39 MB |

## Test setup

- Device: RG35XX-SP with muOS 2601 (Allwinner H700, Mali-G31), default CPU governor.
- Date: 2026-12-11. The unmodified Slay the Princess was tested on 2026-12-10.
- Length: three tests of 240 seconds for Slay the Princess, two tests of 180 seconds for the other games.
  The tables show the averages.
- Input: `tools/probe/zz_play_probe.rpy` advances the game every two seconds and makes the same choices in
  every setup. Seed 13 for Slay the Princess, seed 5 for the other games.
- Memory: `VmRSS` of the game and `MemAvailable`, read every second.
- One test of the unmodified Just Kiss Him Already was repeated, because the device was in use during it.

Peak memory and median frame time differed by less than 10% between tests of the same setup. Other
devices can give different results.

To repeat a test, follow the instructions at the top of `tools/probe/zz_play_probe.rpy`.
