#!/bin/sh
# Renders dmg/background.svg to the two PNGs that tools/dmg.sh puts in the disk image. Needs Google Chrome.
set -eu
cd "$(dirname "$0")/.."
chrome="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
profile=$(mktemp -d)
trap 'rm -rf "$profile"' EXIT
size=$(sed -n 's/.*<svg[^>]* width="\([0-9]*\)" height="\([0-9]*\)".*/\1,\2/p' dmg/background.svg)
for scale in 1 2; do
    [ "$scale" = 1 ] && name=background.png || name=background@2x.png
    "$chrome" --headless --user-data-dir="$profile" --allow-file-access-from-files --hide-scrollbars \
        --window-size="$size" --force-device-scale-factor="$scale" \
        --screenshot="$PWD/dmg/$name" "file://$PWD/dmg/background.svg" 2>/dev/null
done
