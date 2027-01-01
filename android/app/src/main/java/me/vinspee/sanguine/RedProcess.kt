package me.vinspee.sanguine

import android.annotation.TargetApi
import android.content.Context
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.PorterDuff
import android.hardware.HardwareBuffer
import android.hardware.display.DisplayManager
import android.media.ImageReader
import android.net.LocalServerSocket
import android.net.LocalSocket
import android.net.LocalSocketAddress
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.Process
import android.os.SystemClock
import android.view.SurfaceControl
import java.io.File
import java.io.IOException
import java.lang.ref.Reference
import kotlin.concurrent.thread
import kotlin.system.exitProcess
import rikka.shizuku.ShizukuProvider

/**
 * Darkroom's red, over the whole screen, in a process of its own that Android's shell user runs and that also outlives
 * the app's. Android takes the layer and its shader away when the process ends, however it ends. So there is nothing
 * to turn on: the red is there just while this process runs and the phone is awake.
 *
 * The process answers at a socket for as long as it holds the red, and ends when it gets a byte there.
 * [isOn], [show], [hide] and [awaitEnd] are for the other processes of the shell user.
 */
@TargetApi(37)
object RedProcess {
    private const val NAME = "${BuildConfig.APPLICATION_ID}:red"
    private const val START_MILLIS = 5000L
    private const val END_MILLIS = 1000L
    private const val LOOK_MILLIS = 200L
    private const val LOOKS = 5

    /** The layer's own pixels, and how far they stretch: over 20,000 pixels each way, however the phone is turned. */
    private const val SIDE = 8
    private const val SCALE = 2500f

    /** The shader gets the picture of everything under the layer. */
    private const val SAMPLE_BEHIND = 1

    /** Darkroom as `Mode.white` and `LUMA` in `core/look.blood` have it. */
    private const val DARKROOM = """
        uniform shader content;
        half4 main(float2 at) {
            half light = dot(content.eval(at).rgb, half3(0.2126, 0.7152, 0.0722));
            return half4(0.8 * light, 0.0, 0.0, 1.0);
        }
    """

    private fun connect(): LocalSocket? {
        val socket = LocalSocket()
        try {
            socket.connect(LocalSocketAddress(NAME))
            if (isOurs(socket)) return socket
        } catch (e: IOException) {
            // Nobody answers there, so there is no red.
        }
        socket.close()
        return null
    }

    /** Any app may take the name of a socket. */
    private fun isOurs(socket: LocalSocket) = socket.peerCredentials.uid == Process.myUid()

    fun isOn() = connect()?.close() != null

    /** [shizuku] is the process that the red ends with. */
    fun show(shizuku: Int) {
        if (isOn()) return
        val nothing = File("/dev/null")
        val process = ProcessBuilder(*Helper.command(Helper.apk, Helper.RED, "$shizuku"))
            .redirectInput(nothing).redirectOutput(nothing).redirectError(nothing).start()
        if (waitUntil(START_MILLIS) { isOn() || !process.isAlive } && process.isAlive) return
        process.destroyForcibly()
        error("The red did not come")
    }

    fun hide() {
        val red = connect() ?: return
        try {
            red.use { it.outputStream.write(0) }
        } catch (e: IOException) {
            // It has just ended by itself.
        }
        check(waitUntil(END_MILLIS) { !isOn() }) { "The red does not end" }
    }

    /** Comes back when there is no red any more. */
    fun awaitEnd() {
        try {
            connect()?.use { it.inputStream.read() }
        } catch (e: IOException) {
            // The red ended in the middle of it.
        }
    }

    private fun waitUntil(millis: Long, done: () -> Boolean): Boolean {
        val end = SystemClock.elapsedRealtime() + millis
        while (!done()) {
            if (SystemClock.elapsedRealtime() > end) return false
            SystemClock.sleep(10)
        }
        return true
    }

    /**
     * All that the process does. It ends when [shizuku] does, when the app is uninstalled or updated, or when Shizuku
     * may no longer lend it the shell user's rights.
     */
    fun run(shizuku: Int): Nothing {
        // The app's process may be gone when this one ends, and the rest of Darkroom, such as the dark theme, has to
        // go back too.
        val wake = ProcessBuilder("content", "call", "--uri", "content://${BuildConfig.APPLICATION_ID}.shizuku", "--method", Shell.RED_ENDED)
            .redirectErrorStream(true).redirectOutput(File("/dev/null"))
        Runtime.getRuntime().addShutdownHook(Thread { wake.start() })
        // Android drops a shader when nobody holds this any more, and the layer in the same way.
        val shader = checkNotNull(register(NAME)) { "Android does not run this shader" }
        val layer = SurfaceControl.Builder().setName(NAME).setBufferSize(SIDE, SIDE).setFormat(PixelFormat.RGBA_8888).build()
        val change = SurfaceControl.Transaction()
        change.javaClass.getMethod("setLayerStack", SurfaceControl::class.java, Int::class.java).invoke(change, layer, 0)
        postProcess(change.javaClass).invoke(change, layer, shader, null, SAMPLE_BEHIND)
        change.setLayer(layer, Int.MAX_VALUE).setBuffer(layer, clear()).setScale(layer, SCALE, SCALE)
        val follow = follow(layer, change)
        // Not before the red is there, because this is what says so.
        val door = LocalServerSocket(NAME)
        thread { while (true) listen(door.accept()) }
        val allowed = isAllowed()
        while (File(Helper.apk).exists() && File("/proc/$shizuku").exists() && isAllowed() == allowed) {
            repeat(LOOKS) {
                SystemClock.sleep(LOOK_MILLIS)
                follow()
            }
        }
        Reference.reachabilityFence(shader)
        Reference.reachabilityFence(layer)
        exitProcess(0)
    }

    /**
     * Shows [layer] while the phone is awake and hides it while the phone sleeps, so that the always-on display is not
     * red. The first time this also carries out [change]. Android's word about the display comes at once and ahead of a
     * sleep's broadcast, but there is none when the display stays on, as when the person wakes the phone while a message
     * lights it. So the answer looks again.
     */
    private fun follow(layer: SurfaceControl, change: SurfaceControl.Transaction): () -> Unit {
        Looper.prepareMainLooper()
        // The one way to a context in a process that is no app's.
        val threads = Class.forName("android.app.ActivityThread")
        val thread = threads.getDeclaredConstructor().apply { isAccessible = true }.newInstance()
        val context = threads.getMethod("getSystemContext").invoke(thread) as Context
        val power = context.getSystemService(PowerManager::class.java)
        var shown: Boolean? = null
        val look = {
            synchronized(layer) {
                val awake = power.isInteractive
                if (awake != shown) change.setVisibility(layer, awake).apply()
                shown = awake
            }
        }
        val told = object : DisplayManager.DisplayListener {
            override fun onDisplayAdded(id: Int) = Unit
            override fun onDisplayRemoved(id: Int) = Unit
            override fun onDisplayChanged(id: Int) = look()
        }
        val events = DisplayManager.EVENT_TYPE_DISPLAY_CHANGED or DisplayManager.EVENT_TYPE_DISPLAY_STATE
        context.getSystemService(DisplayManager::class.java).registerDisplayListener(Runnable::run, events, told)
        look()
        return look
    }

    /** Android keeps what the person told Shizuku about the app. */
    private fun isAllowed(): Boolean {
        val packages = Class.forName("android.app.ActivityThread").getMethod("getPackageManager").invoke(null)
        val check = Class.forName("android.content.pm.IPackageManager").getMethod("checkPermission", String::class.java, String::class.java, Int::class.java)
        return check.invoke(packages, ShizukuProvider.PERMISSION, BuildConfig.APPLICATION_ID, 0) == PERMISSION_GRANTED
    }

    /** It ends without the shutdown hook, because the app asked for this. */
    private fun listen(socket: LocalSocket) = thread {
        try {
            socket.use { if (isOurs(it) && it.inputStream.read() != -1) Runtime.getRuntime().halt(0) }
        } catch (e: IOException) {
            // The one that asked is gone.
        }
    }

    /** The compositor fills a layer that has no pixels, or only solid ones, and then never runs its shader. */
    private fun clear(): HardwareBuffer {
        val usage = HardwareBuffer.USAGE_GPU_SAMPLED_IMAGE or HardwareBuffer.USAGE_COMPOSER_OVERLAY
        val reader = ImageReader.newInstance(SIDE, SIDE, PixelFormat.RGBA_8888, 1, usage)
        val canvas = reader.surface.lockCanvas(null)
        canvas.drawColor(Color.TRANSPARENT, PorterDuff.Mode.CLEAR)
        reader.surface.unlockCanvasAndPost(canvas)
        val end = SystemClock.elapsedRealtime() + 1000
        while (SystemClock.elapsedRealtime() < end) {
            reader.acquireLatestImage()?.let { return checkNotNull(it.hardwareBuffer) }
            SystemClock.sleep(1)
        }
        error("The empty picture did not arrive")
    }

    private fun postProcess(change: Class<*>) =
        change.getMethod("setPostProcess", SurfaceControl::class.java, IBinder::class.java, ByteArray::class.java, Int::class.java)

    /** Null where Android has the call but not the feature behind it. No two shaders may have one [name]. */
    private fun register(name: String): IBinder? =
        SurfaceControl::class.java.getMethod("registerShader", String::class.java, String::class.java).invoke(null, name, DARKROOM) as IBinder?

    /** Whether this phone's compositor takes the shader. The name of the call alone does not say so. */
    fun works(): Boolean = try {
        postProcess(SurfaceControl.Transaction::class.java)
        val shader = register("$NAME-test")
        if (shader != null) SurfaceControl::class.java.getMethod("unregisterShader", IBinder::class.java).invoke(null, shader)
        shader != null
    } catch (e: ReflectiveOperationException) {
        false
    }
}
