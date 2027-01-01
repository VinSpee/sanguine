package me.vinspee.sanguine

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.net.Uri
import android.os.Binder
import android.os.Bundle
import android.os.IBinder
import android.os.IBinder.FIRST_CALL_TRANSACTION
import android.os.Parcel
import android.os.Process
import android.os.SystemClock
import android.util.Log
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import moe.shizuku.server.IRemoteProcess
import moe.shizuku.server.IShizukuService
import rikka.shizuku.Shizuku
import rikka.shizuku.ShizukuProvider

/** Shizuku lends Sanguine the rights of Android's shell user, while it runs and the person lets it. */
object Shell {
    /** The names are those of `Shizuku` in `core/phone_app.blood`. */
    enum class State { Unavailable, Missing, Stopped, Unasked, Denied, Ready }

    @Volatile private var service: IShell? = null

    /** The process that [service] is in. Shizuku could end it once nobody holds this. */
    private var process: IRemoteProcess? = null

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
        if (state == State.Stopped) find(context)
        if (state != State.Ready) return state to null
        val shell = service?.takeIf { it.asBinder().pingBinder() } ?: start(context)
        return if (shell == null) State.Stopped to null else state to shell
    }

    private fun start(context: Context): IShell? {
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
            process = IShizukuService.Stub.asInterface(shizuku).newProcess(Helper.command(context.packageCodePath, Helper.SHELL), null, null)
        } catch (e: Exception) {
            Log.w("Sanguine", "Shizuku does not start the service", e)
            asked = null
            return null
        }
        if (!again && !bound.await(BIND_MILLIS, TimeUnit.MILLISECONDS)) late = true
        return service
    }

    /**
     * Shizuku sends itself to the apps that it finds when it starts. On Android 17 it finds none
     * (https://github.com/RikkaApps/Shizuku/issues/2180), and [Watcher] keeps this app running, so it would not hear of
     * it. But Shizuku's own app passes it on to anyone who asks like this, for its command line. If the question starts
     * that app, it may have nothing to pass on yet, and the next run asks again.
     */
    private fun find(context: Context) {
        val answer = object : Binder() {
            override fun onTransact(code: Int, data: Parcel, reply: Parcel?, flags: Int): Boolean {
                if (code != FIRST_CALL_TRANSACTION) return super.onTransact(code, data, reply, flags)
                // Just after Shizuku stops, its app can still pass on the one that is gone. The library would keep that
                // and then fail to take the next.
                data.readStrongBinder()?.takeIf { it.pingBinder() }?.let { Shizuku.onBinderReceived(it, BuildConfig.APPLICATION_ID) }
                return true
            }
        }
        val question = Intent("rikka.shizuku.intent.action.REQUEST_BINDER").setPackage(ShizukuProvider.MANAGER_APPLICATION_ID)
            .addFlags(Intent.FLAG_RECEIVER_FOREGROUND).putExtra("data", Bundle().apply { putBinder("binder", answer) })
        context.sendBroadcast(question)
    }

    /** The person's next step with Shizuku. Its own question answers with a wake. */
    fun next(activity: Activity) {
        // Without its service, the screen offers to open Shizuku however ready that is.
        val state = state(activity).let { if (it == State.Ready && service == null) State.Stopped else it }
        val intent = when (state) {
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

    /** A service that has not come by then never will. */
    private const val START_MILLIS = 30_000L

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
            when (method) {
                Helper.SHELL -> {
                    service = IShell.Stub.asInterface(checkNotNull(extras).getBinder(Helper.SHELL))
                    bound.countDown()
                    if (late) wake()
                }
                RED_ENDED -> {
                    came.countDown()
                    wake()
                }
                else -> return super.call(method, arg, extras)
            }
            return null
        }
    }
}
