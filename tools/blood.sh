#!/bin/sh
# Runs the one Blood compiler this project is built with. The first run downloads it into out/ and
# refuses it unless its SHA-256 matches.
set -eu
version=0.0.23
sha256=f211878a859e2c230a952092a10b07979783afc18d68ab321f4ea927c3e34355
[ "$(uname -sm)" = "Darwin arm64" ] || { echo "This project builds only on a Mac with Apple silicon." >&2; exit 1; }

cd "$(dirname "$0")/.."
home="$PWD/out/blood-$version"
if [ ! -x "$home/blood" ]; then
    mkdir -p out
    new=$(mktemp -d out/download.XXXXXX)
    trap 'rm -rf "$new"' EXIT
    curl -fL --silent --show-error -o "$new/blood.tar.gz" \
        "https://github.com/anomalyco/blood/releases/download/v$version/blood-$version-macos-arm64.tar.gz"
    echo "$sha256  $new/blood.tar.gz" | shasum -a 256 -c - >/dev/null || { echo "The downloaded compiler does not match its SHA-256." >&2; exit 1; }
    mkdir "$new/blood"
    tar -xzf "$new/blood.tar.gz" -C "$new/blood"
    mv "$new/blood" "$home"
    rm -rf "$new"
    trap - EXIT
fi
export BLOOD_STD_STORE="$home/std-store"
# The compiler refuses to build until its cache holds the packages that package.lock names, and a Mac
# that never built this project has none. With a full cache this fetches nothing and needs no network.
[ "${1:-}" = pkg ] || "$home/blood" pkg fetch >/dev/null
exec "$home/blood" "$@"
