#!/bin/sh
# Builds the GPU module for one Ren'Py release into build/<version>/out.
# Usage: tools/build-modules.sh <renpy-version>
# Environment: RENPY_GIT, PYGAME_SDL2_GIT (clone sources; local mirrors work), BUILD_DIR.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
VERSION=${1:?usage: build-modules.sh <renpy-version>}

PINS="$ROOT/versions/$VERSION.env"
[ -f "$PINS" ] || { echo "No pins for Ren'Py $VERSION ($PINS)" >&2; exit 1; }
. "$PINS"

RENPY_GIT=${RENPY_GIT:-https://github.com/renpy/renpy.git}
PYGAME_SDL2_GIT=${PYGAME_SDL2_GIT:-https://github.com/renpy/pygame_sdl2.git}
BUILD_DIR=${BUILD_DIR:-$ROOT/build/$VERSION}
IMAGE=renpy-handheld-build:cython-$CYTHON_VERSION

fetch() {
    dest=$1 url=$2 tag=$3
    if [ ! -d "$dest/.git" ]; then
        git -c advice.detachedHead=false clone -q --depth 1 --branch "$tag" "$url" "$dest"
    fi
    git -C "$dest" -c advice.detachedHead=false checkout -q "$tag"
    git -C "$dest" reset -q --hard
    git -C "$dest" clean -qfdx
}

fetch "$BUILD_DIR/src/renpy" "$RENPY_GIT" "$RENPY_TAG"
fetch "$BUILD_DIR/src/pygame_sdl2" "$PYGAME_SDL2_GIT" "$PYGAME_SDL2_TAG"

docker build -q -t "$IMAGE" --build-arg CYTHON_VERSION="$CYTHON_VERSION" "$ROOT/docker" >/dev/null
rm -rf "$BUILD_DIR/gen" "$BUILD_DIR/out"
mkdir -p "$BUILD_DIR/gen" "$BUILD_DIR/out"
docker run --rm --platform linux/arm64 \
    -u "$(id -u):$(id -g)" \
    -v "$BUILD_DIR:/work" \
    -v "$ROOT/docker:/toolkit/docker:ro" -v "$ROOT/native:/toolkit/native:ro" \
    "$IMAGE" sh /toolkit/docker/compile-modules.sh

ls -l "$BUILD_DIR/out"
