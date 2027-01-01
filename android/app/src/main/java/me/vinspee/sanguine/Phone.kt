package me.vinspee.sanguine

import android.Manifest.permission.WRITE_SECURE_SETTINGS
import android.app.UiModeManager
import android.content.Context
import android.content.pm.PackageManager
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.content.res.Configuration
import android.content.res.Resources
import android.database.ContentObserver
import android.hardware.display.DisplayManager
import android.os.Build
import android.os.Bundle
import android.os.DeadObjectException
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.system.Os
import android.system.OsConstants
import android.util.Log
import android.view.Display
import java.io.File
import java.io.FileOutputStream
import java.time.Instant
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId
import java.time.ZoneOffset
import java.time.ZonedDateTime
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.roundToInt
import org.json.JSONArray
import org.json.JSONObject

/** The phone's settings and Sanguine's two files, for one run. It reads and writes, and decides nothing. */
class Phone(private val context: Context) {
    private val resolver = context.contentResolver
    private val modes = context.getSystemService(UiModeManager::class.java)
    private val power = context.getSystemService(PowerManager::class.java)
    private val note = File(context.noBackupFilesDir, "note.json")
    private val prefs = File(context.noBackupFilesDir, "prefs.json")

    /** There while Sanguine has the phone in car mode. */
    private val car = File(context.noBackupFilesDir, "car")

    /** The gray levels that Sanguine asked for, which Android tells nobody. */
    private val levels = File(context.noBackupFilesDir, "levels.json")

    /** What this run wrote to the settings that it cannot read. */
    private val sent = mutableMapOf<String, Int>()

    private val usage = Front.isAllowed(context)
    private val front = if (usage) Front.app(context) else ""

    /**
     * The warmth that this run last showed as the shell user, and null once it wrote one in the plain way or turned
     * Night Light on or off.
     */
    private var shown: Int? = null

    private var shizuku = Shell.take(context, sinceStart().optBoolean(RED))

    private val granted get() = context.checkSelfPermission(WRITE_SECURE_SETTINGS) == PERMISSION_GRANTED

    /** Whether the phone was awake in the last [report]. */
    var awake = true
        private set

    /**
     * `Facts` for Blood. [themed] is that this run has already asked Android to take over the theme, and [about] is
     * what the ask is about.
     */
    fun report(left: Int?, refused: Int?, rooted: Boolean?, themed: Boolean, about: String): ByteArray {
        awake = power.isInteractive
        // First, because these can find out that Shizuku is gone.
        val rates = rates()
        val stages = JSONObject(STAGES.toString()).put(RED, canShowRed())
        val values = JSONArray()
        val levels = levels()
        for (key in KEYS) {
            val value = when (key) {
                in HIDDEN -> sent[key]
                LEVEL -> if (levels.has(SCREEN)) levels.getInt(SCREEN) else null
                in RATES -> Settings.System.getString(resolver, key)?.toFloatOrNull()?.toRawBits()
                RED -> if (isRed()) 1 else null
                else -> read(key)?.toIntOrNull()
            }
            values.put(value ?: JSONObject.NULL)
        }
        val tones = JSONArray()
        for (name in levels.keys()) if (name != SCREEN) tones.put(JSONObject().put("app", name).put("gray", levels.getInt(name)))
        val now = ZonedDateTime.now()
        val zones = (-1L..1L).map { now.toLocalDate().plusDays(it).atTime(LocalTime.NOON).atZone(now.zone).offset.totalSeconds / 60 }
        return JSONObject()
            .put("granted", granted)
            .put("stages", stages)
            .put("values", values)
            .put("turned", turned() ?: JSONObject.NULL)
            .put("stale", !themed && stale())
            .put("shown", shown ?: JSONObject.NULL)
            .put("shizuku", shizuku.first.name)
            .put("tones", tones)
            .put("rates", rates)
            .put("note", text(note) ?: JSONObject.NULL)
            .put("prefs", text(prefs) ?: JSONObject.NULL)
            .put("left", left ?: JSONObject.NULL)
            .put("refused", refused ?: JSONObject.NULL)
            .put("su", Root.there)
            .put("rooted", rooted ?: JSONObject.NULL)
            .put("now", now.toLocalDateTime().toEpochSecond(ZoneOffset.UTC) / 60)
            .put("zone", JSONArray(zones))
            .put("usage", usage)
            .put("front", front)
            .put("limited", !power.isIgnoringBatteryOptimizations(context.packageName))
            .put("about", about)
            .put("awake", awake || Watcher.refused)
            .toString().toByteArray()
    }

    private fun read(key: String): String? =
        if (key == ShellService.MAKER) Settings.Global.getString(resolver, key) else Settings.Secure.getString(resolver, key)

    private fun write(key: String, value: String?) {
        val done = if (key == ShellService.MAKER) Settings.Global.putString(resolver, key, value) else Settings.Secure.putString(resolver, key, value)
        check(done) { key }
    }

    /** [line] is what the root shell runs for the compositor's numbers. [atOnce] is a gray level without a fade. */
    fun set(key: Int, value: Int?, line: String, atOnce: Boolean) {
        if (key == NUMBERS) {
            Root.send(line)
            sent[KEYS[key]] = checkNotNull(value)
            return
        }
        // Android may send its own color for this change, in place of the numbers.
        sent.remove(KEYS[NUMBERS])
        when (KEYS[key]) {
            in HIDDEN -> return setHidden(KEYS[key], checkNotNull(value))
            LEVEL -> return setScreen(value, atOnce)
            in RATES -> return setRate(KEYS[key], value)
            RED -> return shell { if (value == null) Red.hide(it) else Red.show(it) }
        }
        val before = read(TURNED)
        val old = read(KEYS[key])
        if (KEYS[key] in GRAY) writeAndWait(KEYS[key], value?.toString()) else write(KEYS[key], value?.toString())
        if ((KEYS[key] == WARMTH && value != null) || KEYS[key] == NIGHT) shown = null
        // Blood asks only for a change. Without this, it would ask for one that Android ignores again and again.
        check(read(KEYS[key]) != old) { "${KEYS[key]} stays $old" }
        // Off and never set are one state to Android, which then notes no time.
        if (KEYS[key] != NIGHT || (old == "1") == (value == 1)) return
        // Android notes the time a moment after the switch, and would write over the one that goes back.
        val end = SystemClock.elapsedRealtime() + 1000
        while (read(TURNED) == before && SystemClock.elapsedRealtime() < end) SystemClock.sleep(10)
    }

    private fun setRate(key: String, value: Int?) {
        shell { it.setRate(key, value?.let { bits -> Float.fromBits(bits).toString() }) }
        check(Settings.System.getString(resolver, key)?.toFloatOrNull()?.toRawBits() == value) { "$key does not take the change" }
    }

    /** Blood sends this one again until the setting holds [kelvin] and this run has shown it. */
    fun showWarmth(kelvin: Int) {
        sent.remove(KEYS[NUMBERS])
        shell { it.showWarmth(kelvin) }
        shown = kelvin
    }

    fun grant() {
        shell { it.grant() }
        check(granted) { "The permission did not arrive" }
    }

    /** Android knows no app that is gone, and has forgotten its gray. */
    fun setTone(app: String, gray: Int) {
        val there = runCatching { context.packageManager.getPackageInfo(app, 0) }.isSuccess
        setLevel(app, if (gray == 0) null else gray) { if (there) it.setLevel(app, 100 - gray, false) }
    }

    private fun shell(ask: (IShell) -> Unit) {
        val shell = shizuku.second ?: throw DeadObjectException()
        try {
            ask(shell)
        } catch (e: DeadObjectException) {
            shizuku = Shell.State.Stopped to null
            throw e
        }
    }

    /** What Sanguine asked for since the phone started. A restart forgets every level. */
    private fun sinceStart(): JSONObject {
        val boot = Settings.Global.getInt(resolver, Settings.Global.BOOT_COUNT, 0)
        val file = text(levels)?.let { JSONObject(it) }
        return if (file?.getInt("boot") == boot) file else JSONObject().put("boot", boot).put("levels", JSONObject())
    }

    /** By app, or [SCREEN]. */
    private fun levels() = sinceStart().getJSONObject("levels")

    /**
     * The first level after a restart turns the screen black unless it is 100, which is no gray. Only that
     * one needs it: with Android's animations off, a 100 before a level flashes in full color.
     */
    private fun setScreen(level: Int?, atOnce: Boolean) {
        if (level != null && !sinceStart().has("primed")) {
            shell { it.setLevel(null, 100, false) }
            replace(levels, sinceStart().put("primed", true).toString())
        }
        setLevel(SCREEN, level) { it.setLevel(null, level ?: 100, atOnce) }
    }

    /** The file first says that nobody knows, because a stop can come before or after Android takes the level. */
    private fun setLevel(name: String, value: Int?, ask: (IShell) -> Unit) {
        val file = sinceStart()
        for (now in listOf(UNSURE, value)) {
            file.getJSONObject("levels").put(name, now)
            replace(levels, file.toString())
            if (now == UNSURE) shell(ask)
        }
    }

    private fun rates(): JSONObject {
        try {
            if (rateNames == null && shizuku.second != null) shell { rateNames = it.rateNames().toList() }
        } catch (e: Exception) {
            Log.w("Sanguine", "Nobody lists the refresh settings", e)
        }
        val names = if (shizuku.second == null) null else rateNames
        val display = context.getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY)
        val top = display.supportedModes.maxOf { it.refreshRate }
        return JSONObject().put("top", top.roundToInt()).put("names", names?.let { JSONArray(it) } ?: JSONObject.NULL)
    }

    /** The next process of this app reads from the file whether to wait for Shizuku. */
    private fun isRed(): Boolean {
        var on = false
        try {
            if (shizuku.second != null) shell { on = Red.isOn(it) }
        } catch (e: DeadObjectException) {
            Log.w("Sanguine", "Shizuku stopped during the question for the red")
        }
        val file = sinceStart()
        if (on != file.optBoolean(RED)) replace(levels, file.put(RED, on).toString())
        return on
    }

    /** Only the shell user can find out. Until Shizuku lets Sanguine be that, the version of Android has to do. */
    private fun canShowRed(): Boolean {
        try {
            if (red == null && shizuku.second != null) shell { red = it.canShowRed() }
        } catch (e: Exception) {
            Log.w("Sanguine", "Nobody knows about the red", e)
        }
        return red ?: (Build.VERSION.SDK_INT >= 37 && shizuku.first != Shell.State.Unavailable)
    }

    /**
     * Android's color service reads a change of the gray switch some milliseconds later, or up to a second on
     * a busy phone. When the switch is back by then, it sees no change and leaves the old color on. It does
     * not say when it has read one. But Android tells it and this app of a change at the same time.
     */
    private fun writeAndWait(key: String, value: String?) {
        val told = CountDownLatch(1)
        val observer = object : ContentObserver(null) {
            override fun onChange(self: Boolean) = told.countDown()
        }
        resolver.registerContentObserver(Settings.Secure.getUriFor(key), false, observer)
        try {
            write(key, value)
            // An app in the background hears of it 10 seconds late.
            told.await(1, TimeUnit.SECONDS)
        } finally {
            resolver.unregisterContentObserver(observer)
        }
        SystemClock.sleep(READ_MILLIS)
    }

    /**
     * Android refuses to read these settings to an app. For each one it keeps the value that a system app
     * last wrote, and a reset puts that back if this app was the last to write it, under the same tag.
     */
    private fun setHidden(key: String, value: Int) {
        val extras = Bundle().apply { putString("_tag", key) }
        if (value == KEPT) {
            extras.putInt("_reset_mode", RESET_MODE_PACKAGE_DEFAULTS)
            resolver.call(Settings.Secure.CONTENT_URI, "RESET_secure", null, extras)
        } else {
            extras.putString(Settings.NameValueTable.VALUE, value.toString())
            resolver.call(Settings.Secure.CONTENT_URI, "PUT_secure", key, extras)
        }
        sent[key] = value
    }

    /** Android keeps the local time as text. Android 8 and earlier kept milliseconds, and it still reads both. */
    private fun turned(): Long? {
        val text = read(TURNED) ?: return null
        val millis = text.toLongOrNull()
        val time = if (millis != null) LocalDateTime.ofInstant(Instant.ofEpochMilli(millis), ZoneId.systemDefault())
        else runCatching { LocalDateTime.parse(text) }.getOrNull() ?: return null
        return time.toInstant(ZoneOffset.UTC).toEpochMilli()
    }

    fun setTurned(at: Long?) =
        write(TURNED, at?.let { LocalDateTime.ofInstant(Instant.ofEpochMilli(it), ZoneOffset.UTC).toString() })

    /** A phone in a real car mode takes the theme over when it leaves the car, so it is never stale there. */
    private fun stale(): Boolean {
        if (modes.currentModeType == Configuration.UI_MODE_TYPE_CAR) return false
        val written = read(THEME)?.toIntOrNull() ?: system("config_defaultNightMode", "integer", 1) { getInteger(it) }
        return modes.nightMode != written
    }

    /** Android reads the theme setting again only when car mode ends. */
    fun showTheme() {
        car.createNewFile()
        modes.enableCarMode(0)
        leaveCar()
    }

    /**
     * Android keeps car mode on when the app that started it stops, and lets any app end it. So the file says
     * whether a stop came in the middle of [showTheme], or the phone is in a real car.
     */
    fun leaveCar() {
        if (!car.exists()) return
        modes.disableCarMode(0)
        car.delete()
    }

    fun writeNote(text: String) = replace(note, text)

    fun writePrefs(text: String) = replace(prefs, text)

    fun eraseNote() = check(note.delete() || !note.exists())

    private fun text(file: File) = if (file.exists()) file.readText() else null

    /** The file is whole and on the disk before this returns, so no change comes before its note. */
    private fun replace(file: File, text: String) {
        val next = File(file.path + ".new")
        FileOutputStream(next).use {
            it.write(text.toByteArray())
            it.fd.sync()
        }
        Os.rename(next.path, file.path)
        val folder = Os.open(file.parent, OsConstants.O_RDONLY, 0)
        try {
            Os.fsync(folder)
        } finally {
            Os.close(folder)
        }
    }

    companion object {
        /** The place in [KEYS] of the numbers in the compositor, which are no setting. */
        private const val NUMBERS = 10

        /** For Android's color service, when it is slower to read a change than this app is to hear of it. */
        private const val READ_MILLIS = 50L

        private const val WARMTH = "night_display_color_temperature"
        private const val NIGHT = "night_display_activated"
        private const val THEME = "ui_night_mode"
        private const val TURNED = "night_display_last_activated_time"

        /** `KEPT` and `UNSURE` in `core/phone.blood`. */
        private const val KEPT = -1
        private const val UNSURE = -1

        /** Not one of Android's settings. */
        private const val LEVEL = "level"
        private const val RED = "red"
        private val RATES = setOf(ShellService.PEAK, ShellService.LOW)

        /** The whole screen in `levels.json`. No app has an empty name. */
        private const val SCREEN = ""

        /** Once for each process, because it takes a while and changes only with Android itself. */
        private var rateNames: List<String>? = null
        private var red: Boolean? = null
        private const val RESET_MODE_PACKAGE_DEFAULTS = 1
        private val HIDDEN = setOf("reduce_bright_colors_level", "reduce_bright_colors_activated", "numbers")

        /** The gray switch. */
        private val GRAY = setOf("accessibility_display_daltonizer", "accessibility_display_daltonizer_enabled")

        /** In the order of `KEYS` in `core/phone.blood`. */
        private val KEYS = listOf(
            "accessibility_display_daltonizer",
            WARMTH,
            "accessibility_display_daltonizer_enabled",
            NIGHT,
            "reduce_bright_colors_level",
            "reduce_bright_colors_activated",
            THEME,
            "night_display_auto_mode",
            "display_white_balance_enabled",
            "accessibility_display_inversion_enabled",
            "numbers",
            LEVEL,
            ShellService.PEAK,
            ShellService.LOW,
            RED,
            ShellService.MAKER,
        )

        /** What Android itself was built with. An overlay for this app cannot change these. */
        private fun <T> system(name: String, type: String, missing: T, read: Resources.(Int) -> T): T {
            val resources = Resources.getSystem()
            val id = resources.getIdentifier(name, type, "android")
            return if (id == 0) missing else resources.read(id)
        }

        private fun has(name: String) = system(name, "bool", false) { getBoolean(it) }

        private fun int(name: String) = system(name, "integer", null) { getInteger(it) }

        private fun curve(numbers: List<Double>) = JSONObject().put("a", numbers[0]).put("b", numbers[1]).put("c", numbers[2])

        /**
         * Android has each of these formulas twice. The app reads the one that gives color values, as
         * `Mode.white` does. The other counts light: 70 percent there is a color value of 86 percent.
         */
        private fun numbers(name: String, count: Int): List<Double>? =
            system(name, "array", null) { id -> getStringArray(id).mapNotNull { it.toDoubleOrNull() } }?.takeIf { it.size == count }

        /** Night Light is reported to turn the screen black on Samsung phones with Android 16, whatever the phone says it has. */
        private fun night(): JSONObject? {
            if (!has("config_nightDisplayAvailable") || Build.MANUFACTURER.equals("samsung", true)) return null
            val low = int("config_nightDisplayColorTemperatureMin") ?: return null
            val high = int("config_nightDisplayColorTemperatureMax") ?: return null
            val c = numbers("config_nightDisplayColorTemperatureCoefficientsNative", 9) ?: return null
            val usual = int("config_nightDisplayColorTemperatureDefault") ?: return null
            val fixed = system("config_availableColorModes", "array", 0) { getIntArray(it).size } == 0
            return JSONObject().put("low", low).put("high", high).put("usual", usual).put("fixed", fixed)
                .put("red", curve(c.subList(0, 3))).put("green", curve(c.subList(3, 6))).put("blue", curve(c.subList(6, 9)))
        }

        /** Without a display that takes a color matrix, Extra dim's own matrix is all zeros: a black screen. */
        private fun dim(): JSONObject? {
            if (!has("config_reduceBrightColorsAvailable") || !has("config_setColorTransformAccelerated")) return null
            val low = int("config_reduceBrightColorsStrengthMin") ?: return null
            val high = int("config_reduceBrightColorsStrengthMax") ?: return null
            val c = numbers("config_reduceBrightColorsCoefficientsNonlinear", 3) ?: return null
            return JSONObject().put("low", low).put("high", high).put("left", curve(c))
        }

        /** These never change while Android runs. */
        private val STAGES: JSONObject by lazy {
            // Android 12 brought the two commands. A level for the whole screen also needs a display that takes a color matrix.
            val levels = Build.VERSION.SDK_INT >= 31
            JSONObject().put("night", night() ?: JSONObject.NULL).put("dim", dim() ?: JSONObject.NULL)
                .put("balance", has("config_displayWhiteBalanceAvailable"))
                .put("level", levels && has("config_setColorTransformAccelerated")).put("tone", levels)
        }
    }
}
