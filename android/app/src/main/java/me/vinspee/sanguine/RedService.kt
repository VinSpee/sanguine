package me.vinspee.sanguine

import android.annotation.TargetApi
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.PorterDuff
import android.hardware.HardwareBuffer
import android.media.ImageReader
import android.os.IBinder
import android.os.SystemClock
import android.view.SurfaceControl
import java.io.File
import kotlin.concurrent.thread
import kotlin.system.exitProcess

/**
 * Darkroom's red, over the whole screen. Shizuku runs this as Android's shell user, in a process of its own that
 * also outlives the app's. Android takes the layer and its shader away when the process ends, however it ends. So
 * there is nothing to turn on: the red is there just while this process runs.
 */
@TargetApi(37)
class RedService(private val context: Context) : IRed.Stub() {
    /** Android drops a shader when nobody holds this any more. */
    private val shader = checkNotNull(register(NAME)) { "Android does not run this shader" }

    private val layer = SurfaceControl.Builder().setName("$NAME-layer").setBufferSize(SIDE, SIDE).setFormat(PixelFormat.RGBA_8888).build()

    init {
        // Shizuku ends this process when it stops. The app's process may be gone by then, and the rest of
        // Darkroom, such as the dark theme, has to go back too.
        val wake = ProcessBuilder("content", "call", "--uri", "content://${BuildConfig.APPLICATION_ID}.shizuku", "--method", Shell.RED_ENDED)
            .redirectErrorStream(true).redirectOutput(File("/dev/null"))
        Runtime.getRuntime().addShutdownHook(Thread { wake.start() })
        val change = SurfaceControl.Transaction()
        change.javaClass.getMethod("setLayerStack", SurfaceControl::class.java, Int::class.java).invoke(change, layer, 0)
        postProcess(change.javaClass).invoke(change, layer, shader, null, SAMPLE_BEHIND)
        change.setLayer(layer, Int.MAX_VALUE).setBuffer(layer, clear()).setScale(layer, SCALE, SCALE).setVisibility(layer, true).apply()
        thread {
            while (installed()) SystemClock.sleep(LOOK_MILLIS)
            exitProcess(0)
        }
    }

    /**
     * Shizuku would end this process when the app is uninstalled, but it finds out by watching the app's folder, and
     * Android 17 does not tell the shell user about that folder. Asking takes under 10 ms of processor time in 10 seconds.
     */
    private fun installed() = try {
        context.packageManager.getPackageInfo(BuildConfig.APPLICATION_ID, 0)
        true
    } catch (e: PackageManager.NameNotFoundException) {
        false
    }

    /** Without the shutdown hook, because the app asked for this. */
    override fun destroy() = Runtime.getRuntime().halt(0)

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

    companion object {
        private const val NAME = "sanguine-darkroom"
        private const val LOOK_MILLIS = 2000L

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
}
