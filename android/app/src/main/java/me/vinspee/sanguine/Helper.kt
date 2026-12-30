package me.vinspee.sanguine

import android.content.AttributionSource
import android.os.Build
import android.os.Bundle
import android.os.IBinder
import android.os.Process
import android.system.Os
import kotlin.system.exitProcess

/**
 * Where Sanguine's own code starts as Android's shell user. Shizuku runs [command] for it. Shizuku also has a starter
 * of its own for such code, but on the Android of several makers that one ends before the code runs
 * (https://github.com/RikkaApps/Shizuku/issues/2800).
 */
object Helper {
    const val SHELL = "shell"
    const val RED = "red"

    /** [apk] is the app's package, which has this class. [part] is also the end of the name of the process. */
    fun command(apk: String, part: String, vararg more: String) = arrayOf(
        "app_process", "-Djava.class.path=$apk", "/system/bin", "--nice-name=${BuildConfig.APPLICATION_ID}:$part", Helper::class.java.name, part, *more,
    )

    /** The app's package, in the shell user's processes. */
    val apk: String get() = System.getProperty("java.class.path")!!

    @JvmStatic
    fun main(args: Array<String>) {
        if (args[0] == RED) RedProcess.run(shizuku = args[1].toInt())
        give(ShellService(shizuku = Os.getppid()))
        // Shizuku holds the other end of this one, which closes when Shizuku stops.
        while (System.`in`.read() != -1) Unit
        exitProcess(0)
    }

    /** Android's own `content` command calls a provider in this way too, but it cannot pass an object. */
    private fun give(service: IBinder) {
        val authority = "${BuildConfig.APPLICATION_ID}.shizuku"
        val text = String::class.java
        val manager = Class.forName("android.app.ActivityManager").getMethod("getService").invoke(null)
        val calls = Class.forName("android.app.IActivityManager")
        val found = calls.getMethod("getContentProviderExternal", text, Int::class.java, IBinder::class.java, text).invoke(manager, authority, 0, null, authority)
        val provider = checkNotNull(found) { "The app is gone" }.javaClass.getField("provider").get(found)
        val extras = Bundle().apply { putBinder(SHELL, service) }
        val rest = listOf(authority, SHELL, null, extras)
        val caller = when {
            Build.VERSION.SDK_INT >= 31 -> listOf(AttributionSource.Builder(Process.myUid()).build())
            Build.VERSION.SDK_INT == 30 -> listOf(null, null)
            else -> listOf(null)
        }
        try {
            Class.forName("android.content.IContentProvider").methods.first { it.name == "call" && it.parameterCount == caller.size + rest.size }
                .invoke(provider, *(caller + rest).toTypedArray())
        } finally {
            // Or Android would keep the app's process for as long as this one runs.
            calls.getMethod("removeContentProviderExternal", text, IBinder::class.java).invoke(manager, authority, null)
        }
    }
}
