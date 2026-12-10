#!/bin/bash
# Converts gamefiles/ into game/, both in the folder above this one. PortMaster's patcher runs
# this and shows its output.
#
# In the same folder, setup.conf sets
#   FREE_MB       space that the converted files need, in MB
#   MOVE_FOLDERS  folders of the game to move into game/ as they are, separated by spaces
# and profile.json says how to convert the rest.
set -eu

cd "$(dirname "$0")/.."
exec > >(tee setup.log) 2>&1

port=$(basename "$PWD")

fail() {
  echo "PATCH_FAIL_MSG:$1"
  echo "Patching process failed!"
  exit 1
}
trap 'fail "Setup failed. See $port/setup.log."' ERR

MOVE_FOLDERS=
. ./setup.conf

# Turns the converter's "done total" lines into one line per percent.
show_progress() {
  local line percent last=
  while read -r line; do
    if [[ "$line" =~ ^([0-9]+)\ ([0-9]+)$ ]]; then
      percent=$((BASH_REMATCH[1] * 100 / BASH_REMATCH[2]))
      [ "$percent" = "$last" ] || echo "Converting $percent%"
      last=$percent
    elif [ -n "$line" ]; then
      echo "$line"
    fi
  done
}

input=gamefiles/game
[ -d "$input" ] || input=gamefiles

shopt -s nullglob
scripts=("$input"/*.rpa "$input"/*.rpyc "$input"/*.rpy)
[ "${#scripts[@]}" -gt 0 ] || fail "No game files found. Copy the game folder to $port/gamefiles."

for folder in $MOVE_FOLDERS; do
  if [ ! -d "game/$folder" ]; then
    [ -d "$input/$folder" ] || fail "No $folder folder found in $port/$input. Copy the whole game folder."
    mv "$input/$folder" "game/$folder"
  fi
done

if [ ! -f game/data.journal ]; then
  [ "$(df -Pm game | awk 'END {print $4}')" -ge "$FREE_MB" ] || fail "The setup needs $FREE_MB MB of free space."
fi

echo "Converting images and videos for this device."
echo "Keep it charged. If you stop, the next launch continues."

python3 converter/rastc-convert.py --profile profile.json --output game --name data \
  --progress lines "$input"/*.rpa "$input" | show_progress
status=${PIPESTATUS[0]}

case $status in
  0) ;;
  3) echo "The files listed above could not be converted. The game uses them as they are." ;;
  *) fail "The conversion stopped. Launch the game again to continue." ;;
esac

touch game/.converted
echo "Done. You can delete the files in $port/gamefiles."
