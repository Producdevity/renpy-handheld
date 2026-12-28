# shellcheck shell=sh
# fetch <directory> <repository> <commit>: checks out exactly one commit.
fetch() {
    [ -d "$1/.git" ] || git init -q "$1"
    if [ "$(git -C "$1" rev-parse -q --verify HEAD || true)" != "$3" ]; then
        git -C "$1" fetch -q --depth 1 "$2" "$3"
        git -C "$1" -c advice.detachedHead=false checkout -q FETCH_HEAD
    fi
}
