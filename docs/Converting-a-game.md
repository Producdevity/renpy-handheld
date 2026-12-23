# Converting a game

`rastc-convert.py` compresses the images of a game to ASTC, reduces the resolution of its movies and
packs the result into new archives. The scripts of the game do not change.

```sh
python3 out/converter/rastc-convert.py --profile profile.json --output new/game old/game/*.rpa
```

Replace the archives of the game with the new ones. To continue an interrupted conversion, run the same
command again.

The converter runs on the handheld or on an AArch64 Linux computer. On another computer, build the
encoder with `tools/build-codec.sh host` and add `--encoder build/codec/host/rastc-encode`. Movies also need
an `ffmpeg` with libvpx there.

## Profile

`profile.json` sets how each file is converted. All rules that match a file apply, in order.

```json
{ "defaults": { "block": "6x6", "quality": "fastest", "scale": 0.5 },
  "rules": [ { "match": ["gui/*"], "block": "4x4", "scale": 1.0 },
             { "match": ["*.webm"], "action": "movie" },
             { "match": ["*.psd"], "action": "drop" } ] }
```

| Setting | Recommended value |
|--|--|
| `scale` for images | `0.5` for a 1080p game on a 640x480 screen. The images look the same and take a quarter of the space. |
| `scale` for movies | `0.33` for a 1080p game on a 640x480 screen. Larger movies lower the frame rate. |
| `block` | `6x6` for most images, `4x4` for text and thin lines, `8x8` for smaller files. |
| `quality` | `fastest` on a handheld, `fast` or `medium` on a computer. |
| `mipmaps` | `false` if the game never draws images smaller than their textures. Saves a quarter of the space and time. |
| `bounds` | `full` for images that the game loads with `optimize_bounds=False`. |

For a conversion on the handheld, use `5x5`, `fastest` and no mipmaps. The images look better than with
`6x6` and mipmaps, and the files are 7% larger.

`rastc-convert.py --help` lists all settings.

## FAT32 cards

New archives are at most 2 GB and fit on FAT32 cards. To split an archive without converting its images,
use `--repack`.

## Quality and size

60 images of a 1080p game, at `scale` 0.5 and `quality` `fast`:

| Block | Size | Quality (median PSNR) |
|--|--|--|
| 4x4 | 27.1 MB | 49.3 dB |
| 5x5 | 17.4 MB | 43.1 dB |
| 6x6 | 12.1 MB | 39.1 dB |
| 8x8 | 6.8 MB | 34.3 dB |

Compared with `fast`:

| Quality | Time | PSNR |
|--|--|--|
| `fastest` | 65 to 75% | 0.2 to 0.3 dB lower |
| `medium` | 3 to 4 times as long | at least 1 dB higher |

Movie resolution on an RG35XX-H: a scene with a masked movie went from 18 to 39 FPS when the movie was
reduced from 1050x600 to 700x400.
