#!/bin/sh
# Builds out/Sanguine.dmg: the app, a link to Applications and the unblock script in a drawn window.
set -eu
cd "$(dirname "$0")/.."
app=$(tools/app.sh)

venv=out/dmg-venv
if ! "$venv/bin/python3" -c 'import ds_store, mac_alias' 2>/dev/null; then
    rm -rf "$venv"
    /usr/bin/python3 -m venv "$venv"
    "$venv/bin/pip" install --quiet --disable-pip-version-check --no-deps --require-hashes -r dmg/requirements.txt
fi

volume_name=Sanguine
scratch=out/dmg-scratch.dmg
volume=out/dmg-volume
clean() {
    hdiutil detach -quiet -force "$volume" 2>/dev/null || true
    rm -rf "$scratch" "$volume"
}
clean
trap clean EXIT
rm -f out/Sanguine.dmg
mkdir "$volume"

# The default mount point is in /Volumes, where a Sanguine image may already be open. Mounting inside
# out/ avoids that clash.
hdiutil create -quiet -size 32m -fs HFS+ -volname "$volume_name" -layout NONE "$scratch"
hdiutil attach -quiet -nobrowse -noautoopen -mountpoint "$volume" "$scratch"
cp -R "$app" "$volume/"
cp "dmg/Unblock Sanguine.command" "$volume/"
# Sets Finder's "Hide extension" flag, so the icon reads "Unblock Sanguine", as the window's text calls it.
xattr -wx com.apple.FinderInfo 0000000000000000001000000000000000000000000000000000000000000000 "$volume/Unblock Sanguine.command"
ln -s /Applications "$volume/Applications"
# The PNGs are committed, because drawing them needs Google Chrome. tools/picture.sh makes them from
# background.svg.
tiffutil -cathidpicheck dmg/background.png dmg/background@2x.png -out "$volume/.background.tiff"
"$venv/bin/python3" dmg/layout.py "$volume" "$volume_name"

# macOS starts this log on every volume it can write to. It does not come back in the finished image,
# because that image is read-only.
rm -rf "$volume/.fseventsd"

# A program that still reads the new volume makes a plain eject fail. Everything is written and flushed
# by then, so forcing the eject loses nothing.
sync
hdiutil detach -quiet "$volume" || hdiutil detach -quiet -force "$volume"
hdiutil convert -quiet "$scratch" -format UDZO -o out/Sanguine.dmg
echo "Built out/Sanguine.dmg"
