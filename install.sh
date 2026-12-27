#!/bin/sh
# Downloads the latest Sanguine.dmg, copies Sanguine to Applications, or to the folder you name, and opens it.
#   curl -fsSL https://raw.githubusercontent.com/VinSpee/sanguine/main/install.sh | sh
set -eu

# The work is in a function that the last line calls, so a download of this script that stops halfway
# runs nothing.
main() {
    # The pull request check names the image it just built here.
    url=${SANGUINE_DMG:-https://github.com/VinSpee/sanguine/releases/latest/download/Sanguine.dmg}

    if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" != 1 ]; then
        echo "Sanguine needs a Mac with Apple silicon."
        exit 1
    fi
    macos=$(sw_vers -productVersion)
    if [ "${macos%%.*}" -lt 15 ]; then
        echo "Sanguine needs macOS 15 or later. This Mac has macOS $macos."
        exit 1
    fi
    if pgrep -x Sanguine >/dev/null; then
        echo "Sanguine is running. Quit it from its menu, then run this again."
        exit 1
    fi

    to=${1:-}
    if [ -z "$to" ]; then
        to=/Applications
        # tools/install.sh puts a copy built from source in ~/Applications. Replacing that copy avoids
        # leaving two.
        if [ -d "$HOME/Applications/Sanguine.app" ] || [ ! -w /Applications ]; then
            to=$HOME/Applications
        fi
    fi

    scratch=$(mktemp -d)
    trap clean EXIT
    echo "Downloading Sanguine."
    curl -fsSL -o "$scratch/Sanguine.dmg" "$url"
    mkdir "$scratch/volume"
    hdiutil attach -quiet -nobrowse -noautoopen -readonly -mountpoint "$scratch/volume" "$scratch/Sanguine.dmg"

    mkdir -p "$to"
    rm -rf "$to/Sanguine.app"
    cp -R "$scratch/volume/Sanguine.app" "$to/"
    # curl does not put the quarantine mark on what it downloads. If the image is marked anyway, the
    # copy carries the mark and macOS blocks it.
    /usr/bin/xattr -dr com.apple.quarantine "$to/Sanguine.app"
    echo "Installed $to/Sanguine.app."

    if ! open "$to/Sanguine.app"; then
        echo "macOS did not open $to/Sanguine.app. Open it from Applications."
        exit 1
    fi
    echo "Sanguine is open. Look for the drop in the menu bar."
}

clean() {
    hdiutil detach -quiet -force "$scratch/volume" 2>/dev/null || true
    rm -rf "$scratch"
}

main "$@"
