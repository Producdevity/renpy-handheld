# Functions for the launcher of a Ren'Py port. Source this after PortMaster's control.txt, with
# GAMEDIR set. The game's files are in $GAMEDIR/game.

renpydir="$GAMEDIR/renpy"

# Usage: renpy_mount RUNTIME, for example renpy_8.1.3
renpy_mount() {
  local image="$controlfolder/libs/$1.squashfs"

  if [ ! -f "$image" ]; then
    if [ ! -f "$controlfolder/harbourmaster" ]; then
      pm_message "This port requires the latest PortMaster to run, please go to https://portmaster.games/ for more info."
      sleep 5
      exit 1
    fi
    $ESUDO "$controlfolder/harbourmaster" --quiet --no-check runtime_check "$1.squashfs"
  fi

  $ESUDO mkdir -p "$renpydir"
  renpy_unmount 2>/dev/null
  $ESUDO mount "$image" "$renpydir"
  $ESUDO mount --bind "$GAMEDIR/game" "$renpydir/game"

  export PYTHONHOME="$renpydir/"
  export PYTHONPATH="$renpydir/lib/python3.9"
}

renpy_unmount() {
  $ESUDO umount "$renpydir/game"
  $ESUDO umount "$renpydir"
}

# Runs the game and returns its exit status. Status 85 asks for a restart: the player selected a
# language that was not loaded.
renpy_run() {
  local status=85
  while [ "$status" -eq 85 ]; do
    "$renpydir/startRENPY"
    status=$?
  done
  return "$status"
}
