package com.rpmidistudio.app

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/**
 * Conexión por cable USB: con «Conexión USB con la app» encendida en la RP, el cable USB del teléfono a la RP
 * aparece como una red Ethernet (la RP en ${Net.USB_HOST}). Si esa red existe y la RP responde, la app la usa
 * antes que el Wi-Fi. Si se desconecta el cable, avisa para volver al Wi-Fi.
 */
class UsbLink(ctx: Context) {
    private val cm = ctx.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    private var callback: ConnectivityManager.NetworkCallback? = null
    @Volatile var network: Network? = null
        private set

    /** Vigila la red USB. [up] llega cuando la RP responde por el cable; [down] cuando se pierde. */
    fun watch(port: Int, up: (Network) -> Unit, down: () -> Unit) {
        stop()
        val req = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_ETHERNET)
            .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            .build()
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(n: Network) {
                thread(name = "usb-probe") {
                    // La RP tarda un momento en dar dirección por el cable: unos intentos
                    repeat(6) {
                        if (probe(n, port)) { network = n; up(n); return@thread }
                        Thread.sleep(1000)
                    }
                }
            }

            override fun onLost(n: Network) {
                if (n == network) { network = null; down() }
            }
        }
        callback = cb
        try { cm.requestNetwork(req, cb) } catch (_: Exception) { callback = null }
    }

    /** Ata toda la app (WebView incluida) a la red del cable, o la suelta con null. */
    fun bind(n: Network?) { runCatching { cm.bindProcessToNetwork(n) } }

    fun stop() {
        callback?.let { try { cm.unregisterNetworkCallback(it) } catch (_: Exception) {} }
        callback = null
        network = null
    }

    private fun probe(n: Network, port: Int): Boolean = try {
        val p = if (port == 80) "" else ":$port"
        val c = n.openConnection(URL("http://${Net.USB_HOST}$p/api/status")) as HttpURLConnection
        c.connectTimeout = 1200
        c.readTimeout = 1500
        val ok = c.responseCode in 200..299
        c.disconnect()
        ok
    } catch (_: Exception) {
        false
    }
}
