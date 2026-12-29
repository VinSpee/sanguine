package me.vinspee.sanguine

import android.app.AppOpsManager
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.Context
import android.os.Process

/** Which app is in front, as Android tells an app with usage access. For [Engine.worker] only. */
object Front {
    private const val DAY_MILLIS = 86_400_000L
    private var app = ""
    private var read = 0L

    fun isAllowed(context: Context): Boolean {
        val ops = context.getSystemService(AppOpsManager::class.java)
        return ops.unsafeCheckOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), context.packageName) == AppOpsManager.MODE_ALLOWED
    }

    /** The package of the app that came to the front last, or an empty text when none did for a day. */
    fun app(context: Context): String {
        val now = System.currentTimeMillis()
        // An event can arrive a moment after its own time, and the clock can go back.
        val from = if (read == 0L) now - DAY_MILLIS else minOf(read, now) - 2000
        val events = context.getSystemService(UsageStatsManager::class.java).queryEvents(from, now) ?: return app
        val event = UsageEvents.Event()
        while (events.getNextEvent(event)) {
            if (event.eventType == UsageEvents.Event.ACTIVITY_RESUMED) app = event.packageName
        }
        read = now
        return app
    }
}
