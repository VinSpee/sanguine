package me.vinspee.sanguine

import android.os.Handler
import android.os.Looper
import android.util.Log
import java.io.BufferedReader
import java.io.File

/** The one root shell of this process. A root manager may show a message each time an app opens one. */
object Root {
    private const val END = "sanguine: end"

    /** The manager's own question waits for the person, and an answer may never come. */
    private const val ANSWER_MILLIS = 30_000L

    private val main = Handler(Looper.getMainLooper())
    private var shell: Process? = null
    private var said: BufferedReader? = null

    val there get() = System.getenv("PATH").orEmpty().split(":").any { File(it, "su").exists() }

    /** Asks the person for root if nobody has yet. After a no, the next call asks again. */
    fun open(): Boolean = try {
        check(run("id -u") == "0") { "This is not root" }
        true
    } catch (e: Exception) {
        Log.w("Sanguine", "There is no root", e)
        close()
        false
    }

    /** Hands a color table to Android's compositor. `service` ends well even when the compositor says no. */
    fun send(line: String) {
        val answer = run(line)
        check(answer.startsWith("Result: Parcel(") && "Error" !in answer) { answer }
    }

    private fun run(line: String): String {
        val open = shell?.takeIf { it.isAlive } ?: start()
        val stop = Runnable { open.destroy() }
        main.postDelayed(stop, ANSWER_MILLIS)
        try {
            open.outputStream.write("$line; echo '$END'\n".toByteArray())
            open.outputStream.flush()
            val answer = mutableListOf<String>()
            while (true) {
                val next = checkNotNull(said?.readLine()) { "The root shell ended: $answer" }
                if (next == END) return answer.joinToString("\n")
                answer += next
            }
        } catch (e: Exception) {
            close()
            throw e
        } finally {
            main.removeCallbacks(stop)
        }
    }

    private fun close() {
        shell?.destroy()
        shell = null
    }

    private fun start(): Process {
        val new = ProcessBuilder("su").redirectErrorStream(true).start()
        shell = new
        said = new.inputStream.bufferedReader()
        return new
    }
}
