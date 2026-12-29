package me.vinspee.sanguine

import android.Manifest.permission.POST_NOTIFICATIONS
import android.app.Activity
import android.app.StatusBarManager
import android.app.StatusBarManager.TILE_ADD_REQUEST_RESULT_TILE_ADDED
import android.app.StatusBarManager.TILE_ADD_REQUEST_RESULT_TILE_ALREADY_ADDED
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Intent
import android.content.res.Configuration
import android.graphics.drawable.Icon
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.MessageQueue.OnFileDescriptorEventListener.EVENT_INPUT
import android.os.ParcelFileDescriptor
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
        sendStanding()
        val mode = Engine.wanted
        Engine.wanted = null
        if (mode == null) Engine.ask(this, Core.WAKE) else Engine.ask(this, Core.SHOW, mode)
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
    }

    override fun onStop() {
        super.onStop()
        Engine.forget()
    }

    override fun onDestroy() {
        super.onDestroy()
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
        val here = ByteBuffer.allocate(6).order(ByteOrder.LITTLE_ENDIAN)
            .putInt(taps[1].fd).put(if (dark) 1 else 0).put(if (canAdd) 1 else 0)
        view.postEvent(HERE, here.array())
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
