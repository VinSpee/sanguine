#!/usr/bin/env python3
"""Uses the Android app on an emulator as a person does, and reads the phone's own settings.

    tools/android-journey.py emulator-5554 [scenario ...]

It installs out/sanguine.apk and changes the emulator's color and theme settings, so it refuses a real
phone. On an emulator that tools/android-stages.sh has prepared it also checks warmth and dimness. It
needs adb, ffmpeg and Google's Android CLI (`android`).

Source of every check: the ask for the Android app. The grant, gray, the dark theme, the tile and putting
back; "Keep this look?" for 15 seconds; no write to a stage the phone lacks; a changed setting belongs to
whoever changed it; a stop between any two steps loses nothing. The ask for the schedule and the apps
left alone: alarms and no service for the schedule, set again after a restart and a change of the clock or
the time zone; the tile between True color and the hour's look; True color while a listed app is in front.
"""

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
KEYS = [KIND, WARMTH, GRAY, NIGHT, LEVEL, DIM, THEME, SCHEDULE]
STAGE_KEYS = [WARMTH, NIGHT, LEVEL, DIM, SCHEDULE]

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
    while not ready():
        if time.monotonic() > end:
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
    run = subprocess.run(["android", "layout", f"--device={serial}", "--no-idle", "--flat", "--full"], capture_output=True, text=True)
    found = []
    # The first call on a new emulator installs a helper there and prints words about that instead.
    for window in json.loads(run.stdout) if run.stdout.startswith("[") else []:
        for n in window["content"]:
            words = n.get("content-desc") or n.get("text")
            if words and n.get("center"):
                found.append((words, json.loads(n["center"]), "selected" in str(n.get("state")).lower()))
    return found


def find(words):
    """A whole text, or the start of one up to a stop or a comma. "Keep" is not "Keep this look?"."""
    return next((at for text, at, _ in nodes() if text == words or text.startswith((words + ".", words + ","))), None)


def wait_for(words, seconds=8.0):
    end = time.monotonic() + seconds
    while not (spot := find(words)):
        if time.monotonic() > end:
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


def reach(words, up=False):
    """Taps something that can be further down the page, or further up."""
    end = time.monotonic() + 30
    while not find(words) and time.monotonic() < end:
        sh("input swipe 540 900 540 1700 500" if up else "input swipe 540 1700 540 900 500")
    x, y = still(words)
    sh(f"input tap {x} {y}")


def row_on(mode):
    return any(selected and text.startswith(mode + ".") for text, _, selected in nodes())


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


def color(words):
    """The color on the composed screen of the chip in a mode's row. Screenshots leave the looks out."""
    spot = wait_for(words)
    with tempfile.TemporaryDirectory() as folder:
        sh("screenrecord --time-limit 1 /data/local/tmp/look.mp4")
        adb("pull", "/data/local/tmp/look.mp4", f"{folder}/look.mp4")
        crop = f"crop=20:20:120:{spot[1] - 10},scale=1:1:flags=area,format=rgb24"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{folder}/look.mp4", "-vf", crop, "-f", "rawvideo", f"{folder}/rgb"], check=True)
        frames = pathlib.Path(f"{folder}/rgb").read_bytes()
    return [round(v / 2.55) for v in frames[-3:]]


def near(got, want, off=3):
    return all(abs(g - w) <= off for g, w in zip(got, want, strict=True))


def drive(yes):
    """Android takes car mode from the shell's own user, and not from root."""
    sh(("su shell " if rooted else "") + f"cmd uimode car {yes}")


def set_clock(at):
    """Android tells the app of a new clock, as it does when the person sets it."""
    sh(f"cmd alarm set-time {at}000")


def today(time_of_day):
    return sh(f"date -d \"$(date +%Y-%m-%d) {time_of_day}\" +%s")


def fresh():
    """A new install with the permission, on a phone with settings of its own."""
    subprocess.run(["adb", "-s", serial, "uninstall", APP], capture_output=True)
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


def open_tiles():
    """The middle of the tile, once the whole panel has slid in. The first call sometimes opens only half of it."""
    end = time.monotonic() + 8
    while not find("Display brightness") and time.monotonic() < end:
        sh("cmd statusbar expand-settings")
        time.sleep(0.5)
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
    open_tiles()
    until(lambda: find("Lamp"), "the tile names the look that is on")
    until(lambda: find("True color") and state() == before, "when nobody keeps the look, the open panel shows that too", 20)
    close_tiles()
    pick("Newsprint")
    look = settled()
    close_app()
    kill()
    x, y = open_tiles()
    sh(f"input tap {x} {y}")
    until(lambda: state() == before, "a tap with the app not running goes to True color")
    close_tiles()
    kill()
    x, y = open_tiles()
    sh(f"input tap {x} {y}")
    until(lambda: state() == look, "the next tap goes back to the look")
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
    gently = f"for i in 1 2 3 4 5 6; do am kill {APP}; sleep 0.5; pidof {APP} >/dev/null || exit 0; done; am crash {APP}"
    sh(f"kill -9 $(pidof {APP}) 2>/dev/null; true" if rooted else gently)
    until(lambda: not sh(f"pidof {APP}; true"), "the app is dead")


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


def reboot():
    adb("reboot")
    adb("wait-for-disconnect")
    adb("wait-for-device")
    until(lambda: sh("getprop sys.boot_completed") == "1", "the phone is up again", 90)
    if rooted:
        # adbd can restart as root before its answer gets through, so the phone itself says when it has.
        subprocess.run(["adb", "-s", serial, "root"], capture_output=True)
        user = ["adb", "-s", serial, "shell", "id -u"]
        until(lambda: subprocess.run(user, capture_output=True, text=True).stdout.strip() == "0", "adb is root again", 20)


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
    # After a restart with the clock ahead, Android does not say which app is in front until that time comes.
    set_clock(int(time.time()))
    reboot()
    hour = int(sh("date +%H"))
    mode = "Newsprint" if 7 <= hour < 19 else "Lamp" if 19 <= hour < 22 else "Candle"
    # Android turns Extra dim off in each restart, and what something else changes stays until the next look.
    look = looks[mode] | ({DIM: "0"} if looks[mode][DIM] == "1" else {})
    until(lambda: state() == look, f"after a restart at {sh('date +%R')} the look is {mode}", 60)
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
}

if sh("getprop ro.kernel.qemu") != "1" and sh("getprop ro.boot.qemu") != "1":
    raise SystemExit("This changes the phone's settings, so it runs on an emulator only.")
rooted = sh("id -u") == "0"
sh("settings put global hide_error_dialogs 1")  # The dialog of a second crash keeps the crashed app running.
stages = sh("cmd overlay lookup android android:bool/config_nightDisplayAvailable") == "true"
one_warmth = "Color mode: -1" in sh("dumpsys color_display")
for name in sys.argv[2:] or ALL:
    print(name, flush=True)
    began = time.monotonic()
    ALL[name]()
    print(f"  passed in {time.monotonic() - began:.0f} s", flush=True)
