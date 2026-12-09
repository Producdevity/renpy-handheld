#!/bin/sh
# Assembles a release from the built parts.
# Usage: tools/assemble.sh <output-dir> [renpy-version ...]
#
#   game/        copy into a game's game/ directory
#   converter/   image converter, needs Python 3.6 or later
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
[ "$#" -ge 1 ] || { echo "Usage: assemble.sh <output-dir> [renpy-version ...]" >&2; exit 1; }
OUT=$1; shift
[ "$#" -gt 0 ] || set -- 8.0.3 8.1.3 8.3.4

PKG="$OUT/game/renpy-astc/renpy_astc"
rm -rf "$OUT/game" "$OUT/converter"
mkdir -p "$PKG/native" "$OUT/converter"

cp "$ROOT/runtime/00renpy_astc.rpy" "$OUT/game/"
cp "$ROOT"/runtime/renpy_astc/*.py "$PKG/"
cp "$ROOT/build/codec/aarch64/librastcdec.so" "$PKG/native/"
for v in "$@"; do
    mkdir -p "$PKG/native/$v"
    cp "$ROOT/build/$v/out/_renpy_astc.so" "$PKG/native/$v/"
done

cp "$ROOT/converter/rastc-convert.py" "$ROOT/converter/movies.py" "$ROOT/converter/rpa.py" "$ROOT/build/codec/aarch64/rastc-encode" "$OUT/converter/"
[ ! -x "$ROOT/build/ffmpeg/ffmpeg" ] || cp "$ROOT/build/ffmpeg/ffmpeg" "$OUT/converter/"
