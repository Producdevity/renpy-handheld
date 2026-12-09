#!/bin/sh
# Runs inside the build image. Arguments: module names, e.g. renpy.gl2.gl2texture.
# Expects /work/src/{renpy,pygame_sdl2} and writes /work/out/<module>.so.
set -eu

SRC=/work/src
GEN=/work/gen
OUT=/work/out
PYINC=$(python3 -c 'import sysconfig; print(sysconfig.get_paths()["include"])')

mkdir -p "$GEN/include/pygame_sdl2" "$GEN/renpy" "$OUT"

cd "$SRC/pygame_sdl2/src"
for m in rwobject surface display; do
    cython -I../include -Ipygame_sdl2 --3str "pygame_sdl2/$m.pyx" -o "$GEN/pygame_sdl2.$m.c"
    cp "$GEN/pygame_sdl2.${m}_api.h" "$GEN/include/pygame_sdl2/"
done
cp pygame_sdl2/pygame_sdl2.h "$GEN/include/pygame_sdl2/"

cd "$SRC/renpy/module"
for name in "$@"; do
    pyx="../$(echo "$name" | tr . /).pyx"
    c="$GEN/renpy/$name.c"
    cython -Iinclude -I"$GEN/renpy" -I.. --3str -X profile=False -X embedsignature=True "$pyx" -o "$c"
    # Symbols resolve against librenpython.so in the host process, so libpython is not linked.
    cc -shared -fPIC -O2 -g0 -fno-strict-aliasing -DNDEBUG \
        -I"$PYINC" -I"$GEN/include" -I. -Iinclude $(sdl2-config --cflags) \
        "$c" -o "$OUT/$name.so"
    strip --strip-unneeded "$OUT/$name.so"
done
