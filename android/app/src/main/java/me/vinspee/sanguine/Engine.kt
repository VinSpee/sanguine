package me.vinspee.sanguine

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.ZoneOffset
import org.json.JSONObject

/** Carries out what Blood decides, one step at a time and on one thread, for the app, the tile and a wake. */
object Engine {
    private const val ANSWER_MILLIS = 15_000L
    private const val MOST_STEPS = 80

    /** The alarms, which Android tells apart by these numbers. */
    private const val QUESTION = 0
    private const val IDLE = 1
    private const val PROMPT = 2

    private val main = Handler(Looper.getMainLooper())
    val worker by lazy { Handler(HandlerThread("sanguine").apply { start() }.looper) }

    /** When the question ends. Only this process knows, so a look that nobody kept ends with it too. */
    private var end = 0L

    /** The open screen, which gets the last report of every run. */
    var screen: ((ByteArray) -> Unit)? = null

    /** The tile while Android shows it, which gets the last order of every run. A look can go back at that time. */
    var tile: ((JSONObject) -> Unit)? = null

    /** The mode that the tile wants the screen to show, or null. */
    var wanted: Int? = null

    /** [about] is the app to put on the list of apps left alone, or to take off it. [done] gets Blood's last order, on the main thread. */
    fun ask(context: Context, code: Int, index: Int = 0, about: String = "", done: (JSONObject) -> Unit = {}) {
        val app = context.applicationContext
        worker.post {
            val (report, last) = run(app, code, index, about)
            if (last.getString("act") == "rest") setAlarms(app, if (last.isNull("alarm")) null else last.getLong("alarm"))
            main.post {
                screen?.invoke(report)
                tile?.invoke(last)
                Watcher.follow(app, last)
                done(last)
            }
        }
    }

    private fun left(): Int? {
        val millis = end - SystemClock.elapsedRealtime()
        return if (millis > 0) ((millis + 999) / 1000).toInt() else null
    }

    private fun run(app: Context, code: Int, index: Int, about: String): Pair<ByteArray, JSONObject> {
        val phone = Phone(app)
        phone.leaveCar()
        var ask = code
        var refused: Int? = null
        var themed = false
        var key = 0
        var steps = 0
        while (true) {
            // Something else may write a setting back each time. Blood ends the run at a refusal.
            if (steps++ == MOST_STEPS) {
                Log.w("Sanguine", "The steps never end")
                refused = key
            }
            val report = phone.report(left(), refused, themed, about)
            val next = Core.next(ask, index, report)
            if (next == null) {
                Log.w("Sanguine", "Blood gave no answer")
                return phone.report(left(), key, themed, about) to JSONObject().put("act", "none")
            }
            val order = JSONObject(String(next))
            ask = Core.WAKE
            key = order.optInt("key", 0).coerceAtLeast(0)
            try {
                when (order.getString("act")) {
                    "write" -> {
                        phone.writeNote(order.getString("text"))
                        if (order.getBoolean("question")) startQuestion(app)
                    }
                    "erase" -> phone.eraseNote()
                    "set" -> phone.set(order.getInt("key"), if (order.isNull("value")) null else order.getInt("value"))
                    "theme" -> {
                        themed = true
                        phone.showTheme()
                    }
                    "turned" -> phone.setTurned(if (order.isNull("value")) null else order.getLong("value"))
                    "save" -> phone.writePrefs(order.getString("text"))
                    else -> return report to order
                }
            } catch (e: Exception) {
                Log.w("Sanguine", "Android refused $order", e)
                refused = key
            }
        }
    }

    private fun startQuestion(app: Context) {
        end = SystemClock.elapsedRealtime() + ANSWER_MILLIS
        worker.postDelayed({ ask(app, Core.WAKE) }, ANSWER_MILLIS)
        // For a process that Android stops in the meantime.
        app.getSystemService(AlarmManager::class.java)
            .setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, end + 1000, wake(app, QUESTION))
    }

    /**
     * Wakes the app at local [minute] from the start of 1970, or never. Android can hold back an alarm that
     * fires while idle for up to an hour. The second one is at most 10 minutes late, and waits while idle.
     */
    private fun setAlarms(app: Context, minute: Long?) {
        val alarms = app.getSystemService(AlarmManager::class.java)
        if (minute == null) {
            for (alarm in listOf(IDLE, PROMPT)) alarms.cancel(wake(app, alarm))
            return
        }
        val at = LocalDateTime.ofEpochSecond(minute * 60, 0, ZoneOffset.UTC).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, wake(app, IDLE))
        alarms.setWindow(AlarmManager.RTC_WAKEUP, at, 10 * 60_000L, wake(app, PROMPT))
    }

    private fun wake(app: Context, alarm: Int) =
        PendingIntent.getBroadcast(app, alarm, Intent(app, Wake::class.java), PendingIntent.FLAG_IMMUTABLE)
}
