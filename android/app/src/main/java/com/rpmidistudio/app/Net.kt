package com.rpmidistudio.app

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

/** Dirección de la RP y envío de eventos MIDI a su interfaz. */
class Net(ctx: Context) {
    private val prefs = ctx.getSharedPreferences("rp", Context.MODE_PRIVATE)
    private val io = Executors.newSingleThreadExecutor()

    @Volatile var reachable = false
    @Volatile private var lastFail = 0L

    var host: String
        get() = prefs.getString("host", DEFAULT_HOST) ?: DEFAULT_HOST
        set(v) { prefs.edit().putString("host", v.trim().ifEmpty { DEFAULT_HOST }.removePrefix("http://").trimEnd('/')).apply() }

    /** Dirección en uso ahora: la del cable USB cuando está activo; si no, la guardada (Wi-Fi). */
    @Volatile var usb = false

    /** Puerto de la web: el que tenga la dirección guardada (192.168.4.1:8080), o 80. */
    val port: Int get() = host.substringAfter(':', "80").toIntOrNull() ?: 80

    val activeHost: String get() = if (usb) USB_HOST + (if (port == 80) "" else ":$port") else host

    val baseUrl: String get() = "http://$activeHost"

    /** Manda un evento MIDI a /api/inject (en un hilo aparte para no frenar el teclado). */
    fun inject(device: String, type: String, ch: Int, num: Int, value: Int) {
        val body = JSONObject().put("device", device).put("type", type).put("ch", ch).put("num", num).put("val", value)
        io.execute {
            // Si la RP no responde, no se acumulan eventos viejos esperando el tiempo de espera
            if (!reachable && System.currentTimeMillis() - lastFail < 3000) return@execute
            try {
                val c = URL("$baseUrl/api/inject").openConnection() as HttpURLConnection
                c.connectTimeout = 1500
                c.readTimeout = 1500
                c.requestMethod = "POST"
                c.doOutput = true
                c.setRequestProperty("Content-Type", "application/json")
                c.outputStream.use { it.write(body.toString().toByteArray()) }
                reachable = c.responseCode in 200..299
                c.inputStream.close()
                c.disconnect()
            } catch (_: Exception) {
                reachable = false
                lastFail = System.currentTimeMillis()
            }
        }
    }

    /** Comprueba si la RP responde. El resultado llega en un hilo aparte. */
    fun ping(done: (Boolean) -> Unit) {
        io.execute {
            val ok = try {
                val c = URL("$baseUrl/api/status").openConnection() as HttpURLConnection
                c.connectTimeout = 1500
                c.readTimeout = 1500
                val good = c.responseCode in 200..299
                c.disconnect()
                good
            } catch (_: Exception) {
                false
            }
            reachable = ok
            done(ok)
        }
    }

    companion object {
        const val DEFAULT_HOST = "192.168.4.1"
        /** La RP por el cable USB (modo «Conexión USB con la app»). */
        const val USB_HOST = "10.55.0.1"
        const val SSID = "RP-MIDI-STUDIO"
        const val PASS = "midistudio"
    }
}
