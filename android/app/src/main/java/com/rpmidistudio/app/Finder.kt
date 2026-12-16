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

    /** ¿Es una RP MIDI Studio la que responde en [host]? Pregunta /api/ping (instantáneo desde la 0.26.3); una RP
     *  más vieja contesta 404 y entonces se usa /api/status, que tarda más. */
    fun probe(host: String, n: Network? = null, timeout: Int = 1200): Boolean = try {
        val c = open("http://$host/api/ping", n, timeout)
        val code = c.responseCode
        val ok = if (code == 404) {
            c.disconnect()
            val s = open("http://$host/api/status", n, timeout)
            val r = s.responseCode in 200..299 && JSONObject(s.inputStream.bufferedReader().use { it.readText() })
                .let { it.has("audio_ok") && it.has("mode") }
            s.disconnect()
            r
        } else {
            val r = code in 200..299 && JSONObject(c.inputStream.bufferedReader().use { it.readText() }).optBoolean("rp_midi_studio")
            c.disconnect()
            r
        }
        ok
    } catch (_: Exception) {
        false
    }

    private fun open(u: String, n: Network?, timeout: Int): HttpURLConnection {
        val url = URL(u)
        val c = (n?.openConnection(url) ?: url.openConnection()) as HttpURLConnection
        c.connectTimeout = timeout
        c.readTimeout = timeout + 1500
        c.useCaches = false
        return c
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
        // Las direcciones conocidas, todas a la vez (antes una por una: varios segundos si la primera no estaba)
        val tries = known.distinct().flatMap { h -> listOf<Pair<String, Network?>>(h to null) + nets.map { h to it.first } }
        if (tries.isNotEmpty()) {
            val hit = AtomicReference<Pair<String, Network?>?>(null)
            val pool = Executors.newFixedThreadPool(tries.size.coerceAtMost(8))
            for (t in tries) pool.execute { if (hit.get() == null && probe(t.first, t.second, 2500)) hit.compareAndSet(null, t) }
            pool.shutdown()
            val end = System.currentTimeMillis() + 6000
            while (hit.get() == null && !pool.isTerminated && System.currentTimeMillis() < end) Thread.sleep(50)
            pool.shutdownNow()
            hit.get()?.let { return it }
        }
        for ((n, ip) in nets) {
            val own = ip.hostAddress ?: continue
            val base = own.substringBeforeLast('.')
            val found = AtomicReference<String?>(null)
            val pool = Executors.newFixedThreadPool(32)
            for (i in 1..254) {
                val h = "$base.$i"
                if (h == own) continue
                pool.execute { if (found.get() == null && probe("$h$p", n, 900)) found.compareAndSet(null, "$h$p") }
            }
            pool.shutdown()
            val end = System.currentTimeMillis() + 20000
            while (found.get() == null && !pool.isTerminated && System.currentTimeMillis() < end) Thread.sleep(50)
            pool.shutdownNow()
            found.get()?.let { return it to n }
        }
        return null
    }
}
