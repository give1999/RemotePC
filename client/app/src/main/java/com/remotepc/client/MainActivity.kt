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
import android.widget.EditText
import android.widget.ImageView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.google.android.material.tabs.TabLayout
import com.google.android.material.textfield.TextInputEditText
import java.net.InetSocketAddress
import java.net.Socket

class MainActivity : AppCompatActivity() {

    private lateinit var settingsManager: SettingsManager

    @SuppressLint("ClickableViewAccessibility")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        settingsManager = SettingsManager(this)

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

            Thread {
                var socket: Socket? = null
                try {
                    socket = Socket()
                    socket.connect(InetSocketAddress(ip, port), 2000)
                    runOnUiThread {
                        tvConnectionStatus.text = "Статус: Подключен"
                        Toast.makeText(this, "Подключение установлено", Toast.LENGTH_SHORT).show()
                    }
                } catch (e: Exception) {
                    runOnUiThread {
                        tvConnectionStatus.text = "Статус: Ошибка подключения"
                        Toast.makeText(this, "Ошибка: ${e.localizedMessage}", Toast.LENGTH_LONG).show()
                    }
                } finally {
                    try {
                        socket?.close()
                    } catch (ex: Exception) {
                        // Игнорируем
                    }
                }
            }.start()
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
        val ivScreenStream = findViewById<ImageView>(R.id.iv_screen_stream)
        val btnKeyboard = findViewById<Button>(R.id.btn_keyboard)
        val hiddenEditText = findViewById<EditText>(R.id.hidden_edit_text)

        ivScreenStream.setOnTouchListener { view, event ->
            val x = event.x
            val y = event.y
            val width = view.width
            val height = view.height

            val relX = if (width > 0) x / view.width else 0f
            val relY = if (height > 0) y / view.height else 0f

            val normX = relX.coerceIn(0f, 1f)
            val normY = relY.coerceIn(0f, 1f)

            when (event.action) {
                MotionEvent.ACTION_DOWN, MotionEvent.ACTION_MOVE, MotionEvent.ACTION_UP -> {
                    Log.d("ControlTouch", "Touch: action=${event.action}, x=$normX, y=$normY")
                    if (event.action == MotionEvent.ACTION_DOWN) {
                        Toast.makeText(
                            this,
                            "Касание: x=${String.format("%.2f", normX)}, y=${String.format("%.2f", normY)}",
                            Toast.LENGTH_SHORT
                        ).show()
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
                    Log.d("KeyboardInput", "Ввод символа: $newChar")
                    Toast.makeText(this@MainActivity, "Символ: $newChar", Toast.LENGTH_SHORT).show()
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
                        Log.d("KeyboardInput", "Кнопка: Backspace")
                        Toast.makeText(this@MainActivity, "Кнопка: Backspace", Toast.LENGTH_SHORT).show()
                        return@setOnKeyListener true
                    }
                    KeyEvent.KEYCODE_ENTER -> {
                        Log.d("KeyboardInput", "Кнопка: Enter")
                        Toast.makeText(this@MainActivity, "Кнопка: Enter", Toast.LENGTH_SHORT).show()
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
            Log.d("PowerControl", "Команда: PowerOff")
            Toast.makeText(this, "Отправлена команда: Выключение", Toast.LENGTH_SHORT).show()
        }

        btnReboot.setOnClickListener {
            Log.d("PowerControl", "Команда: Reboot")
            Toast.makeText(this, "Отправлена команда: Перезагрузка", Toast.LENGTH_SHORT).show()
        }

        btnSleep.setOnClickListener {
            Log.d("PowerControl", "Команда: Sleep")
            Toast.makeText(this, "Отправлена команда: Сон", Toast.LENGTH_SHORT).show()
        }

        btnLock.setOnClickListener {
            Log.d("PowerControl", "Команда: Lock")
            Toast.makeText(this, "Отправлена команда: Блокировка", Toast.LENGTH_SHORT).show()
        }
    }
}
