package me.vinspee.sanguine

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** A restart, an update, or the end of a question whose process is gone. */
class Wake : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val pending = goAsync()
        Engine.ask(context, Core.WAKE) { pending.finish() }
    }
}
