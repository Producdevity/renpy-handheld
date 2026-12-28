#!/bin/sh
# Assembles a release from the built parts.
# Usage: tools/assemble.sh <output-dir> [renpy-version ...]
#
# A release includes the modules for all its Python versions.
#
#   game/        copy into a game's game/ directory
#   converter/   converter, needs Python 3.6 or later
#   portmaster/  setup script and launcher functions for a PortMaster port
#                Without .sh, because some frontends list every .sh file as a game.
#   licenses/
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
[ "$#" -ge 1 ] || {
    echo "Usage: assemble.sh <output-dir> [renpy-version ...]" >&2
    exit 1
}
OUT=$1
shift
[ "$#" -gt 0 ] || set -- 8.0.3 8.1.3 8.3.4

PKG="$OUT/game/renpy-handheld/renpy_handheld"
DEPS="$ROOT/build/deps"
rm -rf "$OUT/game" "$OUT/converter" "$OUT/portmaster" "$OUT/licenses"
mkdir -p "$PKG/native" "$OUT/converter" "$OUT/licenses"

cp "$ROOT"/runtime/00handheld_*.rpy "$OUT/game/"
cp "$ROOT"/runtime/renpy_handheld/*.py "$PKG/"
cp "$ROOT/build/codec/aarch64/librastcdec.so" "$PKG/native/"
for v in "$@"; do
    mkdir -p "$PKG/native/$v"
    for build in "$ROOT/build/$v" "$ROOT/build/$v"-python*; do
        [ ! -d "$build" ] || cp "$build"/out/_renpy_handheld.*.so "$PKG/native/$v/"
    done
done

cp "$ROOT/converter/rastc-convert.py" "$ROOT/converter/movies.py" "$ROOT/converter/rpa.py" "$ROOT/build/codec/aarch64/rastc-encode" "$OUT/converter/"

cp -R "$ROOT/portmaster" "$OUT/"
mkdir "$OUT/portmaster/libs.aarch64"
cp "$ROOT/build/$1/out/libGL.so.1" "$OUT/portmaster/libs.aarch64/"

cp "$ROOT/LICENSE" "$OUT/licenses/LICENSE.renpy-handheld.txt"
cp "$DEPS/astc-encoder/LICENSE.txt" "$OUT/licenses/LICENSE.astc-encoder.txt"
cp "$DEPS/stb/LICENSE" "$OUT/licenses/LICENSE.stb.txt"
cp "$ROOT/build/codec/LICENSE.libwebp.txt" "$OUT/licenses/"
if [ -x "$ROOT/build/ffmpeg/ffmpeg" ]; then
    cp "$ROOT/build/ffmpeg/ffmpeg" "$OUT/converter/"
    cp "$DEPS/ffmpeg/COPYING.LGPLv2.1" "$OUT/licenses/LICENSE.ffmpeg.txt"
    cp "$DEPS/libvpx/LICENSE" "$OUT/licenses/LICENSE.libvpx.txt"
fi
