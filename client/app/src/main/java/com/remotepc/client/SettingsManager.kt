package com.remotepc.client

import android.content.Context
import android.content.SharedPreferences

class SettingsManager(context: Context) {
    private val prefs: SharedPreferences = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    companion object {
        private const val PREFS_NAME = "RemotePCPrefs"
        private const val KEY_SERVER_IP = "server_ip"
        private const val KEY_SERVER_PORT = "server_port"
        private const val KEY_MAC_ADDRESS = "mac_address"
        private const val KEY_BROADCAST_IP = "broadcast_ip"
    }

    var serverIp: String
        get() = prefs.getString(KEY_SERVER_IP, "") ?: ""
        set(value) = prefs.edit().putString(KEY_SERVER_IP, value).apply()

    var serverPort: Int
        get() = prefs.getInt(KEY_SERVER_PORT, 8082)
        set(value) = prefs.edit().putInt(KEY_SERVER_PORT, value).apply()

    var macAddress: String
        get() = prefs.getString(KEY_MAC_ADDRESS, "") ?: ""
        set(value) = prefs.edit().putString(KEY_MAC_ADDRESS, value).apply()

    var broadcastIp: String
        get() = prefs.getString(KEY_BROADCAST_IP, "255.255.255.255") ?: "255.255.255.255"
        set(value) = prefs.edit().putString(KEY_BROADCAST_IP, value).apply()

    var sensitivity: Float
        get() = prefs.getFloat("sensitivity", 1.0f)
        set(value) = prefs.edit().putFloat("sensitivity", value).apply()

    var trackpadMode: Boolean
        get() = prefs.getBoolean("trackpad_mode", false)
        set(value) = prefs.edit().putBoolean("trackpad_mode", value).apply()
}
