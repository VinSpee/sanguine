package me.vinspee.sanguine

import android.content.ComponentName
import android.content.ServiceConnection
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.os.DeadObjectException
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import rikka.shizuku.Shizuku

/** Darkroom's red, which is on the screen just while Shizuku runs [RedService] for this app. */
object Red {
    // Shizuku leaves a daemon alone when the app's process ends.
    private val args = Shizuku.UserServiceArgs(ComponentName(BuildConfig.APPLICATION_ID, RedService::class.java.name))
        .daemon(true).processNameSuffix("red").version(BuildConfig.VERSION_CODE)

    private const val START_MILLIS = 5000L
    private const val END_MILLIS = 1000L

    /** A red that ends sooner than this would most likely do so each time. */
    private const val SHORT_MILLIS = 5000L

    private val main = Handler(Looper.getMainLooper())

    /** The process of the red, while this one knows of it. The two after it open when it comes and when it ends. */
    @Volatile private var service: IBinder? = null
    @Volatile private var came = CountDownLatch(1)
    @Volatile private var ended = CountDownLatch(0)
    private var cameAt = 0L

    /** Whether the app counts on the red. Anything else that happens to it wakes the app. */
    @Volatile private var on = false
    @Volatile private var short = false

    private val connection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName, binder: IBinder) {
            if (binder != service) {
                ended = CountDownLatch(1)
                cameAt = SystemClock.elapsedRealtime()
            }
            service = binder
            came.countDown()
            if (!on) Shell.wake()
        }

        override fun onServiceDisconnected(name: ComponentName) {
            service = null
            came = CountDownLatch(1)
            // Shizuku's library drops this connection right after this call. It would drop one that is made before that too.
            main.post(ended::countDown)
            if (!on) return
            short = SystemClock.elapsedRealtime() - cameAt < SHORT_MILLIS
            Shell.wake()
        }
    }

    /** It waits, so not for the main thread. */
    fun isOn(): Boolean {
        on = try {
            Shizuku.pingBinder() && Shizuku.checkSelfPermission() == PERMISSION_GRANTED && (service?.pingBinder() == true || find())
        } catch (e: RuntimeException) {
            Log.w("Sanguine", "Shizuku went away", e)
            false
        }
        return on
    }

    /** Shizuku's library keeps something for each of these questions that finds the red, so [isOn] asks only for a new one. */
    private fun find(): Boolean {
        val there = Shizuku.peekUserService(args, connection) != -1
        if (there) came.await(END_MILLIS, TimeUnit.MILLISECONDS)
        return there
    }

    fun show() = withShizuku {
        check(!short) { "The red ended by itself" }
        ended.await(END_MILLIS, TimeUnit.MILLISECONDS)
        on = true
        Shizuku.bindUserService(args, connection)
        if (!came.await(START_MILLIS, TimeUnit.MILLISECONDS)) {
            hide()
            error("The red did not come")
        }
    }

    fun hide() = withShizuku {
        on = false
        Shizuku.unbindUserService(args, connection, true)
        ended.await(END_MILLIS, TimeUnit.MILLISECONDS)
        check(service?.pingBinder() != true) { "The red does not end" }
    }

    private fun withShizuku(step: () -> Unit) {
        try {
            step()
        } catch (e: RuntimeException) {
            on = false
            short = false
            if (!Shizuku.pingBinder()) throw DeadObjectException()
            throw e
        }
    }
}
