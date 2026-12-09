#!/bin/bash
# Device smoke launcher. GAMEDIR, RUNTIME and RENPY_ASTC_DISABLE come from smoke.env.
XDG_DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
if [ -d /opt/system/Tools/PortMaster/ ]; then controlfolder=/opt/system/Tools/PortMaster
elif [ -d /opt/tools/PortMaster/ ]; then controlfolder=/opt/tools/PortMaster
elif [ -d "$XDG_DATA_HOME/PortMaster/" ]; then controlfolder="$XDG_DATA_HOME/PortMaster"
else controlfolder=/roms/ports/PortMaster; fi
source "$controlfolder/control.txt"
[ -f "$controlfolder/mod_${CFW_NAME}.txt" ] && source "$controlfolder/mod_${CFW_NAME}.txt"
get_controls

source "$(dirname "$0")/smoke.env"
cd "$GAMEDIR" || exit 1
> "$GAMEDIR/log.txt" && exec > >(tee "$GAMEDIR/log.txt") 2>&1
echo "smoke: $DEVICE_NAME ($DEVICE_CPU), $CFW_NAME $CFW_VERSION, ${DISPLAY_WIDTH}x${DISPLAY_HEIGHT}, runtime $RUNTIME"

mkdir -p "$GAMEDIR/conf"
export XDG_DATA_HOME="$GAMEDIR/conf"
bind_directories ~/.renpy/ "$GAMEDIR/conf/"

renpydir="$GAMEDIR/renpy"
$ESUDO mkdir -p "$renpydir"
$ESUDO umount "$renpydir/game" 2>/dev/null || true
$ESUDO umount "$renpydir" 2>/dev/null || true
$ESUDO mount "$controlfolder/libs/$RUNTIME.squashfs" "$renpydir"
$ESUDO mount --bind "$GAMEDIR/game" "$renpydir/game"

export SDL_GAMECONTROLLERCONFIG="$sdl_controllerconfig"
export PYTHONHOME="$renpydir/"
export PYTHONPATH="$renpydir/lib/python3.9"
export RENPY_ASTC_DISABLE RENPY_RENDERER=gles2
[ -f "$controlfolder/libgl_${CFW_NAME}.txt" ] && source "$controlfolder/libgl_${CFW_NAME}.txt" || source "$controlfolder/libgl_default.txt"

python="$renpydir/lib/py3-linux-aarch64/python"
pm_platform_helper "$python"
timeout -k 3 60 "$python" "$GAMEDIR/renpy-astc/boot.py" "$renpydir"
echo "smoke: exit=$?"

$ESUDO umount "$renpydir/game"
$ESUDO umount "$renpydir"
$ESUDO umount ~/.renpy
pm_finish
