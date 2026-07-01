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

                val address = InetAddress.getByName(broadcastIp)
                val socket = DatagramSocket()
                val packet = DatagramPacket(bytes, bytes.size, address, port)
                
                socket.send(packet)
                socket.close()

                Log.d(TAG, "Magic Packet успешно отправлен на $broadcastIp:$port для MAC $macAddress")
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
