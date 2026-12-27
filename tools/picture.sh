#!/bin/sh
# Renders dmg/background.svg to the two PNGs that tools/dmg.sh puts in the disk image. Needs Google Chrome.
set -eu
cd "$(dirname "$0")/.."
chrome="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
size=$(sed -n 's/.*<svg[^>]* width="\([0-9]*\)" height="\([0-9]*\)".*/\1,\2/p' dmg/background.svg)
for scale in 1 2; do
    [ "$scale" = 1 ] && name=background.png || name=background@2x.png
    # Chrome writes progress lines to standard error on every run. They are shown only when it fails.
    if ! "$chrome" --headless --user-data-dir="$scratch/profile" --allow-file-access-from-files --hide-scrollbars \
        --window-size="$size" --force-device-scale-factor="$scale" \
        --screenshot="$PWD/dmg/$name" "file://$PWD/dmg/background.svg" 2>"$scratch/chrome.log"; then
        cat "$scratch/chrome.log" >&2
        exit 1
    fi
done
