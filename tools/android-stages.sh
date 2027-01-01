#!/bin/sh
# Turns on Night Light, Extra dim and the always-on display in a plain Android 16 or 17 emulator, whose own
# build has none of them. Then tools/android-journey.py can check warmth, dimness and the sleeping phone there.
# The emulator needs an image without Google Play, and the flag -writable-system or the root manager of
# tools/android-root.sh.
#
#     tools/android-stages.sh emulator-5554             a phone with a choice of screen colors
#     tools/android-stages.sh emulator-5554 one-warmth  a phone without, where only Shizuku can change the warmth
set -eu
cd "$(dirname "$0")/.."
serial=$1
modes='<item>2</item>'
[ "${2:-}" != one-warmth ] || modes=
sdk="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
tools=$(ls -d "$sdk"/build-tools/* | sort -V | tail -n 1)
adb() { command adb -s "$serial" "$@"; }

work=out/android-stages
rm -rf "$work"
mkdir -p "$work/res/values"
cat >"$work/AndroidManifest.xml" <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="me.vinspee.sanguine.stages">
    <application android:hasCode="false" />
    <overlay android:targetPackage="android" android:isStatic="true" android:priority="1" />
</manifest>
XML
# In mode 2 Android uses the same formulas for warmth and dimness as on a phone without modes.
cat >"$work/res/values/values.xml" <<XML
<resources>
    <bool name="config_setColorTransformAccelerated">true</bool>
    <bool name="config_nightDisplayAvailable">true</bool>
    <bool name="config_reduceBrightColorsAvailable">true</bool>
    <integer-array name="config_availableColorModes">$modes</integer-array>
    <string name="config_dozeComponent">com.android.systemui/com.android.systemui.doze.DozeService</string>
    <bool name="config_dozeAlwaysOnDisplayAvailable">true</bool>
</resources>
XML
"$tools/aapt2" compile --dir "$work/res" -o "$work/res.zip"
"$tools/aapt2" link -I "$sdk/platforms/android-36/android.jar" --manifest "$work/AndroidManifest.xml" -o "$work/stages.apk" "$work/res.zip"
"$tools/apksigner" sign --ks "$HOME/.android/debug.keystore" --ks-pass pass:android "$work/stages.apk"

# Asks the phone itself, because adbd can restart as root before its answer gets through.
root() {
    adb root >/dev/null 2>&1 || true
    tries=0
    until [ "$(adb shell id -u 2>/dev/null)" = 0 ]; do
        tries=$((tries + 1))
        [ "$tries" -lt 20 ] || { echo "$serial gives no root. Use an image without Google Play." >&2; exit 1; }
        sleep 1
    done
}
restart() {
    adb reboot
    adb wait-for-disconnect
    adb wait-for-device
    until [ "$(adb shell getprop sys.boot_completed 2>/dev/null)" = 1 ]; do sleep 1; done
    root
}
root
if adb shell which magisk >/dev/null; then
    # What `adb remount` puts over /system hides the root manager's own start, so this goes in as its module.
    module=/data/adb/modules/sanguine-stages
    adb shell mkdir -p "$module/system/product/overlay"
    adb push "$work/stages.apk" "$module/system/product/overlay/sanguine-stages.apk" >/dev/null
    adb shell "echo id=sanguine-stages >$module/module.prop; chcon -R u:object_r:system_file:s0 $module/system"
else
    adb remount >/dev/null 2>&1
    restart
    adb remount >/dev/null 2>&1
    adb push "$work/stages.apk" /product/overlay/sanguine-stages.apk >/dev/null
fi
restart
[ "$(adb shell cmd overlay lookup android android:bool/config_nightDisplayAvailable)" = true ]
[ "$(adb shell cmd overlay lookup android android:bool/config_dozeAlwaysOnDisplayAvailable)" = true ]
echo "Night Light, Extra dim and the always-on display are there in $serial"
