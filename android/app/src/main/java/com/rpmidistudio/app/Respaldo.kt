package com.rpmidistudio.app

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.DocumentsContract
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject

/**
 * Ajustes de la app en una carpeta que se ve desde cualquier explorador de archivos (por ejemplo
 * Documentos/RP-MIDI-Studio/ajustes.json). Cada cambio se guarda ahí; si la app se reinstala y no tiene
 * ajustes, al elegir la misma carpeta los recupera sola. Android solo deja entrar a una carpeta que el usuario
 * elige, por eso se pide una vez después de instalar.
 */
class Respaldo(private val act: Activity, private val prefs: SharedPreferences) {
    private val sys = act.getSharedPreferences("sistema", Context.MODE_PRIVATE)
    private val handler = Handler(Looper.getMainLooper())
    private val saveLater = Runnable { save() }
    // Referencia fuerte: si no, Android suelta el escucha
    private val listener = SharedPreferences.OnSharedPreferenceChangeListener { _, key ->
        if (key in KEYS) { handler.removeCallbacks(saveLater); handler.postDelayed(saveLater, 800) }
    }

    val tree: Uri? get() = sys.getString("tree", null)?.let(Uri::parse)

    fun start() {
        prefs.registerOnSharedPreferenceChangeListener(listener)
        if (tree == null && !sys.getBoolean("asked", false)) handler.postDelayed({ ask() }, 1500)
    }

    fun stop() {
        prefs.unregisterOnSharedPreferenceChangeListener(listener)
        handler.removeCallbacks(saveLater)
    }

    /** Explica y abre el selector de carpeta. */
    fun ask() {
        sys.edit().putBoolean("asked", true).apply()
        AlertDialog.Builder(act)
            .setTitle("Guardar tus ajustes en una carpeta")
            .setMessage("Para no perder los ajustes de la app si la desinstalas o la reinstalas, elige una carpeta " +
                "(te recomiendo crear «RP-MIDI-Studio» dentro de Documentos). Ahí queda el archivo ajustes.json, " +
                "visible desde cualquier explorador de archivos.\n\nSi ya la tenías de antes, elige la misma y se recuperan solos.")
            .setPositiveButton("Elegir carpeta") { _, _ -> pick() }
            .setNegativeButton("Ahora no", null)
            .show()
    }

    fun pick() {
        val i = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).addFlags(
            Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION or Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION)
        runCatching {
            i.putExtra(DocumentsContract.EXTRA_INITIAL_URI,
                Uri.parse("content://com.android.externalstorage.documents/document/primary%3ADocuments"))
        }
        try { act.startActivityForResult(i, REQ_TREE) } catch (e: Exception) { toast("No se pudo abrir el selector: ${e.message}") }
    }

    /** Resultado del selector. Devuelve true si se recuperaron ajustes (hay que volver a abrir la pantalla). */
    fun onPicked(uri: Uri?): Boolean {
        uri ?: return false
        runCatching {
            act.contentResolver.takePersistableUriPermission(uri,
                Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
        }
        val first = tree == null          // primera carpeta de esta instalación (p. ej. recién reinstalada)
        sys.edit().putString("tree", uri.toString()).apply()
        val saved = runCatching { read(uri) }.getOrNull()
        return if (saved != null && first) {
            restore(saved)
            toast("Ajustes recuperados de la carpeta")
            true
        } else {
            save()
            toast("Los ajustes se guardarán en esa carpeta")
            false
        }
    }

    fun save() {
        val t = tree ?: return
        val j = JSONObject().put("app", "RP MIDI Studio Android").put("version", BuildConfig.APP_VERSION)
        for ((k, v) in prefs.all) {
            if (k !in KEYS) continue
            j.put(k, if (v is Set<*>) JSONArray(v.toList()) else v)
        }
        try {
            val doc = find(t) ?: DocumentsContract.createDocument(act.contentResolver, docUri(t), "application/json", FILE)
                ?: throw IllegalStateException("no se pudo crear $FILE")
            act.contentResolver.openOutputStream(doc, "wt")!!.use { it.write(j.toString(2).toByteArray()) }
        } catch (e: Exception) {
            toast("No se pudieron guardar los ajustes en la carpeta: ${e.message}. Elígela otra vez en ⋮.")
        }
    }

    private fun read(t: Uri): JSONObject? {
        val doc = find(t) ?: return null
        val text = act.contentResolver.openInputStream(doc)!!.use { it.bufferedReader().readText() }
        return JSONObject(text)
    }

    private fun restore(j: JSONObject) {
        val e = prefs.edit()
        for (k in KEYS) {
            if (!j.has(k)) continue
            when (val v = j.get(k)) {
                is Boolean -> e.putBoolean(k, v)
                is JSONArray -> e.putStringSet(k, (0 until v.length()).map { v.getString(it) }.toSet())
                is Number -> e.putLong(k, v.toLong())
                else -> e.putString(k, v.toString())
            }
        }
        e.commit()
    }

    private fun docUri(t: Uri) = DocumentsContract.buildDocumentUriUsingTree(t, DocumentsContract.getTreeDocumentId(t))

    /** El archivo ajustes.json dentro de la carpeta, si existe. */
    private fun find(t: Uri): Uri? {
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(t, DocumentsContract.getTreeDocumentId(t))
        act.contentResolver.query(children, arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID,
            DocumentsContract.Document.COLUMN_DISPLAY_NAME), null, null, null)?.use { c ->
            while (c.moveToNext()) {
                if (c.getString(1) == FILE) return DocumentsContract.buildDocumentUriUsingTree(t, c.getString(0))
            }
        }
        return null
    }

    private fun toast(t: String) = Toast.makeText(act, t, Toast.LENGTH_LONG).show()

    companion object {
        const val REQ_TREE = 3
        const val FILE = "ajustes.json"
        /** Lo que se guarda: pantalla, conexión, dirección de la RP, controladores Bluetooth y versión saltada. */
        val KEYS = setOf("orient", "conn", "host", "skip_start", "ble", "upd_skip")
    }
}
