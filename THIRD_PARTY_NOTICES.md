# Third-party notices

`tools/assemble.sh` copies these licences into the release's `licenses` folder.

| Component | Used by | Licence |
|--|--|--|
| [astc-encoder](https://github.com/ARM-software/astc-encoder) | `rastc-encode`, `librastcdec.so` | Apache 2.0 |
| [stb_image](https://github.com/nothings/stb), [stb_image_resize](https://github.com/nothings/stb_image_resize) | `rastc-encode` | MIT or public domain |
| [libwebp](https://chromium.googlesource.com/webm/libwebp) | `rastc-encode` | BSD 3-Clause |
| [FFmpeg](https://ffmpeg.org) | `converter/ffmpeg` | LGPL 2.1 or later |
| [libvpx](https://chromium.googlesource.com/webm/libvpx) | `converter/ffmpeg` | BSD 3-Clause |

`_renpy_handheld.so` is compiled against the headers of
[Ren'Py](https://www.renpy.org/doc/html/license.html) (MIT) and
[pygame_sdl2](https://github.com/renpy/pygame_sdl2) (LGPL 2.1 or later). Neither is included.

The exact versions are in `versions/`, and `tools/build-ffmpeg.sh` rebuilds FFmpeg from source.
