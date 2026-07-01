package com.remotepc.client

import android.os.Handler
import android.os.Looper
import android.util.Log
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress

object WolManager {
    private const val TAG = "WolManager"

    fun sendMagicPacket(
        macAddress: String,
        broadcastIp: String,
        serverIp: String? = null,
        port: Int = 9,
        callback: (Boolean, String?) -> Unit
    ) {
        val mainHandler = Handler(Looper.getMainLooper())
        
        Thread {
            try {
                val cleanMac = macAddress.replace(":", "").replace("-", "").trim()
                if (cleanMac.length != 12) {
                    throw IllegalArgumentException("Некорректный формат MAC-адреса. Должно быть 12 шестнадцатеричных символов.")
                }

                val macBytes = ByteArray(6)
                for (i in 0 until 6) {
                    macBytes[i] = cleanMac.substring(i * 2, i * 2 + 2).toInt(16).toByte()
                }

                val bytes = ByteArray(6 + 16 * macBytes.size)
                for (i in 0 until 6) {
                    bytes[i] = 0xff.toByte()
                }
                for (i in 1..16) {
                    System.arraycopy(macBytes, 0, bytes, i * 6, macBytes.size)
                }

                val destinations = mutableSetOf<String>()
                destinations.add(broadcastIp)
                destinations.add("255.255.255.255")
                if (!serverIp.isNullOrEmpty()) {
                    destinations.add(serverIp)
                }

                val socket = DatagramSocket()
                socket.broadcast = true
                for (dest in destinations) {
                    try {
                        val address = InetAddress.getByName(dest)
                        val packet = DatagramPacket(bytes, bytes.size, address, port)
                        socket.send(packet)
                        Log.d(TAG, "Magic Packet successfully sent to $dest:$port for MAC $macAddress")
                    } catch (e: Exception) {
                        Log.w(TAG, "Failed to send Magic Packet to $dest", e)
                    }
                }
                socket.close()

                mainHandler.post {
                    callback(true, null)
                }
            } catch (e: Exception) {
                Log.e(TAG, "Ошибка при отправке Magic Packet", e)
                mainHandler.post {
                    callback(false, e.localizedMessage ?: e.message)
                }
            }
        }.start()
    }
}
