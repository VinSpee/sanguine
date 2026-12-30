#!/bin/sh
# Builds the iPhone shortcuts in site/kit/ and has Apple sign the ones that changed. Needs a Mac signed in
# to iCloud. No developer account, team or certificate takes part: Apple signs with its own certificate and
# keeps a copy of each file that anyone with its iCloud link can open.
# Give paths inside site/kit/ to build only those.
set -eu
cd "$(dirname "$0")/.."
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
mkdir "$scratch/unsigned" "$scratch/signed"
node tools/kit.mjs write "$scratch/unsigned" "$@" > "$scratch/changed"
if [ ! -s "$scratch/changed" ]; then
    echo "Every shortcut is already signed."
    exit 0
fi
for who in "$(id -F)" "$(id -un)" "$(scutil --get ComputerName)"; do
    if grep -rqiF -- "$who" "$scratch/unsigned"; then
        echo "A shortcut names the person or the Mac that builds it. Nothing was signed." >&2
        exit 1
    fi
done
export scratch
failed=0
# Files with the same name are signed one after another. Signed at the same moment, some came back with each
# other's contents and some came back damaged.
sed 's|.*/||' "$scratch/changed" | sort -u | tr '\n' '\0' | xargs -0 -P 4 -I {} sh -uc '
    cd "$scratch/unsigned"
    find . -name "$1" | {
        status=0
        while read -r file; do
            mkdir -p "$scratch/signed/$(dirname "$file")"
            shortcuts sign --mode anyone --input "$file" --output "$scratch/signed/$file" < /dev/null || status=1
        done
        exit $status
    }
' sign {} || failed=1
node tools/kit.mjs accept "$scratch/signed"
if [ "$failed" = 1 ]; then
    echo "Apple did not sign every file. Run this again to sign the rest." >&2
    exit 1
fi
