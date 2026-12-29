package me.vinspee.sanguine

import android.Manifest.permission.WRITE_SECURE_SETTINGS
import android.app.Activity
import android.app.StatusBarManager
import android.content.ComponentName
import android.content.Intent
import android.content.res.Configuration
import android.graphics.drawable.Icon
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.MessageQueue.OnFileDescriptorEventListener.EVENT_INPUT
import android.os.ParcelFileDescriptor
import android.view.View
import android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
import java.io.FileInputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.bloodlang.ui.BloodView
import org.json.JSONObject

/** Holds the screen that Blood draws, and passes its taps on. */
class MainActivity : Activity() {
    private lateinit var view: BloodView
    private lateinit var taps: Array<ParcelFileDescriptor>
    private val main = Handler(Looper.getMainLooper())

    override fun onCreate(saved: Bundle?) {
        super.onCreate(saved)
        System.loadLibrary("sanguine")
        taps = ParcelFileDescriptor.createPipe()
        main.looper.queue.addOnFileDescriptorEventListener(taps[0].fileDescriptor, EVENT_INPUT) { from, _ ->
            val tap = ByteArray(2)
            if (FileInputStream(from).read(tap) == 2) onTap(tap[0].toInt(), tap[1].toInt())
            EVENT_INPUT
        }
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
    }

    override fun onResume() {
        super.onResume()
        Engine.screen = ::show
        sendStanding()
        val mode = Engine.wanted
        Engine.wanted = null
        if (mode == null) Engine.ask(this, Core.WAKE) else Engine.ask(this, Core.SHOW, mode)
    }

    override fun onPause() {
        super.onPause()
        Engine.screen = null
        main.removeCallbacksAndMessages(null)
    }

    override fun onDestroy() {
        super.onDestroy()
        main.looper.queue.removeOnFileDescriptorEventListener(taps[0].fileDescriptor)
        taps[0].close()
        // Blood's thread may still write a last tap.
        main.postDelayed({ taps[1].close() }, 1000)
    }

    override fun onConfigurationChanged(config: Configuration) {
        super.onConfigurationChanged(config)
        sendStanding()
    }

    /** `HERE` in `android/ui/main.blood`. */
    private fun sendStanding() {
        val dark = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
        val canAdd = Build.VERSION.SDK_INT >= 33 && !LookTile.isAdded(this)
        view.setDarkStatusBarIcons(!dark)
        if (Build.VERSION.SDK_INT >= 30) {
            window.insetsController?.setSystemBarsAppearance(if (dark) 0 else APPEARANCE_LIGHT_NAVIGATION_BARS, APPEARANCE_LIGHT_NAVIGATION_BARS)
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
            main.postDelayed({ Engine.ask(this, Core.WAKE) }, 1000)
        }
    }

    private fun onTap(code: Int, index: Int) {
        when (code) {
            SEND -> {
                val line = "adb shell pm grant $packageName $WRITE_SECURE_SETTINGS"
                startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, line), null))
            }
            ADD_TILE -> if (Build.VERSION.SDK_INT >= 33) {
                getSystemService(StatusBarManager::class.java).requestAddTileService(
                    ComponentName(this, LookTile::class.java), getString(R.string.name), Icon.createWithResource(this, R.drawable.drop), mainExecutor,
                ) { answer ->
                    if (answer == StatusBarManager.TILE_ADD_REQUEST_RESULT_TILE_ALREADY_ADDED) LookTile.setAdded(this, true)
                    sendStanding()
                }
            }
            else -> Engine.ask(this, code, index)
        }
    }

    private companion object {
        const val REPORT = 1
        const val HERE = 2
        const val SEND = 4
        const val ADD_TILE = 5
    }
}
