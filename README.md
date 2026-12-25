# renpy-handheld

renpy-handheld reduces the memory use of Ren'Py games on Linux ARM handhelds and raises the frame rate
of games that render in software. It adds scripts and converted images to a game and runs on
PortMaster's Ren'Py runtimes. The runtime and the scripts of the game stay unmodified.

Results on an RG35XX-SP with 1 GB of RAM:

| Game | Memory before | Memory after | Frame rate before | Frame rate after |
|--|--|--|--|--|
| Cute Fame: Halloween Bash | 566 MB | 231 MB | 60 FPS | 60 FPS |
| Just Kiss Him Already | 297 MB | 173 MB | 8 FPS | 57 FPS |
| Just Kiss Her Already | 239 MB | 166 MB | 6 FPS | 60 FPS |

See [Benchmarks](docs/Benchmarks.md) for all measurements.

Supported: Ren'Py 8.0.3, 8.1.3 and 8.3.4 on AArch64, and PortMaster's build of 8.3.4.

## Parts

Every part is optional. The `.rpy` files go into the game's `game` folder.

| Part | What it does |
|--|--|
| `00handheld_media.rpy`, `renpy-handheld/` | Loads images as compressed ASTC textures. A 1920x1080 image takes 0.9 MB instead of 8.3 MB. Also speeds up movies and scene changes. |
| `00handheld_renderer.rpy` | Turns on GPU rendering in PortMaster's Ren'Py 8.3.4 runtime. Reduces the effects buffer from 128 MB to 22 MB for a 1920x1080 game on a 640x480 screen. |
| `00handheld_language.rpy` | Loads only the scripts of the selected language. |
| `00handheld_startup.rpy` | Reduces dropped frames during garbage collection, autosaves and image loading. |
| `00handheld_saves.rpy` | Makes saving faster and starts autosaves after the new scene is drawn. |
| `00handheld_rollback.rpy` | Shortens the rollback work for each line of dialogue. |
| `00handheld_controls.rpy` | Leaves the Menu button to the firmware. Prevents an error in games with motion controls in console mode. |
| `converter/` | Converts images and movies, and splits archives. Runs on the handheld. |
| `portmaster/` | First-launch setup and launcher functions for PortMaster ports. |

Images that are not converted load as usual. On a GPU without ASTC support, converted images are decoded
in software.

## Building

The build needs Docker.

```sh
tools/build-modules.sh 8.1.3 && tools/build-codec.sh && tools/build-ffmpeg.sh
tools/assemble.sh out 8.1.3
```

The result is in `out`. For PortMaster's Ren'Py 8.3.4 runtime, run
`tools/build-modules.sh` for both `8.3.4` and `8.3.4-python3.12`, then `tools/assemble.sh out 8.3.4`.

## Using it in a port

1. Copy the parts you need from `out/game/` into the port's `game` folder.
2. Copy `out/converter/` and `out/portmaster/` next to the `game` folder.
3. Write a `profile.json`, see [Converting a game](docs/Converting-a-game.md).
4. Write a `setup.conf` with the free space the setup needs, and the folders to move without converting:

   ```sh
   FREE_MB=1800
   MOVE_FOLDERS=audio
   ```

5. In the launcher, run the setup with PortMaster's patcher until `game/.converted` exists:

   ```sh
   export PATCHER_FILE="$GAMEDIR/portmaster/setup"
   ```

6. Start the game with the launcher functions:

   ```sh
   source "$GAMEDIR/portmaster/renpy-functions"
   export RENPY_HANDHELD_LANGUAGE="$GAMEDIR/conf/language"
   renpy_mount renpy_8.1.3
   renpy_run
   renpy_unmount
   ```

Set `RENPY_RENDERER=gles2` on firmware without desktop OpenGL. `renpy_run` adds an empty `libGL.so.1` if
the firmware has none, because Ren'Py does not start without the file.

| Variable | Effect |
|--|--|
| `RENPY_HANDHELD_LANGUAGE` | File that stores the selected language. Required by `00handheld_language.rpy` before Ren'Py 8.3. In those versions, a language change ends the game with exit status 85 and `renpy_run` starts it again. |
| `RENPY_HANDHELD_GPU=0` | Decodes images in software and turns off the faster movie playback, for comparisons. |
| `RENPY_HANDHELD_LOG=1` | Logs each image and how it was loaded. |

## Testing

```sh
tools/build-codec.sh host
python3 -m unittest discover -s tests/unit
tests/engine/run.sh 8.0.3 8.1.3 8.3.4 8.3.4-python3.12
```

The engine tests run Ren'Py in Docker and compare converted images with the originals.

To support another Ren'Py release, add `versions/<version>.env`, run `tools/build-modules.sh <version>` and
run the engine tests.

`tools/probe/zz_play_probe.rpy` plays a game automatically and reports frame times and memory use.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT, see [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
