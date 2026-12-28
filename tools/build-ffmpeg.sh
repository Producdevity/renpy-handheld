#!/bin/sh
# Builds build/ffmpeg/ffmpeg: LGPL, static codecs, only what the movie conversion needs.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/versions/ffmpeg.env"
. "$ROOT/versions/8.1.3.env"
. "$ROOT/tools/fetch.sh"
DEPS="$ROOT/build/deps"
mkdir -p "$DEPS" "$ROOT/build/ffmpeg"

fetch "$DEPS/ffmpeg" https://github.com/FFmpeg/FFmpeg.git "$FFMPEG_COMMIT"
fetch "$DEPS/libvpx" https://chromium.googlesource.com/webm/libvpx "$LIBVPX_COMMIT"

IMAGE=renpy-handheld-build:cython-$CYTHON_VERSION
docker build -q -t "$IMAGE" --build-arg CYTHON_VERSION="$CYTHON_VERSION" "$ROOT/docker" > /dev/null
docker run --rm --platform linux/arm64 -u "$(id -u):$(id -g)" -v "$ROOT:/work" "$IMAGE" sh -eu -c '
    JOBS=$(nproc)
    PREFIX=/work/build/ffmpeg/prefix
    mkdir -p /work/build/ffmpeg/libvpx /work/build/ffmpeg/obj

    cd /work/build/ffmpeg/libvpx
    /work/build/deps/libvpx/configure --prefix="$PREFIX" --target=arm64-linux-gcc --disable-shared --enable-static \
        --disable-examples --disable-tools --disable-docs --disable-unit-tests --disable-vp9-encoder \
        --disable-sve --disable-sve2 --disable-neon-dotprod --disable-neon-i8mm
    make -j"$JOBS" && make install

    cd /work/build/ffmpeg/obj
    /work/build/deps/ffmpeg/configure --prefix="$PREFIX" --disable-everything --disable-autodetect --disable-doc --disable-debug \
        --disable-network --disable-avdevice --disable-postproc --disable-ffplay --disable-ffprobe --enable-small \
        --enable-protocol=file --enable-filter=scale,null,format \
        --enable-demuxer=matroska,ogg,mov,avi,mpegps,mpegts,mpegvideo,m4v,flv \
        --enable-decoder=vp8,vp9,theora,h264,mpeg1video,mpeg2video,mpeg4,vorbis,opus,mp3,aac \
        --enable-parser=vp8,vp9,h264,mpegvideo,mpeg4video,vorbis,opus,mpegaudio,aac \
        --enable-muxer=webm --enable-libvpx --enable-encoder=libvpx_vp8 --enable-bsf=vp9_superframe \
        --extra-cflags="-I$PREFIX/include -O3" --extra-ldflags="-L$PREFIX/lib" --extra-libs="-lpthread -lm"
    make -j"$JOBS" ffmpeg
    strip -o /work/build/ffmpeg/ffmpeg ffmpeg
' > "$ROOT/build/ffmpeg/build.log" 2>&1 || {
    tail -30 "$ROOT/build/ffmpeg/build.log" >&2
    exit 1
}
