package com.remotepc.client

import android.os.Handler
import android.os.Looper
import android.util.Log
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.NetworkInterface

object WolManager {
    private const val TAG = "WolManager"

    fun sendMagicPacket(
        macAddress: String,
        broadcastIp: String,
        serverIp: String? = null,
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
                if (broadcastIp.isNotEmpty()) {
                    destinations.add(broadcastIp)
                }
                destinations.add("255.255.255.255")
                if (!serverIp.isNullOrEmpty()) {
                    destinations.add(serverIp)
                }

                // Autodetect all active interface broadcast addresses
                try {
                    val interfaces = NetworkInterface.getNetworkInterfaces()
                    while (interfaces.hasMoreElements()) {
                        val networkInterface = interfaces.nextElement()
                        if (networkInterface.isLoopback || !networkInterface.isUp) {
                            continue
                        }
                        for (interfaceAddress in networkInterface.interfaceAddresses) {
                            val broadcast = interfaceAddress.broadcast
                            if (broadcast != null) {
                                val addrStr = broadcast.hostAddress
                                if (!addrStr.isNullOrEmpty()) {
                                    destinations.add(addrStr)
                                }
                            }
                        }
                    }
                } catch (e: Exception) {
                    Log.w(TAG, "Failed to get network interface broadcasts", e)
                }

                val ports = listOf(7, 9)
                val socket = DatagramSocket()
                socket.broadcast = true
                
                for (dest in destinations) {
                    for (port in ports) {
                        try {
                            val address = InetAddress.getByName(dest)
                            val packet = DatagramPacket(bytes, bytes.size, address, port)
                            socket.send(packet)
                            Log.d(TAG, "Magic Packet sent to $dest:$port for MAC $macAddress")
                        } catch (e: Exception) {
                            Log.w(TAG, "Failed to send to $dest:$port", e)
                        }
                    }
                }
                socket.close()

                mainHandler.post {
                    callback(true, null)
                }
            } catch (e: Exception) {
                Log.e(TAG, "Ошибка отправки Magic Packet", e)
                mainHandler.post {
                    callback(false, e.localizedMessage ?: e.message)
                }
            }
        }.start()
    }
}
