# Sanguine

Sanguine is a menu bar app for the Mac that tints, grays and dims the whole screen, so it looks more like paper. It is written in [Blood](https://github.com/anomalyco/blood) and has no Swift, Objective-C or C of its own.

> [!WARNING]
> The Mac used to test this restarted by itself twice during display tests. The second time was a kernel panic in macOS's graphics code, about a minute after a test changed the colors on a waking display. The cause is not known. Save your work before you turn Sanguine on for the first time.

## Modes

| Mode | White becomes (red, green, blue) | Gray | Default time |
| --- | --- | --- | --- |
| True color | 100, 100, 100 percent | 0 | |
| Newsprint | 96, 89, 79 percent, with paper grain | 100 | 7:00 AM |
| Dusk | 100, 79, 53 percent | 50 | |
| Lamp | 100, 70, 35 percent | 100 | 7:00 PM |
| Candle | 70, 38, 0 percent | 100 | 10:00 PM |
| Darkroom | 80, 0, 0 percent | 100 | |

Each mode except True color has its own sliders for gray, soft white, paper grain and dimming. A mode you pick by hand lasts until the next scheduled time. Control-Option-Command-0 shows true color and brings the mode back. The menu also holds the schedule, a list of apps to leave alone, and Open at login.

## Install

You need a Mac with Apple silicon and Apple's command line developer tools.

```sh
tools/install.sh
```

The script downloads Blood 0.0.23, checks its SHA-256, builds the app, signs it on your Mac without a certificate, and copies it to `~/Applications`. Name another folder to install it there instead.

To uninstall, turn off Open at login, quit from the menu, and delete the app and `~/Library/Application Support/Sanguine`.

## How it works

- **Tint, soft white and dimming.** `CGSetDisplayTransferByTable` changes how bright each display shows red, green and blue. macOS drops the change when the app ends. Screenshots do not show it.
- **Gray.** macOS's own Color Filters setting does it, through `MADisplayFilterPref` calls that Apple does not document.
- **Paper grain.** One transparent window per display draws it. Clicks pass through.
- **Night Shift.** A mode pauses it, so the two do not tint the screen twice. This uses Apple's private CoreBrightness framework.

A macOS update can break the calls Apple does not document.

## Putting your settings back

Color Filters and Night Shift stay changed after an app ends. Before Sanguine changes either one, it saves how you had them in a note. Turning it off or quitting restores both. If the app crashes, a second process that was waiting for it to end restores them. If both processes die or the Mac loses power, the note stays, and the next launch restores your settings or carries on with the mode. Sanguine deletes the note only after macOS has written your filter setting to its file.

`core/hold.blood` holds this rule. `core/hold_tests.blood` runs it through every order of steps, crashes and power cuts within the limits written in that file.

## Limits

- While a mode is on, Sanguine reverses changes you make to Color Filters in System Settings.
- Other apps that change the display's colors, such as f.lux, will conflict with it.
- If Night Shift's schedule turns on or off in the same second that Sanguine restores it, Night Shift can end up in the earlier state until its next change.

## Work on it

```sh
tools/blood.sh check core app   # compile
tools/blood.sh test core        # tests, which never touch the screen
tools/prove.sh ~/Applications/Sanguine.app
```

`tools/prove.sh` changes the colors of the real screen and ends the app in several ways to check that your settings come back. Read the warning above first.

`pkg/objc` is an unchanged copy from Blood 0.0.23 with its own MIT license. Sanguine is under the MIT license in `LICENSE`.
