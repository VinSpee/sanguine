# Sanguine

Sanguine is a menu bar app for the Mac that tints, grays and dims the whole screen. It is written in [Blood](https://github.com/anomalyco/blood) and has no Swift, Objective-C or C of its own.

## Modes

| Mode | White becomes (red, green, blue) | Gray | Default time |
| --- | --- | --- | --- |
| True color | 100, 100, 100 percent | 0 | |
| Newsprint | 96, 89, 79 percent | 100 | 7:00 AM |
| Dusk | 100, 79, 53 percent | 50 | |
| Lamp | 100, 70, 35 percent | 100 | 7:00 PM |
| Candle | 70, 38, 0 percent | 100 | 10:00 PM |
| Darkroom | 80, 0, 0 percent | 100 | |

Candle and Darkroom also switch the Mac to the dark theme, so apps and pages that follow it turn dark instead of dim white. Each mode except True color has its own sliders for gray and dimming. A mode you pick by hand lasts until the next scheduled time. Control-Option-Command-0 shows true color and brings the mode back. The menu also holds the schedule, a list of apps to leave alone, and Open at login.

## Install

You need a Mac with Apple silicon and Apple's command line developer tools.

```sh
tools/install.sh
```

The script downloads Blood 0.0.23, checks its SHA-256, builds the app, signs it on your Mac without a certificate, and copies it to `~/Applications`. Name another folder to install it there instead.

To uninstall, turn off Open at login, quit from the menu, and delete the app and `~/Library/Application Support/Sanguine`.

## How it works

- **Gray, tint and dimming.** `SLSSetAccessibilityAdjustments`, a SkyLight call that Apple does not document, takes nine numbers that mix the red, green and blue of every display. macOS keeps them until it restarts, and screenshots do not show them. The simpler `CGSetDisplayTransferByTable` tints too, but on the Mac this was written on it had no effect while a gray filter was on.
- **Night Shift.** A mode pauses it, so the two do not tint the screen twice. This uses Apple's private CoreBrightness framework.
- **Dark theme.** `SLSSetAppearanceThemeLegacy`, another undocumented SkyLight call, sets it. The Auto setting stays as it is.

A macOS update can break the calls Apple does not document.

## Putting your settings back

The screen's colors, Night Shift and the theme stay changed after an app ends. Before Sanguine changes any of them, it saves how you had Night Shift and the theme in a note. Turning it off or quitting puts all three back, and your own Color Filter too if you use one. If the app crashes, a second process that was waiting for it to end does the same. If both processes die or the Mac loses power, the note stays, and the next launch restores your settings or carries on with the mode.

`core/hold.blood` holds this rule. `core/hold_tests.blood` runs it through every order of steps, crashes and power cuts within the limits written in that file.

## Limits

- A mode replaces your own Color Filter while it is on.
- macOS does not report the colors it shows, so no check here can see them. The mode table is worked out from the numbers sent, not measured on a screen.
- If you pick the Dark theme in System Settings while Candle or Darkroom is on, Sanguine cannot tell, because the theme is already dark. It goes back to the theme you had before.
- Other apps that change the display's colors, such as f.lux, will conflict with it.
- If a schedule turns Night Shift or the theme on or off in the same second that Sanguine restores it, that setting can end up in the earlier state until its next change.

## Work on it

```sh
tools/blood.sh check core app   # compile
tools/blood.sh test core        # tests, which never touch the screen
tools/prove.sh ~/Applications/Sanguine.app
```

`tools/prove.sh` changes the colors of the real screen and ends the app in several ways. It checks Night Shift, the theme and the note itself; watch the screen for the colors.

`pkg/objc` is an unchanged copy from Blood 0.0.23 with its own MIT license. Sanguine is under the MIT license in `LICENSE`.
