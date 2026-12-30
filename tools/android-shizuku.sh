#!/bin/sh
# Installs Shizuku on an emulator, so that tools/android-journey.py can check what Sanguine does with it.
# Its argument is the emulator's serial, such as emulator-5554.
set -eu
cd "$(dirname "$0")/.."
serial=$1
version=13.6.0.r1086.2650830c
sha256=6e273ab0e991c4e79bc8b1bbb9b9dd739ccac1a8712a541a214078886b7b790f

apk=out/shizuku-$version.apk
if [ ! -f "$apk" ]; then
    mkdir -p out
    curl -fsSL -o "$apk.part" "https://github.com/RikkaApps/Shizuku/releases/download/v${version%%.r*}/shizuku-v$version-release.apk"
    echo "$sha256  $apk.part" | shasum -a 256 -c - >/dev/null
    mv "$apk.part" "$apk"
fi
[ "$(adb -s "$serial" shell getprop ro.kernel.qemu)$(adb -s "$serial" shell getprop ro.boot.qemu)" != "" ] || { echo "$serial is not an emulator." >&2; exit 1; }
adb -s "$serial" install "$apk" >/dev/null
echo "Shizuku $version is on $serial"
