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

# The compiler sets the lowest macOS the binary runs on. If Info.plist names a lower one, an older Mac
# tries to open the app instead of saying it needs a newer macOS.
built=$(vtool -show-build "$app/Contents/MacOS/$name" | awk '$1 == "minos" { print $2 }')
stated=$(/usr/libexec/PlistBuddy -c 'Print :LSMinimumSystemVersion' "$app/Contents/Info.plist")
if [ "$built" != "$stated" ]; then
    echo "The binary needs macOS $built, but Info.plist says $stated." >&2
    exit 1
fi

# "-" signs with no certificate and no keychain. Apple silicon runs only signed code, and this is enough for it.
codesign --force --sign - "$app"
echo "$app"
