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
import android.os.Build
import android.os.PowerManager
import android.util.Log
import org.json.JSONObject

/** Looks once a second which app is in front, while the screen is on and a look is chosen. Only for the apps left alone. */
class Watcher : Service() {
    private var seen: String? = null
    private var told: Pair<String, Boolean>? = null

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
        override fun onReceive(context: Context, intent: Intent) = update()
    }

    override fun onBind(intent: Intent?) = null

    override fun onCreate() {
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel(CHANNEL, getString(R.string.apps), NotificationManager.IMPORTANCE_LOW))
        try {
            startForeground(NOTE, note())
        } catch (e: IllegalStateException) {
            Log.w("Sanguine", REFUSED, e)
            return stopSelf()
        }
        running = this
        registerReceiver(screen, IntentFilter(Intent.ACTION_SCREEN_ON).apply { addAction(Intent.ACTION_SCREEN_OFF) })
        // After Android has stopped the process and started this again, nothing has asked Blood yet.
        if (last == null) Engine.ask(this, Core.WAKE) else update()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, id: Int) = START_STICKY

    override fun onDestroy() {
        if (running == null) return
        running = null
        unregisterReceiver(screen)
        poll(false)
    }

    private fun update() {
        val order = last ?: return
        if (!order.getBoolean("watch")) return stopSelf()
        // The person can swipe the notification away. It comes back only with something new to say.
        val now = order.getString("words") to order.getBoolean("on")
        if (now != told) getSystemService(NotificationManager::class.java).notify(NOTE, note())
        told = now
        poll(order.getBoolean("on") && getSystemService(PowerManager::class.java).isInteractive)
    }

    /** On the worker's own thread, so that no look is in the middle of asking for the next one. */
    private fun poll(yes: Boolean) = Engine.worker.post {
        Engine.worker.removeCallbacks(look)
        if (yes) look.run()
    }

    private fun note(): Notification {
        val order = last
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val builder = Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.drop)
            .setContentTitle(order?.getString("words") ?: getString(R.string.apps))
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
        private const val CHANNEL = "apps"
        private const val NOTE = 1

        /**
         * Android 12 and later refuse the watch to an app in the background. The next time that the person
         * opens the app, or the phone restarts, it gets going.
         */
        private const val REFUSED = "Android does not let the watch start now"

        /** Blood's last order in this process. */
        private var last: JSONObject? = null
        private var running: Watcher? = null

        /** Starts, updates or ends the watch, as the end of each run says. For the main thread. */
        fun follow(context: Context, order: JSONObject) {
            if (order.getString("act") != "rest") return
            last = order
            running?.let { return it.update() }
            if (!order.getBoolean("watch")) return
            try {
                context.startForegroundService(Intent(context, Watcher::class.java))
            } catch (e: IllegalStateException) {
                Log.w("Sanguine", REFUSED, e)
            }
        }
    }
}
