package com.rpmidistudio.app

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.DownloadManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.content.pm.ActivityInfo
import android.graphics.drawable.GradientDrawable
import android.widget.CheckBox
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast

/**
 * Una sola pantalla: arriba el estado de las conexiones (Wi-Fi con la RP y controladores Bluetooth/USB del teléfono)
 * y debajo la misma interfaz web de la RP, con todo el mapeo por modo.
 */
class MainActivity : Activity() {
    private lateinit var net: Net
    private lateinit var wifi: WifiLink
    private lateinit var usb: UsbLink
    private lateinit var updater: Updater
    private lateinit var respaldo: Respaldo
    private lateinit var bridge: MidiBridge
    private lateinit var web: WebView
    private lateinit var status: TextView
    private val handler = Handler(Looper.getMainLooper())
    private var chooser: ValueCallback<Array<Uri>>? = null
    private var wifiText = "Wi-Fi: sin conectar"
    private var loadedOk = false

    private val prefs by lazy { getSharedPreferences("rp", MODE_PRIVATE) }
    private var started = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        installCrashLog()
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.statusBarColor = BG
        window.navigationBarColor = BG
        runCatching { hideBars() }
        net = Net(this)
        wifi = WifiLink(this)
        usb = UsbLink(this)
        updater = Updater(this)
        respaldo = Respaldo(this, prefs)
        respaldo.start()
        bridge = MidiBridge(this, net) { runOnUiThread { refresh() } }
        applyOrientation()
        if (prefs.getBoolean("skip_start", false)) startApp() else showStart()
        handler.post { showLastCrash() }
        handler.postDelayed({ runCatching { updater.checkOnStart() } }, 4000)
    }

    /** Guarda el motivo del cierre inesperado y lo muestra al volver a abrir la app. */
    private fun installCrashLog() {
        val old = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { t, e ->
            runCatching {
                val trace = android.util.Log.getStackTraceString(e).take(3500)
                prefs.edit().putString("crash", "v${BuildConfig.APP_VERSION} · Android ${Build.VERSION.SDK_INT} · ${Build.MODEL}\n$trace").commit()
            }
            old?.uncaughtException(t, e)
        }
    }

    private fun showLastCrash() {
        val crash = prefs.getString("crash", null) ?: return
        prefs.edit().remove("crash").apply()
        val text = TextView(this).apply { this.text = crash; textSize = 10f; setTextIsSelectable(true); setPadding(dp(16), dp(8), dp(16), dp(8)) }
        AlertDialog.Builder(this).setTitle("La app se cerró la última vez")
            .setView(android.widget.ScrollView(this).apply { addView(text) })
            .setPositiveButton("Cerrar", null).show()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) hideBars()
    }

    /** Pantalla completa: sin barra de notificaciones ni de navegación (se asoma al deslizar desde el borde). */
    @Suppress("DEPRECATION")
    private fun hideBars() {
        if (Build.VERSION.SDK_INT >= 30) {
            window.setDecorFitsSystemWindows(false)
            window.insetsController?.let {
                it.hide(WindowInsets.Type.statusBars() or WindowInsets.Type.navigationBars())
                it.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        } else {
            window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
                View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or
                View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
        }
    }

    /** Android TV (o Google TV): siempre horizontal y todo se maneja con el control remoto. */
    private val isTv by lazy {
        val ui = getSystemService(UI_MODE_SERVICE) as android.app.UiModeManager
        ui.currentModeType == android.content.res.Configuration.UI_MODE_TYPE_TELEVISION ||
            packageManager.hasSystemFeature(PackageManager.FEATURE_LEANBACK)
    }

    /** Lo que la web de la RP le puede pedir a la app. Piano y Mezcla se usan en horizontal: al entrar a esas
     *  pestañas la web llama RPApp.orientacion("h"), y al salir RPApp.orientacion("") vuelve a la que elegiste. */
    inner class AppBridge {
        @JavascriptInterface
        fun orientacion(modo: String) {
            handler.post {
                if (isTv) return@post
                if (modo == "h") requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                else applyOrientation()
            }
        }
    }

    private fun applyOrientation() {
        if (isTv) { requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE; return }
        requestedOrientation = if (prefs.getString("orient", "v") == "h") ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        else ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT
    }

    // ---------------------------------------------------------------- pantalla de inicio
    private fun card(selected: Boolean) = GradientDrawable().apply {
        cornerRadius = dp(18).toFloat()
        setColor(if (selected) CYAN else CARD)
        setStroke(dp(2), if (selected) CYAN else EDGE)
    }

    private fun showStart() {
        var orient = prefs.getString("orient", "v") ?: "v"
        var conn = prefs.getString("conn", "wifi") ?: "wifi"
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(BG)
            setPadding(dp(24), dp(24), dp(24), dp(24))
        }
        val scroll = android.widget.ScrollView(this).apply { isFillViewport = true; addView(root) }
        fun label(t: String, size: Float, color: Int, bold: Boolean = false) = TextView(this).apply {
            text = t; textSize = size; setTextColor(color); gravity = Gravity.CENTER
            if (bold) setTypeface(typeface, android.graphics.Typeface.BOLD)
        }
        root.addView(label("RP MIDI Studio", 30f, CYAN, true))
        root.addView(label("v${BuildConfig.APP_VERSION}", 14f, MUTED))

        // Una fila de tarjetas de elección; devuelve las tarjetas para repintarlas al elegir
        fun choices(title: String, options: List<Triple<String, String, String>>, current: () -> String, pick: (String) -> Unit): View {
            val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            box.addView(label(title, 17f, Color.WHITE), LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(24); bottomMargin = dp(10) })
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            val cards = ArrayList<Pair<String, LinearLayout>>()
            fun paint() = cards.forEach { (id, c) ->
                val sel = id == current()
                c.background = card(sel).apply { if (c.isFocused) setStroke(dp(4), Color.WHITE) }
                (c.getChildAt(1) as TextView).setTextColor(if (sel) Color.BLACK else Color.WHITE)
                (c.getChildAt(2) as TextView).setTextColor(if (sel) Color.rgb(20, 40, 60) else MUTED)
            }
            for ((id, name, hint) in options) {
                val c = LinearLayout(this).apply {
                    orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER
                    setPadding(dp(8), dp(16), dp(8), dp(16))
                    addView(label(if (id in setOf("v")) "📱" else if (id == "h") "🖥️" else if (id == "wifi") "📶" else if (id == "bt") "🎹" else "🔗", 32f, Color.WHITE))
                    addView(label(name, 18f, Color.WHITE, true))
                    addView(label(hint, 12f, MUTED))
                    isFocusable = true
                    setOnClickListener { pick(id); paint() }
                }
                c.setOnFocusChangeListener { _, _ -> paint() }
                cards.add(id to c)
                row.addView(c, LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(5); marginEnd = dp(5) })
            }
            paint()
            box.addView(row)
            return box
        }
        if (isTv) root.addView(label("📺 Modo televisor: usa las flechas del control y OK", 15f, MUTED), LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })
        if (!isTv) root.addView(choices("¿Cómo quieres usar la app?",
            listOf(Triple("v", "Vertical", "Teléfono de pie"), Triple("h", "Horizontal", "Más espacio, teclado ancho")),
            { orient }, { orient = it; prefs.edit().putString("orient", it).apply(); applyOrientation() }))
        root.addView(choices("¿Cómo te conectas?",
            listOf(Triple("wifi", "USB / Wi‑Fi", "Cable USB primero; si no, RP-MIDI-STUDIO"), Triple("bt", "Bluetooth", "Controladores MIDI"), Triple("both", "Ambos", "Wi‑Fi y Bluetooth")),
            { conn }, { conn = it }))
        val remember = CheckBox(this).apply {
            text = "Recordar mi elección y no preguntar al abrir"
            setTextColor(Color.WHITE); textSize = 14f
            buttonTintList = android.content.res.ColorStateList.valueOf(EDGE)
        }
        root.addView(remember, LinearLayout.LayoutParams(-2, -2).apply { topMargin = dp(24) })
        root.addView(label("Puedes cambiarlo después en ⋮ → Pantalla.", 13f, MUTED), LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })
        val enter = Button(this).apply {
            text = "Entrar"; isAllCaps = false; textSize = 18f; setTextColor(Color.BLACK)
            background = card(true)
            setOnClickListener {
                prefs.edit().putString("orient", orient).putString("conn", conn).putBoolean("skip_start", remember.isChecked).apply()
                startApp()
            }
            setOnFocusChangeListener { v, f -> v.background = card(true).apply { if (f) setStroke(dp(4), Color.WHITE) } }
        }
        root.addView(enter, LinearLayout.LayoutParams(-1, dp(56)).apply { topMargin = dp(24) })
        setContentView(scroll)
        if (isTv) enter.requestFocus()
    }

    // ---------------------------------------------------------------- pantalla principal
    private fun startApp() {
        if (started) return
        started = true
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(BG) }
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(8), dp(4), dp(8), dp(4))
        }
        status = TextView(this).apply { setTextColor(Color.WHITE); textSize = 12f }
        bar.addView(status, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        val conn = prefs.getString("conn", "wifi")
        if (conn != "bt") bar.addView(button("Wi-Fi") { connectWifi() })
        if (conn != "wifi") bar.addView(button("Bluetooth") { pickBluetooth() })
        bar.addView(button("⋮") { menu() })
        root.addView(bar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        web = WebView(this)
        setupWeb()
        root.addView(web, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)

        refresh()
        runCatching { bridge.start() }
        load()
        handler.post(pinger)
        if (conn != "bt") {
            // Primero el cable USB; si en unos segundos no aparece, Wi-Fi. Si el cable llega después, se pasa a él.
            wifiText = "Buscando la RP por USB…"
            refresh()
            runCatching { usb.watch(net.port, ::onUsbUp, ::onUsbDown) }
            handler.postDelayed({ if (!net.usb) findRP() }, 300)
        }
    }

    // ---------------------------------------------------------------- buscar la RP en el Wi-Fi actual
    private val finder by lazy { Finder(this) }
    @Volatile private var finding = false
    private var findTries = 0

    /** Sin cable: busca la RP en el Wi-Fi donde ya está el teléfono (su red propia o tu red de casa). Si no está, conecta a RP-MIDI-STUDIO. */
    private fun findRP() {
        if (finding || net.usb) return
        finding = true
        wifiText = "Buscando la RP en tu Wi-Fi…"
        refresh()
        kotlin.concurrent.thread(name = "finder") {
            val p = if (net.port == 80) "" else ":${net.port}"
            val r = runCatching { finder.find(listOf(net.host, Net.DEFAULT_HOST + p), net.port) }.getOrNull()
            runOnUiThread {
                finding = false
                if (net.usb) return@runOnUiThread
                if (r != null) {
                    findTries = 0
                    net.host = r.first
                    r.second?.let { usb.bind(it) }
                    net.reachable = true
                    wifiText = "Wi-Fi: RP encontrada en ${r.first}"
                    refresh()
                    load()
                } else if (++findTries < 4) {
                    // La RP puede estar arrancando todavía: se vuelve a buscar antes de cambiar el Wi-Fi del teléfono
                    wifiText = "Buscando la RP en tu Wi-Fi… (intento ${findTries + 1} de 4)"
                    refresh()
                    handler.postDelayed({ findRP() }, 3000)
                } else {
                    findTries = 0
                    runCatching { connectWifi() }
                }
            }
        }
    }

    // ---------------------------------------------------------------- USB
    private fun onUsbUp(n: android.net.Network) = runOnUiThread {
        wifi.release()
        usb.bind(n)
        net.usb = true
        net.reachable = true
        wifiText = "USB: RP conectada por cable"
        refresh()
        load()
    }

    private fun onUsbDown() = runOnUiThread {
        net.usb = false
        usb.bind(null)
        wifiText = "USB desconectado: se vuelve al Wi-Fi"
        refresh()
        findRP()
    }

    private fun button(text: String, click: () -> Unit) = Button(this).apply {
        this.text = text
        textSize = 12f
        isAllCaps = false
        minWidth = 0
        minimumWidth = 0
        setTextColor(Color.WHITE)
        fun bg(f: Boolean) = GradientDrawable().apply { cornerRadius = dp(12).toFloat(); setColor(CARD); setStroke(dp(if (f) 4 else 2), if (f) Color.WHITE else EDGE) }
        background = bg(false)
        setOnFocusChangeListener { v, f -> v.background = bg(f) }
        setOnClickListener { click() }
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun setupWeb() {
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
        }
        CookieManager.getInstance().setAcceptCookie(true)
        web.addJavascriptInterface(AppBridge(), "RPApp")
        web.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView, url: String) { loadedOk = true; refresh(); if (isTv) view.requestFocus() }
            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) {
                    loadedOk = false
                    view.loadData(
                        "<html><body style='background:#00007a;color:#f2f3ff;font-family:sans-serif;padding:24px'>" +
                            "<h2>No se encuentra la RP</h2><p>Conecta el cable USB (con «Conexión USB con la app» encendida en la RP) o toca <b>Wi-Fi</b> para conectarte a ${Net.SSID}, " +
                            "o revisa la dirección en ⋮ → Dirección de la RP.</p><p>Dirección actual: ${net.activeHost}</p></body></html>",
                        "text/html", "utf-8")
                    refresh()
                }
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(w: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                chooser?.onReceiveValue(null)
                chooser = cb
                return try {
                    startActivityForResult(params.createIntent(), REQ_FILE)
                    true
                } catch (e: Exception) {
                    chooser = null
                    false
                }
            }
        }
        web.setDownloadListener { url, _, disposition, mime, _ ->
            try {
                val name = URLUtil.guessFileName(url, disposition, mime)
                val req = DownloadManager.Request(Uri.parse(url))
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name)
                (getSystemService(DOWNLOAD_SERVICE) as DownloadManager).enqueue(req)
                Toast.makeText(this, "Descargando $name", Toast.LENGTH_SHORT).show()
            } catch (e: Exception) {
                Toast.makeText(this, "No se pudo descargar: ${e.message}", Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun load() { web.loadUrl(if (isTv) net.baseUrl + "/?tv=1" else net.baseUrl) }

    private val pinger = object : Runnable {
        override fun run() {
            net.ping { ok ->
                runOnUiThread {
                    if (ok && !loadedOk) load()
                    refresh()
                }
            }
            handler.postDelayed(this, 5000)
        }
    }

    private fun refresh() {
        val wifiPart = when {
            net.usb -> "USB: RP conectada por cable (${net.activeHost})"
            net.reachable -> "Wi-Fi: RP conectada (${net.host})"
            else -> wifiText
        }
        val devs = bridge.connected
        val btPart = if (devs.isEmpty()) "Controladores: ninguno" else "Controladores: " + devs.joinToString(", ")
        val extra = if (bridge.message.isNotEmpty()) "\n${bridge.message}" else ""
        status.text = "$wifiPart\n$btPart$extra"
    }

    // ---------------------------------------------------------------- Wi-Fi
    private fun connectWifi() {
        if (net.usb) { Toast.makeText(this, "Ya estás conectado por USB", Toast.LENGTH_SHORT).show(); return }
        wifiText = "Wi-Fi: conectando a ${Net.SSID}…"
        refresh()
        wifi.connect { ok, text ->
            runOnUiThread {
                wifiText = "Wi-Fi: $text"
                if (ok && !net.usb) { net.host = Net.DEFAULT_HOST + (if (net.port == 80) "" else ":${net.port}"); handler.postDelayed({ load() }, 800) }
                refresh()
            }
        }
    }

    // ---------------------------------------------------------------- Bluetooth
    private fun pickBluetooth() {
        val need = if (Build.VERSION.SDK_INT >= 31)
            arrayOf(Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT)
        else arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
        if (need.any { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }) {
            requestPermissions(need, REQ_BT)
            return
        }
        bridge.message = "Buscando controladores Bluetooth…"
        refresh()
        bridge.startScan {
            runOnUiThread {
                bridge.message = if (bridge.found.isEmpty()) "No se encontró ningún controlador" else ""
                refresh()
                if (bridge.found.isNotEmpty()) {
                    AlertDialog.Builder(this)
                        .setTitle("Controladores Bluetooth MIDI")
                        .setItems(bridge.found.map { it.name + "\n" + it.address }.toTypedArray()) { _, i ->
                            bridge.connectBle(bridge.found[i].address)
                        }
                        .setNegativeButton("Cancelar", null)
                        .show()
                }
            }
        }
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, results: IntArray) {
        if (code == REQ_BT) {
            if (results.isNotEmpty() && results.all { it == PackageManager.PERMISSION_GRANTED }) pickBluetooth()
            else { bridge.message = "Sin permiso de Bluetooth no se pueden buscar controladores"; refresh() }
        }
    }

    // ---------------------------------------------------------------- menú
    private fun menu() {
        val items = arrayOf("Recargar", "Pantalla (vertical u horizontal)", "Conexión (Wi-Fi o Bluetooth)", "Dirección de la RP",
            "Olvidar controladores Bluetooth", "Buscar actualización", "Carpeta de ajustes", "Versión ${BuildConfig.APP_VERSION}")
        AlertDialog.Builder(this).setItems(items) { _, i ->
            when (i) {
                0 -> load()
                1 -> screenMenu()
                2 -> connMenu()
                3 -> askHost()
                4 -> { bridge.forget(); Toast.makeText(this, "Controladores olvidados", Toast.LENGTH_SHORT).show() }
                5 -> updater.check(silent = false)
                6 -> respaldo.ask()
            }
        }.show()
    }

    private fun screenMenu() {
        val showStart = !prefs.getBoolean("skip_start", false)
        val items = arrayOf("Vertical", "Horizontal", if (showStart) "Ya no mostrar la pantalla de inicio" else "Volver a mostrar la pantalla de inicio al abrir")
        AlertDialog.Builder(this).setTitle("Pantalla").setItems(items) { _, i ->
            when (i) {
                0 -> { prefs.edit().putString("orient", "v").apply(); applyOrientation() }
                1 -> { prefs.edit().putString("orient", "h").apply(); applyOrientation() }
                2 -> prefs.edit().putBoolean("skip_start", showStart).apply()
            }
        }.show()
    }

    private fun connMenu() {
        val ids = arrayOf("wifi", "bt", "both")
        AlertDialog.Builder(this).setTitle("Conexión")
            .setItems(arrayOf("Wi-Fi", "Bluetooth", "Ambos")) { _, i ->
                prefs.edit().putString("conn", ids[i]).apply()
                Toast.makeText(this, "Se aplica al reabrir la app", Toast.LENGTH_SHORT).show()
            }.show()
    }

    private fun askHost() {
        val input = EditText(this).apply { setText(net.host) }
        AlertDialog.Builder(this)
            .setTitle("Dirección de la RP")
            .setMessage("Con su Wi-Fi propia es ${Net.DEFAULT_HOST} (por cable USB, ${Net.USB_HOST}). Si la RP está en tu red, escribe su IP. Si cambiaste el puerto, agrégalo así: 192.168.4.1:8080")
            .setView(input)
            .setPositiveButton("Guardar") { _, _ -> net.host = input.text.toString(); load() }
            .setNegativeButton("Cancelar", null)
            .show()
    }

    // ---------------------------------------------------------------- ciclo de vida
    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        if (requestCode == Respaldo.REQ_TREE) {
            if (resultCode == RESULT_OK && respaldo.onPicked(data?.data)) {
                // Ajustes recuperados: se vuelve a abrir con ellos
                recreate()
            }
        } else if (requestCode == REQ_FILE) {
            val r = if (resultCode == RESULT_OK && data != null) android.webkit.WebChromeClient.FileChooserParams.parseResult(resultCode, data) else null
            chooser?.onReceiveValue(r)
            chooser = null
        } else {
            @Suppress("DEPRECATION")
            super.onActivityResult(requestCode, resultCode, data)
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (started && web.canGoBack()) web.goBack() else @Suppress("DEPRECATION") super.onBackPressed()
    }

    override fun onDestroy() {
        handler.removeCallbacksAndMessages(null)
        bridge.stop()
        wifi.release()
        usb.stop()
        respaldo.stop()
        super.onDestroy()
    }

    companion object {
        private val BG = Color.rgb(0, 0, 122)
        private val CARD = Color.rgb(5, 5, 40)
        private val EDGE = Color.rgb(169, 169, 214)
        private val CYAN = Color.rgb(61, 220, 255)
        private val MUTED = Color.rgb(169, 171, 214)
        private const val REQ_FILE = 1
        private const val REQ_BT = 2
    }
}
