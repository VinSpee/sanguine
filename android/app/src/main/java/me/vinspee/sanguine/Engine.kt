package me.vinspee.sanguine

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.DeadObjectException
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

    /**
     * Night Light fades for 3 seconds and the white balance for 4, after a change and at each start of the phone.
     * Android sends its own color all that time.
     */
    private const val FADE_MILLIS = 5_000L

    /** The alarms, which Android tells apart by these numbers. */
    private const val QUESTION = 0
    private const val IDLE = 1
    private const val PROMPT = 2

    private val main = Handler(Looper.getMainLooper())
    val worker by lazy { Handler(HandlerThread("sanguine").apply { start() }.looper) }

    /** When the question ends. Only this process knows, so a look that nobody kept ends with it too. */
    private var end = 0L

    /**
     * What the last run that did anything was refused, and what the root manager said in it. A wake that finds nothing
     * to do reports this again. Many of those follow a refusal, such as the alarm of a question that has its answer,
     * and the words about it must stay on the screen.
     */
    @Volatile private var refusal: Pair<Int?, Boolean?> = null to null

    /** Whether the phone was awake in the last report that Blood decided on, or null before the first one. */
    @Volatile
    var awake: Boolean? = null
        private set

    /** The open screen, which gets the last report of a run, unless the person has asked for something since. */
    var screen: ((ByteArray) -> Unit)? = null

    /** How often the person asked for something. */
    @Volatile
    private var taps = 0

    /** The tile while Android shows it, which gets the last order of every run. A look can go back at that time. */
    var tile: ((JSONObject) -> Unit)? = null

    /** The mode that the tile wants the screen to show, or null. */
    var wanted: Int? = null

    /** [about] is what the ask is about, such as an app. [done] gets Blood's last order, on the main thread. */
    fun ask(context: Context, code: Int, value: Int = 0, about: String = "", done: (JSONObject) -> Unit = {}) {
        val app = context.applicationContext
        if (code != Core.WAKE) taps++
        val tap = taps
        worker.post {
            val (report, last) = run(app, code, value, about)
            if (last.getString("act") == "rest") setAlarms(app, if (last.isNull("alarm")) null else last.getLong("alarm"))
            main.post {
                // The screen already shows a gray level that the person just tapped, and counts the next step from
                // it. A report from before that tap would take it back.
                if (tap == taps) screen?.invoke(report)
                tile?.invoke(last)
                Watcher.follow(app, last)
                done(last)
            }
        }
    }

    /** Finishes what the note says. The numbers of a look go once more when a fade is over. */
    fun settle(context: Context, done: () -> Unit) {
        ask(context, Core.WAKE) { last ->
            if (last.optBoolean("exact")) main.postDelayed({ ask(context, Core.WAKE) { done() } }, FADE_MILLIS) else done()
        }
    }

    /**
     * The person has left the screen, and with it the words about a refusal. This does not wait for the worker: the
     * prompt of a root manager can hide the screen too, and the run that waits for its answer comes to an end later.
     */
    fun forget() {
        refusal = null to null
    }

    private fun left(): Int? {
        val millis = end - SystemClock.elapsedRealtime()
        return if (millis > 0) ((millis + 999) / 1000).toInt() else null
    }

    private fun run(app: Context, code: Int, value: Int, about: String): Pair<ByteArray, JSONObject> {
        val phone = Phone(app)
        phone.leaveCar()
        var ask = code
        var refused: Int? = null
        var rooted: Boolean? = null
        var themed = false
        var exact: Boolean? = null
        var key = 0
        var steps = 0
        while (true) {
            // Something else may write a setting back each time. Blood ends the run at a refusal.
            if (steps++ >= MOST_STEPS) {
                Log.w("Sanguine", "The steps never end")
                refused = key
            }
            val report = phone.report(left(), refused, rooted, themed, about)
            awake = phone.awake
            val next = Core.next(ask, value, report)
            if (next == null) {
                Log.w("Sanguine", "Blood gave no answer")
                return phone.report(left(), key, rooted, themed, about) to JSONObject().put("act", "none")
            }
            val order = JSONObject(String(next))
            val act = order.getString("act")
            // The same ask comes again, with the permission or with the root manager's answer.
            if (act != "root" && act != "grant") ask = Core.WAKE
            key = order.optInt("key", 0).coerceAtLeast(0)
            // Blood has read the refusal. It stands only if this is the last order.
            val read = refused
            refused = null
            try {
                if (exact != order.getBoolean("exact")) {
                    exact = order.getBoolean("exact")
                    ColorWatch.keep(app, exact)
                }
                when (act) {
                    "root" -> rooted = Root.open()
                    "write" -> {
                        phone.writeNote(order.getString("text"))
                        if (order.getBoolean("question")) startQuestion(app)
                    }
                    "erase" -> phone.eraseNote()
                    "set" -> phone.set(order.getInt("key"), if (order.isNull("value")) null else order.getInt("value"), order.getString("text"), order.getBoolean("at_once"))
                    "theme" -> {
                        themed = true
                        phone.showTheme()
                    }
                    "warmth" -> phone.showWarmth(order.getInt("value"))
                    "tone" -> phone.setTone(order.getString("text"), order.getInt("value"))
                    "grant" -> phone.grant()
                    "turned" -> phone.setTurned(if (order.isNull("value")) null else order.getLong("value"))
                    "save" -> phone.writePrefs(order.getString("text"))
                    else -> {
                        if (code == Core.WAKE && steps == 1) return phone.report(left(), refusal.first, refusal.second, themed, about) to order
                        refusal = read to rooted
                        return report to order
                    }
                }
            } catch (e: DeadObjectException) {
                // Not a refusal. The next report says that Shizuku is gone, and Blood goes on without it.
                Log.w("Sanguine", "Shizuku stopped during $order")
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
