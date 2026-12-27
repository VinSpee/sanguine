#!/bin/sh
# Takes the quarantine mark off the installed Sanguine, so that macOS opens it, then opens it.
found=
for app in /Applications/Sanguine.app "$HOME/Applications/Sanguine.app"; do
    [ -d "$app" ] || continue
    /usr/bin/xattr -dr com.apple.quarantine "$app" || exit 1
    echo "Unblocked $app."
    [ -n "$found" ] || found=$app
done
if [ -z "$found" ]; then
    echo "Sanguine is not in Applications yet. Drag it there, then run this again."
    exit 1
fi
if ! open "$found"; then
    echo "macOS did not open $found. Open it from Applications."
    exit 1
fi
echo "Sanguine is open. Look for the drop in the menu bar."
