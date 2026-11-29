package com.rpmidistudio.app

import android.content.Context
import android.content.Intent
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.wifi.WifiNetworkSpecifier
import android.os.Build
import android.provider.Settings

/** Conecta el teléfono a la red Wi-Fi de la RP y manda a la app por ella (aunque no tenga internet). */
class WifiLink(private val ctx: Context) {
    private val cm = ctx.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    private var callback: ConnectivityManager.NetworkCallback? = null

    fun connect(result: (ok: Boolean, text: String) -> Unit) {
        if (Build.VERSION.SDK_INT < 29) {
            ctx.startActivity(Intent(Settings.ACTION_WIFI_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            result(false, "Conéctate a ${Net.SSID} (clave ${Net.PASS}) en los ajustes de Wi-Fi")
            return
        }
        release()
        val spec = WifiNetworkSpecifier.Builder().setSsid(Net.SSID).setWpa2Passphrase(Net.PASS).build()
        val req = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            .setNetworkSpecifier(spec)
            .build()
        val cb = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                cm.bindProcessToNetwork(network)
                result(true, "Conectado a ${Net.SSID}")
            }

            override fun onUnavailable() {
                result(false, "No se encontró ${Net.SSID}. ¿Está encendida la RP y en modo CONFIG?")
            }

            override fun onLost(network: Network) {
                cm.bindProcessToNetwork(null)
                result(false, "Se perdió la conexión Wi-Fi con la RP")
            }
        }
        callback = cb
        try {
            cm.requestNetwork(req, cb, 30000)
        } catch (e: Exception) {
            result(false, "No se pudo pedir la red: ${e.message}")
        }
    }

    fun release() {
        callback?.let { try { cm.unregisterNetworkCallback(it) } catch (_: Exception) {} }
        callback = null
        if (Build.VERSION.SDK_INT >= 23) cm.bindProcessToNetwork(null)
    }
}
