<p>
  <img src="brand/mark.svg" alt="Sanguine mark" width="64" height="64">
</p>

# Sanguine

Six modes. One menu. No window.

Website: [sanguine.vinspee.me](https://sanguine.vinspee.me)

Sanguine is a menu bar app for the Mac that tints, grays and dims the whole screen. It is written in [Blood](https://github.com/anomalyco/blood) and has no Swift, Objective-C or C of its own.

## Modes

| Mode | White becomes (red, green, blue) | Gray | Default time |
| --- | --- | --- | --- |
| True color | 100, 100, 100 percent | 0 | |
| Newsprint | 96, 88, 76 percent | 100 | 7:00 AM |
| Dusk | 100, 79, 53 percent | 50 | |
| Lamp | 100, 70, 35 percent | 100 | 7:00 PM |
| Candle | 70, 38, 0 percent | 100 | 10:00 PM |
| Darkroom | 80, 0, 0 percent | 100 | |

Candle and Darkroom also switch the Mac to the dark theme, so apps and pages that follow it turn dark instead of dim white. Each mode except True color has its own sliders for gray and dimming. A mode you pick by hand lasts until the next scheduled time. Control-Option-Command-0 shows true color and brings the mode back. The menu also holds the schedule, a list of apps to leave alone, and Open at login.

## Comfort switches

All three are off until you turn them on. They work in every mode, True color included, while Sanguine is on.

- **Stop dithering.** The display flickers single pixels to show colors between the ones it has. Without that, smooth gradients can show faint bands.
- **Stop the evenness correction.** The display driver evens out the brightness across the built-in display. Without that, one part can look brighter than another.
- **Hold 60 Hz.** Keeps every display that can do it at a steady 60 Hz instead of a rate that changes. Scrolling looks less smooth on a 120 Hz display.

None of them stops the backlight flicker of a mini-LED display.

## Install

You need a Mac with Apple silicon and macOS 15 or later.

1. Download [Sanguine.dmg](https://github.com/VinSpee/sanguine/releases/latest/download/Sanguine.dmg) and open it.
2. Drag Sanguine to Applications.
3. Open Terminal, drag **Unblock Sanguine** from the disk image into the Terminal window, and press Return.

Sanguine is not signed with an Apple certificate, so macOS refuses to open a downloaded copy. If you open it before step 3, macOS says that "Sanguine" was not opened. Press Done, not Move to Trash. Opening Unblock Sanguine with a double-click gets the same message, which is why step 3 goes through Terminal.

Step 3 removes the quarantine mark that macOS put on the app, then opens it. Look for the drop in the menu bar. The script runs one command, which you can type instead:

```sh
xattr -dr com.apple.quarantine /Applications/Sanguine.app
```

To do it without Terminal, open Sanguine once and press Done. Then open System Settings, choose Privacy & Security, press Open Anyway, and enter your password.

To uninstall, turn off Open at login, quit from the menu, and delete the app and `~/Library/Application Support/Sanguine`.

### With one command

```sh
curl -fsSL https://raw.githubusercontent.com/VinSpee/sanguine/main/install.sh | sh
```

The script downloads the same disk image, copies Sanguine to Applications and opens it. There is no unblock step, because macOS does not put the quarantine mark on a file that curl downloads.

### Build it yourself

You also need Apple's command line developer tools.

```sh
tools/install.sh
```

The script downloads Blood 0.0.23, checks its SHA-256, builds the app, signs it on your Mac without a certificate, and copies it to `~/Applications`. Name another folder to install it there instead. macOS does not block a copy that was built on the same Mac.

## How it works

- **Gray, tint and dimming.** `SLSSetAccessibilityAdjustments`, a SkyLight call that Apple does not document, takes nine numbers that mix the red, green and blue of every display. macOS keeps them until it restarts. The simpler `CGSetDisplayTransferByTable` tints too, but on the Mac this was written on it had no effect while a gray filter was on.
- **Night Shift.** A mode pauses it, so the two do not tint the screen twice. This uses Apple's private CoreBrightness framework.
- **Dithering and evenness.** These are `enableDither` and `uniformity2D`, two undocumented properties that the display driver keeps for each display output.
- **60 Hz.** `CGDisplaySetDisplayMode`, a documented call. macOS undoes it when the app ends, even after a crash.
- **Dark theme.** `SLSSetAppearanceThemeLegacy`, another undocumented SkyLight call, sets it. The Auto setting stays as it is.

A macOS update can break the calls Apple does not document.

## Putting your settings back

The screen's colors, Night Shift, the theme, dithering and the evenness correction stay changed after an app ends. Before Sanguine changes any of them, it saves how you had them in a note. Turning it off or quitting puts everything back, and your own Color Filter too if you use one. If the app crashes, a second process that was waiting for it to end does the same. If both processes die or the Mac loses power, the note stays, and the next launch restores your settings or carries on with the mode.

`core/hold.blood` holds this rule. `core/hold_tests.blood` runs it through every order of steps, crashes and power cuts within the limits written in that file.

## Limits

- While a comfort switch is on, Sanguine cannot tell that another app also turned that setting off. It turns the setting on again afterwards.
- Turning off Hold 60 Hz, or quitting, returns every display to the size and rate chosen in System Settings. A size that another app set for the time being is lost.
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
tools/dmg.sh                    # builds out/Sanguine.dmg
```

`tools/prove.sh` changes the colors of the real screen and ends the app in several ways. It checks Night Shift, the theme, the comfort switches and the note itself; watch the screen for the colors.

To release, set `VERSION` in `core/about.blood`, merge, and push a tag that matches it, such as `v0.1.0`. The tag builds `Sanguine.dmg` and publishes it in a GitHub release. A tag that does not match the version publishes nothing.

`dmg/background.svg` is the picture in the disk image's window, and `dmg/layout.py` places the icons on it. After you change the picture, run `tools/picture.sh`, which needs Google Chrome, and commit the two PNG files it writes.

`site/` holds the website: one page, one stylesheet and one script, with no build step. Its script carries a copy of the numbers in `core/look.blood` and `core/day.blood`, and its words are a shorter version of this file, so change them together. The page loads the cookieless visit counter at `owlee.vinspee.me` after `sanguine.js` so an unresponsive counter does not delay the menu. Counting runs only on `sanguine.vinspee.me` and ignores query and hash changes, and `nginx.conf` allows only `owlee.vinspee.me` in `script-src` and `connect-src`.

```sh
node --test tests/site_tests.mjs                     # the page's numbers and schedule against the app's
docker build -t sanguine-site .                      # nginx serving site/ on port 8080
docker run --rm -p 8080:8080 sanguine-site           # http://localhost:8080, health at /healthz
```

`pkg/objc` is an unchanged copy from Blood 0.0.23 with its own MIT license. Sanguine is under the MIT license in `LICENSE`.
