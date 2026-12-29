package me.vinspee.sanguine

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** A time of the schedule, a restart, an update, a new clock, or the end of a question whose process is gone. */
class Wake : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val pending = goAsync()
        val code = if (intent.action == TRUE_COLOR) Core.SHOW else Core.WAKE
        Engine.ask(context, code) { pending.finish() }
    }

    companion object {
        /** The button of the notification. True color is mode 0. */
        const val TRUE_COLOR = "me.vinspee.sanguine.TRUE_COLOR"
    }
}
