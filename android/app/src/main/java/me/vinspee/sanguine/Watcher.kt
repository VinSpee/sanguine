package me.vinspee.sanguine

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.drawable.Icon
import android.hardware.display.DisplayManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.util.Log
import org.json.JSONObject

/**
 * Starts a run when the phone falls asleep or wakes, so that no color filter is on the always-on display. It runs while
 * a look is on or the schedule is, because Android tells only a running app of this. For the apps left alone it also
 * looks once a second which app is in front, while the phone is awake.
 */
class Watcher : Service() {
    private val power by lazy { getSystemService(PowerManager::class.java) }
    private val displays by lazy { getSystemService(DisplayManager::class.java) }

    private var seen: String? = null
    private var told: Triple<String, Boolean, Boolean>? = null

    private val look = object : Runnable {
        override fun run() {
            val front = Front.app(this@Watcher)
            if (front != seen) {
                seen = front
                Engine.ask(this@Watcher, Core.WAKE)
            }
            Engine.worker.postDelayed(this, 1000)
        }
    }

    private val screen = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) = turn()
    }

    private val display = object : DisplayManager.DisplayListener {
        override fun onDisplayAdded(id: Int) = Unit
        override fun onDisplayRemoved(id: Int) = Unit
        override fun onDisplayChanged(id: Int) = turn()
    }

    override fun onBind(intent: Intent?) = null

    override fun onCreate() {
        val notes = getSystemService(NotificationManager::class.java)
        for ((id, name) in listOf(APPS to R.string.apps, SLEEP to R.string.sleep)) {
            notes.createNotificationChannel(NotificationChannel(id, getString(name), NotificationManager.IMPORTANCE_LOW))
        }
        try {
            startForeground(NOTE, note())
        } catch (e: IllegalStateException) {
            refuse(this, e)
            return stopSelf()
        }
        running = this
        refused = false
        // Android sends the broadcast of a sleep only when the phone has gone to sleep, and the display's state changes
        // before that. The state alone does not say it: a message can turn the display on while the phone sleeps.
        registerReceiver(screen, IntentFilter(Intent.ACTION_SCREEN_ON).apply { addAction(Intent.ACTION_SCREEN_OFF) })
        if (Build.VERSION.SDK_INT >= 36) {
            displays.registerDisplayListener(mainExecutor, DisplayManager.EVENT_TYPE_DISPLAY_CHANGED or DisplayManager.EVENT_TYPE_DISPLAY_STATE, display)
        } else {
            displays.registerDisplayListener(display, Handler(Looper.getMainLooper()))
        }
        // After Android has stopped the process and started this again, nothing has asked Blood yet.
        if (last == null) turn() else update()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, id: Int) = START_STICKY

    override fun onDestroy() {
        if (running == null) return
        running = null
        unregisterReceiver(screen)
        displays.unregisterDisplayListener(display)
        poll(false)
    }

    /**
     * Starts a run if the phone is not as Blood last had it. A run that this already started may not have seen the
     * same: the phone can turn twice before it looks.
     */
    private fun turn() {
        if (power.isInteractive == Engine.awake) return
        // The processor can stop as the phone falls asleep, in the middle of the run.
        val lock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "sanguine:turn").apply { setReferenceCounted(false) }
        lock.acquire(RUN_MILLIS)
        Engine.ask(this, Core.WAKE) { lock.release() }
    }

    private fun update() {
        val order = last ?: return
        if (!order.getBoolean("stays")) return stopSelf()
        // The person can swipe the notification away. It comes back only with something new to say.
        val now = Triple(order.getString("words"), order.getBoolean("on"), order.getBoolean("watch"))
        if (now != told) getSystemService(NotificationManager::class.java).notify(NOTE, note())
        told = now
        poll(order.getBoolean("watch") && order.getBoolean("on") && power.isInteractive)
        turn()
    }

    /** On the worker's own thread, so that no look is in the middle of asking for the next one. */
    private fun poll(yes: Boolean) = Engine.worker.post {
        Engine.worker.removeCallbacks(look)
        if (yes) look.run()
    }

    private fun note(): Notification {
        val order = last
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val builder = Notification.Builder(this, if (order?.getBoolean("watch") == true) APPS else SLEEP)
            .setSmallIcon(R.drawable.drop)
            .setContentTitle(order?.getString("words") ?: getString(R.string.name))
            .setContentIntent(open)
            .setShowWhen(false)
            .setOngoing(true)
        if (order?.getBoolean("on") == true) {
            val press = Intent(this, Wake::class.java).setAction(Wake.TRUE_COLOR)
            val button = PendingIntent.getBroadcast(this, 0, press, PendingIntent.FLAG_IMMUTABLE)
            builder.addAction(Notification.Action.Builder(null as Icon?, getString(R.string.true_color), button).build())
        }
        if (Build.VERSION.SDK_INT >= 31) builder.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
        return builder.build()
    }

    companion object {
        private const val APPS = "apps"
        private const val SLEEP = "sleep"
        private const val NOTE = 1
        private const val RUN_MILLIS = 5000L

        /** Blood's last order in this process. */
        private var last: JSONObject? = null
        private var running: Watcher? = null

        /**
         * Android 12 and later refuse the service to an app in the background. Until the person opens the app or the
         * phone restarts, nothing would then bring the color filters back after a sleep, so they stay on in it.
         */
        @Volatile
        var refused = false
            private set

        private fun refuse(context: Context, e: IllegalStateException) {
            Log.w("Sanguine", "Android does not let the service start now", e)
            if (refused) return
            refused = true
            Engine.ask(context, Core.WAKE)
        }

        /** Starts, updates or ends the service, as the end of each run says. For the main thread. */
        fun follow(context: Context, order: JSONObject) {
            if (order.getString("act") != "rest") return
            last = order
            running?.let { return it.update() }
            if (!order.getBoolean("stays")) return
            try {
                context.startForegroundService(Intent(context, Watcher::class.java))
            } catch (e: IllegalStateException) {
                refuse(context, e)
            }
        }
    }
}
