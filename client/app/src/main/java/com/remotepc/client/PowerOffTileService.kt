package com.remotepc.client

import android.os.Handler
import android.os.Looper
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import android.widget.Toast
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import com.google.gson.Gson

class PowerOffTileService : TileService() {
    private val okHttpClient = OkHttpClient()
    private val gson = Gson()
    private var webSocket: WebSocket? = null

    override fun onClick() {
        val settingsManager = SettingsManager(applicationContext)
        val ip = settingsManager.serverIp
        val port = settingsManager.serverPort

        if (ip.isEmpty()) {
            showToast("IP-адрес сервера не задан. Откройте приложение.")
            return
        }

        val tile = qsTile
        if (tile != null) {
            tile.state = Tile.STATE_ACTIVE
            tile.updateTile()
        }

        val request = Request.Builder().url("ws://$ip:$port").build()
        webSocket = okHttpClient.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: okhttp3.Response) {
                val command = mapOf("type" to "power", "command" to "shutdown")
                val json = gson.toJson(command)
                webSocket.send(json)

                Handler(Looper.getMainLooper()).postDelayed({
                    webSocket.close(1000, "Shutdown sent")
                    cleanup(true, null)
                }, 500)
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: okhttp3.Response?) {
                cleanup(false, t.localizedMessage ?: t.message)
            }

            private fun cleanup(success: Boolean, error: String?) {
                Handler(Looper.getMainLooper()).post {
                    if (tile != null) {
                        tile.state = Tile.STATE_INACTIVE
                        tile.updateTile()
                    }
                    if (success) {
                        showToast("Команда выключения отправлена на ПК")
                    } else {
                        showToast("Ошибка подключения: $error")
                    }
                }
            }
        })
    }

    private fun showToast(message: String) {
        Handler(Looper.getMainLooper()).post {
            Toast.makeText(applicationContext, message, Toast.LENGTH_SHORT).show()
        }
    }
}
