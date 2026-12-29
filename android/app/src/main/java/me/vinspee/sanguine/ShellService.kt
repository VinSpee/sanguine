package me.vinspee.sanguine

import android.Manifest.permission.WRITE_SECURE_SETTINGS
import android.os.IBinder
import kotlin.system.exitProcess

/**
 * Runs as Android's shell user, in a process of its own that Shizuku starts, and ends with the app's.
 *
 * Every failure leaves here as an `IllegalStateException`. Android carries only a few kinds back to the
 * app, and a call that throws another one looks there like a call that went well.
 */
class ShellService : IShell.Stub() {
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
     * nothing away from another one. For the whole screen, the first level after a restart turns it black
     * unless it is 100. Android fades to a level over seconds, so a 100 right before each one shows nothing.
     */
    override fun setLevel(app: String?, level: Int) {
        if (app != null) {
            run("cmd", "color_display", "set-layer-saturation", "$level", BuildConfig.APPLICATION_ID, app)
            return
        }
        run("cmd", "color_display", "set-saturation", "100")
        if (level != 100) run("cmd", "color_display", "set-saturation", "$level")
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
            .toTypedArray()

    override fun destroy() = exitProcess(0)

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
    }
}
