package me.vinspee.sanguine

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import org.json.JSONObject

/** The Quick Settings tile. A tap goes between True color and the look of the hour, or the last look without the schedule. */
class LookTile : TileService() {
    override fun onTileAdded() = setAdded(this, true)

    override fun onTileRemoved() = setAdded(this, false)

    override fun onStartListening() {
        Engine.tile = ::show
        Engine.ask(this, Core.WAKE)
    }

    override fun onStopListening() {
        Engine.tile = null
    }

    override fun onClick() = Engine.ask(this, Core.TAP) { order ->
        if (order.getString("act") == "open") {
            Engine.wanted = order.getInt("value")
            openApp()
        }
    }

    private fun show(order: JSONObject) {
        if (order.getString("act") != "rest") return
        val tile = qsTile ?: return
        tile.state = if (order.optBoolean("on")) Tile.STATE_ACTIVE else Tile.STATE_INACTIVE
        tile.subtitle = order.optString("name")
        tile.updateTile()
    }

    @Suppress("DEPRECATION", "StartActivityAndCollapseDeprecated")
    private fun openApp() {
        val intent = Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (Build.VERSION.SDK_INT >= 34) {
            startActivityAndCollapse(PendingIntent.getActivity(this, 0, intent, PendingIntent.FLAG_IMMUTABLE))
        } else {
            startActivityAndCollapse(intent)
        }
    }

    companion object {
        private fun store(context: Context) = context.getSharedPreferences("tile", Context.MODE_PRIVATE)

        fun isAdded(context: Context) = store(context).getBoolean("added", false)

        fun setAdded(context: Context, added: Boolean) = store(context).edit().putBoolean("added", added).apply()
    }
}
