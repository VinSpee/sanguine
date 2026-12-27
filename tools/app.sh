#!/bin/sh
# Builds out/Sanguine.app and prints its path. Everything else it says goes to standard error.
set -eu
cd "$(dirname "$0")/.."
tools/blood.sh build sanguine.mac.main -o out/app >&2
name=$(out/app name)
app="out/$name.app"
rm -rf "$app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
out/app plist > "$app/Contents/Info.plist"
cp "brand/$name.icns" "$app/Contents/Resources/$name.icns"
cp brand/menubar/sanguine-*Template*.png "$app/Contents/Resources/"
mv out/app "$app/Contents/MacOS/$name"
# "-" signs with no certificate and no keychain. Apple silicon runs only signed code, and this is enough for it.
codesign --force --sign - "$app"
echo "$app"
