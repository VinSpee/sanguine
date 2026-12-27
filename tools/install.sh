#!/bin/sh
# Builds the app and puts it in ~/Applications, or in the folder you name.
set -eu
to=${1:-"$HOME/Applications"}
cd "$(dirname "$0")/.."
app=$(tools/app.sh)
name=$(basename "$app")
mkdir -p "$to"
rm -rf "$to/$name"
mv "$app" "$to/$name"
echo "Installed $to/$name"
