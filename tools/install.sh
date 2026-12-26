#!/bin/sh
# Builds the app and puts it in ~/Applications, or in the folder you name.
set -eu
to=${1:-"$HOME/Applications"}
cd "$(dirname "$0")/.."
tools/blood.sh build sanguine.mac.main -o out/app
name=$(out/app name)
new="out/$name.app"
rm -rf "$new"
mkdir -p "$new/Contents/MacOS" "$to"
out/app plist > "$new/Contents/Info.plist"
mv out/app "$new/Contents/MacOS/$name"
# Signed on this Mac for this Mac: "-" uses no certificate and no keychain.
codesign --force --sign - "$new"
rm -rf "$to/$name.app"
mv "$new" "$to/$name.app"
echo "Installed $to/$name.app"
