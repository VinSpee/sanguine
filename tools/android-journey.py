#!/usr/bin/env python3
"""Uses the Android app on an emulator as a person does, and reads the phone's own settings.

    tools/android-journey.py emulator-5554 [scenario ...]

It installs out/sanguine.apk and changes the emulator's color and theme settings, so it refuses a real
phone. On an emulator that tools/android-stages.sh has prepared it also checks warmth and dimness, and on
one that tools/android-root.sh has prepared, the looks made with root. It needs adb, ffmpeg and Google's
Android CLI (`android`).

Source of every check: the ask for the Android app. The grant, gray, the dark theme, the tile and putting
back; "Keep this look?" for 15 seconds; no write to a stage the phone lacks; a changed setting belongs to
whoever changed it; a stop between any two steps loses nothing. The ask for the schedule and the apps
left alone: alarms and no service for the schedule, set again after a restart and a change of the clock or
the time zone; the tile between True color and the hour's look; True color while a listed app is in front.
For root, the ask for the root tier: each mode's exact numbers, Darkroom included; Android's own color
stages off first; the numbers sent again after a change of Android's color and after a restart; a choice
between light and color values; and True color clears the numbers. For a root manager that says no, "on a
rooted phone that grants su": without a yes nothing changes, and the app says why.
"""

import contextlib
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import time

APP = "me.vinspee.sanguine"
TILE = f"{APP}/.LookTile"
APK = pathlib.Path(__file__).parent.parent / "out/sanguine.apk"
GRAY, KIND = "accessibility_display_daltonizer_enabled", "accessibility_display_daltonizer"
WARMTH, NIGHT, SCHEDULE = "night_display_color_temperature", "night_display_activated", "night_display_auto_mode"
LEVEL, DIM = "reduce_bright_colors_level", "reduce_bright_colors_activated"
THEME = "ui_night_mode"
INVERSION = "accessibility_display_inversion_enabled"
KEYS = [KIND, WARMTH, GRAY, NIGHT, LEVEL, DIM, THEME, SCHEDULE, INVERSION]
STAGE_KEYS = [WARMTH, NIGHT, LEVEL, DIM, SCHEDULE]
# After an app has died, Android connects its tile again in 5 seconds, or in 20 when memory is low. A tap waits for that.
TILE_BACK = 30.0
# On a very busy computer, one look at the screen takes up to 10 seconds. So no wait gives up before this many.
LOOKS = 5

serial = sys.argv[1]


def adb(*words):
    return subprocess.run(["adb", "-s", serial, *words], check=True, capture_output=True, text=True).stdout.strip()


def sh(line):
    return adb("shell", line)


def check(right, what):
    if not right:
        raise SystemExit(f"FAILED: {what}")
    print(f"  ok: {what}", flush=True)


def until(ready, what, seconds=8.0):
    end = time.monotonic() + seconds
    looks = 0
    while not ready():
        looks += 1
        if looks >= LOOKS and time.monotonic() > end:
            check(False, f"{what} (now {state()})")
        time.sleep(0.1)
    check(True, what)


def state():
    """The settings, the theme that apps get, and car mode, which is how Sanguine makes Android show a theme."""
    asks = [f"settings get secure {k}" for k in KEYS] + ["am get-config | grep -oE '(not)?night'", "dumpsys uimode | grep -o 'mCarModeEnabled=[a-z]*'"]
    values = sh("; ".join(asks)).split("\n")
    return {k: None if v == "null" else v for k, v in zip([*KEYS, "theme", "car"], values, strict=True)}


def shows(**want):
    now = state()
    return all(now[globals()[k]] == v for k, v in want.items())


def nodes():
    """The words on the screen, with the middle of each and whether it is the selected one."""
    end = time.monotonic() + 60
    while True:
        run = subprocess.run(["android", "layout", f"--device={serial}", "--no-idle", "--flat", "--full"], capture_output=True, text=True)
        found, front = [], False
        # The first call on a new emulator installs a helper there and prints words about that instead.
        for window in json.loads(run.stdout) if run.stdout.startswith("[") else []:
            for n in window["content"]:
                words = n.get("content-desc") or n.get("text")
                if words and n.get("center"):
                    found.append((words, json.loads(n["center"]), "selected" in str(n.get("state")).lower()))
                    front |= window.get("active", False)
        # On a very busy computer, the window in front can come back without its words. Then nobody knows what it shows.
        if front:
            return found
        if time.monotonic() > end:
            check(False, f"the window in front has words (now {run.stdout[:300] or run.stderr[:300]})")


def find(words):
    """A whole text, or the start of one up to a stop or a comma. "Keep" is not "Keep this look?"."""
    return next((at for text, at, _ in nodes() if text == words or text.startswith((words + ".", words + ","))), None)


def wait_for(words, seconds=8.0):
    end = time.monotonic() + seconds
    looks = 0
    while not (spot := find(words)):
        looks += 1
        if looks >= LOOKS and time.monotonic() > end:
            check(False, f'the screen shows "{words}" (now {[text for text, _, _ in nodes()]})')
    return spot


def tap(words):
    x, y = wait_for(words)
    sh(f"input tap {x} {y}")


def allow():
    """Presses the button in a dialog of Android's own, which some images write in capitals."""
    until(lambda: find("Allow") or find("ALLOW"), "Android asks to allow it")
    tap("Allow" if find("Allow") else "ALLOW")


def still(words):
    """The middle of something, once it no longer moves."""
    last = None
    while (spot := wait_for(words)) != last:
        last = spot
        time.sleep(0.3)
    return spot


def seek(words, up=False):
    """The middle of something that can be further down the page, or further up."""
    end = time.monotonic() + 30
    while not find(words) and time.monotonic() < end:
        sh("input swipe 540 900 540 1700 500" if up else "input swipe 540 1700 540 900 500")
    return still(words)


def reach(words, up=False):
    x, y = seek(words, up)
    sh(f"input tap {x} {y}")


def row_on(words):
    return any(selected and (text == words or text.startswith(words + ".")) for text, _, selected in nodes())


def open_app():
    sh(f"am start -W -n {APP}/.MainActivity")


def close_app():
    sh("input keyevent HOME")


def pick(mode, keep=True):
    """Keeps the look if the app asks. The app answers a tap after its last write: with the question, or with the mode's row as the one that is on."""
    open_app()
    reach(mode, up=True)
    if keep:
        until(lambda: find("Keep this look?") or row_on(mode), f"the app answers a tap on {mode}")
        if find("Keep this look?"):
            tap("Keep")


def settled():
    """The note is written and rewritten through a look, so two equal readings are the end of it."""
    last = None
    while (now := state()) != last:
        last = now
        time.sleep(1.2)
    return now


def true_color(before):
    pick("True color", keep=False)
    until(lambda: state() == before, "True color puts every setting back, unset ones included")
    if rooted:
        until(lambda: "note.json" not in sh(f"ls /data/user/0/{APP}/no_backup"), "the note is gone")


def colors(*spots):
    """The colors on the composed screen around some places. Screenshots leave the looks out."""
    with tempfile.TemporaryDirectory() as folder:
        sh("screenrecord --time-limit 1 /data/local/tmp/look.mp4")
        adb("pull", "/data/local/tmp/look.mp4", f"{folder}/look.mp4")
        found = []
        for x, y in spots:
            crop = f"crop=20:20:{x - 10}:{y - 10},scale=1:1:flags=area,format=rgb24"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{folder}/look.mp4", "-vf", crop, "-f", "rawvideo", f"{folder}/rgb"], check=True)
            found.append([round(v / 2.55) for v in pathlib.Path(f"{folder}/rgb").read_bytes()[-3:]])
    return found


def color(words):
    """The color of the chip in a mode's row."""
    return colors((130, seek(words, up=True)[1]))[0]


def near(got, want, off=3):
    return all(abs(g - w) <= off for g, w in zip(got, want, strict=True))


def drive(yes):
    """Android takes car mode from the shell's own user, and not from root."""
    sh(("/system/xbin/su shell " if rooted else "") + f"cmd uimode car {yes}")


def set_clock(at):
    """Android tells the app of a new clock, as it does when the person sets it."""
    sh(f"cmd alarm set-time {at}000")


def today(time_of_day):
    return sh(f"date -d \"$(date +%Y-%m-%d) {time_of_day}\" +%s")


def fresh():
    """A new install with the permission, on a phone with settings of its own."""
    subprocess.run(["adb", "-s", serial, "uninstall", APP], capture_output=True)
    if rooted:
        sh("service call SurfaceFlinger 1015 i32 0")  # A scenario that failed may have left its numbers.
    sh("settings put global auto_time 0; settings put global auto_time_zone 0; cmd alarm set-timezone Etc/GMT")
    set_clock(int(time.time()))
    sh("; ".join(f"settings delete secure {k}" for k in KEYS) + "; cmd uimode night yes; cmd uimode night no; cmd statusbar collapse")
    drive("no")
    sh(f"settings put secure {KIND} 12; settings put secure {GRAY} 1")
    adb("install", str(APK))
    sh(f"pm grant {APP} android.permission.WRITE_SECURE_SETTINGS")
    return settled()


def sends(button, text):
    """The sheet covers the app, so a text that both show counts only once the button is out of sight."""
    reach(button)
    until(lambda: find(text) and not find(button), f'"{button}" opens Android\'s share sheet with {text}')
    sh("input keyevent BACK")
    until(lambda: find(button), "Back closes the share sheet")


def grant():
    before = fresh()
    sh(f"pm revoke {APP} android.permission.WRITE_SECURE_SETTINGS")
    open_app()
    until(lambda: find("sanguine.vinspee.me/android"), "the setup screen names the setup page")
    sends("Send the link to your computer", "https://sanguine.vinspee.me/android/")
    sends("Send the line to your computer", f"adb shell pm grant {APP} android.permission.WRITE_SECURE_SETTINGS")
    close_app()
    sh(f"cmd statusbar add-tile {TILE}")
    x, y = open_tiles()
    sh(f"input tap {x} {y}")
    until(lambda: find("Send the link to your computer"), "a tap on the tile opens the setup screen")
    check(state() == before, "nothing changed without the permission")
    adb("shell", "pm", "grant", APP, "android.permission.WRITE_SECURE_SETTINGS")
    until(lambda: find("Newsprint"), "the looks appear by themselves after the grant")


def gray_put_back():
    before = fresh()
    pick("Newsprint")
    until(lambda: shows(KIND="0", GRAY="1"), "Newsprint turns gray on")
    chip, white = color("Candle"), color("True color")
    parts = [round(100 * c / w) for c, w in zip(chip, white, strict=True)]
    check(max(parts) - min(parts) <= 4, f"Candle's orange chip has the same share of each color: {parts} percent of white")
    true_color(before)
    check(before[KIND] == "12" and before[GRAY] == "1", "your own color correction is on again")


def keep_this_look():
    before = fresh()
    pick("Lamp", keep=False)
    until(lambda: find("Keep this look?"), "the first gray look asks")
    start = time.monotonic()
    check(state() != before, "the look is on while it asks")
    until(lambda: state() == before, "without an answer it goes back", 20)
    check(time.monotonic() - start > 10, f"it went back after {time.monotonic() - start:.0f} seconds, not at once")
    pick("Lamp", keep=False)
    until(lambda: find("Keep this look?"), "it asks again")
    kill()
    check(state() != before, "the look is still on after the app is killed")
    until(lambda: state() == before, "an alarm puts it back with no tap", 90)
    pick("Lamp", keep=False)
    tap("Keep")
    time.sleep(16)
    check(state() != before, "a kept look stays")
    pick("True color", keep=False)
    until(lambda: state() == before, "True color puts it back")
    pick("Lamp", keep=False)
    time.sleep(1)
    check(not find("Keep this look?") and state() != before, "a kept look does not ask again")
    true_color(before)


def unavailable_stages():
    if stages:
        return print("  skipped: this emulator has both stages")
    before = fresh()
    open_app()
    until(lambda: find("Darkroom. Needs root"), "Darkroom says that it needs root")
    for mode in ["Darkroom", "Dusk"]:
        tap(mode)
        time.sleep(0.5)
        check(state() == before, f"a tap on {mode} changes nothing")
    for mode in ["Newsprint", "Lamp", "Candle"]:
        pick(mode)
        now = settled()
        check(now[GRAY] == "1" and all(now[k] == before[k] for k in STAGE_KEYS), f"{mode} writes no Night Light or Extra dim setting")
    white = color("True color")
    check(near(white, [100, 100, 100]), f"white is still white: {white} percent")
    true_color(before)


def dark_theme():
    before = fresh()
    pick("Candle")
    until(lambda: shows(THEME="2") and state()["theme"] == "night", "Candle turns the dark theme on for every app")
    true_color(before)
    # The dark hours are far from now, so the theme does not change by itself during the test.
    hour = int(sh("date +%H"))
    sh(f"cmd uimode time start {(hour + 10) % 24:02}:00; cmd uimode time end {(hour + 12) % 24:02}:00; cmd uimode night custom_schedule")
    # Android holds back every change of theme from the choice of a schedule until the screen turns off.
    sh("input keyevent SLEEP; sleep 1; input keyevent WAKEUP; wm dismiss-keyguard")
    before = settled()
    check(before[THEME] == "3" and before["theme"] == "notnight", "your own theme follows a schedule, and is light now")
    pick("Candle")
    until(lambda: shows(THEME="2") and state()["theme"] == "night", "Candle turns the dark theme on for every app")
    true_color(before)
    check("custom" in sh("cmd uimode night"), "Android follows your schedule again")


def show_tiles():
    """Opens the whole panel. The first call to Android sometimes opens only half of it."""

    def whole():
        sh("cmd statusbar expand-settings; sleep 0.5")
        return find("Display brightness")

    until(whole, "Quick Settings is open")


def open_tiles():
    """The middle of the tile, once the panel has slid in."""
    show_tiles()
    return still("Sanguine")


def close_tiles():
    sh("cmd statusbar collapse")
    until(lambda: not find("Display brightness"), "Quick Settings is closed")


def tile():
    before = fresh()
    sh(f"cmd statusbar add-tile {TILE}")
    pick("Lamp", keep=False)
    wait_for("Keep")
    close_app()
    # The look goes back after 15 seconds. The wait that a tap needs can take most of them on a busy computer.
    show_tiles()
    until(lambda: find("Lamp"), "the tile names the look that is on")
    until(lambda: find("True color") and state() == before, "when nobody keeps the look, the open panel shows that too", 20)
    close_tiles()
    pick("Newsprint")
    look = settled()
    close_app()
    kill()
    x, y = open_tiles()
    sh(f"input tap {x} {y}")
    until(lambda: state() == before, "a tap with the app not running goes to True color", TILE_BACK)
    close_tiles()
    kill()
    x, y = open_tiles()
    sh(f"input tap {x} {y}")
    until(lambda: state() == look, "the next tap goes back to the look", TILE_BACK)
    sh(f"input swipe {x} {y} {x} {y} 1000")
    until(lambda: f"{APP}/{APP}.MainActivity" in sh("dumpsys window | grep mCurrentFocus"), "a long press opens the app")
    true_color(before)


def theirs():
    before = fresh()
    pick("Candle")
    settled()
    close_app()
    kill()
    sh(f"settings put secure {GRAY} 0")
    open_app()
    time.sleep(2)
    check(shows(GRAY="0", THEME="2"), "Sanguine does not turn gray on again")
    true_color(before | {GRAY: "0"})


def kill():
    """SIGKILL needs root. Elsewhere Android ends an app in the background, and only a crash ends one in use.

    A second crash within two minutes would keep Android from starting the app for an alarm.
    """
    # Android may start the app again at once, for an alarm or a change that it watches for.
    process = sh(f"pidof {APP}; true")
    gently = f"for i in 1 2 3 4 5 6; do am kill {APP}; sleep 0.5; pidof {APP} >/dev/null || exit 0; done; am crash {APP}"
    sh(f"kill -9 {process} 2>/dev/null; true" if rooted else gently)
    until(lambda: not process or process != sh(f"pidof {APP}; true"), "the app is dead")


def tap_and_kill(x, y, millis):
    """Kills the app so long after a tap makes it write a new note."""
    seen = f"$(stat -c %i /data/user/0/{APP}/no_backup/note.json 2>/dev/null)"
    return (
        f"pid=$(pidof {APP}); was={seen}; end=$(($(date +%s) + 3)); "
        f'(while [ "{seen}" = "$was" ] && [ $(date +%s) -lt $end ]; do :; done; sleep {millis / 1000}; kill -9 $pid) & '
        f"sleep 0.2; input tap {x} {y}; wait"
    )


def stop_between_steps():
    before = fresh()
    pick("Candle")
    candle = settled()
    true_color(before)
    middles = 0
    # A look takes about 30 ms from its first note.
    stops = range(0, 32, 4) if rooted else [0, 50, 100, 200, 400]
    for stop in stops:
        for mode, end in [("Candle", candle), ("True color", before)]:
            open_app()
            x, y = wait_for(mode)
            sh(tap_and_kill(x, y, stop) if rooted else f"input tap {x} {y}; sleep {stop / 1000}; am crash {APP}")
            now = state()
            middles += now not in (before, candle)
            open_app()
            now = settled()
            check(now in (end, before, candle), f"killed {stop} ms into {mode}, the app finishes")
            if mode == "Candle" and now == before:
                pick("Candle")
                until(lambda: state() == candle, "Candle is on")
        true_color(before)
    count = f"{middles} of {2 * len(stops)} kills came between two steps"
    # A crash from the shell comes too late to aim, so only a rooted emulator can show stops in the middle.
    check(middles >= 4, count) if rooted else print(f"  not checked without root: {count}", flush=True)


def answer(line):
    """What the phone answers, or nothing. While an emulator boots it starts adb once more, which cuts a request off."""
    return subprocess.run(["adb", "-s", serial, "shell", line], capture_output=True, text=True).stdout.strip()


def reboot(open_at_once=False):
    # The way the power menu does it. `adb reboot` stops Android before it has saved the last settings.
    answer("svc power reboot")
    adb("wait-for-disconnect")
    adb("wait-for-device")
    until(lambda: answer("getprop sys.boot_completed") == "1", "the phone is up again", 90)
    if open_at_once:
        # Android refuses it for a moment, until it has unlocked the person's files.
        until(lambda: answer(f"pidof {APP} || am start -n {APP}/.MainActivity >/dev/null 2>&1"), "the app is open")
    if rooted:
        until(lambda: subprocess.run(["adb", "-s", serial, "root"], capture_output=True) and answer("id -u") == "0", "adb has root again", 20)


def restart():
    before = fresh()
    pick("Newsprint")
    look = settled()
    reboot()
    check(settled() == look, "the look stays through a restart")
    true_color(before)


def alarms():
    return len(re.findall(rf"RTC_WAKEUP #\d+: Alarm\{{.* {APP}\}}", sh("dumpsys alarm")))


def watched():
    return f"{APP}/.Watcher" in sh(f"dumpsys activity services {APP}")


def schedule():
    before = fresh()
    if stages:
        # After a restart, Android gives back an Extra dim level only if the person had moved it before.
        dim_in_settings(SWITCH, 300, 700, SWITCH)
        before = settled()
    set_clock(today("18:00:00"))
    looks = {}
    for mode in ["Newsprint", "Lamp", "Candle"]:
        pick(mode)
        looks[mode] = settled()
    reach("Schedule")
    until(lambda: state() == looks["Newsprint"], "at 6 PM the schedule shows Newsprint")
    reach("Let it run in the background")
    allow()
    until(lambda: sh(f"am get-standby-bucket {APP}") == "5", "Android does not hold back the alarms of an app that nobody opens")
    until(lambda: not find("Let it run in the background"), "the app no longer asks for that")
    close_app()
    kill()
    set_clock(today("22:30:00"))
    until(lambda: state() == looks["Candle"], "a new clock changes the look to Candle, with the app not running")
    set_clock(today("06:59:30"))
    kill()
    check(state() == looks["Candle"], "half a minute before 7 AM the look is still Candle")
    until(lambda: state() == looks["Newsprint"], "an alarm changes the look to Newsprint, with the app not running", 90)
    print(f"  the alarm came at {sh('date +%T')}", flush=True)
    check(not watched(), "no service runs for the schedule")

    sh(f"cmd statusbar add-tile {TILE}")
    x, y = open_tiles()
    sh(f"input tap {x} {y}")
    until(lambda: state() == before, "a tap on the tile goes to True color")
    sh(f"input tap {x} {y}")
    until(lambda: state() == looks["Newsprint"], "the next tap goes back to the look of the hour")
    close_tiles()

    kill()
    sh("cmd alarm set-timezone Etc/GMT+8")
    until(lambda: state() == looks["Candle"], "a time zone where it is night changes the look to Candle")
    # In this zone it is 8 PM now. So the real time, at any hour of the day, changes the look right before the restart.
    sh(f"cmd alarm set-timezone Etc/GMT{(time.gmtime().tm_hour - 8) % 24 - 12:+d}")
    # The look is Candle already. Noon comes first, so that the wait for Candle ends only when the app has nothing left to do.
    for at, mode in [("12:00:00", "Newsprint"), ("23:00:00", "Candle")]:
        set_clock(today(at))
        until(lambda: state() == looks[mode], f"at {at} in another time zone the look is {mode}")
    # After a restart with the clock ahead, Android does not say which app is in front until that time comes.
    set_clock(int(time.time()))
    reboot()
    until(lambda: state() == looks["Lamp"], f"after a restart at {sh('date +%R')} the look is Lamp", 60)
    until(lambda: alarms() == 2, "the restart has set the alarms again", 60)
    for at, mode in [("12:00:00", "Newsprint"), ("22:30:00", "Candle")]:
        set_clock(today(at))
        until(lambda: state() == looks[mode], f"after that, {mode} is whole again")
    open_app()
    reach("Schedule")
    until(lambda: alarms() == 0, "without the schedule there is no alarm")
    true_color(before)


def left_alone():
    before = fresh()
    pick("Newsprint")
    look = settled()
    reach("Apps left alone")
    allow()
    reach("Open usage access")
    tap("Permit access to app usage data")
    until(lambda: sh(f"appops get {APP} GET_USAGE_STATS").startswith("GET_USAGE_STATS: allow"), "Android's own page gives usage access")
    check(not watched(), "nothing watches while no app is on the list")
    open_app()
    reach("Choose apps")
    reach("Clock")
    tap("Done")
    until(watched, "the watch starts with the first app on the list")
    clock = "am start -W -a android.intent.action.SHOW_ALARMS"
    for _ in range(2):
        sh(clock)
        until(lambda: state() == before, "an app on the list is in front, in true color")
        close_app()
        until(lambda: state() == look, "the look is back when the app is not in front")
    kill()
    until(watched, "Android starts the watch again after a stop", 60)
    sh(clock)
    until(lambda: state() == before, "the app on the list is in true color again")
    close_app()
    until(lambda: state() == look, "the look is back")
    sh("cmd statusbar expand-notifications")
    tap("True color")
    sh("cmd statusbar collapse")
    until(lambda: state() == before, "the button of the notification goes to True color")
    pick("Newsprint")
    until(lambda: state() == look, "Newsprint is on")
    reach("Apps left alone")
    until(lambda: not watched(), "without the switch nothing watches")
    true_color(before)


def car_mode():
    """The app shows a theme by turning car mode on and off again. Android keeps car mode on for a dead app.

    That moment is too short to aim a kill at, so this sets up what such a stop leaves: car mode and the app's mark.
    """
    before = fresh()
    drive("yes")
    driving = state()
    pick("Candle")
    settled()
    check(state()["car"] == driving["car"] != before["car"], "in a real car, the app leaves car mode on")
    drive("no")
    until(lambda: state()["theme"] == "night", "after the car, Candle's dark theme is on")
    candle = settled()
    true_color(before)
    if not rooted:
        return print("  not checked without root: a stop in the middle of car mode")
    pick("Candle")
    until(lambda: state() == candle, "Candle is on")
    close_app()
    kill()
    drive("yes")
    sh(f"cmd uimode night no; f=/data/user/0/{APP}/no_backup/car; touch $f; restorecon $f")
    sh(f"settings put secure {THEME} 2")
    check(state() != candle, "a stop left the phone in car mode, with the dark theme not on")
    open_app()
    until(lambda: state() == candle, "the app ends car mode, and the dark theme is on")
    true_color(before)


def warmth_and_dim():
    if not stages:
        return print("  skipped: this emulator has neither stage")
    before = fresh()
    dim_in_settings(SWITCH, 300, 700, SWITCH)
    sh(f"settings put secure {SCHEDULE} 1")
    before = settled()
    check(before[LEVEL] and before[DIM] != "1", f"your own Extra dim is off, at level {before[LEVEL]} from Android's Settings")
    # From the phone's own formulas, worked out in core/phone_tests.blood. Without a choice of screen colors
    # every warm look has the 2850 K that Android starts with, and Newsprint's own white is nearer to none.
    looks = [("Newsprint", "4082", [100, 86, 72]), ("Lamp", "2596", [100, 72, 46]), ("Dusk", "3022", [100, 76, 54]), ("Candle", "2596", [70, 51, 32])]
    if one_warmth:
        looks = [("Newsprint", None, [100, 100, 100]), ("Lamp", None, [100, 75, 51]), ("Dusk", None, [100, 75, 51]), ("Candle", None, [70, 52, 36])]
        open_app()
        wait_for("On this phone only Android's own Night Light settings change the warmth")
    for mode, warmth, white in looks:
        pick(mode)
        night = "0" if one_warmth and mode == "Newsprint" else "1"
        until(lambda: shows(WARMTH=warmth, NIGHT=night, SCHEDULE="0"), f"{mode} sets Night Light's switch to {night} and its warmth to {warmth}")
        settled()
        got = color("True color")
        check(near(got, white), f"{mode}: white is {got} percent, near {white}")
    true_color(before)
    time.sleep(2)
    check(state() == before, "your own Extra dim level and Night Light schedule stay")

    dim_in_settings(SWITCH)
    before = settled()
    check(before[DIM] == "1", "your own Extra dim is on")
    pick("Candle")
    until(lambda: shows(DIM="1", LEVEL="50"), "Candle dims to its own level")
    true_color(before)

    pick("Candle")
    settled()
    dim_in_settings(600)
    yours = state()[LEVEL]
    check(yours not in ("50", before[LEVEL]), f"with Candle on, you move Extra dim to {yours} in Android's Settings")
    true_color(before | {LEVEL: yours})


# Red, green and blue at white in percent, and the share of gray, from the plan's table of modes.
MODES = {
    "Newsprint": ([96, 87.7, 76.3], 1), "Dusk": ([100, 79, 53], 0.5), "Lamp": ([100, 70, 35], 1),
    "Candle": ([70, 38, 0], 1), "Darkroom": ([80, 0, 0], 1),
}  # fmt: skip


def light(percent):
    """The light that a color value gives off, by the sRGB standard."""
    v = percent / 100
    return 100 * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)


TABLE = "dumpsys SurfaceFlinger --comp-displays | grep -m1 colorTransformMatrix"


def table(line):
    """Android's color table: how much of drawn red, green and blue goes into each."""
    n = [float(v) for v in re.findall(r"-?\d+\.\d+", line)]
    return n[0:3] + n[4:7] + n[8:11]


def compositor():
    """The table that the compositor holds. It is one frame behind."""
    return table(sh(f"sleep 0.3; {TABLE}"))


def same(one, other):
    return all(abs(a - b) < 0.002 for a, b in zip(one, other, strict=True))


def numbers(mode, counts=lambda percent: percent):
    """The mode's own nine numbers."""
    white, gray = MODES[mode]
    luma = [0.2126, 0.7152, 0.0722]
    return [counts(w) / 100 * (gray * luma[f] + (1 - gray) * (f == to)) for to, w in enumerate(white) for f in range(3)]


def holds(mode, counts=lambda percent: percent):
    return same(compositor(), numbers(mode, counts))


def let_in(yes):
    """Answers for the person in the root manager. It remembers an answer for 3 seconds."""
    uid = sh(f"stat -c %u /data/user/0/{APP}")
    sh(f"magisk --sqlite 'REPLACE INTO policies (uid,policy,until,logging,notification) VALUES({uid},{2 if yes else 1},0,0,0)'")
    time.sleep(4)


def fresh_root(yes=True):
    """A new install that may use root or not."""
    fresh()
    let_in(yes)
    return settled()


def use_root():
    open_app()
    reach("Use root")
    until(lambda: not find("Use root"), "the app uses root")


def needs_root(scenario):
    def run():
        scenario() if manager else print("  skipped: this emulator has no root manager")

    return run


@contextlib.contextmanager
def late_settings():
    """Android tells of a changed setting on a thread of its own. This holds up that thread, and not the app."""
    thread = sh("for t in /proc/$(pidof system_server)/task/*; do grep -q SettingsProvide $t/comm && basename $t; done; true")
    mask = sh(f"taskset -p {thread}").split()[-1]
    busy = sh(f"taskset -p 1 {thread} >/dev/null; for n in $(seq 24); do taskset 1 sh -c 'while [ $SECONDS -lt 30 ]; do :; done' >/dev/null 2>&1 & echo $!; done")
    try:
        yield
    finally:
        sh(f"taskset -p {mask} {thread}; kill {' '.join(busy.split())} 2>/dev/null; true")


@needs_root
def exact_colors():
    fresh_root()
    if stages:
        sh(f"settings put secure {NIGHT} 1")
        dim_in_settings(SWITCH)
        time.sleep(4)
    before, own = settled(), compositor()
    use_root()
    check(state() == before and same(compositor(), own), "the use of root alone changes nothing")
    for mode, (white, _) in MODES.items():
        pick(mode)
        until(lambda: holds(mode), f"{mode}: the compositor holds the mode's own nine numbers")
        now = settled()
        check(all(now[k] in ("0", None) for k in [GRAY, NIGHT, DIM, INVERSION]), "Android's own color stages are off")
        check((now["theme"] == "night") == (mode in ("Candle", "Darkroom")), "only Candle and Darkroom use the dark theme")
        got = color("True color")
        check(near(got, white), f"{mode}: white is {got} percent, near {white}")
    true_color(before)
    until(lambda: same(compositor(), own), "Android's own colors are back")


@needs_root
def sent_again():
    fresh_root()
    use_root()
    pick("Lamp")
    until(lambda: holds("Lamp"), "Lamp is on")
    close_app()
    changes = {"gray": GRAY} | ({"Night Light": NIGHT, "Extra dim": DIM} if stages else {})
    for what, key in changes.items():
        # Android starts a watcher again at once when it is killed at work, and then the app is not dead.
        until(lambda: f"{APP}/.ColorWatch" not in sh(f"dumpsys activity services {APP}"), "the watcher has finished", 20)
        kill()
        # The numbers can be back within half a second, so the phone itself reads the table in that time.
        seen = sh(f"settings put secure {key} 1; for i in $(seq 40); do {TABLE}; sleep 0.02; done").splitlines()
        began = time.monotonic()
        check(any(not same(table(line), numbers("Lamp")) for line in seen), f"you turn on {what} with the app dead, and Android's own color takes over")
        until(lambda: holds("Lamp"), "the numbers come again with no tap", 10)
        time.sleep(7)
        check(holds("Lamp"), f"they are still there {time.monotonic() - began:.0f} seconds after the change")
    kill()
    sh(f"settings put secure {GRAY} 0")
    until(lambda: sh(f"pidof {APP}; true"), "you turn off gray, and Android starts the app")
    kill()
    sh(f"settings put secure {GRAY} 1")
    until(lambda: holds("Lamp"), "killed in the middle of that, the app still sends the numbers after your next change", 15)
    if stages:
        # Android turns Extra dim off at each start, and that change would bring the numbers back by itself.
        sh(f"settings put secure {DIM} 0")
        time.sleep(7)
    yours = settled()
    for how, at_once in [("after a restart", False), ("opened right after a restart, while Night Light fades in", True)]:
        reboot(at_once)
        time.sleep(10)
        until(lambda: holds("Lamp"), f"{how}, the app sends the numbers with no tap")
    check(settled() == yours, "the settings stay as they were through a restart")


@needs_root
def root_put_back():
    fresh_root()
    if stages:
        sh(f"settings put secure {NIGHT} 1")
        time.sleep(4)
    sh(f"settings put secure {KIND} 11")
    time.sleep(1)
    other, changed = settled(), compositor()
    sh(f"settings put secure {KIND} 12")
    time.sleep(1)
    before, own = settled(), compositor()
    yours = "color correction" + (" and Night Light" if stages else "")
    use_root()
    pick("Darkroom")
    until(lambda: holds("Darkroom"), f"Darkroom is on, over your own {yours}")
    true_color(before)
    until(lambda: same(compositor(), own), "Android's own colors are back")
    pick("Darkroom")
    until(lambda: holds("Darkroom"), "Darkroom is on again")
    close_app()
    sh(f"settings put secure {GRAY} 1; settings put secure {KIND} 11" + (f"; settings put secure {NIGHT} 1" if stages else ""))
    time.sleep(8)
    pick("True color", keep=False)
    until(lambda: state() == other, f"True color leaves on the {yours} that you turned on in Darkroom")
    until(lambda: same(compositor(), changed), "Android's own colors are back, with that")


@needs_root
def root_stops():
    before = fresh_root()
    own = compositor()
    use_root()
    pick("Candle")
    candle = settled()
    true_color(before)
    middles = 0
    stops = range(0, 200, 20)
    for stop in stops:
        for mode, end in [("Candle", candle), ("True color", before)]:
            open_app()
            x, y = wait_for(mode)
            sh(tap_and_kill(x, y, stop))
            now = state()
            middles += now not in (before, candle)
            open_app()
            now = settled()
            check(now in (end, before, candle), f"killed {stop} ms into {mode}, the app finishes")
            check(same(compositor(), own) if now == before else holds("Candle"), "the compositor holds the colors that belong to that")
            if mode == "Candle" and now == before:
                pick("Candle")
                until(lambda: state() == candle and holds("Candle"), "Candle is on")
        true_color(before)
        until(lambda: same(compositor(), own), "Android's own colors are back")
    check(middles >= 4, f"{middles} of {2 * len(stops)} kills came between two steps")


@needs_root
def count_choice():
    before = fresh_root()
    use_root()
    pick("Newsprint")
    until(lambda: holds("Newsprint"), "Newsprint's numbers count color values at first")
    seek("The left side")
    x, top = wait_for("Phones apply exact colors in two ways")
    y = (top + wait_for("The left side")[1]) // 2
    left, middle, right = colors((x - 330, y), (x, y), (x + 330, y))
    check(near(left, middle) and right[0] > middle[0] + 20, f"red comes out as {middle} percent, like the left side {left}, and not like the right side {right}")
    reach("The right side")
    until(lambda: holds("Newsprint", light), "the right side sends the numbers that count light")
    until(lambda: not find("The left side"), "the squares go away after the answer")
    seek("Compare the squares again")
    got, off = color("True color"), [light(w) for w in MODES["Newsprint"][0]]
    check(near(got, off), f"on this display that makes white {got} percent, which is too dark")
    kill()
    open_app()
    time.sleep(1)
    check(holds("Newsprint", light) and not find("The left side"), "the choice stays when the app starts again, and nobody asks again")
    reach("Compare the squares again")
    seek("The right side", up=True)
    until(lambda: row_on("The right side"), "the squares come back, with the side that you chose")
    reach("The left side")
    until(lambda: holds("Newsprint"), "the left side sends the numbers that count color values")
    true_color(before)


@needs_root
def root_question():
    before = fresh_root()
    own = compositor()
    # Candle asks about gray and the dark theme here, so only the numbers are left for Darkroom to ask about.
    pick("Candle")
    true_color(before)
    use_root()
    pick("Darkroom", keep=False)
    until(lambda: find("Keep this look?"), "the first look made with root asks")
    start = time.monotonic()
    check(holds("Darkroom"), "Darkroom is on while it asks")
    until(lambda: state() == before and same(compositor(), own), "without an answer Android's own colors are back", 20)
    check(time.monotonic() - start > 8, f"they came back after {time.monotonic() - start:.0f} seconds, not at once")
    pick("Darkroom", keep=False)
    until(lambda: holds("Darkroom"), "it is on again")
    kill()
    until(lambda: state() == before and same(compositor(), own), "with the app killed, Android's own colors come back with no tap", 90)


def root_refused():
    if not manager:
        fresh()
        open_app()
        wait_for("Newsprint")
        check(not find("Use root"), "a phone without root shows nothing about it")
        return
    before = fresh_root(yes=False)
    own = compositor()
    uid = sh(f"stat -c %u /data/user/0/{APP}")

    def says_no():
        return find("Sanguine has no root access")

    def untouched():
        return state() == before and same(compositor(), own)

    open_app()
    reach("Use root")
    until(says_no, "the app says that the root manager refused")
    check(untouched() and find("Use root"), "nothing changed")
    let_in(True)
    use_root()
    let_in(False)
    kill()
    pick("Darkroom", keep=False)
    until(says_no, "root is gone when you pick Darkroom, and the app says so")
    check(not find("Keep this look?") and not row_on("Darkroom"), "it does not ask about a look that it cannot show")
    time.sleep(1)
    check(untouched() and "note.json" not in sh(f"ls /data/user/0/{APP}/no_backup"), "nothing changed")

    let_in(True)
    pick("Darkroom", keep=False)
    until(lambda: holds("Darkroom"), "with root allowed, Darkroom is on")
    let_in(False)
    # The app says it only while it asks. So nothing reads the screen before this, which can take seconds on a busy computer.
    note = sh(f"pkill -9 -u {uid} -x su; cat /data/user/0/{APP}/no_backup/note.json; true")
    check('"trial":true' in note, "root goes away while the app asks about it")
    until(lambda: says_no() and not find("Keep this look?"), "the app says that root is gone, in place of the question")
    until(untouched, "the look that nobody kept goes back all the same", 20)

    let_in(True)
    pick("Darkroom")
    until(lambda: holds("Darkroom"), "with root allowed, Darkroom is on")
    close_app()
    let_in(False)
    kill()
    with late_settings():
        true_color(before)
        until(lambda: same(compositor(), own), "with root taken away again, True color still brings Android's own colors back, on a phone that reads a change late")
    until(lambda: not says_no(), "and the app does not say that anything was refused")
    sh(f"cmd statusbar add-tile {TILE}")
    close_app()
    kill()
    x, y = open_tiles()
    sh(f"input tap {x} {y}")
    until(says_no, "with the app not running, a tap on the tile opens it, and it says why there is no look", TILE_BACK)
    check(untouched(), "nothing changed")
    # Quick Settings starts the app's work, as an alarm or a change of color does at times that are hard to aim at.
    open_tiles()
    close_tiles()
    check(says_no(), "the message stays when the app has worked for the tile")
    close_app()
    # Android can take half a second to stop the app. Someone who is back before that never left it.
    until(lambda: "state=STOPPED" in sh(f"dumpsys activity -p {APP} activities"), "the app is off the screen")
    open_app()
    until(lambda: find("Newsprint") and not says_no(), "the message is gone when you come back to the app")

    let_in(True)
    pick("Darkroom")
    until(lambda: holds("Darkroom"), "with root allowed, Darkroom is on")
    let_in(False)
    kill()
    open_app()
    reach("Stop using root")
    until(untouched, "Stop using root brings everything back too, without root")
    until(lambda: find("Use root") and not says_no(), "and the app does not say that anything was refused")


@needs_root
def root_schedule():
    before = fresh_root()
    own = compositor()
    set_clock(today("18:00:00"))
    use_root()
    for mode in ["Newsprint", "Lamp"]:
        pick(mode)
    reach("Schedule")
    until(lambda: holds("Newsprint"), "at 6 PM the schedule shows Newsprint's own numbers")
    close_app()
    kill()
    set_clock(today("18:59:30"))
    kill()
    check(holds("Newsprint"), "half a minute before 7 PM they are still there")
    until(lambda: holds("Lamp"), "an alarm sends Lamp's own numbers, with the app not running", 90)

    sh(f"appops set {APP} GET_USAGE_STATS allow")
    open_app()
    reach("Apps left alone")
    allow()
    reach("Choose apps")
    reach("Clock")
    tap("Done")
    clock = "am start -W -a android.intent.action.SHOW_ALARMS"
    for _ in range(2):
        sh(clock)
        until(lambda: state() == before and same(compositor(), own), "an app on the list is in front, in Android's own colors")
        close_app()
        until(lambda: holds("Lamp"), "Lamp's numbers are back when the app is not in front")

    let_in(False)
    sh(f"pkill -9 -u $(stat -c %u /data/user/0/{APP}) -x su")
    sh(clock)
    until(lambda: state() == before and same(compositor(), own), "with root taken away, the app on the list still gets Android's own colors")
    close_app()
    time.sleep(3)
    check(state() == before and same(compositor(), own), "and nothing changes after it, because the look needs root")
    open_app()
    until(lambda: find("Sanguine has no root access"), "the app says why Lamp is not on")
    let_in(True)
    close_app()
    open_app()
    until(lambda: holds("Lamp"), "with root allowed again, Lamp is on")
    true_color(before)
    until(lambda: same(compositor(), own), "Android's own colors are back")


SWITCH = "Make screen extra dim"


def dim_in_settings(*acts):
    """Turns Extra dim on or off, or moves it to a place on its slider, as the person does. Only a write by a system app counts as the person's own."""
    sh("am start -W -a android.settings.REDUCE_BRIGHT_COLORS_SETTINGS")
    until(lambda: find("Intensity"), "Android's Extra dim page is open")
    y = [at for words, at, _ in nodes() if words == "Intensity"][-1][1]
    for act in acts:
        tap(act) if act == SWITCH else sh(f"input tap {act} {y}")
        time.sleep(0.5)
    close_app()


ALL = {
    "grant": grant,
    "gray-put-back": gray_put_back,
    "keep-this-look": keep_this_look,
    "unavailable-stages": unavailable_stages,
    "dark-theme": dark_theme,
    "tile": tile,
    "theirs": theirs,
    "stop-between-steps": stop_between_steps,
    "car-mode": car_mode,
    "restart": restart,
    "schedule": schedule,
    "left-alone": left_alone,
    "warmth-and-dim": warmth_and_dim,
    "exact-colors": exact_colors,
    "sent-again": sent_again,
    "root-put-back": root_put_back,
    "root-stops": root_stops,
    "count-choice": count_choice,
    "root-question": root_question,
    "root-refused": root_refused,
    "root-schedule": root_schedule,
}

if sh("getprop ro.kernel.qemu") != "1" and sh("getprop ro.boot.qemu") != "1":
    raise SystemExit("This changes the phone's settings, so it runs on an emulator only.")
rooted = sh("id -u") == "0"
sh("settings put global hide_error_dialogs 1")  # The dialog of a second crash keeps the crashed app running.
stages = sh("cmd overlay lookup android android:bool/config_nightDisplayAvailable") == "true"
manager = "magisk" in sh("which magisk; true")
one_warmth = "Color mode: -1" in sh("dumpsys color_display")
for name in sys.argv[2:] or ALL:
    print(name, flush=True)
    began = time.monotonic()
    ALL[name]()
    print(f"  passed in {time.monotonic() - began:.0f} s", flush=True)
