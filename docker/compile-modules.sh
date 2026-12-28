#!/bin/sh
# Runs inside the build image. Expects /work/src/{renpy,pygame_sdl2}, writes
# /work/out/_renpy_handheld.<python>.so and /work/out/libGL.so.1.
set -eu

SRC=/work/src
GEN=/work/gen
OUT=/work/out
TAG=$(python3 -c 'import sys; print(sys.implementation.cache_tag)')
PYINC=$(python3 -c 'import sysconfig; print(sysconfig.get_paths()["include"])')

mkdir -p "$GEN/include/pygame_sdl2" "$OUT"

cd "$SRC/pygame_sdl2/src"
for m in rwobject surface display; do
    cython -I../include -Ipygame_sdl2 --3str "pygame_sdl2/$m.pyx" -o "$GEN/pygame_sdl2.$m.c"
    cp "$GEN/pygame_sdl2.${m}_api.h" "$GEN/include/pygame_sdl2/"
done
cp pygame_sdl2/pygame_sdl2.h "$GEN/include/pygame_sdl2/"

# Later releases keep the declarations in src instead of module/include.
cd "$SRC/renpy"
cython -Isrc -Imodule/include -I. --3str -X profile=False /toolkit/native/_renpy_handheld.pyx -o "$GEN/_renpy_handheld.c"
# Python symbols come from the host process, so libpython is not linked.
# shellcheck disable=SC2046 # sdl2-config prints several flags.
cc -shared -fPIC -O2 -fno-strict-aliasing -DNDEBUG -s \
    -I"$PYINC" -I"$GEN/include" -Isrc -Imodule -Imodule/include $(sdl2-config --cflags) \
    "$GEN/_renpy_handheld.c" -o "$OUT/_renpy_handheld.$TAG.so"

# librenpython.so is linked to libGL.so.1 but takes no symbols from it. Firmware with only GLES
# lacks that file, so this empty one lets the engine start.
cc -shared -nostdlib -s -Wl,-soname,libGL.so.1 -x c /dev/null -o "$OUT/libGL.so.1"
