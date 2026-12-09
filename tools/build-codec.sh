#!/bin/sh
# Builds the encoder and the software decoder into build/codec/<platform>.
# Usage: tools/build-codec.sh [aarch64|host]
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
PLATFORM=${1:-aarch64}
. "$ROOT/versions/codec.env"
. "$ROOT/versions/8.1.3.env"
DEPS="$ROOT/build/deps"
mkdir -p "$DEPS" "$ROOT/build/codec"

fetch() {
    dest=$1 url=$2 commit=$3
    [ -d "$dest/.git" ] || git init -q "$dest"
    if [ "$(git -C "$dest" rev-parse -q --verify HEAD || true)" != "$commit" ]; then
        git -C "$dest" fetch -q --depth 1 "$url" "$commit"
        git -C "$dest" -c advice.detachedHead=false checkout -q FETCH_HEAD
    fi
}
fetch "$DEPS/astc-encoder" https://github.com/ARM-software/astc-encoder.git "$ASTCENC_COMMIT"
fetch "$DEPS/stb" https://github.com/nothings/stb.git "$STB_COMMIT"
fetch "$DEPS/stb_image_resize" https://github.com/nothings/stb_image_resize.git "$STB_RESIZE_COMMIT"

case "$PLATFORM" in
    host)
        make -C "$ROOT/codec" -j4 OUT="$ROOT/build/codec/host" ;;
    aarch64)
        IMAGE=renpy-astc-build:cython-$CYTHON_VERSION
        docker build -q -t "$IMAGE" --build-arg CYTHON_VERSION="$CYTHON_VERSION" "$ROOT/docker" >/dev/null
        docker run --rm --platform linux/arm64 -u "$(id -u):$(id -g)" -v "$ROOT:/work" "$IMAGE" \
            make -C /work/codec -j4 OUT=/work/build/codec/aarch64 \
            WEBP_CFLAGS= WEBP_LIBS=-l:libwebp.a EXTRA_LDFLAGS="-static-libstdc++ -static-libgcc -s" ;;
    *) echo "Unknown platform $PLATFORM" >&2; exit 1 ;;
esac
