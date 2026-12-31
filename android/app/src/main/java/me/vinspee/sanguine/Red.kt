package me.vinspee.sanguine

import android.os.RemoteException
import android.os.SystemClock
import android.util.Log
import kotlin.concurrent.thread

/** Darkroom's red, which is on the screen just while [RedProcess] runs. */
object Red {
    /** A red that ends sooner than this would most likely do so each time. */
    private const val SHORT_MILLIS = 5000L

    /** Whether the app counts on the red. Anything else that happens to it wakes the app. */
    @Volatile private var on = false
    @Volatile private var short = false

    /** Waits for the end of the red. */
    @Volatile private var watch: Thread? = null

    fun isOn(shell: IShell): Boolean {
        on = shell.isRed
        if (on && watch?.isAlive != true) watch(shell)
        return on
    }

    fun show(shell: IShell) {
        val again = short
        short = false
        check(!again) { "The red ended by itself" }
        shell.showRed()
        on = true
        watch(shell)
    }

    fun hide(shell: IShell) {
        on = false
        shell.hideRed()
    }

    private fun watch(shell: IShell) {
        val since = SystemClock.elapsedRealtime()
        val waits = thread(start = false) {
            val ended = try {
                shell.awaitRedEnd()
                true
            } catch (e: RemoteException) {
                Log.w("Sanguine", "Nobody watches the red", e)
                false
            }
            if (!on || watch != Thread.currentThread()) return@thread
            short = ended && SystemClock.elapsedRealtime() - since < SHORT_MILLIS
            Shell.wake()
        }
        watch = waits
        waits.start()
    }
}
