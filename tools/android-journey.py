#!/usr/bin/env python3
"""Uses the Android app on an emulator as a person does, and reads the phone's own settings.

    tools/android-journey.py emulator-5554 [scenario ...]

It installs out/sanguine.apk and changes the emulator's color and theme settings, so it refuses a real
phone. On an emulator that tools/android-stages.sh has prepared it also checks warmth, dimness and the always-on
display; on one that has Shizuku from tools/android-shizuku.sh, what Sanguine does as the shell user; and on one that
tools/android-root.sh has prepared, the looks made with root. It needs adb, ffmpeg and Google's Android CLI
(`android`).

Source of every check: the ask for the Android app. The grant, gray, the dark theme, the tile and putting
back; "Keep this look?" for 15 seconds; no write to a stage the phone lacks; a changed setting belongs to
whoever changed it; a stop between any two steps loses nothing. The ask for the schedule and the apps
left alone: alarms for the schedule, set again after a restart and a change of the clock or the time zone; the
tile between True color and the hour's look; True color while a listed app is in front. The ask for a
schedule that the person edits, "make the schedule customizable from within the app" and "add dark room to the
schedule", and its plan: a start that you move, by the clock or by the sun; steps that you add and remove; a
step that waits leaves the one before it on; the location only after your tap, only while the app is open and to a
tenth of a degree, and without one the clock time; no other new permission; an update keeps the first three steps.
The ask for a preset day: "preset the schedule with every step", "drag and drop them to move them around", "set the
schedule by selecting a new time" and "set a time that the schedule ends".
Of every check whose scenario starts with "aod", the ask about the always-on display, "I want to not have filters
apply to" it, and its plan: a color filter may be on only while the phone is awake, and a message can turn the
display on while it sleeps; the dark theme and 60 Hz stay; a step of the schedule shows at the next wake, and no
question starts; the filter is gone within 1 second of a sleep and back within half a second of a wake; the service
runs while a mode or the schedule is on, and Sanguine does not ask for notifications because of it. A later ruling:
leave Android's animations alone, so a gray between no gray and all gray takes Android's own 3 seconds each way.
Of every check whose scenario starts with "shizuku", the ask for Shizuku: "grant the tier 1 permission, so
setup needs no computer; change warmth through the system's own setter, with no gray blink; offer any gray
level, per app and for the whole screen; hold 60 Hz, noting the earlier values and putting them back;
everything falls back when Shizuku is not running; a phone whose refresh keys differ shows the 60 Hz switch
as unavailable". For "shizuku-unihertz", the ask for Unihertz phones: their own refresh setting is saved and
put back too, so 60 Hz holds.
Where a "shizuku" scenario has "darkroom" in its name, the ask for Darkroom through Shizuku: white reads
(204, 0, 0); the red ends when its process ends or Shizuku stops; a step of the schedule starts and ends at its
times with the app closed, and is skipped with the reason shown while Shizuku does not run.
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
# An earlier version of the app, signed with the same key, for the scenario "update".
EARLIER = APK.with_name("earlier.apk")
GRAY, KIND = "accessibility_display_daltonizer_enabled", "accessibility_display_daltonizer"
WARMTH, NIGHT, SCHEDULE = "night_display_color_temperature", "night_display_activated", "night_display_auto_mode"
LEVEL, DIM = "reduce_bright_colors_level", "reduce_bright_colors_activated"
THEME = "ui_night_mode"
INVERSION = "accessibility_display_inversion_enabled"
KEYS = [KIND, WARMTH, GRAY, NIGHT, LEVEL, DIM, THEME, SCHEDULE, INVERSION]
STAGE_KEYS = [WARMTH, NIGHT, LEVEL, DIM, SCHEDULE]
PEAK, LOW = "peak_refresh_rate", "min_refresh_rate"
RATES = [PEAK, LOW]
MAKER = "agui_force_refresh_rate"
SHIZUKU = "moe.shizuku.privileged.api"
SETTINGS = "com.android.settings"
# What the app says where a look cannot have a warmth of its own.
ANDROIDS_WARMTH = "Every warm look has the warmth from Android's own Night Light settings"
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
    asks = [f"settings get secure {k}" for k in KEYS] + [f"settings get system {k}" for k in RATES] + [f"settings get global {MAKER}", "am get-config | grep -oE '(not)?night'", "dumpsys uimode | grep -o 'mCarModeEnabled=[a-z]*'"]
    values = sh("; ".join(asks)).split("\n")
    return {k: None if v == "null" else v for k, v in zip([*KEYS, *RATES, MAKER, "theme", "car"], values, strict=True)}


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


def still(words):
    """Where the words are once they no longer move: Android slides an app and a panel in."""
    last = None
    while (spot := wait_for(words)) != last:
        last = spot
        time.sleep(0.3)
    return spot


def tap(words):
    x, y = still(words)
    sh(f"input tap {x} {y}")


def press(words):
    """Presses the button in a dialog of Android's own, which some images write in capitals."""
    until(lambda: find(words) or find(words.upper()), f'Android asks, with the button "{words}"')
    tap(words if find(words) else words.upper())


def show(words, up=False, seconds=30):
    """Scrolls a page or a list to something further down, or further up, and answers where it stands still. The
    finger goes along the edge, because a gray level in the middle takes it for its own. Android can start the
    screen over from its top in between: the emulator applies its own skin a few seconds after each restart."""
    end = time.monotonic() + seconds
    last = None
    while time.monotonic() < end:
        spot = find(words)
        if spot and spot == last:
            return spot
        if not spot:
            sh("input swipe 1060 900 1060 1700 500" if up else "input swipe 1060 1700 1060 900 500")
        last = spot
    return still(words)


def reach(words, up=False):
    """Taps something that can be further down the page, or further up."""
    x, y = show(words, up)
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
    # Further down, a step of the schedule can have the name of the same look.
    show("True color", up=True)
    reach(mode)
    if keep:
        until(lambda: find("Keep") or row_on(mode), f"the app answers a tap on {mode}")
        # The question ends after 15 seconds, and on a busy computer each look at the screen takes some of them.
        if spot := find("Keep"):
            sh(f"input tap {spot[0]} {spot[1]}")


def settled():
    """The note is written and rewritten through a look, so two equal readings are the end of it."""
    last = None
    while (now := state()) != last:
        last = now
        time.sleep(1.2)
    return now


def learn(*modes):
    """Picks and keeps each look, and answers what it sets."""
    looks = {}
    for mode in modes:
        pick(mode)
        looks[mode] = settled()
    return looks


def true_color(before):
    pick("True color", keep=False)
    until(lambda: state() == before, "True color puts every setting back, unset ones included")
    if rooted:
        until(lambda: "note.json" not in sh(f"ls /data/user/0/{APP}/no_backup"), "the note is gone")


def record(view, seconds=1, during=lambda: None):
    """Every frame of the composed screen while `during` runs, after ffmpeg's filter `view`. Screenshots leave the looks out."""
    with tempfile.TemporaryDirectory() as folder:
        # The seconds count from the first frame in the file. A record that ends before it fails, and on a busy
        # computer the first frame can take longer than a second.
        look = "/data/local/tmp/look.mp4"
        film = subprocess.Popen(["adb", "-s", serial, "shell", f"rm -f {look}; screenrecord {look} & film=$!; while [ ! -s {look} ] && kill -0 $film; do sleep 0.05; done; sleep {seconds}; kill -INT $film; wait $film"])
        during()
        if film.poll() is not None:
            raise SystemExit("FAILED: the record ended before what it was to show")
        if film.wait():
            raise SystemExit("Android did not record its screen")
        adb("pull", look, f"{folder}/look.mp4")
        # By itself ffmpeg evens out the time between frames, which drops most of those that come soon after
        # another. With its own clock instead of the film's, it complains about each of them.
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{folder}/look.mp4", "-fps_mode", "passthrough", "-enc_time_base", "demux", "-vf", f"{view},format=rgb24", "-f", "rawvideo", f"{folder}/rgb"], check=True)
        return pathlib.Path(f"{folder}/rgb").read_bytes()


def around(x, y):
    """The part of the screen around a place, as one color."""
    return f"crop=20:20:{x - 10}:{y - 10},scale=1:1:flags=area"


def chip(words):
    """The part of the screen inside the chip in a mode's row, as one color."""
    return around(130, show(words, up=True)[1])


def percents(frame):
    return [round(v / 2.55) for v in frame]


def color(words):
    """The color on the composed screen of the chip in a mode's row."""
    return percents(record(chip(words))[-3:])


def near(got, want, off=3):
    return all(abs(g - w) <= off for g, w in zip(got, want, strict=True))


def drive(yes):
    """Android takes car mode from the shell's own user, and not from root."""
    as_shell(f"cmd uimode car {yes}")


def set_clock(at):
    """Android tells the app of a new clock, as it does when the person sets it."""
    sh(f"cmd alarm set-time {at}000")


def today(time_of_day):
    return sh(f"date -d \"$(date +%Y-%m-%d) {time_of_day}\" +%s")


def fresh(app=APK):
    """A new install with the permission, on a phone with settings of its own."""
    subprocess.run(["adb", "-s", serial, "uninstall", APP], capture_output=True)
    if rooted:
        sh("service call SurfaceFlinger 1015 i32 0")  # A scenario that failed may have left its numbers.
    sh("settings put global auto_time 0; settings put global auto_time_zone 0; cmd alarm set-timezone Etc/GMT")
    set_clock(int(time.time()))
    sh("; ".join([f"settings delete secure {k}" for k in KEYS] + [f"settings delete system {k}" for k in RATES]) + f"; settings delete global {MAKER}" + "; cmd uimode night yes; cmd uimode night no; cmd statusbar collapse")
    drive("no")
    sh(f"settings put secure {KIND} 12; settings put secure {GRAY} 1")
    adb("install", str(app))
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
    until(lambda: find("Send the link to your computer") or find("Send the line to your computer"), "a tap on the tile opens the setup screen")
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
    until(lambda: find(f"Darkroom. Needs {darkroom}"), f"Darkroom says that it needs {darkroom}")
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
    until(serves, "the service starts with it")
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
    # Android notes the end some time after the process is gone. If the app starts in between, Android closes its
    # screen as that of the process that ended.
    until(lambda: not process or f" {process}:{APP}/" not in sh("dumpsys activity processes"), "the app is dead")


def tap_and_kill(x, y, millis, victim=APP):
    """Kills the app, or Shizuku, so long after a tap makes the app write a new note."""
    # Android names the note as soon as it is there. A loop that looks for it kills so late that the look is
    # over by then on a phone without Night Light and Extra dim.
    pause = f"sleep {millis / 1000}; " if millis else ""
    return (
        f"pid=$(pidof {victim}); "
        f"(timeout 3 inotifyd - /data/user/0/{APP}/no_backup:y | while read -r event; do "
        f'case "$event" in *note.json) {pause}kill -9 $pid; pkill inotifyd;; esac; done) & '
        f"sleep 0.2; input tap {x} {y}; wait"
    )


def note():
    return sh(f"cat /data/user/0/{APP}/no_backup/note.json 2>/dev/null; true")


def stop_between_steps():
    before = fresh()
    pick("Candle")
    candle = settled()
    true_color(before)
    middles = 0
    # A look takes about 30 ms from its first note, and half of that without Night Light and Extra dim.
    stops = (range(0, 32, 4) if stages else range(0, 16, 2)) if rooted else [0, 50, 100, 200, 400]
    for stop in stops:
        for mode, end in [("Candle", candle), ("True color", before)]:
            open_app()
            x, y = wait_for(mode)
            sh(tap_and_kill(x, y, stop) if rooted else f"input tap {x} {y}; sleep {stop / 1000}; am crash {APP}")
            left = note()
            open_app()
            now = settled()
            # The app notes each step it finishes, so steps were left if it still writes. The settings show less:
            # without Night Light and Extra dim, all of them change within a few milliseconds.
            middles += note() != left
            check(now in (end, before, candle), f"killed {stop} ms into {mode}, the app finishes")
            if mode == "Candle" and now == before:
                pick("Candle")
                until(lambda: state() == candle, "Candle is on")
        true_color(before)
    # A crash from the shell comes too late to aim, and only root reads the note.
    if rooted:
        check(middles >= 4, f"{middles} of {2 * len(stops)} kills came between two steps")
    else:
        print("  not checked without root: whether a kill came between two steps", flush=True)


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
    """When the app's alarms come, in seconds."""
    return [int(at) // 1000 for at in re.findall(rf"RTC_WAKEUP #\d+: Alarm\{{.* origWhen (\d+) .* {APP}\}}", sh("dumpsys alarm"))]


def serves():
    """Whether the service runs that hears the phone fall asleep and wake."""
    return f"{APP}/.Watcher" in sh(f"dumpsys activity services {APP}")


def category():
    """The category of the service's notification."""
    found = re.search(r"foregroundNoti=.*channel=(\w+)", sh(f"dumpsys activity services {APP}"))
    return found and found.group(1)


def watched():
    """Whether the service looks out for the apps left alone too, as its notification says."""
    return category() == "apps"


def dead_before_step(at):
    """Sets the clock to `at`, in the last minute before a step starts, and kills the app once its alarm is set."""
    now = int(today(at) if isinstance(at, str) else at)
    set_clock(now)
    # A new clock wakes the app, which sets its alarms last. Killed before that, it has no alarm for this step, or one
    # from longer ago. Android may bring an alarm late by most of the time that was left when the app set it, so only
    # one set in this minute has a window of seconds.
    fresh_alarm = rf"RTC_WAKEUP #\d+: Alarm\{{.* {APP}\}}\n.*\n.* window=\+\d+s"
    until(lambda: alarms() == [now - now % 60 + 60] * 2 and re.search(fresh_alarm, sh("dumpsys alarm")), "the app has set its alarm for the next step", 20)
    kill()


def schedule():
    before = fresh()
    if stages:
        # After a restart, Android gives back an Extra dim level only if the person had moved it before.
        dim_in_settings(SWITCH, 300, 700, SWITCH)
        before = settled()
    set_clock(today("18:00:00"))
    looks = learn("Newsprint", evening, "Lamp", "Candle")
    reach("Schedule")
    until(lambda: state() == looks[evening], f"at 6 PM the schedule shows {evening}")
    reach("Let it run in the background")
    press("Allow")
    until(lambda: sh(f"am get-standby-bucket {APP}") == "5", "Android does not hold back the alarms of an app that nobody opens")
    until(lambda: not find("Let it run in the background"), "the app no longer asks for that")
    close_app()
    kill()
    set_clock(today("22:30:00"))
    until(lambda: state() == looks["Candle"], "a new clock changes the look to Candle, with the app not running")
    dead_before_step("06:59:30")
    check(state() == looks["Candle"], "half a minute before 7 AM the look is still Candle")
    until(lambda: state() == looks["Newsprint"], "an alarm changes the look to Newsprint, with the app not running", 90)
    print(f"  the alarm came at {sh('date +%T')}", flush=True)
    check(serves() and not watched(), "the service runs for the schedule, and looks out for no app")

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
    # An emulator takes its time zone from the computer again, so another look can be due.
    hour = int(sh("date +%H"))
    mode = "Newsprint" if 7 <= hour < 16 else evening if 16 <= hour < 19 else "Lamp" if 19 <= hour < 22 else "Candle"
    until(lambda: state() == looks[mode], f"after a restart at {sh('date +%R')} the look is {mode}", 60)
    until(lambda: len(alarms()) == 2, "the restart has set the alarms again", 60)
    for at, mode in [("12:00:00", "Newsprint"), ("22:30:00", "Candle")]:
        set_clock(today(at))
        until(lambda: state() == looks[mode], f"after that, {mode} is whole again")
    open_app()
    reach("Schedule")
    until(lambda: not alarms(), "without the schedule there is no alarm")
    true_color(before)


def open_step(row):
    """Opens a step by the start of its row, which is its look and its time."""
    reach(row)
    until(lambda: find("Step") and find("Look"), f"the page of {row} is open")


def done(row):
    """Closes the page of a step and finds the step on the schedule."""
    reach("Done", up=True)
    show(row)


def by_alarm(at, look):
    """Lets a step start with the app not running, and answers once the screen is as `look` says."""
    dead_before_step(at)
    check(not look(), f"the look for {at} is not there before its time")
    until(look, f"an alarm brings the look for {at}, with the app not running", 90)
    print(f"  the alarm came at {sh('date +%T')}", flush=True)


def told():
    """What the notification says."""
    return re.findall(r"android.title=String \((.*)\)", sh(f"dumpsys notification --noredact | grep -A40 'pkg={APP}' ; true"))


def edited_time():
    before = fresh()
    set_clock(today("18:00:00"))
    looks = learn("Newsprint", evening, "Lamp", "Candle")
    reach("Schedule")
    until(lambda: state() == looks[evening], f"at 6 PM the schedule shows {evening}")
    open_step("Lamp. 7:00 PM")
    wait_for("Lamp starts at 7:00 PM and lasts until Candle at 10:00 PM")
    for at in ["6:45 PM", "6:30 PM"]:
        reach("15 min earlier")
        wait_for(at)
    show("Lamp starts at 6:30 PM and lasts until Candle at 10:00 PM", up=True)
    done(f"{evening} until 6:30 PM")
    show("Lamp. 6:30 PM")
    close_app()
    by_alarm("18:29:30", lambda: state() == looks["Lamp"])
    sh(f"cmd statusbar add-tile {TILE}")
    open_tiles()
    check(find("Lamp"), "the tile names Lamp")
    close_tiles()

    open_app()
    open_step("Candle. 10:00 PM")
    reach("15 min later")
    wait_for("10:15 PM")
    done("Candle. 10:15 PM")
    close_app()
    set_clock(today("22:05:00"))
    kill()
    check(settled() == looks["Lamp"], "nothing starts at the time from before the edit")
    by_alarm("22:14:30", lambda: state() == looks["Candle"])

    sh(f"appops set {APP} GET_USAGE_STATS allow")
    open_app()
    reach("Apps left alone")
    press("Allow")
    reach("Choose apps")
    reach("Clock")
    tap("Done")
    until(lambda: "Candle until 7:00 AM" in told(), "the notification names the next start")
    open_step("Newsprint. 7:00 AM")
    reach("15 min later")
    wait_for("7:15 AM")
    until(lambda: "Candle until 7:15 AM" in told(), "and follows an edit of it")
    done("Newsprint. 7:15 AM")
    true_color(before)


def added_step():
    before = fresh()
    set_clock(today("18:00:00"))
    looks = learn("Newsprint", evening, "Lamp", "Candle")
    reach("Schedule")
    reach("Add a step")
    # Darkroom has 11:30 PM.
    wait_for("Candle starts at 10:30 PM and lasts until Newsprint at 7:00 AM")
    reach("Lamp")
    wait_for("Lamp starts at 10:30 PM and lasts until Newsprint at 7:00 AM")
    done("Lamp. 10:30 PM")
    check(state() == looks[evening], "a step for later changes nothing now")
    close_app()
    set_clock(today("22:29:30"))
    until(lambda: state() == looks["Candle"], "before the new step, the look is Candle")
    by_alarm("22:29:35", lambda: state() == looks["Lamp"])

    open_app()
    open_step("Lamp. 10:30 PM")
    reach("Remove this step")
    until(lambda: state() == looks["Candle"], "without the new step, the one before it carries on at once")
    show("Candle. 10:00 PM")
    check(not find("Lamp. 10:30 PM"), "the step is gone from the schedule")
    close_app()
    set_clock(today("22:29:50"))
    kill()
    time.sleep(20)
    check(settled() == looks["Candle"], f"at {sh('date +%T')} its time has passed, and the look is still Candle")
    true_color(before)


def dp(n):
    return round(n * int(sh("wm density").split()[-1]) / 160)


def rows():
    """The steps on the screen, from the top, by their look and their time."""
    there = sorted((y, words) for words, (_, y), _ in nodes() if re.match(r"[A-Z][a-z]+\. \d+:\d\d [AP]M", words))
    return [" ".join(words.split(". ")[:2]) for _, words in there]


def choose_time(button, hour, minute, half):
    """Selects a time on Android's own clock, by its keyboard."""
    reach(button)
    press("Switch to text input mode for the time input")
    time.sleep(1)
    sh(f"input text {hour:02d}; input keyevent TAB")
    time.sleep(0.5)
    sh(f"input text {minute:02d}")
    if not find(half):
        press("AM" if half == "PM" else "PM")
        press(half)
    press("OK")


def preset_day():
    """A new phone has every look in its schedule. A drag gives a look another time, and the times stay."""
    before = fresh()
    set_clock(today("18:00:00"))
    looks = learn("Newsprint", evening, "Lamp", "Candle")
    reach("Schedule")
    until(lambda: state() == looks[evening], f"at 6 PM the schedule shows {evening}")
    show("Darkroom. 11:30 PM")
    day = ["Newsprint 7:00 AM", "Dusk 4:00 PM", "Lamp 7:00 PM", "Candle 10:00 PM", "Darkroom 11:30 PM"]
    check(rows()[-3:] == day[-3:], f"the last steps are {rows()}")
    (_, lamp), (_, candle) = wait_for("Lamp. 7:00 PM"), wait_for("Candle. 10:00 PM")
    # The handle is the first 44 dp of a row, after the 20 dp beside the page.
    x = dp(42)
    sh(f"input swipe {x} {candle} {x} {lamp} 800")
    show("Candle. 7:00 PM")
    show("Lamp. 10:00 PM")
    check(state() == looks[evening], "the move changes nothing before its time")

    # Held still near the bottom, the look takes the page along. From the top of the page, the last steps are out of sight.
    show("True color. Your own settings", up=True)
    _, y = still("Newsprint. 7:00 AM")
    check(not find("Darkroom. 11:30 PM"), "the end of the schedule is below the screen")
    bottom = int(sh("wm size").split()[-1].split("x")[1]) - dp(48)
    sh(f"input motionevent DOWN {x} {y}; input motionevent MOVE {x} {(y + bottom) // 2}; input motionevent MOVE {x} {bottom}")
    time.sleep(4)
    check(not find("True color. Your own settings"), "the page has moved along under the finger")
    sh(f"input motionevent UP {x} {bottom}")
    show("Newsprint. 11:30 PM")
    show("Dusk. 7:00 AM", up=True)
    open_app()
    # A tap on a handle opens the step.
    _, y = show("Dusk. 7:00 AM", up=True)
    sh(f"input tap {x} {y}")
    until(lambda: find("Step") and find("Look"), "a tap on the handle opens the step")
    tap("Done")
    true_color(before)


def chosen_time():
    before = fresh()
    set_clock(today("18:00:00"))
    looks = learn("Newsprint", evening, "Lamp", "Candle")
    reach("Schedule")
    until(lambda: state() == looks[evening], f"at 6 PM the schedule shows {evening}")
    choose_time("Lamp starts at 7:00 PM", 6, 40, "PM")
    show("Lamp. 6:40 PM")
    open_step("Candle. 10:00 PM")
    choose_time("Choose a time", 9, 5, "PM")
    done("Candle. 9:05 PM")
    close_app()
    by_alarm("18:39:30", lambda: state() == looks["Lamp"])
    by_alarm("21:04:30", lambda: state() == looks["Candle"])
    true_color(before)


def end_of_schedule():
    before = fresh()
    set_clock(today("18:00:00"))
    looks = learn("Newsprint", evening, "Lamp", "Candle")
    reach("Schedule")
    until(lambda: state() == looks[evening], f"at 6 PM the schedule shows {evening}")
    reach("Set when it ends")
    press("OK")
    show("True color. The schedule ends. Newsprint starts it again at 7:00 AM")
    choose_time("The schedule ends at 6:00 AM", 11, 15, "PM")
    show("The schedule ends at 11:15 PM")
    close_app()
    set_clock(today("22:30:00"))
    until(lambda: state() == looks["Candle"], "before the end, the look is Candle")
    by_alarm("23:14:30", lambda: state() == before)
    by_alarm(int(today("06:59:30")) + 86400, lambda: state() == looks["Newsprint"])
    set_clock(today("23:40:00"))
    until(lambda: state() == before, "after the end, the screen is in True color")
    open_app()
    reach("Remove the end")
    until(lambda: state() == looks["Candle"], "without an end, the last look goes on through the night")
    show("Set when it ends")
    true_color(before)


def most_and_least():
    before = fresh()
    open_app()
    reach("Schedule")
    for count in range(6, 9):
        reach("Add a step")
        until(lambda: find("Step"), f"step {count} has its page")
        reach("Done", up=True)
    show("A schedule has at most 8 steps")
    check(not find("Add a step"), "after eight steps there is no way to add one")
    for count in range(7, 0, -1):
        show("Tap a time to change it", up=True)
        there = [words for words, _, _ in nodes() if re.search(r"\. \d+:\d\d [AP]M", words)]
        open_step(there[-1])
        reach("Remove this step")
        until(lambda: not find("Look"), f"{count} steps are left")
    show("Tap a time to change it", up=True)
    there = [words for words, _, _ in nodes() if re.search(r"\. \d+:\d\d [AP]M", words)]
    check(len(there) == 1, f"one step is left: {there}")
    open_step(there[0])
    sh("input swipe 1060 1700 1060 300 500")
    check(not find("Remove this step"), "the last step cannot be removed")
    true_color(before)


def waiting_step():
    before = fresh()
    set_clock(today("18:00:00"))
    look = learn("Newsprint", evening)[evening]
    reach("Schedule")
    until(lambda: state() == look, f"at 6 PM the schedule shows {evening}")
    open_step("Candle. 10:00 PM. Waits: pick it above and keep it once")
    tap("Done")
    open_step("Lamp. 7:00 PM")
    reach("Darkroom")
    wait_for(f"Darkroom needs {darkroom}, so this step waits")
    done(f"Darkroom. 7:00 PM. Waits: needs {darkroom}")
    show(f"{evening} until 7:00 AM", up=True)
    close_app()
    until(lambda: alarms() == [int(today("07:00:00")) + 86400] * 2, "no alarm is set for the steps that wait")
    for at in ["19:30:00", "22:30:00"]:
        set_clock(today(at))
        time.sleep(3)
        check(settled() == look, f"at {at} the step before the ones that wait is still on")
    candle = learn("Candle")["Candle"]
    show("Candle until 7:00 AM")
    show("Candle. 10:00 PM")
    check(any(words == "Candle. 10:00 PM" for words, _, _ in nodes()), "once you keep Candle, its step no longer waits")
    close_app()
    set_clock(today("21:30:00"))
    until(lambda: state() == look, f"at 9:30 PM the look is {evening} again")
    by_alarm("21:59:30", lambda: state() == candle)

    open_app()
    open_step("Newsprint. 7:00 AM")
    reach("Darkroom")
    done(f"Darkroom. 7:00 AM. Waits: needs {darkroom}")
    close_app()
    then = "16:00:00" if evening == "Dusk" else "22:00:00"
    until(lambda: alarms() == [int(today(then)) + 86400] * 2, "no alarm is set for the first step of the day, which waits too")
    set_clock(int(today("07:30:00")) + 86400)
    time.sleep(3)
    check(settled() == candle, "after it, the last look of the day before is still on")
    open_app()
    for row in ["Candle. 10:00 PM", "Darkroom. 7:00 PM"] + ["Dusk. 4:00 PM"] * (evening == "Dusk"):
        open_step(row)
        reach("Remove this step")
    show(f"Darkroom. 7:00 AM. Waits: needs {darkroom}")
    close_app()
    until(lambda: state() == before and not alarms(), "with only steps that wait, the schedule shows True color and sets no alarm")
    true_color(before)


# Each is the middle of a tenth of a degree, because Android moves an approximate location by a mile or two.
# The sun sets there at 9:12 PM and at 9:29 PM in Detroit's time on June 21, 2027, by PyEphem 4.2.1.
DETROIT, CHICAGO = (42.3, -83.0), (41.9, -87.6)
UNPLACED = "Lamp. At sunset, but 7:00 PM until Sanguine knows this phone's place"


def stand(place):
    """Puts the phone somewhere. Android makes no new approximate location for 10 minutes after the last, unless
    location was turned off in between."""
    sh("cmd location set-location-enabled false")
    until(lambda: "last location=Location" not in sh("dumpsys location"), "Android has forgotten where the phone was")
    sh("cmd location set-location-enabled true")
    adb("emu", "geo", "fix", str(place[1]), str(place[0]))


def saved_place():
    """Only root reads the file."""
    return json.loads(sh(f"cat /data/user/0/{APP}/no_backup/prefs.json")).get("place")


def in_front():
    return sh("dumpsys window | grep mCurrentFocus")


def ask_for_place():
    """Makes Lamp start at sunset, and taps the button for the location."""
    open_step("Lamp. 7:00 PM")
    reach("At sunset")
    show("Use this phone's location")
    check("permission" not in in_front().lower(), "Android asks nothing before a tap")
    tap("Use this phone's location")


def sun_step():
    before = fresh()
    sh("cmd alarm set-timezone America/Detroit")
    stand(DETROIT)
    set_clock(sh('date -d "2027-06-21 18:00:00" +%s'))
    looks = learn("Newsprint", evening, "Lamp")
    reach("Schedule")
    until(lambda: state() == looks[evening], f"at 6 PM the schedule shows {evening}")
    ask_for_place()
    press("While using the app")
    until(lambda: find("9:12 PM"), "the step has the time of today's sunset", 60)
    done("Lamp. At sunset. Today 9:12 PM")
    if rooted:
        check(saved_place() == {"north": 423, "east": -830}, "the place is saved to a tenth of a degree")
    close_app()
    set_clock(today("19:30:00"))
    time.sleep(3)
    check(settled() == looks[evening], "its clock time starts nothing")
    by_alarm("21:11:30", lambda: state() == looks["Lamp"])

    open_app()
    reach("Stop using location")
    until(lambda: not find("Stop using location"), "the app uses no location")
    show(UNPLACED, up=True)
    open_step("Lamp. At sunset")
    reach("Use this phone's location")
    until(lambda: find("9:12 PM"), "a second tap uses the location that Android still has", 12)
    done("Lamp. At sunset. Today 9:12 PM")
    close_app()

    stand(CHICAGO)
    open_app()
    # The row is there with the old time first, and a page that scrolls on meanwhile would lose it.
    show("Lamp. At sunset", up=True)
    wait_for("Lamp. At sunset. Today 9:29 PM", 60)
    until(lambda: state() == looks[evening], "somewhere else, where the sun is still up, the step waits for its sunset there")
    reach("Stop using location")
    until(lambda: not find("Stop using location"), "the app uses no location")
    show(UNPLACED, up=True)
    if rooted:
        check(saved_place() is None, "the place is gone from the phone")
    close_app()
    open_app()
    time.sleep(3)
    show(UNPLACED, up=True)
    close_app()
    by_alarm("18:59:30", lambda: state() == looks["Lamp"])
    true_color(before)


def refused_place():
    before = fresh()
    set_clock(today("18:00:00"))
    looks = learn("Newsprint", evening, "Lamp")
    reach("Schedule")
    until(lambda: state() == looks[evening], f"at 6 PM the schedule shows {evening}")
    ask_for_place()
    press("Don’t allow")
    wait_for("Use this phone's location")
    done(UNPLACED)
    close_app()
    open_app()
    time.sleep(3)
    check("permission" not in in_front().lower(), "Android does not ask again by itself")
    open_step("Lamp. At sunset")
    reach("Use this phone's location")
    press("Don’t allow")
    reach("Open App info")
    until(lambda: SETTINGS in in_front(), "after a second no, the way there is Android's own page about the app")
    close_app()
    by_alarm("18:59:30", lambda: state() == looks["Lamp"])
    true_color(before)


def permissions():
    fresh()
    wants = sh(f"dumpsys package {APP}").split("requested permissions:")[1].split("install permissions:")[0]
    names = {line.split(":")[0].strip() for line in wants.splitlines() if line.strip()}
    known = {f"android.permission.{name}" for name in (
        "ACCESS_COARSE_LOCATION", "FOREGROUND_SERVICE", "FOREGROUND_SERVICE_SPECIAL_USE", "PACKAGE_USAGE_STATS", "POST_NOTIFICATIONS",
        "RECEIVE_BOOT_COMPLETED", "REQUEST_IGNORE_BATTERY_OPTIMIZATIONS", "WAKE_LOCK", "WRITE_SECURE_SETTINGS"
    )} | {"moe.shizuku.manager.permission.API_V23"}
    if names != known:
        print(f"  new: {sorted(names - known)}, missing: {sorted(known - names)}")
    check(names == known, "the app has the permissions that it needs, and no other")


def update():
    if not EARLIER.exists():
        return print(f"  skipped: there is no {EARLIER.name} beside the app")
    before = fresh(EARLIER)
    set_clock(today("18:00:00"))
    looks = learn("Newsprint", "Lamp", "Candle")
    reach("Schedule")
    until(lambda: state() == looks["Newsprint"], "at 6 PM the schedule shows Newsprint")
    close_app()
    adb("install", "-r", str(APK))
    check(settled() == looks["Newsprint"], "the look stays through the update")
    by_alarm("18:59:30", lambda: state() == looks["Lamp"])
    open_app()
    for row in ["Newsprint. 7:00 AM", "Lamp. 7:00 PM", "Candle. 10:00 PM"]:
        show(row)
    reach("Add every look")
    for row in ["Dusk. 4:00 PM", "Darkroom. 11:30 PM"]:
        show(row, up=True)
    until(lambda: not find("Add every look"), "with a step for every look there is none to add")
    check(state() == looks["Lamp"], "the new steps change nothing before their time")
    true_color(before)


def left_alone():
    before = fresh()
    pick("Newsprint")
    look = settled()
    reach("Apps left alone")
    press("Allow")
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


TABLE = "dumpsys SurfaceFlinger --comp-displays | grep -m1 colorTransformMatrix"
RED_LAYERS = f"dumpsys SurfaceFlinger --comp-displays | grep -c 'Output Layer.*{APP}:red'"


def sleeps():
    return re.search(r"mWakefulness=(\w+)", sh("dumpsys power")).group(1) in ("Dozing", "Asleep")


def turn(key, read=TABLE, parse=lambda line: table(line)):
    """Presses the key that puts the phone to sleep or wakes it, and reads the compositor for five seconds: its table,
    or the numbers that `parse` finds in the line that `read` prints. Answers how many seconds after the press they
    still changed, and what they were at the end."""
    lines = sh(f"date +%s%N; input keyevent {key}; end=$(($(date +%s) + 5)); while [ $(date +%s) -lt $end ]; do {read}; date +%s%N; done").splitlines()
    began, seen = int(lines[0]), list(zip(lines[1::2], lines[2::2]))
    last = next((int(at) for line, at in reversed(seen) if not same(parse(line), parse(seen[-1][0]))), began)
    return (last - began) / 1e9, parse(seen[-1][0])


def sleep_and_wake(name, look, held, fades=False):
    """The phone sleeps and wakes with the look `name` on. `held` is the compositor's table for it. `fades` is that
    Android's fade of 3 seconds goes on: that of a gray level, or that of Night Light where nothing can end it. Else
    each change has one second here, which such a fade would miss. The goal at a wake is half a second on a phone, but
    a busy computer slows an emulator."""
    limit = 4 if fades else 1
    after, now = turn("SLEEP")
    check(sleeps() and same(now, PLAIN), f"{name}: the always-on display has no filter")
    check(after < limit, f"{name}: the filter was gone {after:.2f} s after the press")
    rest = state()
    check(all(rest[k] == look[k] for k in [THEME, "theme", *RATES]), "the theme and the refresh rate stay")
    after, now = turn("WAKEUP")
    sh("wm dismiss-keyguard")
    check(not sleeps() and same(now, held), f"{name}: the wake brings it back")
    check(after < limit, f"{name}: it was whole {after:.2f} s after the press")
    until(lambda: state() == look, "every setting is as the mode has it")


PLAIN = [1, 0, 0, 0, 1, 0, 0, 0, 1]


def always_on(scenario):
    def run():
        if not stages:
            return print("  skipped: this emulator has no always-on display")
        sh("settings put secure doze_always_on 1")
        scenario()

    return run


@always_on
def aod_modes():
    before = fresh()
    held = {}
    for mode in ["Newsprint", "Dusk", "Lamp", "Candle"]:
        pick(mode)
        look = settled()
        time.sleep(3)  # A pick fades the warmth in.
        held[mode] = compositor()
        sleep_and_wake(mode, look, held[mode], fades=one_warmth and look[NIGHT] == "1")
    for keys in ["SLEEP WAKEUP SLEEP", "WAKEUP SLEEP WAKEUP"] * 5:
        sh("; ".join(f"input keyevent {key}" for key in keys.split()))
        # Android can leave out a press that comes this soon, so only the phone says whether it sleeps now.
        until(lambda: same(compositor(), PLAIN if sleeps() else held["Candle"]), f"after {keys} Candle is on just if the phone is awake")
    sh("input keyevent WAKEUP; wm dismiss-keyguard")
    # Presses this fast can leave Android's notification shade over the app, unseen, where it takes every touch until
    # the phone sleeps and wakes once in full.
    sleep_and_wake("Candle", look, held["Candle"], fades=one_warmth and look[NIGHT] == "1")
    true_color(before)
    tap("Lamp")
    time.sleep(0.5)
    check(not same(compositor(), held["Lamp"]), "Lamp still fades in")
    after, now = turn("SLEEP")
    check(sleeps() and same(now, PLAIN) and after < (4 if one_warmth else 1), f"asleep in the middle of that, the phone has no filter after {after:.2f} s")
    turn("WAKEUP")
    sh("wm dismiss-keyguard")
    check(same(compositor(), held["Lamp"]), "the wake brings Lamp back")
    true_color(before)


@always_on
def aod_message():
    """A message lights the display while the phone sleeps."""
    before = fresh()
    pick("Candle")
    look = settled()
    close_app()
    turn("SLEEP")
    sh("cmd notification post -t Hello message 'A message'")
    until(lambda: "pulse" in sh("dumpsys activity service com.android.systemui/.doze.DozeService").lower(), "the message lights the display")
    for _ in range(10):
        check(sleeps() and same(compositor(), PLAIN), "the phone sleeps, and no filter is on")
    turn("WAKEUP")
    until(lambda: state() == look, "the wake brings Candle back")
    true_color(before)


def asleep_at(at, mode):
    """The step at `at` starts while the phone sleeps."""
    step = [int(today(at))] * 2
    set_clock(step[0] - 20)
    until(lambda: alarms() == step, "the app has set its alarm for the next step", 20)
    turn("SLEEP")
    until(lambda: alarms() != step, f"{mode}'s time comes while the phone sleeps", 90)
    check(sleeps(), "the phone still sleeps")


@always_on
def aod_step():
    before = fresh()
    set_clock(today("18:00:00"))
    looks = learn("Newsprint", "Dusk", "Lamp")
    reach("Schedule")
    until(lambda: state() == looks["Dusk"], "at 6 PM the schedule shows Dusk")
    close_app()
    asleep_at("19:00:00", "Lamp")
    check(same(compositor(), PLAIN), "no filter is on")
    turn("WAKEUP")
    until(lambda: state() == looks["Lamp"], "Lamp shows at the wake")
    set_clock(today("21:59:50"))
    turn("SLEEP")
    until(lambda: int(sh("date +%H%M")) >= 2200, "Candle's time comes while the phone sleeps", 20)
    check(sleeps() and same(compositor(), PLAIN), "no filter is on")
    turn("WAKEUP")
    check(settled() == looks["Lamp"], "the wake brings Lamp back, without the Extra dim that nobody has kept")
    open_app()
    show("Candle. 10:00 PM. Waits: pick it above and keep it once")
    check(not find("Keep this look?"), "nobody is asked")
    true_color(before)


@always_on
def aod_question():
    before = fresh()
    pick("Lamp", keep=False)
    until(lambda: find("Keep this look?"), "the first gray look asks")
    turn("SLEEP")
    check(sleeps() and state() == before, "when the phone falls asleep, the look goes back at once")
    turn("WAKEUP")
    sh("wm dismiss-keyguard")
    until(lambda: find("Lamp") and not find("Keep this look?"), "nobody is asked after the wake")
    check(state() == before, "the screen is in True color")


@always_on
def aod_stop():
    """The app is killed while the phone falls asleep or wakes, and the phone restarts."""
    before = fresh()
    pick("Candle")
    look = settled()
    close_app()
    for stop in [0, 20, 50, 100, 200]:
        for key, want in [("SLEEP", lambda: sleeps() and same(compositor(), PLAIN)), ("WAKEUP", lambda: state() == look)]:
            sh("input keyevent WAKEUP; wm dismiss-keyguard")
            # Android starts a service again 1 second after its process ended, or up to 30 seconds after it when memory is
            # low. After a second crash within a minute it waits half an hour. That count starts over with a new service.
            sh(f"am force-stop {APP}")
            open_app()
            until(lambda: serves() and state() == look, "the service runs")
            close_app()
            if key == "WAKEUP":
                sh("input keyevent SLEEP")
                until(lambda: sleeps() and same(compositor(), PLAIN), "no filter is on while the phone sleeps")
            sh(f"input keyevent {key} & sleep {stop / 1000}; kill -9 $(pidof {APP}); wait" if rooted else f"input keyevent {key}; sleep {stop / 1000}; am crash {APP}")
            until(want, f"killed {stop} ms after {key}, the app finishes", 60)
    turn("SLEEP")
    reboot()

    def woken():
        # Some seconds after a restart out of a sleep, Android puts the phone back to sleep.
        sh("input keyevent WAKEUP")
        return serves() and state() == look

    until(woken, "after a restart out of a sleep the service runs and Candle is on", 60)
    turn("SLEEP")
    until(lambda: same(compositor(), PLAIN), "no filter is on while the phone sleeps")
    turn("WAKEUP")
    sh("wm dismiss-keyguard")
    until(lambda: state() == look, "the wake brings all of Candle back")
    # After a restart Android no longer knows which app wrote a level that no system app ever set, so that one stays.
    true_color(before | {LEVEL: look[LEVEL]})


@always_on
def aod_service():
    before = fresh()
    open_app()
    wait_for("Newsprint")
    check(not serves(), "no service runs in True color")
    pick("Newsprint")
    until(serves, "the service runs while a mode is on")
    until(lambda: category() == "sleep", "its notification has a category of its own")
    check(not find("Allow") and "POST_NOTIFICATIONS: granted=false" in sh(f"dumpsys package {APP}"), "Sanguine does not ask for notifications")
    look = settled()
    sh(f"am stop-app {APP}")  # Stop under Active apps does the same.
    until(lambda: not serves(), "Stop ends the service")
    turn("SLEEP")
    check(state() == look, "the mode then stays on the always-on display")
    turn("WAKEUP")
    sh("wm dismiss-keyguard")
    open_app()
    until(serves, "the service runs again once the app is open")
    turn("SLEEP")
    check(same(compositor(), PLAIN), "no filter is on while the phone sleeps")
    turn("WAKEUP")
    sh("wm dismiss-keyguard")
    until(lambda: state() == look, "the wake brings the mode back")
    true_color(before)
    until(lambda: not serves(), "the service ends with True color")
    reach("Schedule")
    until(serves, "the service runs while the schedule is on")
    reach("Schedule")
    until(lambda: find("Schedule") and state()[THEME] is not None, "the schedule is off")
    true_color(before)
    until(lambda: not serves(), "the service ends with the schedule and True color")


@always_on
def aod_shizuku():
    before = with_shizuku()
    pick("Lamp")
    pick("Dusk")
    until(lambda: find("Gray at 50 percent") and lent()[0], "Dusk is half gray")
    if rate() > 60:
        reach("Hold 60 Hz")
        until(lambda: find("Keep this look?"), "the first 60 Hz asks")
        tap("Keep")
        until(lambda: rate() == 60, "the screen holds 60 Hz")
    look = settled()
    time.sleep(3)
    held = compositor()
    sleep_and_wake("half gray", look, held, fades=True)
    # On Android 17, Shizuku does not tell a running app that it has started, and the service keeps this one running.
    close_app()
    shizuku(False)
    shizuku(True)
    sh("input keyevent SLEEP")
    until(lambda: sleeps() and same(compositor(), PLAIN), "Shizuku starts again with the app closed, and the next sleep takes the gray away", 10)
    sh("input keyevent WAKEUP; wm dismiss-keyguard")
    until(lambda: state() == look and same(compositor(), held), "the wake brings it back", 10)
    true_color(before)


@always_on
def aod_darkroom():
    before = with_shizuku()
    if find("Darkroom. Needs root"):
        return print("  skipped: this emulator's compositor takes no shader from an app")
    pick("Darkroom")
    until(lambda: brightest() == RED, f"white is exactly {RED}")
    look, process = settled(), red()
    count = lambda line: [int(line)]
    close_app()
    for stopped in [False, True]:
        if stopped:
            kill()
        alone = " with the app not running" * stopped
        after, there = turn("SLEEP", RED_LAYERS, count)
        check(sleeps() and there == [0] and len(set(brightest())) == 1, "the always-on display is not red" + alone)
        check(after < 1, f"the red was gone {after:.2f} s after the press" + alone)
        check(red() == process and state() == look, "the process of the red stays, and every setting of Darkroom too")
        after, there = turn("WAKEUP", RED_LAYERS, count)
        sh("wm dismiss-keyguard")
        check(there == [1] and only_red(), "the wake brings the red back" + alone)
        check(after < 0.5, f"the red was back {after:.2f} s after the press" + alone)
    true_color(before)


@always_on
def aod_darkroom_step():
    before = with_shizuku()
    if find("Darkroom. Needs root"):
        return print("  skipped: this emulator's compositor takes no shader from an app")
    set_clock(today("15:00:00"))
    looks = learn("Newsprint", "Candle", "Darkroom")
    reach("Schedule")
    until(lambda: state() == looks["Newsprint"], "at 3 PM the schedule shows Newsprint")
    close_app()
    set_clock(today("23:00:00"))
    until(lambda: state() == looks["Candle"], "at 11 PM it shows Candle")
    asleep_at("23:30:00", "Darkroom")
    check(same(compositor(), PLAIN) and len(set(brightest())) == 1, "no filter is on, and nothing is red")
    turn("WAKEUP")
    sh("wm dismiss-keyguard")
    until(lambda: state() == looks["Darkroom"] and only_red(), "Darkroom shows at the wake")
    true_color(before)


@always_on
def aod_root():
    if not manager:
        return print("  skipped: this emulator has no root manager")
    before = fresh_root()
    use_root()
    for mode in MODES:
        pick(mode)
        until(lambda: holds(mode), f"{mode}: the compositor holds the mode's own nine numbers")
        sleep_and_wake(mode, settled(), numbers(mode))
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
        wait_for(ANDROIDS_WARMTH)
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


def shizuku(on):
    """Starts Shizuku as its own app says to from a computer, or stops it."""
    pid = "$(pidof shizuku_server)"
    if not on:
        sh(f"kill -9 {pid} 2>/dev/null; true")
        return until(lambda: not sh("pidof shizuku_server; true"), "Shizuku is stopped")
    if sh("pidof shizuku_server; true"):
        return
    start = sh(f"pm path {SHIZUKU}").removeprefix("package:").replace("/base.apk", "/lib/arm64/libshizuku.so")
    # From root this would be Shizuku as root, which lends more than the shell user can do. Without root there is
    # nothing to change, and Android refuses to try.
    as_shell(f"runcon u:r:shell:s0 sh -c {start}" if rooted else start)
    # Shizuku runs a moment before it watches for the apps that start or come to the front.
    until(lambda: " 2000 null android.app.IUidObserver" in sh("dumpsys activity processes"), "Shizuku runs")


def lent():
    """What Android says about levels: whether the whole screen has one, and the one that Sanguine gave each app."""
    lines = [line.strip() for line in sh("dumpsys color_display").splitlines()]
    whole = lines[lines.index("Global saturation:") + 1] == "Activated: true"
    apps = {}
    for line in lines[lines.index("App Saturation:") + 1 : lines.index("Display white balance:")]:
        if "." in line and line.endswith(":"):
            name = line[:-1]
        if level := re.search(rf"mSaturationLevels: .*\b{APP}=(\d+)", line):
            apps[name] = int(level.group(1))
    return whole, apps


def let_shizuku(words):
    """Taps the app's button for Shizuku, and answers Shizuku's own question."""
    reach("Use Shizuku")
    until(lambda: find("Allow all the time"), "Shizuku asks whether Sanguine may use it")
    tap(words)


def as_shell(line):
    """With root adb is root, and a root manager puts its own su first."""
    return sh(f"/system/xbin/su shell {line}" if rooted else line)


def with_shizuku():
    """A new install that may use Shizuku, on a phone with settings and a refresh rate of its own."""
    fresh()
    # A scenario that failed can leave these.
    as_shell("cmd color_display set-saturation 100")
    as_shell(f"cmd color_display set-layer-saturation 100 {APP} {SETTINGS}")
    sh(f"settings put system {PEAK} 120.0; settings put system {LOW} 120.0")
    shizuku(True)
    open_app()
    let_shizuku("Allow all the time")
    show("Gray for single apps")
    check(lent() == (False, {}), "Android has no gray level from before")
    return settled()


def drawn(first=""):
    """Starts the app, and says whether its page shows anything three seconds later by the phone's own clock."""
    with tempfile.TemporaryDirectory() as folder:
        sh(f"{first}am start -W -n {APP}/.MainActivity; sleep 3; screencap -p /data/local/tmp/page.png")
        adb("pull", "/data/local/tmp/page.png", f"{folder}/page.png")
        # The top of the page, which has no part of the icon that Android shows during a start.
        page = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f"{folder}/page.png", "-vf", "crop=1080:600:0:200,format=gray", "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
    return max(page) - min(page) > 100


def shizuku_setup():
    before = fresh()
    sh(f"pm revoke {APP} android.permission.WRITE_SECURE_SETTINGS")
    shizuku(False)
    open_app()
    until(lambda: find("Open Shizuku"), "without the permission, the app says to open Shizuku")
    shizuku(True)
    if darkroom != "root":  # As in `shizuku_darkroom`.
        close_app()
        open_app()
    until(lambda: find("Use Shizuku"), "once Shizuku runs, the app sees it by itself")
    let_shizuku("Deny")
    until(lambda: find("Use Shizuku"), "after Deny, the app says that Shizuku asks first")
    check(find("Send the link to your computer") and not find("Newsprint"), "the way with a computer is still there")
    let_shizuku("Allow all the time")
    until(lambda: find("Newsprint"), "the looks appear with no computer")
    granted = sh(f"dumpsys package {APP} | grep 'WRITE_SECURE_SETTINGS: granted'")
    check("granted=true" in granted, "Android says that the permission is there")
    check(state() == before, "nothing else changed")
    # Shizuku answers on another thread than the one that asks it. Some starts once missed its answer, and
    # showed an empty screen for five seconds.
    for _ in range(6):
        close_app()
        kill()
        check(drawn(), "a cold start is ready within three seconds")
        show("Gray for single apps")
    close_app()
    kill()
    # The brackets keep the shell that runs this line from finding itself.
    service = f"pgrep -f '{APP}:shel[l]'"
    until(lambda: not sh(f"{service}; true"), "Sanguine's service in Shizuku ends with the app")
    try:
        check(not drawn(f"(until {service}; do :; done; kill -STOP $({service})) >/dev/null & "), "without the service the page is still empty then, so that check can see a slow start")
        until(lambda: find("Newsprint"), "the app goes on without a service that takes over five seconds", 15)
        show("Open Shizuku")
        tap("Open Shizuku")
        until(lambda: SHIZUKU in sh("dumpsys activity activities | grep topResumedActivity"), "that button opens Shizuku, also when Shizuku runs and only the service is missing")
    finally:
        sh(f"kill -CONT $({service}); true")
    open_app()
    show("Gray for single apps")
    check(True, "once the service comes, the app uses it by itself")


def shades(frames):
    """The color of each frame of a record of one color."""
    return [percents(frames[i : i + 3]) for i in range(0, len(frames), 3)]


def off_gray(there, mode, white):
    """Changes only the warmth, from the look `there` under a white of `white` to `mode`. Says what white is then,
    and how far from gray the screen was at most on the way, as a part of full color."""
    # With the whole list in sight the page does not scroll in the record, which looks at one place on the screen.
    show("True color", up=True)
    here, back = still(mode), still(there)

    # Without gray the screen shows a frame or two, and a record misses about four such blinks in ten, so it
    # holds nine changes. Android records a last frame only once another follows, which the volume's panel makes.
    def to_and_fro():
        time.sleep(1.5)
        for x, y in [here, back] * 4 + [here]:
            sh(f"input tap {x} {y}")
            time.sleep(1)
        sh("input keyevent VOLUME_UP")

    # Candle's chip is orange, so one frame without gray shows as a color.
    frames = shades(record(chip("Candle"), 18, to_and_fro))
    after = color("True color")
    for at, f, e in [("starts", frames[0], white), ("ends", frames[-1], after)]:
        got, want = ([round(100 * c / max(rgb[0], 1)) for c in rgb] for rgb in (f, e))
        check(near(got, want, 5), f"the record {at} with this warmth: {got} percent of its red, near {want}")
    # Android fades from one warmth to the next, so each frame's own white is somewhere between the two.
    low = [min(e[i] / e[0] for e in (white, after)) for i in range(3)]
    high = [max(e[i] / e[0] for e in (white, after)) for i in range(3)]
    return after, max(max(low[i] - f[i] / max(f[0], 1), f[i] / max(f[0], 1) - high[i]) for f in frames for i in (1, 2))


def shizuku_warmth():
    if not stages:
        return print("  skipped: this emulator has no Night Light")
    before = with_shizuku()
    pick("Newsprint")
    until(lambda: shows(WARMTH="4082", NIGHT="1", GRAY="1"), "Newsprint is on")
    time.sleep(4)
    white, off = off_gray("Newsprint", "Lamp", color("True color"))
    until(lambda: shows(WARMTH="2596", GRAY="1"), "Lamp changes the warmth")
    check(near(white, [100, 72, 46]), f"the new warmth is on the screen: white is {white} percent")
    check(off < 0.06, f"no frame lost the gray (off by {off:.2f} at most)")
    check(before[WARMTH] is None, "nobody ever set a warmth on this phone")
    true_color(before)
    if one_warmth:
        # Gray shows no warmth on this phone, so it never blinks for one.
        return
    pick("Lamp")
    until(lambda: shows(WARMTH="2596", GRAY="1"), "Lamp is on again")
    time.sleep(4)
    shizuku(False)
    show("Open Shizuku")
    _, off = off_gray("Lamp", "Newsprint", white)
    check(off > 0.12, f"without Shizuku the gray blinks, so this check can see it (off by {off:.2f})")
    true_color(before)


def chip_at(gray, white):
    """What Candle's chip, 70/38/0 percent, comes to at a gray level, under a look whose white is `white`."""
    light = 0.231 * 70 + 0.715 * 38
    return [round(((100 - gray) * c + gray * light) * w / 10000) for c, w in zip([70, 38, 0], white, strict=True)]


def is_gray_at(gray, white):
    time.sleep(4)  # Android fades to a level for three seconds.
    got, want = color("Candle"), chip_at(gray, white)
    check(near(got, want, 5), f"gray at {gray} percent: Candle's chip is {got} percent, near {want}")


def drag(percent):
    """Drags the first gray level on the screen from the middle of its bar, and answers where it went."""
    (left, y), (right, _) = show("Less gray", up=True), wait_for("More gray")
    # Half a button and the gap, 34 dp of 420 dpi.
    left, right = left + 89, right - 89
    sh(f"input swipe {(left + right) // 2} {y} {round(left + (right - left) * percent / 100)} {y} 400")
    until(lambda: any(find(f"Gray at {n} percent") for n in range(percent - 1, percent + 2)), f"a drag sets about {percent} percent")
    return next(n for n in range(percent - 1, percent + 2) if find(f"Gray at {n} percent"))


def quick_steps():
    """Taps faster than Shizuku takes a level. Each step counts from the tap before it, not from the last level that
    Android took."""
    if not rooted:
        return print("  not checked without root: quick steps while Shizuku is slow")
    service = sh(f"pgrep -f '{APP}:shel[l]'")
    slow = f"while :; do kill -STOP {service}; sleep 0.3; kill -CONT {service}; sleep 0.02; done"
    for words, end in [("More gray", 85), ("Less gray", 55)]:
        x, y = still(words)
        try:
            sh(f"({slow}) & busy=$!; for i in 1 2 3 4 5 6; do input tap {x} {y}; sleep 0.1; done; kill $busy")
        finally:
            sh(f"kill -CONT {service}")
        until(lambda: find(f"Gray at {end} percent"), f"six quick taps on {words} are six steps")


def steps_without_a_flash():
    """Steps the gray up and down with Android's animations off. A flash of full color between two levels lasts
    one frame, and a record has about one in three of those, so this takes 16 steps."""
    view, (up, y), (down, _) = chip("Candle"), still("More gray"), still("Less gray")
    steps = f"sleep 1; for i in 1 2 3 4 5 6 7 8; do input tap {up} {y}; sleep 0.4; input tap {down} {y}; sleep 0.4; done"
    sh("settings put global animator_duration_scale 0")
    try:
        seen = [max(s) - min(s) for s in shades(record(view, 12, lambda: sh(steps)))]
    finally:
        sh("settings put global animator_duration_scale 1")
    check(min(seen) < seen[0], f"Candle's chip goes from {seen[0]} to {min(seen)} percent off gray and back")
    check(max(seen) <= seen[0] + 3, f"no frame on the way has more color than that (at most {max(seen)} percent off gray)")


def shizuku_one_warmth():
    """A warmth on a phone where only Shizuku can show another one."""
    if not one_warmth:
        return print("  skipped: this emulator takes a new warmth from an app")
    before = with_shizuku()
    pick("Lamp")
    until(lambda: shows(WARMTH="2596", NIGHT="1"), "Lamp is on, with its own warmth")
    check(not find(ANDROIDS_WARMTH), "the app says nothing about Android's own warmth")

    shizuku(False)
    wait_for(ANDROIDS_WARMTH)
    pick("Newsprint")
    until(lambda: shows(WARMTH="2596", NIGHT="0"), "without Shizuku, Newsprint is plain, because Lamp's warmth is too warm for it")
    settled()
    white = color("True color")
    check(near(white, [100, 100, 100]), f"white is {white} percent")
    pick("True color", keep=False)
    until(lambda: state() == before | {WARMTH: "2596"}, "True color puts back all that needs no Shizuku")
    show("Part of the last look is still on")
    reboot()
    pick("Newsprint")
    until(lambda: shows(WARMTH="2596", NIGHT="0"), "after a restart, the warmth still waits")

    shizuku(True)
    until(lambda: shows(WARMTH="4082", NIGHT="1"), "once Shizuku runs, the look gets its own warmth by itself", 20)
    settled()
    white = color("True color")
    check(near(white, [100, 86, 72]), f"and shows it: white is {white} percent")
    true_color(before)
    sh(f"settings put secure {NIGHT} 1")
    time.sleep(4)
    white = color("True color")
    check(near(white, [100, 75, 51]), f"your own Night Light has Android's 2850 K again: white is {white} percent")


def shizuku_gray():
    before = with_shizuku()
    pick("Lamp")
    pick("Dusk", keep=False)
    until(lambda: find("Keep this look?"), "the first part gray asks")
    tap("Keep")
    until(lambda: find("Gray at 50 percent"), "Dusk starts half gray")
    time.sleep(4)
    white = color("True color")
    check(near(white, [100, 76, 54] if stages else [100, 100, 100]), f"white is {white} percent")
    is_gray_at(50, white)
    tap("More gray")
    until(lambda: find("Gray at 55 percent"), "a step more is 55 percent")
    is_gray_at(55, white)
    quick_steps()
    is_gray_at(55, white)
    steps_without_a_flash()
    is_gray_at(drag(20), white)
    is_gray_at(drag(0), white)
    is_gray_at(drag(100), white)
    check(shows(GRAY="1") and not lent()[0], "all gray is Android's own gray switch")
    pick("Lamp")
    pick("Dusk")
    until(lambda: find("Gray at 100 percent"), "Dusk keeps the level that you gave it")
    level = drag(70)
    until(lambda: lent()[0], "Android has the level")
    look = settled()

    reboot()
    until(lambda: not lent()[0], "a restart ends the level")
    open_app()
    show("Open Shizuku")
    check(settled()[GRAY] == "1", "70 percent is nearer to all gray, so the look has that until then")
    # Without a level of 100 first, Android's first level after a restart turns the screen black.
    def back():
        shizuku(True)
        until(lambda: lent()[0], "once Shizuku runs, the level is back by itself", 15)

    whites = shades(record(chip("True color"), 22, back))
    darkest = min(w[0] for w in whites)
    check(darkest > 90, f"white never went below {darkest} percent on the way")
    is_gray_at(level, white)
    check(settled() == look, "the look is as it was before the restart")
    true_color(before)
    check(lent() == (False, {}), "Android has no gray level any more")


def shizuku_trial_put_back():
    before = with_shizuku()
    none = (before, (False, {}))

    def asks(what):
        until(lambda: find("Keep this look?"), what)
        check((state(), lent()) != none, "it is on while it asks")

    def asks_nothing(mode, gray):
        pick(mode, keep=False)
        until(lambda: find(f"Gray at {gray} percent"), f"{mode} is at {gray} percent, which you kept")
        look = settled()
        check(look != before and look[PEAK] == before[PEAK] and not lent()[0], "it has no part gray and no 60 Hz")
        check(not find("Keep this look?"), "and asks nothing")

    pick("Lamp")
    settled()
    tap("Less gray")
    asks("the first part gray asks")
    until(lambda: (state(), lent()) == none, "without an answer, all of it goes back", 20)
    asks_nothing("Lamp", 100)
    drag(0)
    tap("More gray")
    asks("the first part gray asks again")
    tap("Go back")
    until(lambda: (state(), lent()) == none, "Go back puts all of it back")
    asks_nothing("Lamp", 0)

    if rate() <= 60:
        return print("  not checked: this emulator's screen has nothing above 60 Hz")
    reach("Hold 60 Hz")
    asks("the first 60 Hz asks")
    until(lambda: (state(), lent()) == none, "without an answer, all of it goes back", 20)
    asks_nothing("Newsprint", 100)
    true_color(before)
    reach("Hold 60 Hz")
    pick("Newsprint", keep=False)
    asks("60 Hz that you turn on in True color asks with the next look")
    tap("Go back")
    until(lambda: (state(), lent()) == none, "Go back puts all of it back")
    asks_nothing("Newsprint", 100)
    true_color(before)


def colorful(white):
    """Opens a page of Android's Settings that has a bar of each color, and says how far from gray the most
    colorful bar is, in percent, under a look whose white is `white`."""
    sh("am start -W -a com.android.settings.ACCESSIBILITY_COLOR_SPACE_SETTINGS")
    still("Purple")
    frame = record("crop=60:1190:900:727,scale=1:8:flags=area")[-8 * 3 :]
    bars = ([c / 2.55 / w * 100 for c, w in zip(frame[i : i + 3], white, strict=True)] for i in range(0, len(frame), 3))
    return round(max(max(b) - min(b) for b in bars))


def shizuku_apps():
    before = with_shizuku()
    pick("Dusk")
    until(lambda: find("Gray at 50 percent"), "Dusk is on")
    drag(0)
    time.sleep(4)
    white = color("True color")
    had = colorful(white)
    check(had > 60, f"Android's Settings has colors, up to {had} percent from gray")

    open_app()
    reach("Gray for single apps")
    reach("Settings")
    check(show("Gray at 100 percent"), "Settings starts all gray")
    until(lambda: lent()[1] == {SETTINGS: 0}, "Android has the level for Settings alone")
    has = colorful(white)
    check(has < 10, f"Settings is gray now, at most {has} percent off")
    open_app()
    show("More gray")
    level = drag(40)
    until(lambda: lent()[1] == {SETTINGS: 100 - level}, "the level goes to Android")
    tap("Done")
    show(f"Settings at {level} percent")
    is_gray_at(0, white)

    reboot()
    check(lent()[1] == {}, "a restart ends the gray of single apps")
    has = colorful(white)
    check(has > 60, f"Settings has its colors again, up to {has} percent from gray")
    open_app()
    show("Open Shizuku")
    close_app()
    shizuku(True)
    until(lambda: lent()[1] == {SETTINGS: 100 - level}, "once Shizuku runs, the gray of Settings is back by itself", 20)

    true_color(before)
    until(lambda: lent() == (False, {}), "True color ends the gray of single apps")
    pick("Dusk")
    until(lambda: lent()[1] == {SETTINGS: 100 - level}, "the next look brings it back")
    reach("Gray for single apps")
    reach("Settings")
    until(lambda: lent()[1] == {}, "Settings is off the list")
    tap("Done")
    true_color(before)


def rate():
    """How often the screen draws, in Hz."""
    return round(float(re.search(r"mActiveRenderFrameRate=([0-9.]+)", sh("dumpsys display")).group(1)))


def shizuku_rate():
    before = with_shizuku()
    fast = rate()
    if fast <= 60:
        return print("  skipped: this emulator's screen has nothing above 60 Hz")
    pick("Lamp")
    reach("Hold 60 Hz")
    until(lambda: find("Keep this look?"), "the first 60 Hz asks")
    tap("Keep")
    until(lambda: shows(PEAK="60.0", LOW="60.0"), "both refresh settings are at 60")
    until(lambda: rate() == 60, f"the screen goes from {fast} Hz to 60")
    true_color(before)
    until(lambda: rate() == fast, f"the screen is back at {fast} Hz")

    sh(f"settings delete system {PEAK}; settings delete system {LOW}")
    before |= {PEAK: None, LOW: None}
    pick("Newsprint")
    until(lambda: shows(PEAK="60.0", LOW="60.0"), "the next look holds 60 Hz too, where nobody ever set a rate")
    settled()
    shizuku(False)
    pick("True color", keep=False)
    until(lambda: state() == before | {PEAK: "60.0", LOW: "60.0"}, "without Shizuku, True color puts back all but the refresh rate")
    show("Pick True color before you uninstall Sanguine")
    check(any("Set the refresh rate again too" in words for words, _, _ in nodes()), "the app says how to undo that by hand")
    reboot()
    check(shows(PEAK="60.0", LOW="60.0"), "a restart keeps the refresh rate")
    shizuku(True)
    until(lambda: state() == before, "once Shizuku runs, the refresh rate is unset again by itself", 20)

    pick("Newsprint")
    until(lambda: shows(PEAK="60.0", LOW="60.0"), "a look holds 60 Hz again")
    settled()
    sh(f"settings put system {PEAK} 90.0")
    open_app()
    time.sleep(2)
    check(shows(PEAK="90.0"), "Sanguine does not write over a refresh rate that you change")
    true_color(before | {PEAK: "90.0"})


def shizuku_rate_unavailable():
    before = with_shizuku()
    pick("Lamp")
    look = settled()
    sh("settings put system user_refresh_rate 120")
    try:
        close_app()
        kill()
        open_app()
        reach("Hold 60 Hz is not available")
        time.sleep(1)
        check(settled() == look, "a tap there changes nothing")
        true_color(before)
    finally:
        sh("settings delete system user_refresh_rate")


def shizuku_unihertz():
    """An emulator has no refresh manager of that maker, so `touch` and `choose` write what a real one does."""
    before = with_shizuku()
    if rate() <= 60:
        return print("  skipped: this emulator's screen has nothing above 60 Hz")

    def touch():
        if state()[MAKER] == "3":
            for hz in ["120.0", "60.0"]:
                sh(f"settings put system {LOW} {hz}")

    def choose(choice, hz):
        sh(f"settings put system {LOW} {hz}; settings put global {MAKER} {choice}")

    choose(3, "120.0")
    before |= {LOW: "120.0", MAKER: "3"}
    # Sanguine lists the refresh settings once for each process.
    close_app()
    kill()
    pick("Lamp")
    reach("Hold 60 Hz")
    until(lambda: find("Keep this look?"), "on a phone with Unihertz's own refresh setting, the first 60 Hz asks")
    tap("Keep")
    until(lambda: shows(PEAK="60.0", LOW="60.0", MAKER="0"), "Unihertz's setting is at 60 Hz too, and both of Android's")
    touch()
    check(shows(LOW="60.0") and rate() == 60, "the screen stays at 60 Hz")
    pick("True color", keep=False)
    until(lambda: shows(PEAK="120.0", MAKER="3"), "True color puts Unihertz's own choice back")
    touch()
    before |= {LOW: "60.0"}
    until(lambda: settled() == before, "the lowest rate is the phone's own again")

    pick("Newsprint")
    until(lambda: shows(PEAK="60.0", LOW="60.0", MAKER="0"), "the next look holds 60 Hz too")
    settled()
    shizuku(False)
    pick("True color", keep=False)
    until(lambda: state() == before | {PEAK: "60.0"}, "without Shizuku, Unihertz's own choice still goes back")
    shizuku(True)
    until(lambda: state() == before, "once Shizuku runs, the rest goes back too", 20)

    pick("Newsprint")
    until(lambda: shows(PEAK="60.0", LOW="60.0", MAKER="0"), "a look holds 60 Hz again")
    settled()
    choose(1, "90.0")
    open_app()
    time.sleep(2)
    check(shows(LOW="90.0", MAKER="1"), "Sanguine does not write over a rate that you pick in Unihertz's settings")
    true_color(before | {LOW: "90.0", MAKER: "1"})

    if rooted:
        # Until somebody picks a rate there, only the phone's build says that it is one of Unihertz's.
        sh(f"settings delete global {MAKER}; settings delete system {LOW}; setprop ro.agui.refresh_rate_support yes")
        before |= {LOW: None, MAKER: None}
        close_app()
        kill()
        pick("Newsprint")
        until(lambda: shows(PEAK="60.0", LOW="60.0", MAKER="0"), "a look holds 60 Hz where nobody has picked a rate yet")
        true_color(before)
        reboot()  # Nothing else takes that property away.


def shizuku_fallback():
    before = with_shizuku()
    pick("Dusk")
    until(lambda: find("Gray at 50 percent"), "Dusk is half gray")
    fast = rate() > 60
    if fast:
        reach("Hold 60 Hz")
        tap("Keep")
        until(lambda: shows(PEAK="60.0", LOW="60.0"), "it holds 60 Hz")
    look, levels = settled(), lent()
    held = {k: look[k] for k in [PEAK, LOW, *([WARMTH] if one_warmth else [])]}

    shizuku(False)
    show("Open Shizuku")
    check(settled() == look and lent() == levels, "the look stays as it is")
    pick("Lamp")
    until(lambda: shows(GRAY="1"), "a look without Shizuku still works")
    check(all(state()[k] == v for k, v in held.items()), "and leaves what it could not put back")
    pick("True color", keep=False)
    until(lambda: state() == before | held, "True color puts back all that needs no Shizuku")
    show("Part of the last look is still on")
    close_app()
    shizuku(True)
    until(lambda: state() == before and lent() == (False, {}), "once Shizuku runs, the rest goes back with the app closed", 20)
    if not rooted:
        return
    check("note.json" not in sh(f"ls /data/user/0/{APP}/no_backup"), "the note is gone")

    sh("logcat -c")
    # With all that Shizuku adds, a look takes about 100 ms from its first note.
    for stop in range(0, 100, 20):
        open_app()
        x, y = show("Dusk", up=True)
        sh(tap_and_kill(x, y, stop, "shizuku_server"))
        show("Open Shizuku")
        check(settled()[GRAY] == "0", f"Shizuku stops {stop} ms into Dusk, and without it half gray is no gray")
        shizuku(True)
        until(lambda: (settled(), lent()) == (look, levels), "once Shizuku runs, the look is whole", 20)
        true_color(before)
        until(lambda: lent() == (False, {}), "True color ends the gray level too")
    cut = int(sh("logcat -d -s Sanguine | grep -c 'Shizuku stopped during'; true"))
    check(cut > 0, f"{cut} of 5 stops cut off a step of the look")


def red():
    """The process that Shizuku runs for Darkroom's red, or an empty text."""
    return sh(f"pgrep -f '{APP}:re[d]'; true")


def brightest():
    """The highest red, green and blue anywhere on a screenshot. It has the red in it, and none of Android's own color
    stages. On a page with something white these are the numbers of white."""
    with tempfile.TemporaryDirectory() as folder:
        sh("screencap -p /data/local/tmp/red.png")
        adb("pull", "/data/local/tmp/red.png", f"{folder}/red.png")
        page = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f"{folder}/red.png", "-vf", "format=rgb24", "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
    return tuple(max(page[at::3]) for at in range(3))


def only_red():
    return brightest()[1:] == (0, 0)


RED, WHITE = (204, 0, 0), (255, 255, 255)


def shizuku_darkroom():
    """The red is there just while its process runs, and that ends with Shizuku."""
    before = with_shizuku()
    # The app asks the phone itself, as soon as Shizuku lets it.
    if find("Darkroom. Needs root"):
        return print("  skipped: this emulator's compositor takes no shader from an app")
    pick("Darkroom", keep=False)
    until(lambda: find("Keep this look?"), "the first red asks")
    check(brightest() == RED, f"white is exactly {RED} while it asks")
    until(lambda: state() == before and not red(), "without an answer, all of it goes back", 20)
    check(brightest() == WHITE, "white is white again")

    pick("Darkroom")
    until(lambda: shows(THEME="2") and red(), "you keep Darkroom")
    look = settled()
    check(brightest() == RED, f"white is exactly {RED}")
    close_app()
    kill()
    check(red() and only_red(), "with the app not running, no pixel of the home screen has green or blue")
    # The home screen turns itself back, so Settings comes first.
    sh("am start -W -a android.settings.SETTINGS; wm user-rotation lock 1")
    until(lambda: "mCurrentRotation=ROTATION_90" in sh("dumpsys window displays | grep mCurrentRotation"), "the phone is on its side")
    check(only_red(), "no pixel has green or blue")
    sh("wm user-rotation free")
    close_app()
    sh("input keyevent SLEEP; sleep 2; input keyevent WAKEUP; wm dismiss-keyguard; sleep 1")
    check(only_red(), "it is there after the screen was off")

    kill()
    sh(f"kill -9 {red()}")
    check(not only_red(), "when the process of the red ends, the red ends too, with the app not running")
    open_app()
    until(lambda: red() and brightest() == RED, "the app brings it back")
    time.sleep(6)  # One that ends in its first five seconds does not come back by itself.
    sh(f"kill -9 {red()}")
    until(lambda: red() and brightest() == RED, "and by itself while it runs")

    close_app()
    kill()
    shizuku(False)
    until(lambda: state() == before and not red(), "Shizuku stops with the app not running: the red ends, and the rest of Darkroom goes back", 20)
    check(not only_red(), "the screen has its colors")
    open_app()
    show("Darkroom. Needs Shizuku to run", up=True)
    tap("Darkroom")
    close_app()
    check(settled() == before, "a tap on Darkroom changes nothing now")
    shizuku(True)
    open_app()  # On Android 17, Shizuku 13.6.0 tells no app that it has started, and this one asks when it comes to the front.
    until(lambda: state() == look and red() and only_red(), "once Shizuku runs, Darkroom is back with no new pick", 20)
    close_app()

    reboot()
    until(lambda: state() == before and not red(), "a restart ends the red, and the rest of Darkroom goes back", 60)
    shizuku(True)
    open_app()
    until(lambda: state() == look and red(), "once Shizuku runs, Darkroom is back with no new pick", 20)
    close_app()
    kill()
    true_color(before)
    check(not red() and brightest() == WHITE, "True color ends the red")
    pick("Darkroom")
    until(red, "Darkroom is on again")
    earlier = red()
    adb("install", "-r", str(APK))
    until(lambda: red() not in ("", earlier), "an update of the app starts the red again", 20)
    adb("uninstall", APP)
    until(lambda: not red(), "the red ends when you uninstall the app")


def shizuku_darkroom_step():
    """A step with Darkroom starts and ends by an alarm with the app not running, and waits while Shizuku does not run."""
    before = with_shizuku()
    if find("Darkroom. Needs root"):
        return print("  skipped: this emulator's compositor takes no shader from an app")
    set_clock(today("15:00:00"))
    looks = learn("Newsprint", "Candle", "Darkroom")
    reach("Schedule")
    until(lambda: state() == looks["Newsprint"] and not red(), "the schedule shows Newsprint")
    open_step("Darkroom. 11:30 PM")
    wait_for("Darkroom starts at 11:30 PM and lasts until Newsprint at 7:00 AM")
    done("Darkroom. 11:30 PM")
    close_app()
    set_clock(today("23:29:30"))
    until(lambda: state() == looks["Candle"], "before 11:30 PM the look is Candle")
    by_alarm("23:29:35", lambda: state() == looks["Darkroom"] and red())
    check(only_red(), "no pixel has green or blue")
    by_alarm(int(today("06:59:30")) + 86400, lambda: state() == looks["Newsprint"] and not red())
    check(not only_red(), "the screen is not red any more")

    set_clock(today("23:29:30"))
    until(lambda: state() == looks["Candle"], "in the evening the look is Candle again")
    shizuku(False)
    kill()
    until(lambda: int(sh("date +%H%M")) >= 2331, "the time of the Darkroom step has passed without Shizuku", 120)
    check(settled() == looks["Candle"] and not red(), "Candle, the step before it, is still on")
    open_app()
    show(f"Darkroom. 11:30 PM. Waits: needs {darkroom}")
    open_step("Darkroom. 11:30 PM")
    wait_for(f"Darkroom needs {darkroom}, so this step waits. The step before it goes on")
    done("Darkroom. 11:30 PM")
    close_app()
    kill()
    shizuku(True)
    set_clock(today("23:40:00"))  # As in `shizuku_darkroom`: something has to start the app.
    until(lambda: state() == looks["Darkroom"] and red(), "once Shizuku runs, the step is on at the app's next start", 20)
    kill()
    shizuku(False)
    until(lambda: state() == looks["Candle"] and not red(), "Shizuku stops in the middle of the step: Candle goes on", 20)
    true_color(before)


def shizuku_schedule():
    """The looks of the schedule with what Shizuku adds, with the app closed or not running."""
    before = with_shizuku()
    if stages:
        # As in `schedule`: only then does an Extra dim that a restart turns off look as before.
        dim_in_settings(SWITCH, 300, 700, SWITCH)
        before = settled()
    fast = rate() > 60
    set_clock(today("15:00:00"))
    looks = learn("Newsprint", "Lamp", "Candle")
    true_color(before)
    reach("Schedule")
    until(lambda: state() == looks["Newsprint"], "the schedule shows Newsprint")
    pick("True color", keep=False)
    until(lambda: state() == before, "True color is on")
    if fast:
        reach("Hold 60 Hz")
    close_app()
    set_clock(today("19:30:00"))
    until(lambda: state() == looks["Lamp"], "Lamp comes by itself, without the 60 Hz that nobody has kept", 20)
    if fast:
        open_app()
        show("Pick Lamp again to try it with 60 Hz", up=True)
        pick("Lamp", keep=False)
        tap("Keep")
        for mode in looks:
            looks[mode] |= {PEAK: "60.0", LOW: "60.0"}
        until(lambda: state() == looks["Lamp"], "a pick asks, and then Lamp holds 60 Hz")
    pick("Lamp")
    tap("Less gray")
    tap("Keep")
    until(lambda: find("Gray at 95 percent") and lent()[0], "you keep Lamp at 95 percent gray")
    lamp = (settled(), lent())
    close_app()
    kill()
    set_clock(today("22:30:00"))
    until(lambda: (state(), lent()) == (looks["Candle"], (False, {})), "a new clock changes the look to Candle, with all of its gray", 20)
    dead_before_step("18:59:30")
    check(lent() == (True, {}), "and to Dusk at half gray, because you have kept a gray level")
    until(lambda: (state(), lent()) == lamp, "an alarm changes the look to Lamp at 95 percent gray", 90)
    # As in `schedule`: a restart with the clock ahead keeps Android from saying which app is in front.
    set_clock(int(time.time()))
    reboot()
    until(lambda: len(alarms()) == 2, "the restart has set the alarms again", 60)
    shizuku(True)
    set_clock(today("19:30:00"))
    until(lambda: (state(), lent()) == lamp, "after a restart, Lamp is whole again once Shizuku runs", 60)
    true_color(before)
    check(lent() == (False, {}), "Android has no gray level any more")


def shizuku_stops():
    """The same as stop-between-steps, with a gray level, 60 Hz and a single app in the look."""
    if not rooted:
        return print("  skipped: only a rooted emulator can stop the app at a chosen moment")
    before = with_shizuku()
    pick("Dusk")
    until(lambda: find("Gray at 50 percent"), "Dusk is half gray")
    if rate() > 60:
        reach("Hold 60 Hz")
        tap("Keep")
        until(lambda: shows(PEAK="60.0", LOW="60.0"), "it holds 60 Hz")
    reach("Gray for single apps")
    reach("Settings")
    until(lambda: lent()[1] != {}, "Settings is gray")
    tap("Done")
    both = lambda: (settled(), lent())
    dusk, none = both(), (before, (False, {}))
    true_color(before)
    until(lambda: lent() == none[1], "Android has no gray level")
    middles = 0
    # With all that Shizuku adds, a look takes about 100 ms from its first note.
    stops = range(0, 120, 15)
    for stop in stops:
        for mode, end in [("Dusk", dusk), ("True color", none)]:
            open_app()
            x, y = wait_for(mode)
            sh(tap_and_kill(x, y, stop))
            middles += (state(), lent()) not in (dusk, none)
            open_app()
            until(lambda: both() == end, f"killed {stop} ms into {mode}, the app finishes", 20)
    check(middles >= 4, f"{middles} of {2 * len(stops)} kills came between two steps")


# Red, green and blue at white in percent, and the share of gray, from the plan's table of modes.
MODES = {
    "Newsprint": ([96, 87.7, 76.3], 1), "Dusk": ([100, 79, 53], 0.5), "Lamp": ([100, 70, 35], 1),
    "Candle": ([70, 38, 0], 1), "Darkroom": ([80, 0, 0], 1),
}  # fmt: skip


def light(percent):
    """The light that a color value gives off, by the sRGB standard."""
    v = percent / 100
    return 100 * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)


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
    show("True color", up=True)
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
    show("The left side")
    x, top = wait_for("Phones apply exact colors in two ways")
    y = (top + wait_for("The left side")[1]) // 2
    left, middle, right = [percents(record(around(at, y))[-3:]) for at in (x - 330, x, x + 330)]
    check(near(left, middle) and right[0] > middle[0] + 20, f"red comes out as {middle} percent, like the left side {left}, and not like the right side {right}")
    reach("The right side")
    until(lambda: holds("Newsprint", light), "the right side sends the numbers that count light")
    until(lambda: not find("The left side"), "the squares go away after the answer")
    show("Compare the squares again")
    got, off = color("True color"), [light(w) for w in MODES["Newsprint"][0]]
    check(near(got, off), f"on this display that makes white {got} percent, which is too dark")
    kill()
    open_app()
    time.sleep(1)
    check(holds("Newsprint", light) and not find("The left side"), "the choice stays when the app starts again, and nobody asks again")
    reach("Compare the squares again")
    show("The right side", up=True)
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
    learn("Newsprint", "Lamp")
    reach("Schedule")
    until(lambda: holds("Dusk"), "at 6 PM the schedule shows Dusk's own numbers")
    close_app()
    kill()
    dead_before_step("18:59:30")
    check(holds("Dusk"), "half a minute before 7 PM they are still there")
    until(lambda: holds("Lamp"), "an alarm sends Lamp's own numbers, with the app not running", 90)

    sh(f"appops set {APP} GET_USAGE_STATS allow")
    open_app()
    reach("Apps left alone")
    press("Allow")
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


@needs_root
def darkroom_step():
    before = fresh_root()
    own = compositor()
    set_clock(today("21:00:00"))
    plain, by_settings = learn("Candle")["Candle"], compositor()
    use_root()
    learn("Newsprint", "Candle", "Darkroom")
    reach("Schedule")
    until(lambda: holds("Lamp"), "at 9 PM the schedule shows Lamp's own numbers")
    open_step("Darkroom. 11:30 PM")
    wait_for("Darkroom starts at 11:30 PM and lasts until Newsprint at 7:00 AM")
    done("Darkroom. 11:30 PM")
    close_app()
    set_clock(today("23:29:30"))
    until(lambda: holds("Candle"), "before 11:30 PM the look is Candle")
    by_alarm("23:29:35", lambda: holds("Darkroom"))

    set_clock(int(time.time()))
    reboot()
    set_clock(today("23:45:00"))
    until(lambda: holds("Darkroom"), "after a restart, Darkroom is on again", 60)
    by_alarm(int(today("06:59:30")) + 86400, lambda: holds("Newsprint"))

    set_clock(today("23:45:00"))
    until(lambda: holds("Darkroom"), "at night Darkroom is back")
    open_app()
    reach("Stop using root")
    until(lambda: same(compositor(), by_settings) and state() == plain, "without root, the step before it carries on")
    show(f"Darkroom. 11:30 PM. Waits: needs {darkroom}", up=True)
    use_root()
    until(lambda: holds("Darkroom"), "with root again, Darkroom is on")
    true_color(before)
    until(lambda: same(compositor(), own), "Android's own colors are back")


@needs_root
def shizuku_root():
    """What Shizuku adds to a look made with root, and which of the two gives a look its gray."""
    before = with_shizuku()
    own, none = compositor(), (False, {})
    pick("Dusk")
    until(lambda: lent() == (True, {}), "without root, Shizuku gives Dusk its half gray")
    settled()
    time.sleep(4)  # Android fades to a warmth for three seconds.
    without_root = compositor()
    check(not same(without_root, own) and not holds("Dusk"), "that is neither Android's own color nor Dusk's own numbers")
    true_color(before)

    let_in(True)
    use_root()
    pick("Dusk")
    until(lambda: holds("Dusk"), "Dusk is on, with its own numbers")
    settled()
    check(lent() == none and find("Dusk") and not find("More gray"), "Shizuku gives it no gray level, and the app offers none")

    fast = rate() > 60
    if fast:
        reach("Hold 60 Hz", up=True)
        tap("Keep")
        until(lambda: shows(PEAK="60.0", LOW="60.0"), "it holds 60 Hz")
    reach("Gray for single apps")
    reach("Settings")
    until(lambda: lent() == (False, {SETTINGS: 0}), "Android has the level for Settings alone")
    tap("Done")
    check(holds("Dusk"), "the numbers stay through both")

    reach("Stop using root")
    until(lambda: lent() == (True, {SETTINGS: 0}), "without root, Shizuku gives Dusk its half gray again")
    until(lambda: same(compositor(), without_root), "the numbers are gone, and Dusk is as it was without root")
    use_root()
    until(lambda: holds("Dusk") and lent() == (False, {SETTINGS: 0}), "with root again, the numbers take over")

    shizuku(False)
    pick("True color", keep=False)
    until(lambda: same(compositor(), own), "without Shizuku, True color still takes the numbers away")
    if fast:
        check(shows(PEAK="60.0", LOW="60.0"), "the refresh rate waits for Shizuku")
    shizuku(True)
    until(lambda: state() == before and lent() == none, "once Shizuku runs, the rest goes back too", 20)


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
    "edited-time": edited_time,
    "preset-day": preset_day,
    "chosen-time": chosen_time,
    "end-of-schedule": end_of_schedule,
    "added-step": added_step,
    "most-and-least": most_and_least,
    "waiting-step": waiting_step,
    "sun-step": sun_step,
    "refused-place": refused_place,
    "permissions": permissions,
    "update": update,
    "left-alone": left_alone,
    "aod-modes": aod_modes,
    "aod-message": aod_message,
    "aod-step": aod_step,
    "aod-question": aod_question,
    "aod-stop": aod_stop,
    "aod-service": aod_service,
    "aod-root": aod_root,
    "warmth-and-dim": warmth_and_dim,
    "exact-colors": exact_colors,
    "sent-again": sent_again,
    "root-put-back": root_put_back,
    "root-stops": root_stops,
    "count-choice": count_choice,
    "root-question": root_question,
    "root-refused": root_refused,
    "root-schedule": root_schedule,
    "darkroom-step": darkroom_step,
}
# These need Shizuku on the emulator.
LENT = {
    "aod-shizuku": aod_shizuku,
    "aod-darkroom": aod_darkroom,
    "aod-darkroom-step": aod_darkroom_step,
    "shizuku-setup": shizuku_setup,
    "shizuku-warmth": shizuku_warmth,
    "shizuku-one-warmth": shizuku_one_warmth,
    "shizuku-gray": shizuku_gray,
    "shizuku-apps": shizuku_apps,
    "shizuku-trial-put-back": shizuku_trial_put_back,
    "shizuku-rate": shizuku_rate,
    "shizuku-rate-unavailable": shizuku_rate_unavailable,
    "shizuku-unihertz": shizuku_unihertz,
    "shizuku-fallback": shizuku_fallback,
    "shizuku-darkroom": shizuku_darkroom,
    "shizuku-darkroom-step": shizuku_darkroom_step,
    "shizuku-schedule": shizuku_schedule,
    "shizuku-stops": shizuku_stops,
    "shizuku-root": shizuku_root,
}

if sh("getprop ro.kernel.qemu") != "1" and sh("getprop ro.boot.qemu") != "1":
    raise SystemExit("This changes the phone's settings, so it runs on an emulator only.")
rooted = sh("id -u") == "0"
sh("settings put global hide_error_dialogs 1")  # The dialog of a second crash keeps the crashed app running.
# What Darkroom needs besides Android's own settings.
darkroom = "Shizuku to run" if int(sh("getprop ro.build.version.sdk")) >= 37 else "root"
stages = sh("cmd overlay lookup android android:bool/config_nightDisplayAvailable") == "true"
# The look that a new schedule shows at 6 PM. The app asks once for each of Android's settings, not for each look,
# so Dusk needs no answer of its own after Newsprint, but it does need Night Light.
evening = "Dusk" if stages else "Newsprint"
manager = "magisk" in sh("which magisk; true")
one_warmth = "Color mode: -1" in sh("dumpsys color_display")
has_shizuku = SHIZUKU in sh(f"pm list packages {SHIZUKU}")
if not has_shizuku:
    print("Without Shizuku on this emulator, its scenarios are left out. tools/android-shizuku.sh installs it.")
for name in sys.argv[2:] or [*ALL, *(LENT if has_shizuku else [])]:
    print(name, flush=True)
    began = time.monotonic()
    (ALL | LENT)[name]()
    print(f"  passed in {time.monotonic() - began:.0f} s", flush=True)
