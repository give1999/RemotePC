package com.remotepc.client

import android.os.Handler
import android.os.Looper
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import android.widget.Toast

class WakePcTileService : TileService() {
    override fun onClick() {
        val settingsManager = SettingsManager(applicationContext)
        val mac = settingsManager.macAddress
        val broadcast = settingsManager.broadcastIp
        val serverIp = settingsManager.serverIp

        if (mac.isEmpty()) {
            showToast("MAC-адрес не задан. Откройте приложение.")
            return
        }

        val tile = qsTile
        if (tile != null) {
            tile.state = Tile.STATE_ACTIVE
            tile.updateTile()
        }

        // Send Magic Packet
        WolManager.sendMagicPacket(mac, broadcast, serverIp) { success, error ->
            Handler(Looper.getMainLooper()).post {
                if (tile != null) {
                    tile.state = Tile.STATE_INACTIVE
                    tile.updateTile()
                }
                if (success) {
                    showToast("Пакет включения (WOL) отправлен")
                } else {
                    showToast("Ошибка WOL: $error")
                }
            }
        }
    }

    private fun showToast(message: String) {
        Handler(Looper.getMainLooper()).post {
            Toast.makeText(applicationContext, message, Toast.LENGTH_SHORT).show()
        }
    }
}
