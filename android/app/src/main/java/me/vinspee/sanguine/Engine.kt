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
import org.json.JSONObject

/** Carries out what Blood decides, one step at a time and on one thread, for the app, the tile and a wake. */
object Engine {
    private const val ANSWER_MILLIS = 15_000L
    private const val MOST_STEPS = 80

    private val main = Handler(Looper.getMainLooper())
    private val worker by lazy { Handler(HandlerThread("sanguine").apply { start() }.looper) }

    /** When the question ends. Only this process knows, so a look that nobody kept ends with it too. */
    private var end = 0L

    /** The open screen, which gets the last report of every run. */
    var screen: ((ByteArray) -> Unit)? = null

    /** The tile while Android shows it, which gets the last order of every run. A look can go back at that time. */
    var tile: ((JSONObject) -> Unit)? = null

    /** The mode that the tile wants the screen to show, or null. */
    var wanted: Int? = null

    /** [done] gets Blood's last order, on the main thread. */
    fun ask(context: Context, code: Int, index: Int = 0, done: (JSONObject) -> Unit = {}) {
        val app = context.applicationContext
        worker.post {
            val (report, last) = run(app, code, index)
            main.post {
                screen?.invoke(report)
                tile?.invoke(last)
                done(last)
            }
        }
    }

    private fun left(): Int? {
        val millis = end - SystemClock.elapsedRealtime()
        return if (millis > 0) ((millis + 999) / 1000).toInt() else null
    }

    private fun run(app: Context, code: Int, index: Int): Pair<ByteArray, JSONObject> {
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
            val report = phone.report(left(), refused, themed)
            val next = Core.next(ask, index, report)
            if (next == null) {
                Log.w("Sanguine", "Blood gave no answer")
                return phone.report(left(), key, themed) to JSONObject().put("act", "none")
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
        val wake = PendingIntent.getBroadcast(app, 0, Intent(app, Wake::class.java), PendingIntent.FLAG_IMMUTABLE)
        app.getSystemService(AlarmManager::class.java)
            .setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, end + 1000, wake)
    }
}
