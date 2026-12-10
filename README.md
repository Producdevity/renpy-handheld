# renpy-handheld

Runs Ren'Py games on handhelds with little memory and a slow processor. It works with unmodified
games and engines. Each part can be used alone:

- **Textures** (`runtime/renpy_handheld`, `native`): an add-on for a game's `game` folder. It teaches
  the engine to load ASTC images, which go to the GPU as they are: no PNG decoding, no RGBA copy
  in RAM, no premultiplication at run time. A 1920x1080 image takes 8.3 MB as RGBA and 0.9 MB as
  ASTC 6x6. It also uploads movie frames with less work. Tested with Ren'Py 8.0.3, 8.1.3 and
  8.3.4 on AArch64.
- **Converter** (`converter`, `codec`): compresses the images of a game, re-encodes its movies at
  a lower resolution, and packs or splits archives.
- **Container** (`runtime/renpy_handheld/container.py`): the image file format between the two.

## Use

```sh
tools/build-modules.sh 8.1.3 && tools/build-codec.sh && tools/build-ffmpeg.sh
tools/assemble.sh out 8.1.3
```

Docker is needed for the build. `out` then holds everything:

1. Copy `out/game/` into the game's `game` folder.
2. Convert the game, on the device or on an AArch64 Linux computer:

   ```sh
   python3 out/converter/rastc-convert.py --profile profile.json --output new/game old/game/*.rpa
   ```

3. Start the game with the new archives in place of the old ones.

`tools/build-codec.sh host` builds an encoder for this computer. Pass it with `--encoder`.

An interrupted conversion continues when the same command runs again. New archives are at most
2 GB, so they fit on FAT32 cards. `--repack` splits an archive without converting anything.

## Profile

```json
{ "defaults": { "block": "6x6", "quality": "fastest", "scale": 0.5 },
  "rules": [ { "match": ["gui/*"], "block": "4x4", "scale": 1.0 },
             { "match": ["*.webm"], "action": "movie" },
             { "match": ["*.psd"], "action": "drop" } ] }
```

Run `rastc-convert.py --help` for all settings. What to choose:

- `scale`: on a 640x480 screen, a 1080p game draws its images at a third of their size. The GPU
  then samples the half-size mipmap anyway, so 0.5 looks the same and saves three quarters.
- `block`: 6x6 is a good default. 4x4 for text and thin lines, 8x8 to save more.
- `quality`: `fastest` is 0.2 dB below `fast` at 6x6 and takes about 60% of the time.
- `bounds`: `full` for images that the game loads with `optimize_bounds=False`.

Measured on 40 images of a 1080p game, at the size a 640x360 picture shows them:

| Scale | Block | Size | PSNR, median |
|--|--|--|--|
| 0.5 | 4x4 | 13.8 MB | 40.1 dB |
| 0.5 | 5x5 | 8.8 MB | 39.7 dB |
| 0.5 | 6x6 | 6.1 MB | 39.0 dB |
| 0.5 | 8x8 | 3.5 MB | 37.2 dB |

## How it works

A converted image keeps its name, so scripts do not change. When the engine asks its image
cache for a texture, the runtime reads the container, uploads each mipmap level with
`glCompressedTexImage2D` and hands the engine a texture of the original logical size. The texture
class extends the engine's own, so drawing, shaders, transforms and memory accounting are the
engine's code. Images larger than the maximum texture size are stored as tiles.

Movie frames are uploaded directly as well, with their mask applied on the way. On a Cortex-A53,
this takes 2100x600 masked clips from 29 to 40 fps.

Everything else takes the stock path: ordinary images, dynamic textures, render targets. If the
GPU has no ASTC support, or the engine needs pixels (for `im.` manipulators and similar),
the container is decoded in software.

| Variable | Effect |
|--|--|
| `RENPY_HANDHELD_GPU=0` | decode in software, even if the GPU supports ASTC |
| `RENPY_HANDHELD_LOG=1` | log every image and how it was loaded |

## Another Ren'Py version

The native module uses the engine's internal types, so every release needs its own build. Add
`versions/<version>.env`, run `tools/build-modules.sh <version>` and then the engine tests.

## Tests

```sh
tools/build-codec.sh host
python3 -m unittest discover -s tests/unit
tests/engine/run.sh 8.0.3 8.1.3 8.3.4
```

The engine tests run official Ren'Py builds in Docker, draw the same scenes from PNG and from
ASTC, and compare the pixels, with and without hardware decoding.

`tools/probe/zz_play_probe.rpy` plays any Ren'Py game unattended and reports frame times, memory
and the cause of slow frames.

## Licence

MIT, see [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
