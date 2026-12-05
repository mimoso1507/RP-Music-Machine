package com.rpmidistudio.app

import android.app.Activity
import android.app.AlertDialog
import android.app.DownloadManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.Settings
import android.widget.Toast
import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/**
 * Actualizaciones desde GitHub Releases: busca la APK más nueva (etiquetas apk-vX.Y.Z), la descarga con el
 * administrador de descargas de Android y abre el instalador. Como todas las versiones van firmadas con la misma
 * llave, se instala encima y se conservan los ajustes.
 */
class Updater(private val act: Activity) {
    private val prefs = act.getSharedPreferences("rp", Context.MODE_PRIVATE)

    data class Release(val version: String, val url: String, val name: String, val notes: String)

    /** Al abrir la app: como mucho una vez cada 12 horas y sin avisar si no hay nada nuevo. */
    fun checkOnStart() {
        val last = prefs.getLong("upd_last", 0)
        if (System.currentTimeMillis() - last < 12 * 3600_000L) return
        check(silent = true)
    }

    fun check(silent: Boolean) {
        if (!silent) toast("Buscando actualizaciones…")
        thread(name = "updater") {
            val rel = try { latest() } catch (e: Exception) {
                if (!silent) act.runOnUiThread { toast("No se pudo revisar (¿hay internet?): ${e.message}") }
                return@thread
            }
            prefs.edit().putLong("upd_last", System.currentTimeMillis()).apply()
            act.runOnUiThread {
                if (rel == null || newer(rel.version, BuildConfig.APP_VERSION) <= 0) {
                    if (!silent) toast("Ya tienes la última versión (${BuildConfig.APP_VERSION})")
                } else if (!(silent && prefs.getString("upd_skip", "") == rel.version)) {
                    offer(rel, silent)
                }
            }
        }
    }

    private fun offer(rel: Release, silent: Boolean) {
        val b = AlertDialog.Builder(act)
            .setTitle("Nueva versión ${rel.version}")
            .setMessage("Tienes la ${BuildConfig.APP_VERSION}.\n\n" + rel.notes.take(1500).ifBlank { "" })
            .setPositiveButton("Descargar e instalar") { _, _ -> download(rel) }
            .setNegativeButton("Ahora no", null)
        if (silent) b.setNeutralButton("Saltar esta versión") { _, _ -> prefs.edit().putString("upd_skip", rel.version).apply() }
        b.show()
    }

    private fun download(rel: Release) {
        if (Build.VERSION.SDK_INT >= 26 && !act.packageManager.canRequestPackageInstalls()) {
            AlertDialog.Builder(act)
                .setTitle("Permiso para instalar")
                .setMessage("Android pide permitir que RP MIDI Studio instale actualizaciones. Activa «Permitir de esta fuente», vuelve y toca otra vez «Buscar actualización».")
                .setPositiveButton("Abrir ajustes") { _, _ ->
                    act.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${act.packageName}")))
                }
                .setNegativeButton("Cancelar", null).show()
            return
        }
        val dm = act.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val id = try {
            // Se borra la descarga anterior con el mismo nombre para no juntar APKs viejas
            act.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)?.listFiles()?.forEach { if (it.name.endsWith(".apk")) it.delete() }
            dm.enqueue(DownloadManager.Request(Uri.parse(rel.url))
                .setTitle("RP MIDI Studio ${rel.version}")
                .setMimeType(APK_MIME)
                .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                .setDestinationInExternalFilesDir(act, Environment.DIRECTORY_DOWNLOADS, rel.name))
        } catch (e: Exception) {
            toast("No se pudo descargar: ${e.message}")
            return
        }
        toast("Descargando la versión ${rel.version}…")
        val rx = object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                if (i.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1) != id) return
                runCatching { act.unregisterReceiver(this) }
                val uri = dm.getUriForDownloadedFile(id)
                if (uri == null) { toast("La descarga falló. Prueba otra vez con internet."); return }
                try {
                    act.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, APK_MIME)
                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
                } catch (e: Exception) {
                    toast("No se pudo abrir el instalador: ${e.message}")
                }
            }
        }
        val f = IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE)
        if (Build.VERSION.SDK_INT >= 33) act.registerReceiver(rx, f, Context.RECEIVER_EXPORTED) else act.registerReceiver(rx, f)
    }

    /** La APK más nueva publicada. Sale por la red con internet aunque la app esté atada a la red de la RP. */
    private fun latest(): Release? {
        val url = URL("https://api.github.com/repos/$REPO/releases?per_page=60")
        val cm = act.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        @Suppress("DEPRECATION")
        val inet = cm.allNetworks.firstOrNull {
            cm.getNetworkCapabilities(it)?.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) == true
        }
        val c = (inet?.openConnection(url) ?: url.openConnection()) as HttpURLConnection
        c.connectTimeout = 8000
        c.readTimeout = 10000
        c.setRequestProperty("Accept", "application/vnd.github+json")
        c.setRequestProperty("User-Agent", "RP-MIDI-Studio-Android")
        val text = c.inputStream.bufferedReader().use { it.readText() }
        c.disconnect()
        val arr = JSONArray(text)
        var best: Release? = null
        for (i in 0 until arr.length()) {
            val r = arr.getJSONObject(i)
            val tag = r.optString("tag_name")
            if (!tag.startsWith("apk-v") || r.optBoolean("draft") || r.optBoolean("prerelease")) continue
            val v = tag.removePrefix("apk-v")
            val assets = r.optJSONArray("assets") ?: continue
            val apk = (0 until assets.length()).map { assets.getJSONObject(it) }.firstOrNull { it.optString("name").endsWith(".apk") } ?: continue
            if (best == null || newer(v, best.version) > 0) {
                best = Release(v, apk.getString("browser_download_url"), apk.getString("name"), r.optString("body"))
            }
        }
        return best
    }

    private fun toast(t: String) = Toast.makeText(act, t, Toast.LENGTH_LONG).show()

    companion object {
        const val REPO = "mimoso1507/RP-Music-Machine"
        private const val APK_MIME = "application/vnd.android.package-archive"

        /** >0 si [a] es más nueva que [b] (versiones X.Y.Z). */
        fun newer(a: String, b: String): Int {
            val x = a.split(".").map { it.toIntOrNull() ?: 0 }
            val y = b.split(".").map { it.toIntOrNull() ?: 0 }
            for (i in 0 until maxOf(x.size, y.size)) {
                val d = x.getOrElse(i) { 0 } - y.getOrElse(i) { 0 }
                if (d != 0) return d
            }
            return 0
        }
    }
}
