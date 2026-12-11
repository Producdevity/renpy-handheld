# renpy-handheld

Makes Ren'Py games run well on low-memory Linux handhelds. An add-on for PortMaster's Ren'Py
runtimes: it works with unmodified games and engines. Tested on AArch64 with Ren'Py 8.0.3, 8.1.3
and 8.3.4, and with PortMaster's own build of 8.3.4.

Three PortMaster games on an RG35XX-SP use 73 to 335 MB less memory. Two of them drew 6 and 8 frames per
second and now draw 57 to 60. See [the benchmarks](docs/Benchmarks.md).

## Parts

Each part can be used alone. The scripts go into the game's `game` folder.

| Part | What it does |
|--|--|
| `00handheld_media.rpy`, `renpy-handheld/` | Loads images as ASTC. They go to the GPU as they are: no PNG decoding, no RGBA copy in RAM. A 1920x1080 image takes 0.9 MB instead of 8.3 MB. Also uploads movie frames with less work, and draws a new scene before it loads the images for later. |
| `00handheld_renderer.rpy` | Turns the GPU on in PortMaster's runtime for Ren'Py 8.3.4, which draws in software otherwise. Also fits the engine's 128 MB buffer for effects to the screen: 22 MB for a 1920x1080 game at 640x480. |
| `00handheld_language.rpy` | Loads the translation scripts of the selected language only. |
| `00handheld_startup.rpy` | Keeps the garbage collector away from the loaded script and screens, and shortens waits between threads. |
| `00handheld_saves.rpy` | Saves in less time, and after a new choice or scene is drawn instead of before. Also draws an autosave's picture at its own size. |
| `00handheld_rollback.rpy` | Records what rollback needs in less time, for each line of dialogue. |
| `00handheld_controls.rpy` | Leaves the Menu button to the firmware, and adds a constant that games with motion controls need in console mode. |
| `converter/` | Compresses the images of a game, re-encodes its movies at a lower resolution, and packs or splits archives. Runs on the device. |
| `portmaster/` | First-launch setup and launcher functions for a PortMaster port. |

## Build

```sh
tools/build-modules.sh 8.1.3 && tools/build-codec.sh && tools/build-ffmpeg.sh
tools/assemble.sh out 8.1.3
```

Docker is needed for the build. `out` then holds everything. PortMaster's 8.3.4 runtime has another
Python version than the official release, so it needs its own module: run
`tools/build-modules.sh 8.3.4-python3.12` before `tools/assemble.sh out 8.3.4`.

## Use in a port

1. Copy `out/game/` into the port's `game` folder and leave out the scripts you do not want.
2. Copy `out/converter/` and `out/portmaster/` next to it. Write a `profile.json` (see below) and
   a `setup.conf`:

   ```sh
   FREE_MB=1800
   MOVE_FOLDERS=audio
   ```

3. In the launcher, run the setup with PortMaster's patcher until `game/.converted` exists, then
   start the game:

   ```sh
   export PATCHER_FILE="$GAMEDIR/portmaster/setup"

   source "$GAMEDIR/portmaster/renpy-functions"
   export RENPY_HANDHELD_LANGUAGE="$GAMEDIR/conf/language"
   renpy_mount renpy_8.1.3
   renpy_run
   renpy_unmount
   ```

   Set `RENPY_RENDERER=gles2` on firmware without desktop OpenGL. Ren'Py is linked to `libGL.so.1`
   even then, so `renpy_run` adds an empty one after the firmware's own libraries.

| Variable | Effect |
|--|--|
| `RENPY_HANDHELD_LANGUAGE` | File that keeps the selected language. Before Ren'Py 8.3, `00handheld_language.rpy` needs it, and the game ends with status 85 to be started again in another language. `renpy_run` does that. |
| `RENPY_HANDHELD_GPU=0` | Decodes images in software and leaves movies to the engine, for comparisons. |
| `RENPY_HANDHELD_LOG=1` | Logs every image and how it was loaded. |

## Convert a game by hand

```sh
python3 out/converter/rastc-convert.py --profile profile.json --output new/game old/game/*.rpa
```

This runs on the device or on an AArch64 Linux computer. `tools/build-codec.sh host` builds an
encoder for this computer; pass it with `--encoder`. Start the game with the new archives in
place of the old ones.

An interrupted conversion continues when the same command runs again. New archives are at most
2 GB, so they fit on FAT32 cards. `--repack` splits an archive without converting anything.

```json
{ "defaults": { "block": "6x6", "quality": "fastest", "scale": 0.5 },
  "rules": [ { "match": ["gui/*"], "block": "4x4", "scale": 1.0 },
             { "match": ["*.webm"], "action": "movie" },
             { "match": ["*.psd"], "action": "drop" } ] }
```

Run `rastc-convert.py --help` for all settings. What to choose:

- `scale`: on a 640x480 screen, a 1080p game draws its images at a third of their size. The GPU
  then samples the half-size mipmap anyway, so 0.5 looks the same and saves three quarters.
- `scale` for movies: use the size the screen shows, a third for 1080p on 640x480. Every frame is
  decoded and uploaded whole. On an RG35XX-H, a scene with a masked 40 fps clip went from 18 to
  39 fps when the clip shrank from 1050x600 to 700x400.
- `block`: 6x6 is a good default. 4x4 for text and thin lines, 8x8 to save more.
- `quality`: `fastest` is 0.2 to 0.3 dB below `fast` at 5x5 and 6x6 and takes 65 to 75% of the time.
  `medium` is 1 dB or more above `fast` and takes 3 to 4 times as long.
- `mipmaps`: turn them off if the game never shrinks its images below the texture size. This saves
  a quarter of the space and of the time.
- For a conversion on the device, use 5x5 with `fastest` and no mipmaps. It looks better than 6x6
  with mipmaps and is 7% larger.
- `bounds`: `full` for images that the game loads with `optimize_bounds=False`.

Measured on 60 images of a 1080p game at scale 0.5 with `fast`, against the resized image:

| Block | Size | PSNR, median |
|--|--|--|
| 4x4 | 27.1 MB | 49.3 dB |
| 5x5 | 17.4 MB | 43.1 dB |
| 6x6 | 12.1 MB | 39.1 dB |
| 8x8 | 6.8 MB | 34.3 dB |

## How images and movies work

A converted image keeps its name, so scripts do not change. When the engine asks its image
cache for a texture, the runtime reads the container, uploads each mipmap level with
`glCompressedTexImage2D` and hands the engine a texture of the original logical size. The texture
class extends the engine's own, so drawing, shaders, transforms and memory accounting are the
engine's code. Images larger than the maximum texture size are stored as tiles.

Movie frames are uploaded directly as well, with their mask applied on the way. On a Cortex-A53,
this takes 2100x600 masked clips from 29 to 40 fps.

Before each line of dialogue, the engine looks for the images that everything on the screen could show
later, and loads them before it draws. The runtime draws first and does this between the next
frames. An animation is searched once, not again for every line.

Everything else takes the stock path: ordinary images, dynamic textures, render targets. If the
GPU has no ASTC support, or the engine needs pixels (for `im.` manipulators and similar),
the container is decoded in software.

## Development

The native module uses the engine's internal types, so every release needs its own build. Add
`versions/<version>.env`, run `tools/build-modules.sh <version>` and then the engine tests.

```sh
tools/build-codec.sh host
python3 -m unittest discover -s tests/unit
tests/engine/run.sh 8.0.3 8.1.3 8.3.4 8.3.4-python3.12
```

The engine tests run official Ren'Py builds and PortMaster's 8.3.4 in Docker. They draw the
same scenes from PNG and from ASTC and compare the pixels, and they check each script,
including a language change with restart.

`tools/probe/zz_play_probe.rpy` plays any Ren'Py game unattended and reports frame times, memory
and the cause of slow frames.

See [CONTRIBUTING.md](CONTRIBUTING.md) for what belongs here.

## Licence

MIT, see [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
