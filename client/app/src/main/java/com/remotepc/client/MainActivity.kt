package com.remotepc.client

import android.annotation.SuppressLint
import android.content.Context
import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.util.Log
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ImageView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.tabs.TabLayout
import com.google.android.material.textfield.TextInputEditText
import com.google.gson.Gson
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import android.graphics.BitmapFactory
import java.net.InetSocketAddress
import java.net.Socket

class MainActivity : AppCompatActivity() {

    private lateinit var settingsManager: SettingsManager
    private val okHttpClient = OkHttpClient()
    private val gson = Gson()
    private var webSocket: WebSocket? = null

    private lateinit var ivScreenStream: ImageView
    private lateinit var cbRightClick: CheckBox
    private lateinit var cbDragMode: CheckBox

    private fun sendCommand(command: Any) {
        val json = gson.toJson(command)
        webSocket?.send(json)
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        settingsManager = SettingsManager(this)

        ivScreenStream = findViewById(R.id.iv_screen_stream)
        cbRightClick = findViewById(R.id.cb_right_click)
        cbDragMode = findViewById(R.id.cb_drag_mode)

        // Элементы вкладок и контейнеров
        val tabLayout = findViewById<TabLayout>(R.id.tabLayout)
        val layoutWol = findViewById<View>(R.id.layout_wol)
        val layoutConnection = findViewById<View>(R.id.layout_connection)
        val layoutControl = findViewById<View>(R.id.layout_control)
        val layoutPower = findViewById<View>(R.id.layout_power)

        // Переключение вкладок
        tabLayout.addOnTabSelectedListener(object : TabLayout.OnTabSelectedListener {
            override fun onTabSelected(tab: TabLayout.Tab?) {
                layoutWol.visibility = View.GONE
                layoutConnection.visibility = View.GONE
                layoutControl.visibility = View.GONE
                layoutPower.visibility = View.GONE

                when (tab?.position) {
                    0 -> layoutWol.visibility = View.VISIBLE
                    1 -> layoutConnection.visibility = View.VISIBLE
                    2 -> layoutControl.visibility = View.VISIBLE
                    3 -> layoutPower.visibility = View.VISIBLE
                }
            }
            override fun onTabUnselected(tab: TabLayout.Tab?) {}
            override fun onTabReselected(tab: TabLayout.Tab?) {}
        })

        // --- Вкладка 1: Wake-on-LAN ---
        val etMacAddress = findViewById<TextInputEditText>(R.id.et_mac_address)
        val etBroadcastIp = findViewById<TextInputEditText>(R.id.et_broadcast_ip)
        val btnWakePc = findViewById<Button>(R.id.btn_wake_pc)

        // Загрузка сохраненных настроек WOL
        etMacAddress.setText(settingsManager.macAddress)
        etBroadcastIp.setText(settingsManager.broadcastIp)

        btnWakePc.setOnClickListener {
            val mac = etMacAddress.text.toString().trim()
            val broadcastIp = etBroadcastIp.text.toString().trim()

            if (mac.isEmpty() || broadcastIp.isEmpty()) {
                Toast.makeText(this, "Заполните MAC-адрес и Broadcast IP", Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }

            settingsManager.macAddress = mac
            settingsManager.broadcastIp = broadcastIp

            WolManager.sendMagicPacket(mac, broadcastIp) { success, error ->
                if (success) {
                    Toast.makeText(this, "Magic Packet успешно отправлен", Toast.LENGTH_SHORT).show()
                } else {
                    Toast.makeText(this, "Ошибка отправки: $error", Toast.LENGTH_LONG).show()
                }
            }
        }

        // --- Вкладка 2: Подключение ---
        val etServerIp = findViewById<TextInputEditText>(R.id.et_server_ip)
        val etServerPort = findViewById<TextInputEditText>(R.id.et_server_port)
        val btnConnect = findViewById<Button>(R.id.btn_connect)
        val btnAutoDiscover = findViewById<Button>(R.id.btn_auto_discover)
        val tvConnectionStatus = findViewById<TextView>(R.id.tv_connection_status)

        // Загрузка сохраненных настроек сервера
        etServerIp.setText(settingsManager.serverIp)
        etServerPort.setText(settingsManager.serverPort.toString())

        btnConnect.setOnClickListener {
            val ip = etServerIp.text.toString().trim()
            val portStr = etServerPort.text.toString().trim()

            if (ip.isEmpty() || portStr.isEmpty()) {
                Toast.makeText(this, "Заполните IP-адрес и Порт", Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }

            val port = portStr.toIntOrNull() ?: 8082
            settingsManager.serverIp = ip
            settingsManager.serverPort = port

            tvConnectionStatus.text = "Статус: Подключение..."

            webSocket?.close(1000, "Новое подключение")
            webSocket = null

            val request = Request.Builder().url("ws://$ip:$port").build()
            webSocket = okHttpClient.newWebSocket(request, object : WebSocketListener() {
                override fun onOpen(webSocket: WebSocket, response: okhttp3.Response) {
                    runOnUiThread {
                        tvConnectionStatus.text = "Статус: Подключен"
                        Toast.makeText(this@MainActivity, "Подключение установлено", Toast.LENGTH_SHORT).show()
                    }
                }

                override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
                    val byteArray = bytes.toByteArray()
                    val bitmap = BitmapFactory.decodeByteArray(byteArray, 0, byteArray.size)
                    if (bitmap != null) {
                        runOnUiThread {
                            ivScreenStream.setImageBitmap(bitmap)
                        }
                    }
                }

                override fun onFailure(webSocket: WebSocket, t: Throwable, response: okhttp3.Response?) {
                    runOnUiThread {
                        tvConnectionStatus.text = "Статус: Ошибка подключения"
                        Toast.makeText(this@MainActivity, "Ошибка: ${t.localizedMessage}", Toast.LENGTH_LONG).show()
                    }
                }

                override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                    runOnUiThread {
                        tvConnectionStatus.text = "Статус: Отключен"
                    }
                }
            })
        }

        btnAutoDiscover.setOnClickListener {
            tvConnectionStatus.text = "Статус: Автопоиск сервера..."
            btnAutoDiscover.isEnabled = false

            ServerDiscoverer.discover(this) { foundIp ->
                btnAutoDiscover.isEnabled = true
                if (foundIp != null) {
                    etServerIp.setText(foundIp)
                    settingsManager.serverIp = foundIp
                    tvConnectionStatus.text = "Статус: Сервер найден ($foundIp). Подключение..."
                    btnConnect.performClick()
                } else {
                    tvConnectionStatus.text = "Статус: Сервер не найден"
                    Toast.makeText(this, "Сервер не найден в локальной сети", Toast.LENGTH_LONG).show()
                }
            }
        }

        // --- Вкладка 3: Управление ---
        val btnKeyboard = findViewById<Button>(R.id.btn_keyboard)
        val hiddenEditText = findViewById<EditText>(R.id.hidden_edit_text)

        var touchStartX = 0f
        var touchStartY = 0f
        var touchStartTime = 0L

        ivScreenStream.setOnTouchListener { view, event ->
            val x = event.x
            val y = event.y
            val width = view.width
            val height = view.height

            val relX = if (width > 0) x / view.width else 0f
            val relY = if (height > 0) y / view.height else 0f

            val normX = relX.coerceIn(0f, 1f)
            val normY = relY.coerceIn(0f, 1f)

            if (cbDragMode.isChecked) {
                when (event.action) {
                    MotionEvent.ACTION_DOWN -> {
                        sendCommand(mapOf(
                            "type" to "mouse_drag",
                            "x" to normX,
                            "y" to normY,
                            "action" to "start"
                        ))
                    }
                    MotionEvent.ACTION_MOVE -> {
                        sendCommand(mapOf(
                            "type" to "mouse_drag",
                            "x" to normX,
                            "y" to normY,
                            "action" to "move"
                        ))
                    }
                    MotionEvent.ACTION_UP -> {
                        sendCommand(mapOf(
                            "type" to "mouse_drag",
                            "x" to normX,
                            "y" to normY,
                            "action" to "end"
                        ))
                    }
                }
            } else {
                when (event.action) {
                    MotionEvent.ACTION_DOWN -> {
                        touchStartX = normX
                        touchStartY = normY
                        touchStartTime = System.currentTimeMillis()
                        sendCommand(mapOf(
                            "type" to "mouse_move",
                            "x" to normX,
                            "y" to normY
                        ))
                    }
                    MotionEvent.ACTION_MOVE -> {
                        sendCommand(mapOf(
                            "type" to "mouse_move",
                            "x" to normX,
                            "y" to normY
                        ))
                    }
                    MotionEvent.ACTION_UP -> {
                        val duration = System.currentTimeMillis() - touchStartTime
                        val dx = normX - touchStartX
                        val dy = normY - touchStartY
                        val dist = Math.hypot(dx.toDouble(), dy.toDouble())
                        if (dist < 0.02 && duration < 300) {
                            if (cbRightClick.isChecked) {
                                sendCommand(mapOf(
                                    "type" to "mouse_click",
                                    "button" to "right",
                                    "action" to "click"
                                ))
                                cbRightClick.isChecked = false
                            } else {
                                sendCommand(mapOf(
                                    "type" to "mouse_click",
                                    "button" to "left",
                                    "action" to "click"
                                ))
                            }
                        }
                    }
                }
            }
            true
        }

        btnKeyboard.setOnClickListener {
            hiddenEditText.requestFocus()
            val imm = getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager
            imm.showSoftInput(hiddenEditText, InputMethodManager.SHOW_IMPLICIT)
        }

        hiddenEditText.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {
                if (count > 0) {
                    val newChar = s?.subSequence(start, start + count).toString()
                    sendCommand(mapOf("type" to "key_press", "key" to newChar))
                }
            }
            override fun afterTextChanged(s: Editable?) {
                if (s != null && s.isNotEmpty()) {
                    hiddenEditText.text.clear()
                }
            }
        })

        hiddenEditText.setOnKeyListener { _, keyCode, event ->
            if (event.action == KeyEvent.ACTION_DOWN) {
                when (keyCode) {
                    KeyEvent.KEYCODE_DEL -> {
                        sendCommand(mapOf("type" to "key_press", "key" to "backspace"))
                        return@setOnKeyListener true
                    }
                    KeyEvent.KEYCODE_ENTER -> {
                        sendCommand(mapOf("type" to "key_press", "key" to "enter"))
                        return@setOnKeyListener true
                    }
                }
            }
            false
        }

        // --- Вкладка 4: Питание ---
        val btnPowerOff = findViewById<Button>(R.id.btn_power_off)
        val btnReboot = findViewById<Button>(R.id.btn_reboot)
        val btnSleep = findViewById<Button>(R.id.btn_sleep)
        val btnLock = findViewById<Button>(R.id.btn_lock)

        btnPowerOff.setOnClickListener {
            sendCommand(mapOf("type" to "power", "command" to "shutdown"))
        }

        btnReboot.setOnClickListener {
            sendCommand(mapOf("type" to "power", "command" to "reboot"))
        }

        btnSleep.setOnClickListener {
            sendCommand(mapOf("type" to "power", "command" to "sleep"))
        }

        btnLock.setOnClickListener {
            sendCommand(mapOf("type" to "power", "command" to "lock"))
        }
    }
}
