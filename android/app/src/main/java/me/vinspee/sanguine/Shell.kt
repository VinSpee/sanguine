package me.vinspee.sanguine

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.net.Uri
import android.os.Bundle
import android.os.IBinder
import android.os.Process
import android.os.SystemClock
import android.util.Log
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import rikka.shizuku.Shizuku
import rikka.shizuku.ShizukuProvider

/** Shizuku lends Sanguine the rights of Android's shell user, while it runs and the person lets it. */
object Shell {
    /** The names are those of `Shizuku` in `core/phone_app.blood`. */
    enum class State { Unavailable, Missing, Stopped, Unasked, Denied, Ready }

    private val args = Shizuku.UserServiceArgs(ComponentName(BuildConfig.APPLICATION_ID, ShellService::class.java.name))
        .daemon(false).processNameSuffix("shell").version(BuildConfig.VERSION_CODE)

    @Volatile private var service: IShell? = null

    /** The Shizuku that was last asked for the service, when, and what opens when the service comes. */
    private var asked: IBinder? = null
    private var askedAt = 0L
    @Volatile private var bound = CountDownLatch(0)

    /** No run waits for the service any more, so its arrival wakes the app. */
    @Volatile private var late = false
    var wake = {}
        private set

    /** Shizuku sends itself to a new process of this app, a moment after the start. Until then it looks stopped. */
    private val came = CountDownLatch(1)

    private val connection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName, binder: IBinder) {
            service = IShell.Stub.asInterface(binder)
            bound.countDown()
            if (late) wake()
        }

        override fun onServiceDisconnected(name: ComponentName) {
            service = null
        }
    }

    /** Whether the phone has Shizuku. */
    private fun installed(context: Context) = try {
        context.packageManager.getPackageInfo(ShizukuProvider.MANAGER_APPLICATION_ID, 0)
        true
    } catch (e: PackageManager.NameNotFoundException) {
        false
    }

    private fun state(context: Context): State = try {
        when {
            // Shizuku acts for the phone's first user only.
            Process.myUid() / 100_000 != 0 -> State.Unavailable
            !Shizuku.pingBinder() -> if (installed(context)) State.Stopped else State.Missing
            Shizuku.isPreV11() -> State.Missing
            Shizuku.checkSelfPermission() == PERMISSION_GRANTED -> State.Ready
            Shizuku.shouldShowRequestPermissionRationale() -> State.Denied
            else -> State.Unasked
        }
    } catch (e: RuntimeException) {
        // Shizuku can stop between any two of these calls.
        Log.w("Sanguine", "Shizuku went away", e)
        State.Stopped
    }

    /**
     * Where Sanguine stands with Shizuku, and the shell user when it is ready. It waits, so not for the main thread.
     * [red] is whether the red was there when the app last looked. Then it is still there, or Shizuku has stopped,
     * and the rest of Darkroom may go back only in the second case.
     */
    fun take(context: Context, red: Boolean): Pair<State, IShell?> {
        if (red) {
            came.await(COME_MILLIS, TimeUnit.MILLISECONDS)
            came.countDown()
        }
        val state = state(context)
        if (state != State.Ready) return state to null
        val shell = service?.takeIf { it.asBinder().pingBinder() } ?: bind()
        return if (shell == null) State.Stopped to null else state to shell
    }

    private fun bind(): IShell? {
        service = null
        val shizuku = Shizuku.getBinder()
        val again = shizuku == asked && bound.count == 1L
        if (again && SystemClock.elapsedRealtime() - askedAt < START_MILLIS) return service
        if (!again) {
            late = false
            bound = CountDownLatch(1)
        }
        asked = shizuku
        askedAt = SystemClock.elapsedRealtime()
        try {
            Shizuku.bindUserService(args, connection)
        } catch (e: RuntimeException) {
            Log.w("Sanguine", "Shizuku went away", e)
            asked = null
            return null
        }
        if (!again && !bound.await(BIND_MILLIS, TimeUnit.MILLISECONDS)) late = true
        return service
    }

    /** The person's next step with Shizuku. Its own question answers with a wake. */
    fun next(activity: Activity) {
        val intent = when (state(activity)) {
            State.Missing -> Intent(Intent.ACTION_VIEW, Uri.parse("https://shizuku.rikka.app/download/"))
            State.Stopped, State.Denied -> activity.packageManager.getLaunchIntentForPackage(ShizukuProvider.MANAGER_APPLICATION_ID)
            State.Unasked -> return Shizuku.requestPermission(0)
            State.Ready, State.Unavailable -> return Engine.ask(activity, Core.WAKE)
        }
        try {
            activity.startActivity(intent ?: return)
        } catch (e: ActivityNotFoundException) {
            Log.w("Sanguine", "This phone cannot open $intent", e)
        }
    }

    private const val BIND_MILLIS = 5000L
    private const val COME_MILLIS = 2000L

    /** What the process of the red calls [Provider] with when Shizuku has stopped. */
    const val RED_ENDED = "red-ended"

    /** Shizuku gives up on a service that has not come after 30 seconds, and starts it again only when asked. */
    private const val START_MILLIS = 31_000L

    /**
     * Shizuku calls this in every app that knows it, when it starts and when the app does. A restart forgets
     * the gray levels, so this wake is what brings them back.
     */
    class Provider : ShizukuProvider() {
        override fun onCreate(): Boolean {
            val app = context!!.applicationContext
            // A broadcast, because Android lets a process with nothing on the screen finish that much.
            wake = { app.sendBroadcast(Intent(app, Wake::class.java)) }
            Shizuku.addBinderReceivedListenerSticky {
                came.countDown()
                wake()
            }
            Shizuku.addBinderDeadListener { wake() }
            Shizuku.addRequestPermissionResultListener { _, _ -> wake() }
            return super.onCreate()
        }

        override fun call(method: String, arg: String?, extras: Bundle?): Bundle? {
            if (method != RED_ENDED) return super.call(method, arg, extras)
            came.countDown()
            wake()
            return null
        }
    }
}
