#!/bin/sh
# Gives a plain Android 16 emulator the root manager Magisk, so tools/android-journey.py can check the
# looks made with root there. It writes out/android-root/ramdisk.img. Start the emulator again with
# `-ramdisk out/android-root/ramdisk.img` added, and root is there after every restart. The emulator needs
# an image without Google Play, and tools/android-stages.sh comes after this script and not before. The
# argument is the emulator's serial, such as emulator-5554.
set -eu
cd "$(dirname "$0")/.."
serial=$1
sdk="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
adb() { command adb -s "$serial" "$@"; }

work=out/android-root
apk=$work/Magisk-v31.1.apk
rm -rf "$work/push"
mkdir -p "$work/push"
[ -f "$apk" ] || curl -fsSL -o "$apk" https://github.com/topjohnwu/Magisk/releases/download/v31.1/Magisk-v31.1.apk
echo "89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7  $apk" | shasum -a 256 -c - >/dev/null
for tool in busybox init-ld magisk magiskboot magiskinit magiskpolicy; do
    unzip -p "$apk" "lib/arm64-v8a/lib$tool.so" >"$work/push/$tool"
done
unzip -oqj "$apk" 'assets/*.sh' -d "$work/push"
cp "$sdk/system-images/android-36/default/arm64-v8a/ramdisk.img" "$work/push/"

adb root >/dev/null
adb wait-for-device
adb install -r "$apk" >/dev/null
adb shell rm -rf /data/local/tmp/sanguine-root
adb push "$work/push" /data/local/tmp/sanguine-root >/dev/null
# These are the steps of Magisk's own scripts/avd_patch.sh, and the files that its app installs at first use.
adb shell 'set -e; cd /data/local/tmp/sanguine-root; chmod 755 *
    ./magiskboot decompress ramdisk.img ramdisk.cpio; cp ramdisk.cpio plain.cpio
    export KEEPVERITY=true KEEPFORCEENCRYPT=true
    printf "KEEPVERITY=true\nKEEPFORCEENCRYPT=true\nPREINITDEVICE=%s\n" "$(./magisk --preinit-device)" >config
    ./magiskboot compress=xz magisk magisk.xz; ./magiskboot compress=xz init-ld init-ld.xz
    ./magiskboot cpio ramdisk.cpio "add 0750 init magiskinit" "mkdir 0750 overlay.d" "mkdir 0750 overlay.d/sbin" \
        "add 0644 overlay.d/sbin/magisk.xz magisk.xz" "add 0644 overlay.d/sbin/init-ld.xz init-ld.xz" \
        patch "backup plain.cpio" "mkdir 000 .backup" "add 000 .backup/.magisk config"
    ./magiskboot compress=gzip ramdisk.cpio root.img
    mkdir -p /data/adb/magisk; cp busybox magisk magiskboot magiskinit magiskpolicy *.sh /data/adb/magisk/; sync' >/dev/null 2>&1
adb pull /data/local/tmp/sanguine-root/root.img "$work/ramdisk.img" >/dev/null
adb shell rm -rf /data/local/tmp/sanguine-root
echo "$work/ramdisk.img"
