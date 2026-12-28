#!/bin/sh
# Builds the GPU module for one Ren'Py release into build/<version>/out.
# Usage: tools/build-modules.sh <renpy-version>
# Environment: RENPY_GIT, PYGAME_SDL2_GIT (clone sources; local mirrors work), BUILD_DIR.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
VERSION=${1:?usage: build-modules.sh <renpy-version>}

PINS="$ROOT/versions/$VERSION.env"
[ -f "$PINS" ] || {
    echo "No pins for Ren'Py $VERSION ($PINS)" >&2
    exit 1
}
# shellcheck source=/dev/null
. "$PINS"

RENPY_GIT=${RENPY_GIT:-https://github.com/renpy/renpy.git}
PYGAME_SDL2_GIT=${PYGAME_SDL2_GIT:-https://github.com/renpy/pygame_sdl2.git}
BUILD_DIR=${BUILD_DIR:-$ROOT/build/$VERSION}
PYTHON_IMAGE=${PYTHON_IMAGE:-python:3.9.10-slim-bullseye}
IMAGE=renpy-handheld-build:cython-$CYTHON_VERSION

# Usage: fetch <directory> <url> <tag-or-commit>
fetch() {
    dest=$1 url=$2 revision=$3 pin=refs/pins/$3
    [ -d "$dest/.git" ] || git init -q "$dest"
    git -C "$dest" show-ref -q --verify "$pin" || git -C "$dest" fetch -q --depth 1 "$url" "$revision:$pin"
    git -C "$dest" checkout -q --detach "$pin"
    git -C "$dest" reset -q --hard
    git -C "$dest" clean -qfdx
}

fetch "$BUILD_DIR/src/renpy" "$RENPY_GIT" "$RENPY_TAG"
fetch "$BUILD_DIR/src/pygame_sdl2" "$PYGAME_SDL2_GIT" "$PYGAME_SDL2_TAG"

docker build -q -t "$IMAGE" --build-arg PYTHON_IMAGE="$PYTHON_IMAGE" --build-arg CYTHON_VERSION="$CYTHON_VERSION" "$ROOT/docker" > /dev/null
rm -rf "$BUILD_DIR/gen" "$BUILD_DIR/out"
mkdir -p "$BUILD_DIR/gen" "$BUILD_DIR/out"
docker run --rm --platform linux/arm64 \
    -u "$(id -u):$(id -g)" \
    -v "$BUILD_DIR:/work" \
    -v "$ROOT/docker:/toolkit/docker:ro" -v "$ROOT/native:/toolkit/native:ro" \
    "$IMAGE" sh /toolkit/docker/compile-modules.sh

ls -l "$BUILD_DIR/out"
