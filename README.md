<p>
  <img src="brand/mark.svg" alt="Sanguine mark" width="64" height="64">
</p>

# Sanguine

Six modes. One menu. No window.

Website: [sanguine.vinspee.me](https://sanguine.vinspee.me)

Sanguine is a menu bar app for the Mac that tints, grays and dims the whole screen. It is written in [Blood](https://github.com/anomalyco/blood) and has no Swift, Objective-C or C of its own. There is also [an Android app](#android) with the same modes, as near as Android's own settings get to them, or exact on a rooted phone, and [a kit of shortcuts](#iphone-and-ipad) for iPhone and iPad.

## Modes

| Mode | White becomes (red, green, blue) | Gray | Default time |
| --- | --- | --- | --- |
| True color | 100, 100, 100 percent | 0 | |
| Newsprint | 96, 88, 76 percent | 100 | 7:00 AM |
| Dusk | 100, 79, 53 percent | 50 | |
| Lamp | 100, 70, 35 percent | 100 | 7:00 PM |
| Candle | 70, 38, 0 percent | 100 | 10:00 PM |
| Darkroom | 80, 0, 0 percent | 100 | |

Candle and Darkroom also switch the Mac to the dark theme, so apps and pages that follow it turn dark instead of dim white. Each mode except True color has its own sliders for gray and dimming. A mode you pick by hand lasts until the next scheduled time. Control-Option-Command-0 shows true color and brings the mode back. The menu also holds a list of apps to leave alone, and Open at login.

## Schedule

The default times are only a start. The menu lists the steps of the schedule in the order of today's times. Open a step to change its mode or when it starts:

- **At a time** starts it at the hour and the quarter hour that you choose.
- **At sunrise** and **At sunset** follow the sun, and the menu shows today's time. **Earlier or later** moves the start by up to 3 hours, 15 minutes at a time.
- **Remove this step** takes it off the schedule.

**Add a step** adds one at 11:30 PM, or an hour or more earlier if another step starts then. It has the mode that the schedule already shows at that time, so nothing changes until you edit it. To end the day in Darkroom, add a step and choose Darkroom.

A schedule has 1 to 8 steps. If two steps start in the same minute, the upper one in the menu runs. A change to the schedule does not end a mode that you picked by hand.

The sun times come from macOS, so Sanguine does not ask for your location. When macOS has no sun times, the step starts at the time it had before it followed the sun, and the menu says "Sunset unknown" or "Sunrise unknown".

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
- **Sunrise and sunset.** The same framework gives the times that Night Shift uses for "Sunset to Sunrise".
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

## Android

The Android app needs Android 10 or later and a 64-bit ARM phone. The [setup page](https://sanguine.vinspee.me/android/) installs it over USB from Chrome or Edge on a computer, and gives it the one permission that it needs.

To do the same by hand, turn on USB debugging on the phone, connect it, and download [sanguine.apk](https://github.com/VinSpee/sanguine/releases/latest/download/sanguine.apk). Then run these two lines in the folder with the file:

```sh
adb install sanguine.apk
adb shell pm grant me.vinspee.sanguine android.permission.WRITE_SECURE_SETTINGS
```

The permission stays through updates and ends when you uninstall the app. You can also open `sanguine.apk` on the phone itself, but no mode works until the app has the permission. [Shizuku](#with-shizuku) can give it, and on Android 11 or later that takes no computer. Until then, the app names each way. A button sends the setup page's link or the `adb shell` line to your computer.

From 2027, Google extends [a check of app developers](https://developer.android.com/blog/posts/android-developer-verification-2027) to every way of installing on phones that it certifies. Sanguine is not registered for it. To install or update Sanguine by opening the file, you then need [Google's advanced flow](https://support.google.com/android/answer/17588095), which has a 24-hour wait. The setup page and the two lines above do not need it.

[Without root](#with-root), a mode is made only from settings that Android has itself. Android keeps them when the app is closed and when the phone restarts, except Extra dim, which it turns off at each restart. In Candle it comes back at the next wake.

| Mode | Gray | Night Light | Extra dim | Dark theme |
| --- | --- | --- | --- | --- |
| Newsprint | on | 4082 K | | |
| Dusk | off | 3022 K | | |
| Lamp | on | 2596 K | | |
| Candle | on | 2596 K | level 50 | on |

These numbers are for Android's own Night Light. Other phones have other limits, and the app works out the warmth whose white is nearest to the mode's. Darkroom needs [root](#with-root), or [Shizuku](#with-shizuku) on Android 17, because Night Light cannot take away green. Android's own gray is all or nothing, so Dusk has none without Shizuku or root.

The first time a mode uses one of these four, the exact colors of a rooted phone or the red from Shizuku, the app asks "Keep this look?" and goes back after 15 seconds without an answer. The Quick Settings tile switches between True color and the last mode, or the mode for the hour while the schedule is on. Hold it to open the app.

Turn on **Schedule** to change the mode by itself. It starts with a step for every mode, nearer to amber through the day and then Darkroom: Newsprint at 7:00 AM, Dusk at 4:00 PM, Lamp at 7:00 PM, Candle at 10:00 PM and Darkroom at 11:30 PM.

- To change when a step starts, tap its time and select a new one.
- To move a mode to another time, drag it by the handle at its left. The times stay where they are, and the modes between move up or down by one.
- To change a step's mode, make it follow the sun or remove it, tap the mode.
- To end the schedule each day, tap **Set when it ends** and select a time. From then on the screen is in True color until the next step starts. Without an end, the last mode stays on until the first step of the next day.
- **Add a step** adds one, up to eight. **Add every look** adds a step for each mode that the schedule does not have. A schedule from an earlier version keeps its steps, so this is how it gets the new ones.

A mode you pick by hand lasts until the next step starts or the schedule ends. Editing the schedule does not end it. Android wakes the app when a step starts, after a restart and when the clock or the time zone changes.

A step waits when its mode cannot start by itself, and its row says why. You may not have picked and kept that mode yet, and nobody may be there to answer when its time comes. Or the phone cannot show it now. The step before it goes on meanwhile.

A step can also start at sunrise or sunset, or up to 3 hours before or after. For that, tap **Use this phone's location** on the step's page, and Android asks you to allow the approximate location. Sanguine reads it only while the app is open, and saves it rounded to a tenth of a degree, about 11 km. It works out the sun times on the phone and has no access to the network. After a trip, open the app once to get the times of the new place. Without a location, or on a day when the sun does not rise or set, the step starts at the time that it had before, and its row says so. **Stop using location** forgets the place.

Turn on **Apps left alone** and choose apps to see them in true color while they are in front. This needs Android's usage access, which tells Sanguine which app is in front. Sanguine keeps no record of it. A notification stays there meanwhile, with a button for True color.

While the phone sleeps, Sanguine takes its color filters off, so the always-on display has its own colors. The filters are gray, Night Light, Extra dim, the exact colors of a rooted phone and the red of Darkroom. The dark theme and 60 Hz stay. The mode comes back when the phone wakes, also on the lock screen. A message that lights the display of a sleeping phone does not bring it back. There is no switch for this. A step of the schedule that starts while the phone sleeps shows at the next wake.

Android tells only a running app that the phone falls asleep or wakes. So a small service of Sanguine's runs while a mode or the schedule is on, and ends when you pick True color and the schedule is off. Android 13 and later list it under Active apps. If you press Stop there, the mode stays on the always-on display too, until you open Sanguine again or the phone restarts.

True color puts every setting back the way it was, by the same rule as [on the Mac](#putting-your-settings-back): a setting that something else has changed stays as it is. `core/phone.blood` holds the rule, and `core/phone_tests.blood` and `core/phone_app_tests.blood` run it through every order of steps and stops within the limits in those files. Pick True color before you uninstall the app, because Android keeps the settings.

- Android lets no app read Extra dim. Sanguine asks Android to put back the value that you set in Android's Settings or Quick Settings. If another app or `adb` set it, or if you have changed it only once ever, Extra dim goes back to off and its normal level.
- If you turn off Extra dim while Candle is on, Sanguine cannot tell and still shows Candle. Extra dim comes back at the next wake.
- On a phone with a screen lock, Android starts Sanguine after a restart only when you first unlock the phone. Until then, a mode that was on also shows on the always-on display. If the phone restarted while it slept, its lock screen has no mode until then.
- At each wake, the screen shows for a moment before the mode is back. Without Shizuku or root, the screen also turns gray for a moment at a wake to Dusk.
- Android fades Night Light for 3 seconds. Sanguine ends that fade when the phone falls asleep or wakes. On a phone whose settings offer no choice of screen colors, it cannot do that without Shizuku or root. There the warmth takes about 3 seconds to leave the always-on display, and about 3 seconds to come back at a wake.
- On a phone without Night Light or Extra dim, the app leaves that part out and says so. It never writes the settings of a part that Android says is missing, because that can turn the screen black. Samsung phones have a blue light filter of their own instead of Night Light, so no mode is warm there.
- If your phone's theme changes by itself at sunset or on a schedule, Android can hold Candle's dark theme back until the screen next turns off. It does this after a change of that schedule while the screen is on.
- Without Shizuku or root, the gray blinks once when a mode changes only the warmth. Android shows a new warmth only when gray goes on or off.
- Android can start a mode up to 10 minutes late, or up to an hour late while the phone lies idle, because exact times need a permission that Android keeps for alarm clocks and calendars.
- If you do not open Sanguine for 8 days, Android 13 and later let the schedule start only one mode a day, unless the phone is charging. Choose **Let it run in the background** under the schedule to keep them all.
- From Android 15, usage access is locked for an app that you installed from a downloaded file. To unlock it, open Sanguine's App info in Android's Settings, then the menu at the top, and choose Allow restricted settings.
- An app left alone can take a second or two to get its colors. While two apps share the screen, only the one you used last counts.
- If you force Sanguine to stop in Android's Settings, the schedule and the apps left alone stop until you open it again, and the mode stays on the always-on display.
- Android can end Sanguine by itself, for example when the phone is short of memory. It starts Sanguine again after about a second, or up to half a minute while memory stays short. Until then, a mode that was on stays on the always-on display, and a wake does not bring a mode back. You can also open Sanguine yourself.
- Without Shizuku or root, Sanguine leaves the warmth alone on a phone whose settings offer no choice of screen colors, because Android does not reliably show one that an app sets there. Every warm mode then has the intensity that you set in Android's own Night Light settings. Newsprint stays plain gray when that is too warm for it.
- Without root, no mode is warmer than the phone's own Night Light goes, which is 2596 K in Android's numbers.

### With root

On a rooted phone, press **Use root** in the app and let Sanguine in when your root manager asks. Some do not ask: allow Sanguine there, then press **Use root** again. When root is refused, now or when you pick a mode later, the app tells you and changes nothing. With root, every mode has the exact white and gray of [the table of modes](#modes), and Darkroom works too.

Sanguine first turns off Android's own gray, Night Light, Extra dim, color inversion and fitting of white to the light in the room. Then it gives a mode's nine numbers to SurfaceFlinger, the part of Android that puts the screen together, with `service call SurfaceFlinger 1015`. Android does not document this call and takes it only from root.

Some phones multiply color values by the numbers, and others multiply light. Android does not say which. While a mode with full gray is on, the app shows three squares and asks which side is as bright as the middle one. Your answer picks the right numbers for the phone, and the squares go away. **Compare the squares again** brings them back.

A restart clears the numbers, and Android replaces them when one of its own color settings changes. Sanguine starts by itself after both and sends them again. True color takes them away and makes Android send its own colors again, also when Sanguine has lost its root access by then. A phone that sleeps has Android's own colors too, and Sanguine sends the numbers again at each wake.

The schedule and the apps left alone use these colors too. The first look made with root asks "Keep this look?" once more, and the schedule waits for that answer. If root is refused when a step starts, the mode before it stays. A step with Darkroom waits while Sanguine uses neither root nor Shizuku.

- Android decides when Sanguine may start after a change of a color setting. Until then, the screen shows Android's own colors.
- Sanguine cannot tell when another app replaces the numbers without changing a setting. Open Sanguine to send them again.
- If you uninstall the app without picking True color, the numbers stay until the phone restarts.
- **Use root** shows only when the app can see a `su` command. Some root managers hide it until you allow the app in them.

### With Shizuku

[Shizuku](https://shizuku.rikka.app) is a free app by other people. It lends an app the rights of Android's shell user, which are those that `adb` has. While it runs and lets Sanguine in, Sanguine adds:

- any gray level for a mode. Dusk starts at 50 percent. This needs Android 12 or later.
- a steady 60 Hz while a mode is on, on a screen that can go faster.
- gray for single apps while a mode is on. An app can be grayer than the mode, not less gray. This needs Android 12 or later.
- a change of warmth with no blink, also on a phone without a choice of screen colors.
- Darkroom, with the exact red of [the table of modes](#modes). This needs Android 17. Sanguine offers it only when the phone's own compositor says that it takes the red.

On a rooted phone where Sanguine uses root, a mode has its exact gray and warmth already, and Darkroom needs no Shizuku. Shizuku then adds only the steady 60 Hz and the gray for single apps.

The first level between no gray and all gray, and the first 60 Hz, ask "Keep this look?" too. If you do not keep it, the mode has the gray from before at its next pick, and 60 Hz is off again. The schedule brings a mode without a part that you have not kept yet, and the app says when a new pick would add one.

For Darkroom, Shizuku starts a small process of Sanguine's own. It lays one clear layer over the screen with a shader that turns every color below it into red. Android documents neither call. The process hides the red while the phone sleeps. Otherwise the red lasts just as long as that process, also when you close or force stop the app. When Shizuku stops, the process and the red end, and Sanguine puts the rest of Darkroom back. Screenshots and recordings are red too.

Shizuku stops when the phone restarts, and so do the gray levels and the red. Sanguine then uses what it can do alone, and brings them back when Shizuku runs again. A step of the schedule with Darkroom waits until then, and the step before it goes on: with the starting steps, Candle stays on through the night. Start Shizuku again and open Sanguine, and Darkroom comes on if it is still its time. What only Shizuku can undo waits for it too: if you pick True color while it is stopped, the app says that a part is still on and puts it back once Shizuku runs. On a phone without a choice of screen colors, that part includes the warmth of Night Light.

- On Android 17, Shizuku 13.6.0 [does not find the apps that use it](https://github.com/RikkaApps/Shizuku/issues/2180), so it does not tell Sanguine that it has started. Open Sanguine after you start Shizuku. Otherwise Sanguine finds out the next time that the phone sleeps and wakes, or at a step of the schedule.
- Some makers keep the refresh rate in a setting of their own. Sanguine knows the one on Unihertz phones. While a mode holds 60 Hz, that setting is at 60 Hz too, and True color puts your own choice back. On a phone with another maker's setting, Sanguine does not offer 60 Hz.
- Android fades a gray level for 3 seconds, and Sanguine does not end that fade. So a gray between no gray and all gray takes about 3 seconds to leave the always-on display, and about 3 seconds to come back at a wake.
- Shizuku works for the main user of the phone only.
## iPhone and iPad

[sanguine.vinspee.me/phone](https://sanguine.vinspee.me/phone/) has a kit of eight shortcuts for iOS 27 and iPadOS 27: one for each mode, and two that show true color while an app you choose is open. There is no app. The shortcuts switch settings that iOS already has:

| Mode | Zoom, with its Grayscale filter | Night Shift | Color Filters, with a red tint | Reduce White Point | Dark appearance | Time |
| --- | --- | --- | --- | --- | --- | --- |
| True color | | | | | | |
| Newsprint | on | | | | | 7:00 AM |
| Dusk | | on | | | | |
| Lamp | on | on | | | | 7:00 PM |
| Candle | on | on | | on | on | 10:00 PM |
| Darkroom | on | | on | on | on | |

A shortcut can only turn these settings on and off. The page says how to set the filters and the warmth by hand, once.

## Work on it

```sh
tools/blood.sh check core app       # compile
tools/blood.sh test core --release  # tests, which never touch the screen
tools/prove.sh ~/Applications/Sanguine.app
tools/dmg.sh                        # builds out/Sanguine.dmg
tools/android-app.sh                # builds out/sanguine.apk
```

`tools/prove.sh` changes the colors of the real screen and ends the app in several ways. It checks Night Shift, the theme, the comfort switches and the note itself; watch the screen for the colors.

`tools/android-app.sh` needs the Android SDK with its NDK, and a JDK 17. It signs with your computer's own debug key, so uninstall a downloaded copy before you install one that you built. The app's decisions are in `core/phone.blood` and `core/phone_app.blood` and its screen is in `android/ui`, all in Blood. The Kotlin in `android/app` reads the phone and carries out one step at a time. `tools/android-journey.py` uses the app on an arm64 Android 16 emulator as a person does and reads the settings after each step. It is not part of CI, so run it before you merge a change to the app. To check an update too, put an earlier version that you built in `out/earlier.apk`. The scenarios for Darkroom through Shizuku need Android 17 and skip themselves on an earlier one. Most emulators have no Night Light, Extra dim or always-on display. `tools/android-stages.sh` turns all three on in one with a system image without Google Play:

```sh
emulator -avd <name> -writable-system
tools/android-stages.sh emulator-5554
tools/android-shizuku.sh emulator-5554
tools/android-journey.py emulator-5554
```

`tools/android-shizuku.sh` installs Shizuku for the part of the journey that needs it. Set `hw.lcd.vsync=120` in the emulator's `config.ini` too, because a screen that never goes above 60 Hz has nothing to hold.

Then run `tools/android-stages.sh emulator-5554 one-warmth`, which makes a phone without a choice of screen colors, and the journey again.

The modes made with root need an emulator with a root manager. `tools/android-root.sh` prepares a plain one for Magisk, without `-writable-system`. Start that emulator again with the file that the script writes, and then add Night Light, Extra dim and Shizuku:

```sh
emulator -avd <name>
tools/android-root.sh emulator-5554
emulator -avd <name> -ramdisk out/android-root/ramdisk.img
tools/android-stages.sh emulator-5554
tools/android-shizuku.sh emulator-5554
tools/android-journey.py emulator-5554
```

To release, set `VERSION` in `core/about.blood`, merge, and push a tag that matches it, such as `v0.2.0`. The tag builds `Sanguine.dmg` and `sanguine.apk`, signs the Android app, and publishes both in a GitHub release. A tag that does not match the version publishes nothing.

The signing key is the secret `ANDROID_SIGNING_KEY` in the repository's `release` environment, which only a version tag can use. It is one PEM text with the private key and its certificate. Phones accept an update only when the same key signed it, so the release stops if the certificate is not the one in `release.yml`.

`dmg/background.svg` is the picture in the disk image's window, and `dmg/layout.py` places the icons on it. After you change the picture, run `tools/picture.sh`, which needs Google Chrome, and commit the two PNG files it writes.

`site/` holds the website: the main page, the Android setup page in `site/android`, the iPhone page in `site/phone`, and one stylesheet for all three. `site/sanguine.js` carries a copy of the numbers in `core/look.blood` and `core/day.blood`, `site/kit.js` carries the modes and times again for the iPhone shortcuts, and the words of the pages are a shorter version of this file, so change them together.

The setup page speaks to the phone through [ya-webadb](https://github.com/yume-chan/ya-webadb). The `Dockerfile` bundles the parts that `adb/` names, which is the site's only build step. The page downloads the app from the site itself, at `/sanguine.apk`. `nginx.conf` passes that on from the latest GitHub release, because GitHub does not let another site's page read the file.

Every page loads the cookieless visit counter at `owlee.vinspee.me` after its own scripts, so an unresponsive counter does not delay it. Counting runs only on `sanguine.vinspee.me` and ignores query and hash changes, and `nginx.conf` allows only the site itself and `owlee.vinspee.me` in `script-src` and `connect-src`.

```sh
node --test tests/*.mjs                              # the pages and the iPhone shortcuts against the apps
docker build -t sanguine-site .                      # nginx serving the pages on port 8080
docker run --rm -p 8080:8080 sanguine-site           # http://localhost:8080, health at /healthz
```

`tools/kit.sh` builds the iPhone shortcuts in `site/kit/` from the table in `site/kit.js` and has Apple sign the ones that changed. It needs a Mac signed in to iCloud, and no developer account. It leaves out a signed file whose contents are not the ones it sent, and on a Mac the tests open every signed file to check the same. Apple keeps a copy of every file it signs, which the page's Add buttons open, so run it only when the table or the steps in `tools/kit.mjs` change. A shortcut with a time has one file for each offset from UTC, because iOS stores the time as one moment.

`pkg/objc` and `pkg/jni` are unchanged copies from Blood 0.0.23 with their own MIT license. The Android app contains Shizuku's API library, also under the MIT license, in `android/app/src/main/assets/licenses`. Sanguine is under the MIT license in `LICENSE`.
