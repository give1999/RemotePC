package com.remotepc.client

import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.util.Log
import android.graphics.BitmapFactory
import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ImageButton
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import android.widget.Spinner
import android.widget.ArrayAdapter
import android.widget.AdapterView
import org.json.JSONObject
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.tabs.TabLayout
import com.google.android.material.textfield.TextInputEditText
import com.google.gson.Gson
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString

class MainActivity : AppCompatActivity() {

    private lateinit var settingsManager: SettingsManager
    private val okHttpClient = OkHttpClient()
    private val gson = Gson()
    private var webSocket: WebSocket? = null

    private lateinit var ivScreenStream: ZoomableImageView
    private lateinit var cbRightClick: CheckBox
    private lateinit var cbDragMode: CheckBox
    private lateinit var cbTrackpadMode: CheckBox

    private lateinit var cbRightClickSidebar: CheckBox
    private lateinit var cbDragModeSidebar: CheckBox
    private lateinit var cbTrackpadModeSidebar: CheckBox
    private lateinit var sbSensitivity: SeekBar
    private lateinit var tvSensitivityLabel: TextView
    private lateinit var spWindowsScale: Spinner
    private lateinit var spWindowsScaleSidebar: Spinner

    private var sensitivity: Float = 1.0f
    private var virtualX: Float = 0.5f
    private var virtualY: Float = 0.5f

    private var isConnected = false
    private var isConnecting = false
    private var isManuallyDisconnected = false
    private lateinit var tvConnectionStatus: TextView
    private lateinit var tabLayout: TabLayout
    private lateinit var btnConnect: Button

    private val autoConnectHandler = android.os.Handler(android.os.Looper.getMainLooper())
    private val autoConnectRunnable = object : Runnable {
        override fun run() {
            if (!isConnected && !isConnecting && !isManuallyDisconnected) {
                val ip = settingsManager.serverIp
                val port = settingsManager.serverPort
                if (ip.isNotEmpty()) {
                    android.util.Log.i("MainActivity", "Auto-connecting to $ip:$port...")
                    connectToServer(ip, port)
                }
            }
            autoConnectHandler.postDelayed(this, 3000)
        }
    }

    private fun sendCommand(command: Any) {
        val json = gson.toJson(command)
        webSocket?.send(json)
    }

    override fun onResume() {
        super.onResume()
        autoConnectHandler.post(autoConnectRunnable)
    }

    override fun onPause() {
        super.onPause()
        autoConnectHandler.removeCallbacks(autoConnectRunnable)
    }

    private fun disconnectFromServer() {
        isManuallyDisconnected = true
        webSocket?.close(1000, "User disconnected")
        webSocket = null
        runOnUiThread {
            isConnected = false
            isConnecting = false
            tvConnectionStatus.text = "Статус: Не подключен"
            tvConnectionStatus.setTextColor(android.graphics.Color.RED)
            btnConnect.text = "ПОДКЛЮЧИТЬСЯ"
        }
    }

    private fun connectToServer(ip: String, port: Int) {
        if (isConnected) return
        isConnecting = true
        
        runOnUiThread {
            tvConnectionStatus.text = "Статус: Подключение..."
            tvConnectionStatus.setTextColor(android.graphics.Color.YELLOW)
        }

        webSocket?.close(1000, "Новое подключение")
        webSocket = null

        val request = Request.Builder().url("ws://$ip:$port").build()
        webSocket = okHttpClient.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: okhttp3.Response) {
                runOnUiThread {
                    isConnected = true
                    isConnecting = false
                    isManuallyDisconnected = false
                    tvConnectionStatus.text = "Статус: Подключен"
                    tvConnectionStatus.setTextColor(android.graphics.Color.GREEN)
                    btnConnect.text = "ОТКЛЮЧИТЬСЯ"
                    Toast.makeText(this@MainActivity, "Подключение установлено", Toast.LENGTH_SHORT).show()
                    tabLayout.getTabAt(0)?.select()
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

            override fun onMessage(webSocket: WebSocket, text: String) {
                runOnUiThread {
                    try {
                        val json = org.json.JSONObject(text)
                        if (json.optString("type") == "config") {
                            val mac = json.optString("mac")
                            val broadcast = json.optString("broadcast")
                            if (mac.isNotEmpty()) {
                                settingsManager.macAddress = mac
                                findViewById<TextInputEditText>(R.id.et_mac_address)?.setText(mac)
                            }
                            if (broadcast.isNotEmpty()) {
                                settingsManager.broadcastIp = broadcast
                                findViewById<TextInputEditText>(R.id.et_broadcast_ip)?.setText(broadcast)
                            }
                        }
                    } catch (e: Exception) {
                        android.util.Log.e("MainActivity", "Failed to parse config packet: $text", e)
                    }
                }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: okhttp3.Response?) {
                runOnUiThread {
                    isConnected = false
                    isConnecting = false
                    tvConnectionStatus.text = "Статус: Не подключен"
                    tvConnectionStatus.setTextColor(android.graphics.Color.RED)
                    btnConnect.text = "ПОДКЛЮЧИТЬСЯ"
                }
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                runOnUiThread {
                    isConnected = false
                    isConnecting = false
                    tvConnectionStatus.text = "Статус: Подключение закрыто"
                    tvConnectionStatus.setTextColor(android.graphics.Color.RED)
                    btnConnect.text = "ПОДКЛЮЧИТЬСЯ"
                }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                runOnUiThread {
                    isConnected = false
                    isConnecting = false
                    tvConnectionStatus.text = "Статус: Не подключен"
                    tvConnectionStatus.setTextColor(android.graphics.Color.RED)
                    btnConnect.text = "ПОДКЛЮЧИТЬСЯ"
                }
            }
        })
    }

    @SuppressLint("ClickableViewAccessibility", "DefaultLocale")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
        setContentView(R.layout.activity_main)

        settingsManager = SettingsManager(this)

        ivScreenStream = findViewById(R.id.iv_screen_stream)

        // Programmatic self-verification of zoom matrix logic
        val verificationResult = ivScreenStream.verifyZoomLogic(1920, 1080)
        Log.i("MainActivity", "ZOOM VERIFICATION: $verificationResult")

        cbRightClick = findViewById(R.id.cb_right_click)
        cbDragMode = findViewById(R.id.cb_drag_mode)
        cbTrackpadMode = findViewById(R.id.cb_trackpad_mode)

        cbRightClickSidebar = findViewById(R.id.cb_right_click_sidebar)
        cbDragModeSidebar = findViewById(R.id.cb_drag_mode_sidebar)
        cbTrackpadModeSidebar = findViewById(R.id.cb_trackpad_mode_sidebar)
        sbSensitivity = findViewById(R.id.sb_sensitivity)
        tvSensitivityLabel = findViewById(R.id.tv_sensitivity_label)

        spWindowsScale = findViewById(R.id.sp_windows_scale)
        spWindowsScaleSidebar = findViewById(R.id.sp_windows_scale_sidebar)

        val scaleOptions = arrayOf("100%", "125%", "150%", "175%", "200%")
        val scaleAdapter = ArrayAdapter(this, android.R.layout.simple_spinner_item, scaleOptions)
        scaleAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        spWindowsScale.adapter = scaleAdapter
        spWindowsScaleSidebar.adapter = scaleAdapter

        var isUpdatingSpinner = false
        val spinnerListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                if (isUpdatingSpinner) return
                isUpdatingSpinner = true

                if (parent?.id == R.id.sp_windows_scale) {
                    spWindowsScaleSidebar.setSelection(position)
                } else {
                    spWindowsScale.setSelection(position)
                }

                val scaleStr = scaleOptions[position].replace("%", "")
                val scaleVal = scaleStr.toIntOrNull() ?: 100
                sendCommand(ScaleCommand(scale = scaleVal))

                isUpdatingSpinner = false
            }
            override fun onNothingSelected(parent: AdapterView<*>?) {}
        }
        spWindowsScale.onItemSelectedListener = spinnerListener
        spWindowsScaleSidebar.onItemSelectedListener = spinnerListener

        // Элементы вкладок и контейнеров
        tabLayout = findViewById<TabLayout>(R.id.tabLayout)
        val layoutConnection = findViewById<View>(R.id.layout_connection)
        val layoutControl = findViewById<View>(R.id.layout_control)
        val layoutPower = findViewById<View>(R.id.layout_power)

        // Переключение вкладок
        tabLayout.addOnTabSelectedListener(object : TabLayout.OnTabSelectedListener {
            override fun onTabSelected(tab: TabLayout.Tab?) {
                layoutConnection.visibility = View.GONE
                layoutControl.visibility = View.GONE
                layoutPower.visibility = View.GONE

                when (tab?.position) {
                    0 -> layoutControl.visibility = View.VISIBLE
                    1 -> layoutPower.visibility = View.VISIBLE
                    2 -> layoutConnection.visibility = View.VISIBLE
                }
            }
            override fun onTabUnselected(tab: TabLayout.Tab?) {}
            override fun onTabReselected(tab: TabLayout.Tab?) {}
        })

        // --- Вкладка: Настройки ---
        val etServerIp = findViewById<TextInputEditText>(R.id.et_server_ip)
        val etServerPort = findViewById<TextInputEditText>(R.id.et_server_port)
        val etMacAddress = findViewById<TextInputEditText>(R.id.et_mac_address)
        val etBroadcastIp = findViewById<TextInputEditText>(R.id.et_broadcast_ip)
        btnConnect = findViewById<Button>(R.id.btn_connect)
        tvConnectionStatus = findViewById<TextView>(R.id.tv_connection_status)

        // Загрузка сохраненных настроек
        etServerIp.setText(settingsManager.serverIp)
        etServerPort.setText(settingsManager.serverPort.toString())
        etMacAddress.setText(settingsManager.macAddress)
        etBroadcastIp.setText(settingsManager.broadcastIp)

        // Автосохранение при вводе
        etServerIp.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                settingsManager.serverIp = s.toString().trim()
            }
        })
        etServerPort.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                val portVal = s.toString().trim().toIntOrNull() ?: 8082
                settingsManager.serverPort = portVal
            }
        })
        etMacAddress.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                settingsManager.macAddress = s.toString().trim()
            }
        })
        etBroadcastIp.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
            override fun afterTextChanged(s: Editable?) {
                settingsManager.broadcastIp = s.toString().trim()
            }
        })

        btnConnect.setOnClickListener {
            if (isConnected) {
                disconnectFromServer()
            } else {
                val ip = etServerIp.text.toString().trim()
                val portStr = etServerPort.text.toString().trim()

                if (ip.isEmpty() || portStr.isEmpty()) {
                    Toast.makeText(this, "Заполните IP-адрес и Порт", Toast.LENGTH_SHORT).show()
                    return@setOnClickListener
                }

                val port = portStr.toIntOrNull() ?: 8082
                settingsManager.serverIp = ip
                settingsManager.serverPort = port

                isManuallyDisconnected = false
                connectToServer(ip, port)
            }
        }

        // --- Вкладка 3: Управление ---
        val btnKeyboard = findViewById<Button>(R.id.btn_keyboard)
        val btnKeyboardSidebar = findViewById<Button>(R.id.btn_keyboard_sidebar)
        val hiddenEditText = findViewById<EditText>(R.id.hidden_edit_text)

        val btnRotatePortrait = findViewById<Button>(R.id.btn_rotate_portrait)
        val btnRotateSidebar = findViewById<Button>(R.id.btn_rotate_sidebar)
        val btnMenuFloating = findViewById<ImageButton>(R.id.btn_menu_floating)
        val btnCloseSidebar = findViewById<Button>(R.id.btn_close_sidebar)
        val btnResetZoom = findViewById<Button>(R.id.btn_reset_zoom)
        val layoutSidebar = findViewById<View>(R.id.layout_sidebar)

        // Синхронизация чекбоксов и загрузка настроек
        cbTrackpadMode.isChecked = settingsManager.trackpadMode
        cbTrackpadModeSidebar.isChecked = settingsManager.trackpadMode

        cbRightClick.setOnCheckedChangeListener { _, isChecked ->
            if (cbRightClickSidebar.isChecked != isChecked) cbRightClickSidebar.isChecked = isChecked
        }
        cbRightClickSidebar.setOnCheckedChangeListener { _, isChecked ->
            if (cbRightClick.isChecked != isChecked) cbRightClick.isChecked = isChecked
        }

        cbDragMode.setOnCheckedChangeListener { _, isChecked ->
            if (cbDragModeSidebar.isChecked != isChecked) cbDragModeSidebar.isChecked = isChecked
        }
        cbDragModeSidebar.setOnCheckedChangeListener { _, isChecked ->
            if (cbDragMode.isChecked != isChecked) cbDragMode.isChecked = isChecked
        }

        cbTrackpadMode.setOnCheckedChangeListener { _, isChecked ->
            if (cbTrackpadModeSidebar.isChecked != isChecked) cbTrackpadModeSidebar.isChecked = isChecked
            settingsManager.trackpadMode = isChecked
        }
        cbTrackpadModeSidebar.setOnCheckedChangeListener { _, isChecked ->
            if (cbTrackpadMode.isChecked != isChecked) cbTrackpadMode.isChecked = isChecked
            settingsManager.trackpadMode = isChecked
        }

        // Настройка чувствительности
        sbSensitivity.max = 29
        val initialProgress = ((settingsManager.sensitivity / 0.1f) - 1f).toInt().coerceIn(0, 29)
        sbSensitivity.progress = initialProgress
        sensitivity = (initialProgress + 1) * 0.1f
        tvSensitivityLabel.text = String.format("Чувствительность: %.1fx", sensitivity)

        sbSensitivity.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(seekBar: SeekBar?, progress: Int, fromUser: Boolean) {
                sensitivity = (progress + 1) * 0.1f
                tvSensitivityLabel.text = String.format("Чувствительность: %.1fx", sensitivity)
                settingsManager.sensitivity = sensitivity
            }
            override fun onStartTrackingTouch(seekBar: SeekBar?) {}
            override fun onStopTrackingTouch(seekBar: SeekBar?) {}
        })

        // Кнопки переключения ориентации
        btnRotatePortrait.setOnClickListener {
            requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
        }
        btnRotateSidebar.setOnClickListener {
            requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
        }

        // Кнопки управления боковым меню
        btnMenuFloating.setOnClickListener {
            layoutSidebar.visibility = View.VISIBLE
        }
        btnCloseSidebar.setOnClickListener {
            layoutSidebar.visibility = View.GONE
        }
        btnResetZoom.setOnClickListener {
            ivScreenStream.resetZoom()
            Toast.makeText(this, "Масштаб сброшен", Toast.LENGTH_SHORT).show()
        }

        // Координаты для жестов
        var touchStartX = 0f
        var touchStartY = 0f
        var lastTouchTime = 0L
        var hasMovedSignificant = false

        ivScreenStream.onSingleTapOrDragListener = View.OnTouchListener { view, event ->
            val x = event.x
            val y = event.y

            val drawable = ivScreenStream.drawable
            val imgWidth = drawable?.intrinsicWidth ?: view.width
            val imgHeight = drawable?.intrinsicHeight ?: view.height

            val relX = if (imgWidth > 0) x / imgWidth else 0f
            val relY = if (imgHeight > 0) y / imgHeight else 0f

            val normX = relX.coerceIn(0f, 1f)
            val normY = relY.coerceIn(0f, 1f)

            val isRightClick = cbRightClick.isChecked
            val isDragMode = cbDragMode.isChecked
            val isTrackpad = cbTrackpadMode.isChecked

            if (isTrackpad) {
                // Режим трекпада (относительное движение на стороне клиента)
                when (event.action) {
                    MotionEvent.ACTION_DOWN -> {
                        touchStartX = event.x
                        touchStartY = event.y
                        lastTouchTime = System.currentTimeMillis()
                        hasMovedSignificant = false
                        if (isDragMode) {
                            sendCommand(mapOf(
                                "type" to "mouse_drag",
                                "x" to virtualX,
                                "y" to virtualY,
                                "action" to "start"
                            ))
                        }
                    }
                    MotionEvent.ACTION_MOVE -> {
                        val dx = (event.x - touchStartX) / imgWidth
                        val dy = (event.y - touchStartY) / imgHeight

                        if (Math.hypot(dx.toDouble(), dy.toDouble()) > 0.002) {
                            hasMovedSignificant = true
                        }

                        virtualX = (virtualX + dx * sensitivity).coerceIn(0f, 1f)
                        virtualY = (virtualY + dy * sensitivity).coerceIn(0f, 1f)

                        touchStartX = event.x
                        touchStartY = event.y

                        if (isDragMode) {
                            sendCommand(mapOf(
                                "type" to "mouse_drag",
                                "x" to virtualX,
                                "y" to virtualY,
                                "action" to "move"
                            ))
                        } else {
                            sendCommand(mapOf(
                                "type" to "mouse_move",
                                "x" to virtualX,
                                "y" to virtualY
                            ))
                        }
                    }
                    MotionEvent.ACTION_UP -> {
                        val duration = System.currentTimeMillis() - lastTouchTime
                        if (!hasMovedSignificant && duration < 300) {
                            if (isRightClick) {
                                sendCommand(mapOf(
                                    "type" to "mouse_click",
                                    "button" to "right",
                                    "action" to "click"
                                ))
                                runOnUiThread { cbRightClick.isChecked = false }
                            } else {
                                sendCommand(mapOf(
                                    "type" to "mouse_click",
                                    "button" to "left",
                                    "action" to "click"
                                ))
                            }
                        } else if (isDragMode) {
                            sendCommand(mapOf(
                                "type" to "mouse_drag",
                                "x" to virtualX,
                                "y" to virtualY,
                                "action" to "end"
                            ))
                        }
                    }
                }
            } else {
                // Сенсорный режим (абсолютные координаты)
                if (isDragMode) {
                    when (event.action) {
                        MotionEvent.ACTION_DOWN -> {
                            virtualX = normX
                            virtualY = normY
                            sendCommand(mapOf(
                                "type" to "mouse_drag",
                                "x" to normX,
                                "y" to normY,
                                "action" to "start"
                            ))
                        }
                        MotionEvent.ACTION_MOVE -> {
                            virtualX = normX
                            virtualY = normY
                            sendCommand(mapOf(
                                "type" to "mouse_drag",
                                "x" to normX,
                                "y" to normY,
                                "action" to "move"
                            ))
                        }
                        MotionEvent.ACTION_UP -> {
                            virtualX = normX
                            virtualY = normY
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
                            virtualX = normX
                            virtualY = normY
                            lastTouchTime = System.currentTimeMillis()
                            sendCommand(mapOf(
                                "type" to "mouse_move",
                                "x" to normX,
                                "y" to normY
                            ))
                        }
                        MotionEvent.ACTION_MOVE -> {
                            virtualX = normX
                            virtualY = normY
                            sendCommand(mapOf(
                                "type" to "mouse_move",
                                "x" to normX,
                                "y" to normY
                            ))
                        }
                        MotionEvent.ACTION_UP -> {
                            virtualX = normX
                            virtualY = normY
                            val duration = System.currentTimeMillis() - lastTouchTime
                            val dx = normX - touchStartX
                            val dy = normY - touchStartY
                            val dist = Math.hypot(dx.toDouble(), dy.toDouble())
                            if (dist < 0.02 && duration < 300) {
                                if (isRightClick) {
                                    sendCommand(mapOf(
                                        "type" to "mouse_click",
                                        "button" to "right",
                                        "action" to "click"
                                    ))
                                    runOnUiThread { cbRightClick.isChecked = false }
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
            }
            true
        }

        // Слушатели для клавиатуры
        val keyboardAction: (View) -> Unit = {
            hiddenEditText.requestFocus()
            val imm = getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager
            imm.showSoftInput(hiddenEditText, InputMethodManager.SHOW_IMPLICIT)
        }
        btnKeyboard.setOnClickListener(keyboardAction)
        btnKeyboardSidebar.setOnClickListener(keyboardAction)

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
        val btnWakePc = findViewById<Button>(R.id.btn_wake_pc)

        btnWakePc.setOnClickListener {
            val mac = settingsManager.macAddress
            val broadcast = settingsManager.broadcastIp
            val serverIp = settingsManager.serverIp
            if (mac.isEmpty()) {
                Toast.makeText(this, "MAC-адрес не задан. Введите его во вкладке Настройки.", Toast.LENGTH_LONG).show()
                return@setOnClickListener
            }
            WolManager.sendMagicPacket(mac, broadcast, serverIp) { success, error ->
                if (success) {
                    Toast.makeText(this, "Пакет включения (WOL) отправлен", Toast.LENGTH_SHORT).show()
                } else {
                    Toast.makeText(this, "Ошибка отправки: $error", Toast.LENGTH_LONG).show()
                }
            }
        }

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

        // Применить конфигурацию
        applyLayoutForOrientation(resources.configuration.orientation)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        applyLayoutForOrientation(newConfig.orientation)
    }

    private fun applyLayoutForOrientation(orientation: Int) {
        val tabLayout = findViewById<TabLayout>(R.id.tabLayout)
        val layoutCheckboxes = findViewById<View>(R.id.layout_checkboxes)
        val layoutControlButtons = findViewById<View>(R.id.layout_control_buttons)
        val btnMenuFloating = findViewById<View>(R.id.btn_menu_floating)
        val layoutSidebar = findViewById<View>(R.id.layout_sidebar)
        val layoutScalePortrait = findViewById<View>(R.id.layout_scale_portrait)

        if (orientation == Configuration.ORIENTATION_LANDSCAPE) {
            tabLayout.visibility = View.GONE
            layoutCheckboxes.visibility = View.GONE
            layoutControlButtons.visibility = View.GONE
            btnMenuFloating.visibility = View.VISIBLE
            layoutScalePortrait.visibility = View.GONE

            val params = ivScreenStream.layoutParams as androidx.constraintlayout.widget.ConstraintLayout.LayoutParams
            params.topToTop = androidx.constraintlayout.widget.ConstraintLayout.LayoutParams.PARENT_ID
            params.bottomToBottom = androidx.constraintlayout.widget.ConstraintLayout.LayoutParams.PARENT_ID
            params.height = 0
            ivScreenStream.layoutParams = params

            // Fullscreen / Immersive mode for landscape
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.R) {
                window.insetsController?.let { controller ->
                    controller.hide(android.view.WindowInsets.Type.statusBars() or android.view.WindowInsets.Type.navigationBars())
                    controller.systemBarsBehavior = android.view.WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                }
            } else {
                @Suppress("DEPRECATION")
                window.decorView.systemUiVisibility = (
                    View.SYSTEM_UI_FLAG_FULLSCREEN
                    or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                )
            }
        } else {
            tabLayout.visibility = View.VISIBLE
            layoutCheckboxes.visibility = View.VISIBLE
            layoutControlButtons.visibility = View.VISIBLE
            btnMenuFloating.visibility = View.GONE
            layoutSidebar.visibility = View.GONE
            layoutScalePortrait.visibility = View.VISIBLE

            val params = ivScreenStream.layoutParams as androidx.constraintlayout.widget.ConstraintLayout.LayoutParams
            params.topToTop = androidx.constraintlayout.widget.ConstraintLayout.LayoutParams.PARENT_ID
            params.bottomToBottom = -1
            params.bottomToTop = R.id.layout_scale_portrait
            params.height = 0
            ivScreenStream.layoutParams = params

            // Restore bars for portrait
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.R) {
                window.insetsController?.show(android.view.WindowInsets.Type.statusBars() or android.view.WindowInsets.Type.navigationBars())
            } else {
                @Suppress("DEPRECATION")
                window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_VISIBLE
            }
        }
        ivScreenStream.resetZoom()
    }

    override fun onBackPressed() {
        val layoutSidebar = findViewById<View>(R.id.layout_sidebar)
        val tabLayout = findViewById<TabLayout>(R.id.tabLayout)

        if (layoutSidebar != null && layoutSidebar.visibility == View.VISIBLE) {
            layoutSidebar.visibility = View.GONE
        } else if (resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE) {
            requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
        } else if (tabLayout != null && tabLayout.selectedTabPosition > 0) {
            tabLayout.getTabAt(tabLayout.selectedTabPosition - 1)?.select()
        } else {
            @Suppress("DEPRECATION")
            super.onBackPressed()
        }
    }
}

private data class ScaleCommand(
    val type: String = "change_scale",
    val scale: Int
)
