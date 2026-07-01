package com.remotepc.client

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.Looper
import android.util.Log
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.Socket
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

object ServerDiscoverer {
    private const val TAG = "ServerDiscoverer"
    private const val PORT = 8082
    private const val TIMEOUT_MS = 150
    private const val SCAN_TIMEOUT_SEC = 6L

    fun discover(context: Context, callback: (String?) -> Unit) {
        val mainHandler = Handler(Looper.getMainLooper())
        val localIp = getLocalIpAddress()
        
        if (localIp == null) {
            Log.w(TAG, "Не удалось определить локальный IP-адрес")
            callback(null)
            return
        }

        Log.d(TAG, "Локальный IP-адрес устройства: $localIp")
        val parts = localIp.split(".")
        if (parts.size != 4) {
            Log.w(TAG, "Неверный формат IP-адреса: $localIp")
            callback(null)
            return
        }

        val prefix = "${parts[0]}.${parts[1]}.${parts[2]}."
        val activeScan = AtomicBoolean(true)
        val executor = Executors.newFixedThreadPool(40)

        // Запуск таймаута сканирования
        val timeoutExecutor = Executors.newSingleThreadScheduledExecutor()
        timeoutExecutor.schedule({
            if (activeScan.compareAndSet(true, false)) {
                Log.d(TAG, "Сканирование завершено по таймауту")
                executor.shutdownNow()
                mainHandler.post {
                    callback(null)
                }
            }
        }, SCAN_TIMEOUT_SEC, TimeUnit.SECONDS)

        for (i in 1..254) {
            val targetIp = prefix + i
            // Не пингуем сами себя
            if (targetIp == localIp) continue

            executor.execute {
                if (!activeScan.get()) return@execute
                var socket: Socket? = null
                try {
                    socket = Socket()
                    socket.connect(InetSocketAddress(targetIp, PORT), TIMEOUT_MS)
                    
                    // Если соединение успешно
                    if (activeScan.compareAndSet(true, false)) {
                        Log.d(TAG, "Сервер успешно обнаружен на IP: $targetIp")
                        executor.shutdownNow()
                        timeoutExecutor.shutdownNow()
                        mainHandler.post {
                            callback(targetIp)
                        }
                    }
                } catch (e: Exception) {
                    // Игнорируем ошибки подключения
                } finally {
                    try {
                        socket?.close()
                    } catch (ex: Exception) {
                        // Игнорируем
                    }
                }
            }
        }

        // Завершаем пул, когда задачи закончатся
        executor.shutdown()
        Thread {
            try {
                if (executor.awaitTermination(SCAN_TIMEOUT_SEC, TimeUnit.SECONDS)) {
                    if (activeScan.compareAndSet(true, false)) {
                        Log.d(TAG, "Сканирование завершено, сервер не найден")
                        timeoutExecutor.shutdownNow()
                        mainHandler.post {
                            callback(null)
                        }
                    }
                }
            } catch (e: InterruptedException) {
                Log.e(TAG, "Поток ожидания сканирования прерван", e)
            }
        }.start()
    }

    private fun getLocalIpAddress(): String? {
        try {
            val interfaces = NetworkInterface.getNetworkInterfaces()
            while (interfaces.hasMoreElements()) {
                val networkInterface = interfaces.nextElement()
                if (networkInterface.isLoopback || !networkInterface.isUp) continue
                val addresses = networkInterface.inetAddresses
                while (addresses.hasMoreElements()) {
                    val address = addresses.nextElement()
                    if (!address.isLoopbackAddress && address is java.net.Inet4Address) {
                        return address.hostAddress
                    }
                }
            }
        } catch (ex: Exception) {
            Log.e(TAG, "Ошибка при получении локального IP", ex)
        }
        return null
    }
}
