#!/bin/sh
# Runs the engine tests in an official Ren'Py build, on Mesa's software renderer. 8.3.4-python3.12 is
# PortMaster's runtime.
# Usage: tests/engine/run.sh <renpy-version>...
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
IMAGE=renpy-handheld-engine-test
STATUS=0
PORTMASTER_RUNTIME=https://github.com/PortsMaster/PortMaster-New/releases/download/2025-03-06_1114/renpy_8.3.4.squashfs

# Usage: run_game <project> <output-file> [docker-argument ...]
run_game() {
    project=$1 output=$2
    shift 2
    docker run --rm --platform linux/arm64 -v "$SDK:/sdk" -v "$project:/project" \
        -e RENPY_RENDERER="${RENPY_RENDERER:-gles2}" -e SDL_AUDIODRIVER=dummy -e RENPY_SKIP_SPLASHSCREEN=1 "$@" \
        "$IMAGE" timeout 300 xvfb-run -a -s "-screen 0 ${SCREEN:-1280x720}x24" \
        /sdk/lib/py3-linux-aarch64/python /sdk/renpy.py /project run >> "$output" 2>&1
}

# Usage: fetch_engine <version> <directory>
fetch_engine() {
    mkdir -p "$ROOT/build/sdk"
    case $1 in
        *-python*)
            curl -fsSL "$PORTMASTER_RUNTIME" -o "$ROOT/build/sdk/runtime.squashfs"
            docker run --rm --platform linux/arm64 -u "$(id -u):$(id -g)" -v "$ROOT/build/sdk:/work" "$IMAGE" \
                unsquashfs -q -n -d "/work/$(basename "$2")" /work/runtime.squashfs
            cp "$2/startRENPY.py" "$2/renpy.py"
            ;;
        *) curl -fsSL "https://www.renpy.org/dl/$1/renpy-$1-sdkarm.tar.bz2" | tar xj -C "$ROOT/build/sdk" ;;
    esac
}

report() {
    grep -E "^(ok|FAIL|RESULT|renderer|renpy-handheld)" "$1" | grep -v "reference is\|^ok .*path" || true
    if ! grep -q "^RESULT OK" "$1" || grep -q "^FAIL" "$1"; then
        STATUS=1
        tail -25 "$1"
        cat "$2/traceback.txt" 2> /dev/null || true
    fi
}

test_media() {
    PROJECT="$WORK/media"
    mkdir -p "$PROJECT/game/images"
    cp -R "$WORK/release/game/." "$ROOT/tests/engine/media/." "$PROJECT/game/"

    python3 "$ROOT/tests/engine/media_assets.py" "$WORK/source/astc"
    # A still picture with a side-by-side mask.
    ffmpeg -loglevel error -f lavfi -i "color=gray:s=400x300:r=10:d=2,format=rgb24,geq=r='X*255/W':g='Y*255/H':b=128" \
        -f lavfi -i "color=black:s=400x300:r=10:d=2,drawbox=x=100:y=80:w=200:h=140:c=white:t=fill" \
        -filter_complex hstack -pix_fmt yuv420p -auto-alt-ref 0 -c:v libvpx -crf 4 -b:v 8M "$WORK/source/astc/mask.webm"
    cp -R "$WORK/source/astc" "$PROJECT/game/images/png"
    cat > "$WORK/profile.json" << JSON
{ "defaults": { "block": "4x4", "quality": "thorough" },
  "rules": [ { "match": ["*/large.png"], "max_texture": 512 },
             { "match": ["*/kept.png"], "action": "keep" },
             { "match": ["*.webm"], "action": "movie", "scale": 0.5 } ] }
JSON
    python3 "$ROOT/converter/rastc-convert.py" --encoder "$ROOT/build/codec/host/rastc-encode" --profile "$WORK/profile.json" \
        --progress none --output "$PROJECT/game" "$WORK/source" > /dev/null

    for GPU in 1 0; do
        echo "== Ren'Py $VERSION, images and movies, RENPY_HANDHELD_GPU=$GPU"
        run_game "$PROJECT" "$WORK/media-$GPU.txt" -e RENPY_HANDHELD_GPU="$GPU" || STATUS=1
        report "$WORK/media-$GPU.txt" "$PROJECT"
    done
}

test_scripts() {
    PROJECT="$WORK/scripts"
    mkdir -p "$PROJECT/game" "$WORK/home"
    cp -R "$WORK/release/game/." "$ROOT/tests/engine/scripts/." "$PROJECT/game/"

    echo "== Ren'Py $VERSION, scripts"
    LAUNCH=0 RESULT=85
    while [ "$RESULT" -eq 85 ]; do
        LAUNCH=$((LAUNCH + 1)) RESULT=0
        SCREEN=320x180 run_game "$PROJECT" "$WORK/scripts.txt" -v "$WORK/home:/home/player" -e HOME=/home/player -e LAUNCH="$LAUNCH" \
            -e RENPY_HANDHELD_LANGUAGE=/home/player/language || RESULT=$?
        echo "launch $LAUNCH: exit status $RESULT"
    done
    [ "$RESULT" -eq 0 ] || STATUS=1
    report "$WORK/scripts.txt" "$PROJECT"
}

docker build -q --platform linux/arm64 -t "$IMAGE" "$ROOT/tests/engine" > /dev/null

for VERSION in "$@"; do
    SDK="$ROOT/build/sdk/renpy-$VERSION-sdkarm"
    [ -d "$SDK" ] || fetch_engine "$VERSION" "$SDK"

    WORK="$ROOT/build/engine-test/$VERSION"
    rm -rf "$WORK"
    mkdir -p "$WORK"
    "$ROOT/tools/assemble.sh" "$WORK/release" "${VERSION%-python*}"

    test_scripts
    test_media
done
exit $STATUS
