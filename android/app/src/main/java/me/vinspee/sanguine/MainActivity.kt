package me.vinspee.sanguine

import android.Manifest.permission.ACCESS_COARSE_LOCATION
import android.Manifest.permission.POST_NOTIFICATIONS
import android.app.Activity
import android.app.StatusBarManager
import android.app.StatusBarManager.TILE_ADD_REQUEST_RESULT_TILE_ADDED
import android.app.StatusBarManager.TILE_ADD_REQUEST_RESULT_TILE_ALREADY_ADDED
import android.app.TimePickerDialog
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Intent
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.content.res.Configuration
import android.graphics.drawable.Icon
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.CancellationSignal
import android.os.Handler
import android.os.Looper
import android.os.MessageQueue.OnFileDescriptorEventListener.EVENT_INPUT
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.provider.Settings
import android.view.View
import android.view.View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
import android.view.View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
import android.view.View.SYSTEM_UI_FLAG_LAYOUT_STABLE
import android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
import android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
import java.io.FileInputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.text.Collator
import org.bloodlang.ui.BloodView
import org.json.JSONArray
import org.json.JSONObject

/** Holds the screen that Blood draws, and passes its taps on. */
class MainActivity : Activity() {
    private lateinit var view: BloodView
    private val main = Handler(Looper.getMainLooper())
    private val thisApp get() = Uri.fromParts("package", packageName, null)
    private val locations get() = getSystemService(LocationManager::class.java)

    /** Stops the read of the phone's location that is under way. */
    private var reading: CancellationSignal? = null

    /** The person has tapped the button for the location and has not got one yet, maybe because of Android's Settings. */
    private var wantsPlace = false

    /** Android has answered a request without the person, or after they said that it should not ask again. */
    private var blocked = false

    /** The last read gave no location. */
    private var nowhere = false

    /** Android's clock, while it is open for a step or for the end of the schedule. */
    private var clock: TimePickerDialog? = null

    private val front get() = Engine.screen != null

    @Suppress("DEPRECATION")
    override fun onCreate(saved: Bundle?) {
        super.onCreate(saved)
        System.loadLibrary("sanguine")
        open = this
        view = BloodView(this)
        view.id = R.id.screen
        view.addOnAttachStateChangeListener(object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) {
                sendStanding()
                Engine.ask(this@MainActivity, Core.WAKE)
            }

            override fun onViewDetachedFromWindow(v: View) {}
        })
        setContentView(view)
        // Blood keeps clear of the system bars itself. Android 15 and later always draw the app under them.
        if (Build.VERSION.SDK_INT >= 30) window.setDecorFitsSystemWindows(false)
        else view.systemUiVisibility = SYSTEM_UI_FLAG_LAYOUT_STABLE or SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION or SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
    }

    override fun onResume() {
        super.onResume()
        Engine.screen = ::show
        Shell.find(this)
        sendStanding()
        val mode = Engine.wanted
        Engine.wanted = null
        Engine.ask(this, if (mode == null) Core.WAKE else Core.SHOW, mode ?: 0) { last ->
            if (wantsPlace || last.optBoolean("place")) readPlace()
        }
        Engine.worker.post {
            val apps = apps().toString().toByteArray()
            view.post { view.postEvent(APPS, apps) }
        }
    }

    /** The other apps that the phone can open, by name. */
    private fun apps(): JSONArray {
        val names = packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
            .associate { it.activityInfo.packageName to it.loadLabel(packageManager).toString() } - packageName
        val sorted = names.toList().sortedWith(compareBy(Collator.getInstance()) { it.second })
        return JSONArray(sorted.map { (id, name) -> JSONObject().put("id", id).put("name", name) })
    }

    override fun onPause() {
        super.onPause()
        Engine.screen = null
        main.removeCallbacksAndMessages(null)
        stopReading()
    }

    override fun onStop() {
        super.onStop()
        Engine.forget()
    }

    override fun onDestroy() {
        super.onDestroy()
        clock?.dismiss()
        if (open === this) open = null
    }

    override fun onConfigurationChanged(config: Configuration) {
        super.onConfigurationChanged(config)
        sendStanding()
    }

    /** `HERE` in `android/ui/main.blood`. */
    @Suppress("DEPRECATION")
    private fun sendStanding() {
        val dark = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
        val canAdd = Build.VERSION.SDK_INT >= 33 && !LookTile.isAdded(this)
        view.setDarkStatusBarIcons(!dark)
        if (Build.VERSION.SDK_INT >= 30) {
            window.insetsController?.setSystemBarsAppearance(if (dark) 0 else APPEARANCE_LIGHT_NAVIGATION_BARS, APPEARANCE_LIGHT_NAVIGATION_BARS)
        } else {
            val others = view.systemUiVisibility and SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR.inv()
            view.systemUiVisibility = if (dark) others else others or SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
        }
        val here = ByteBuffer.allocate(7).order(ByteOrder.LITTLE_ENDIAN)
            .putInt(taps[1].fd).put(if (dark) 1 else 0).put(if (canAdd) 1 else 0).put(locating().toByte())
        view.postEvent(HERE, here.array())
    }

    /** The place in `LOCATING` in `android/ui/schedule.blood`. */
    private fun locating() = when {
        checkSelfPermission(ACCESS_COARSE_LOCATION) != PERMISSION_GRANTED -> if (blocked) BLOCKED else UNASKED
        !locations.isLocationEnabled -> OFF
        reading != null -> READING
        nowhere -> NOWHERE
        else -> READY
    }

    /** The person's next step to a location. A read follows when they come back with what it needs. */
    private fun locate() {
        wantsPlace = true
        when (locating()) {
            UNASKED -> requestPermissions(arrayOf(ACCESS_COARSE_LOCATION), PLACE)
            BLOCKED -> startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).setData(thisApp))
            OFF -> startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS))
            else -> readPlace()
        }
    }

    override fun onRequestPermissionsResult(request: Int, permissions: Array<String>, results: IntArray) {
        super.onRequestPermissionsResult(request, permissions, results)
        if (request != PLACE || results.isEmpty()) return
        val given = results[0] == PERMISSION_GRANTED
        // After a second no, Android answers by itself and shows nothing.
        blocked = !given && !shouldShowRequestPermissionRationale(ACCESS_COARSE_LOCATION)
        wantsPlace = given
        sendStanding()
    }

    /** Reads the approximate location once, only while the app is open. */
    private fun readPlace() {
        if (!front || locating() in listOf(UNASKED, BLOCKED, OFF, READING)) return
        // Before Android 12, only the precise location gives an app the use of GPS.
        val sources = listOf("fused", LocationManager.NETWORK_PROVIDER) + if (Build.VERSION.SDK_INT >= 31) listOf(LocationManager.GPS_PROVIDER) else listOf()
        val source = sources.firstOrNull { locations.isProviderEnabled(it) }
        val last = source?.let { locations.getLastKnownLocation(it) }
        if (source == null) nowhere = true
        else if (last != null && SystemClock.elapsedRealtimeNanos() - last.elapsedRealtimeNanos < NEXT_PLACE_NANOS) place(last)
        else {
            val stop = CancellationSignal()
            reading = stop
            ask(source, stop) { place(it ?: last) }
        }
        sendStanding()
    }

    private fun ask(source: String, stop: CancellationSignal, done: (Location?) -> Unit) {
        if (Build.VERSION.SDK_INT >= 30) return locations.getCurrentLocation(source, stop, mainExecutor) { done(it) }
        // Android 10 calls all four, and has no code of its own for any.
        val listener = object : LocationListener {
            override fun onLocationChanged(at: Location) = end(at)
            override fun onProviderDisabled(source: String) = end(null)
            override fun onProviderEnabled(source: String) {}

            @Deprecated("Android 10 still calls it")
            override fun onStatusChanged(source: String?, status: Int, extras: Bundle?) {}

            private fun end(at: Location?) {
                stop.cancel()
                done(at)
            }
        }
        val late = Runnable { listener.onProviderDisabled(source) }
        stop.setOnCancelListener {
            locations.removeUpdates(listener)
            view.removeCallbacks(late)
        }
        @Suppress("DEPRECATION")
        locations.requestSingleUpdate(source, listener, mainLooper)
        view.postDelayed(late, READ_MILLIS)
    }

    private fun place(at: Location?) {
        nowhere = at == null
        if (at == null) {
            reading = null
            return sendStanding()
        }
        wantsPlace = false
        val spot = JSONObject().put("north", at.latitude).put("east", at.longitude)
        Engine.ask(this, Core.PLACE, about = spot.toString()) {
            reading = null
            sendStanding()
        }
    }

    private fun stopReading() {
        reading?.cancel()
        reading = null
    }

    private fun show(report: ByteArray) {
        view.postEvent(REPORT, report)
        // The permission arrives from outside, and a question counts down.
        val facts = JSONObject(String(report))
        main.removeCallbacksAndMessages(null)
        if (!facts.getBoolean("granted") || !facts.isNull("left")) {
            // Each ask lets Shizuku try the grant again, so one that Android refused can wait longer.
            main.postDelayed({ Engine.ask(this, Core.WAKE) }, if (facts.isNull("refused")) 1000 else 5000)
        }
    }

    /** Opens Android's clock at [minute] past midnight, for the step [slot], or for the end of the schedule when it is [END]. */
    private fun pickTime(slot: Int, minute: Int) {
        clock?.dismiss()
        clock = TimePickerDialog(this, { _, hour, min ->
            val at = hour * 60 + min
            if (slot == END) Engine.ask(this, Core.ENDS, at) else Engine.ask(this, Core.STARTS, slot, at.toString())
        }, minute / 60, minute % 60, false).apply { show() }
    }

    private fun onTap(code: Int, value: Int, text: String) {
        when (code) {
            SEND -> startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), null))
            ADD_TILE -> if (Build.VERSION.SDK_INT >= 33) {
                getSystemService(StatusBarManager::class.java).requestAddTileService(
                    ComponentName(this, LookTile::class.java), getString(R.string.name), Icon.createWithResource(this, R.drawable.drop), mainExecutor,
                ) { answer ->
                    if (answer == TILE_ADD_REQUEST_RESULT_TILE_ADDED || answer == TILE_ADD_REQUEST_RESULT_TILE_ALREADY_ADDED) LookTile.setAdded(this, true)
                    sendStanding()
                }
            }
            ACCESS -> {
                val page = Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS)
                try {
                    startActivity(Intent(page).setData(thisApp))
                } catch (e: ActivityNotFoundException) {
                    startActivity(page)
                }
            }
            NOTICES -> if (Build.VERSION.SDK_INT >= 33) requestPermissions(arrayOf(POST_NOTIFICATIONS), 0)
            STAY -> startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS).setData(thisApp))
            SHIZUKU -> Shell.next(this)
            LOCATE -> locate()
            CLOCK -> pickTime(value, text.toInt())
            Core.FORGET -> {
                // Or a read that ends now would bring the place back.
                wantsPlace = false
                stopReading()
                sendStanding()
                Engine.ask(this, code)
            }
            else -> Engine.ask(this, code, value, text)
        }
    }

    private companion object {
        const val REPORT = 1
        const val HERE = 2
        const val APPS = 3
        const val SEND = 20
        const val ADD_TILE = 21
        const val ACCESS = 22
        const val NOTICES = 23
        const val STAY = 24
        const val SHIZUKU = 25
        const val LOCATE = 26
        const val CLOCK = 27

        /** The end of the schedule in place of a step, 255 in the one byte that Blood writes. */
        const val END = -1

        /** The places in `LOCATING`. */
        const val UNASKED = 0
        const val BLOCKED = 1
        const val OFF = 2
        const val READING = 3
        const val NOWHERE = 4
        const val READY = 5

        /** The request for the location, apart from the one for notifications. */
        const val PLACE = 1

        /** Newer versions of Android end a read by themselves after half a minute. */
        const val READ_MILLIS = 30_000L

        /**
         * Android makes no new approximate location in the 10 minutes after the last one. A read in that time ends
         * after half a minute without one.
         */
        const val NEXT_PLACE_NANOS = 10 * 60_000_000_000L

        /** The screen that a tap is for. */
        var open: MainActivity? = null

        /**
         * Where Blood writes its taps. There is one pipe for the whole process and it never closes: a BloodView's
         * thread can still write after Android has taken the view away, and a closed number may be another file by then.
         */
        val taps: Array<ParcelFileDescriptor> by lazy {
            val ends = ParcelFileDescriptor.createPipe()
            Looper.getMainLooper().queue.addOnFileDescriptorEventListener(ends[0].fileDescriptor, EVENT_INPUT) { from, _ ->
                // Blood writes each tap in one piece, so the rest of it is there.
                val stream = FileInputStream(from)
                val tap = ByteArray(3)
                if (stream.read(tap) == 3) {
                    val text = ByteArray(tap[2].toUByte().toInt())
                    if (text.isNotEmpty()) stream.read(text)
                    open?.onTap(tap[0].toInt(), tap[1].toInt(), String(text))
                }
                EVENT_INPUT
            }
            ends
        }
    }
}
