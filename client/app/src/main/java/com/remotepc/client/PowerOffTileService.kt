package com.remotepc.client

import android.os.Handler
import android.os.Looper
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import android.widget.Toast
import android.util.Log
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
        Log.d("TileService", "PowerOffTileService onClick triggered")
        val settingsManager = SettingsManager(applicationContext)
        val ip = settingsManager.serverIp
        val port = settingsManager.serverPort
        Log.d("TileService", "Retrieved settings: ip='$ip', port=$port")

        if (ip.isEmpty()) {
            showToast("IP-адрес сервера не задан. Откройте приложение.")
            return
        }

        val tile = qsTile
        if (tile != null) {
            tile.state = Tile.STATE_ACTIVE
            tile.updateTile()
        }

        val url = "ws://$ip:$port"
        Log.d("TileService", "Connecting to WebSocket: $url")
        val request = Request.Builder().url(url).build()
        webSocket = okHttpClient.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: okhttp3.Response) {
                Log.d("TileService", "WebSocket connection opened successfully")
                val command = mapOf("type" to "power", "command" to "shutdown")
                val json = gson.toJson(command)
                Log.d("TileService", "Sending command: $json")
                webSocket.send(json)

                Handler(Looper.getMainLooper()).postDelayed({
                    Log.d("TileService", "Closing WebSocket connection")
                    webSocket.close(1000, "Shutdown sent")
                    cleanup(true, null)
                }, 500)
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: okhttp3.Response?) {
                Log.e("TileService", "WebSocket connection failed", t)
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
        Log.d("TileService", "Showing toast: $message")
        Handler(Looper.getMainLooper()).post {
            Toast.makeText(applicationContext, message, Toast.LENGTH_SHORT).show()
        }
    }
}
