#!/bin/sh
# Builds the Android app into out/sanguine.apk. Needs the Android SDK with its NDK, and a JDK 17.
set -eu
cd "$(dirname "$0")/.."
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
: "${ANDROID_NDK_HOME:=$(ls -d "$ANDROID_HOME"/ndk/* 2>/dev/null | sort -V | tail -n 1)}"
[ -d "$ANDROID_NDK_HOME" ] || { echo "Install an NDK in $ANDROID_HOME, or set ANDROID_NDK_HOME." >&2; exit 1; }
export ANDROID_NDK_HOME

# Blood's Android host is C and Java inside its ui packages. The compiler builds C only from the package
# that lists it, so the files come from the copies that package.lock names. The .blood files stay behind,
# because they would count as this package's own.
tools/blood.sh pkg fetch >/dev/null
store() { echo "$HOME/.cache/blood/v1/pkgs/$(sed -n "/name: \"$1\"\$/,/hash:/s/.*blake3:\([0-9a-f]*\).*/\1/p" package.lock)"; }
host=android/ui/host
rm -rf "$host"
mkdir -p "$host/ui/android" "$host/ui/mac"
cp "$(store ui)"/*.h "$host/ui/"
cp "$(store ui)/mac/ui_types.h" "$host/ui/mac/"
cp -R "$(store ui.android)/AndroidApp.h" "$(store ui.android)/host" "$(store ui.android)/java" "$host/ui/android/"

libs=android/app/src/main/jniLibs/arm64-v8a
mkdir -p "$libs" out
tools/blood.sh build sanguine.android.main --release --opt z --lto full --emit cdylib --target android-arm64 -o "$libs/libsanguine.so"

version=$(sed -n 's/^pub const VERSION: str = "\(.*\)"/\1/p' core/about.blood)
(cd android && ./gradlew --quiet --no-daemon assembleRelease -Pversion="$version")
cp android/app/build/outputs/apk/release/app-release.apk out/sanguine.apk
echo "out/sanguine.apk"
