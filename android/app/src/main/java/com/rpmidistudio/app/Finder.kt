package com.rpmidistudio.app

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.Inet4Address
import java.net.URL
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/** Busca la RP en el Wi-Fi al que ya está conectado el teléfono (la RP en su red propia o conectada a tu red de casa). */
class Finder(ctx: Context) {
    private val cm = ctx.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager

    /** ¿Es una RP MIDI Studio la que responde en [host]? */
    fun probe(host: String, n: Network? = null, timeout: Int = 1200): Boolean = try {
        val url = URL("http://$host/api/status")
        val c = (n?.openConnection(url) ?: url.openConnection()) as HttpURLConnection
        c.connectTimeout = timeout
        c.readTimeout = timeout + 800
        val ok = c.responseCode in 200..299 && JSONObject(c.inputStream.bufferedReader().use { it.readText() })
            .let { it.has("audio_ok") && it.has("mode") }
        c.disconnect()
        ok
    } catch (_: Exception) {
        false
    }

    /** Las redes Wi-Fi del teléfono con su dirección IPv4 privada. */
    @Suppress("DEPRECATION")
    private fun wifiNets(): List<Pair<Network, Inet4Address>> = cm.allNetworks.mapNotNull { n ->
        val caps = cm.getNetworkCapabilities(n) ?: return@mapNotNull null
        if (!caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) return@mapNotNull null
        val ip = cm.getLinkProperties(n)?.linkAddresses?.map { it.address }?.filterIsInstance<Inet4Address>()
            ?.firstOrNull { it.isSiteLocalAddress } ?: return@mapNotNull null
        n to ip
    }

    /**
     * Prueba primero las direcciones conocidas ([known]) y después todas las de la red (/24) del Wi-Fi actual.
     * Devuelve la dirección (con puerto si no es 80) y la red por la que respondió (null = la de siempre), o null.
     * Tarda unos segundos como mucho.
     */
    fun find(known: List<String>, port: Int): Pair<String, Network?>? {
        val p = if (port == 80) "" else ":$port"
        val nets = wifiNets()
        for (h in known.distinct()) {
            if (probe(h)) return h to null
            for ((n, _) in nets) if (probe(h, n)) return h to n
        }
        for ((n, ip) in nets) {
            val own = ip.hostAddress ?: continue
            val base = own.substringBeforeLast('.')
            val found = AtomicReference<String?>(null)
            val pool = Executors.newFixedThreadPool(32)
            for (i in 1..254) {
                val h = "$base.$i"
                if (h == own) continue
                pool.execute { if (found.get() == null && probe("$h$p", n, 700)) found.compareAndSet(null, "$h$p") }
            }
            pool.shutdown()
            pool.awaitTermination(20, TimeUnit.SECONDS)
            pool.shutdownNow()
            found.get()?.let { return it to n }
        }
        return null
    }
}
