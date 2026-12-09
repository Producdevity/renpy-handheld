#!/bin/sh
# Runs the engine tests in an official Ren'Py build, on Mesa's software renderer.
# Usage: tests/engine/run.sh <renpy-version>...
set -eu

ROOT=$(cd "$(dirname "$0")/../.." && pwd)
IMAGE=renpy-astc-engine-test
STATUS=0

docker build -q --platform linux/arm64 -t "$IMAGE" "$ROOT/tests/engine" >/dev/null

for VERSION in "$@"; do
    SDK="$ROOT/build/sdk/renpy-$VERSION-sdkarm"
    if [ ! -d "$SDK" ]; then
        mkdir -p "$ROOT/build/sdk"
        curl -fsSL "https://www.renpy.org/dl/$VERSION/renpy-$VERSION-sdkarm.tar.bz2" | tar xj -C "$ROOT/build/sdk"
    fi

    WORK="$ROOT/build/engine-test/$VERSION"
    rm -rf "$WORK"
    mkdir -p "$WORK/project/game/images"
    "$ROOT/tools/assemble.sh" "$WORK/release" "$VERSION"
    cp -R "$WORK/release/game/." "$ROOT/tests/engine/game/." "$WORK/project/game/"

    python3 "$ROOT/tests/engine/make_assets.py" "$WORK/source/astc"
    # A still picture with a side-by-side mask.
    ffmpeg -loglevel error -f lavfi -i "color=gray:s=400x300:r=10:d=2,format=rgb24,geq=r='X*255/W':g='Y*255/H':b=128" \
        -f lavfi -i "color=black:s=400x300:r=10:d=2,drawbox=x=100:y=80:w=200:h=140:c=white:t=fill" \
        -filter_complex hstack -pix_fmt yuv420p -auto-alt-ref 0 -c:v libvpx -crf 4 -b:v 8M "$WORK/source/astc/mask.webm"
    cp -R "$WORK/source/astc" "$WORK/project/game/images/png"
    cat > "$WORK/profile.json" <<JSON
{ "defaults": { "block": "4x4", "quality": "thorough" },
  "rules": [ { "match": ["*/large.png"], "max_texture": 512 },
             { "match": ["*.webm"], "action": "movie", "scale": 0.5 } ] }
JSON
    python3 "$ROOT/converter/rastc-convert.py" --encoder "$ROOT/build/codec/host/rastc-encode" --profile "$WORK/profile.json" \
        --progress none --output "$WORK/project/game" "$WORK/source" >/dev/null

    for MODE in 1 0; do
        echo "== Ren'Py $VERSION, RENPY_ASTC=$MODE"
        docker run --rm --platform linux/arm64 -v "$SDK:/sdk" -v "$WORK/project:/project" \
            -e RENPY_ASTC="$MODE" -e RENPY_RENDERER="${RENPY_RENDERER:-gles2}" -e SDL_AUDIODRIVER=dummy -e RENPY_SKIP_SPLASHSCREEN=1 \
            "$IMAGE" timeout 300 xvfb-run -a -s "-screen 0 1280x720x24" \
            /sdk/lib/py3-linux-aarch64/python /sdk/renpy.py /project run > "$WORK/output-$MODE.txt" 2>&1 || STATUS=1
        grep -E "^(ok|FAIL|RESULT|renderer|renpy-astc)" "$WORK/output-$MODE.txt" | grep -v "reference is\|^ok .*path" || true
        grep -q "^RESULT OK" "$WORK/output-$MODE.txt" || { STATUS=1; tail -25 "$WORK/output-$MODE.txt"; cat "$WORK/project/traceback.txt" 2>/dev/null || true; }
    done
done
exit $STATUS
