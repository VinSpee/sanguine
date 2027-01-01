package me.vinspee.sanguine

import android.Manifest.permission.WRITE_SECURE_SETTINGS
import android.os.IBinder

/**
 * Runs as Android's shell user, in a process of its own that ends with the app's and with [shizuku], the process that
 * started it.
 *
 * Every failure leaves here as an `IllegalStateException`. Android carries only a few kinds back to the
 * app, and a call that throws another one looks there like a call that went well.
 */
class ShellService(private val shizuku: Int) : IShell.Stub() {
    override fun grant() {
        run("pm", "grant", "--user", "0", BuildConfig.APPLICATION_ID, WRITE_SECURE_SETTINGS)
    }

    /**
     * Android has no command for this one. An app may not call it either, but nothing checks for that in
     * this process. By name, because its number is another one in each version of Android.
     */
    override fun showWarmth(kelvin: Int) = orFail("$kelvin K") {
        val service = Class.forName("android.os.ServiceManager").getMethod("getService", String::class.java).invoke(null, "color_display")
        val display = Class.forName("android.hardware.display.IColorDisplayManager\$Stub").getMethod("asInterface", IBinder::class.java).invoke(null, service)
        val shown = display.javaClass.getMethod("setNightDisplayColorTemperature", Int::class.java).invoke(display, kelvin)
        check(shown == true) { "Android did not take $kelvin K" }
    }

    /**
     * Android takes the lowest level that any caller gave an app, so Sanguine gives its own name and takes
     * nothing away from another one. Only the whole screen's level fades.
     */
    override fun setLevel(app: String?, level: Int, atOnce: Boolean) {
        if (app != null) run("cmd", "color_display", "set-layer-saturation", "$level", BuildConfig.APPLICATION_ID, app)
        else if (atOnce) run("sh", "-c", "cmd color_display set-saturation $level && { $END_FADE; }")
        else run("cmd", "color_display", "set-saturation", "$level")
    }

    override fun setRate(name: String, hz: String?) {
        require(name == PEAK || name == LOW) { name }
        if (hz == null) run("settings", "delete", "system", name) else run("settings", "put", "system", name, hz)
    }

    override fun rateNames(): Array<String> =
        listOf("system", "secure", "global")
            .flatMap { run("settings", "list", it).lines() }
            .map { it.substringBefore('=') }
            .filter { "refresh_rate" in it }
            // Android lists a setting only once it has a value, and the owner may never have picked a rate.
            .plus(if (run("getprop", "ro.agui.refresh_rate_support").trim() == "yes") listOf(MAKER) else listOf())
            .toTypedArray()

    override fun canShowRed() = RedProcess.works()

    override fun isRed() = RedProcess.isOn()

    override fun showRed() = orFail("the red") { RedProcess.show(shizuku) }

    override fun hideRed() = orFail("no red") { RedProcess.hide() }

    override fun awaitRedEnd() = RedProcess.awaitEnd()

    private fun run(vararg command: String): String = orFail(command.joinToString(" ")) {
        val process = ProcessBuilder(*command).redirectErrorStream(true).start()
        process.outputStream.close()
        val said = process.inputStream.bufferedReader().readText()
        check(process.waitFor() == 0) { said }
        said
    }

    private fun <T> orFail(what: String, step: () -> T): T = try {
        step()
    } catch (e: Exception) {
        throw IllegalStateException("$what: $e")
    }

    companion object {
        const val PEAK = "peak_refresh_rate"
        const val LOW = "min_refresh_rate"

        /**
         * Android fades a level in and out for 3 seconds, and ends that at once while the speed of its animations is 0.
         * One process does all of this, because it goes on when Sanguine or Shizuku ends in the middle. Android keeps the
         * last speed when nobody has set one any more, so 1, which it starts with, has to get there first.
         */
        private const val END_FADE = "speed=animator_duration_scale; was=\$(settings get global \$speed); " +
            "case \$was in 0|0.0) exit;; null) to=1;; *) to=\$was;; esac; " +
            "settings put global \$speed 0; sleep 0.1; settings put global \$speed \$to; " +
            "if [ \$was = null ]; then sleep 0.1; settings delete global \$speed; fi"

        /** The refresh rate that the owner of a Unihertz phone chose. */
        const val MAKER = "agui_force_refresh_rate"
    }
}
