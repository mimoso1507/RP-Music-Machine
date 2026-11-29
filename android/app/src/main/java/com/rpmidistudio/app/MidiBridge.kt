package com.rpmidistudio.app

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.media.midi.MidiDevice
import android.media.midi.MidiDeviceInfo
import android.media.midi.MidiManager
import android.media.midi.MidiOutputPort
import android.media.midi.MidiReceiver
import android.os.Handler
import android.os.Looper
import android.os.ParcelUuid
import java.util.UUID

class BleFound(val address: String, val name: String)

/**
 * Abre los controladores MIDI del teléfono (Bluetooth LE y USB por OTG) y manda lo que tocan a la RP.
 * La RP los trata como si fueran un dispositivo USB suyo, así que se pueden asignar a cada modo.
 */
class MidiBridge(private val ctx: Context, private val net: Net, private val onChange: () -> Unit) {
    private val handler = Handler(Looper.getMainLooper())
    private val manager: MidiManager? = ctx.getSystemService(Context.MIDI_SERVICE) as? MidiManager
    private val prefs = ctx.getSharedPreferences("rp", Context.MODE_PRIVATE)
    private val open = HashMap<Int, Pair<MidiDevice, List<MidiOutputPort>>>()
    private val names = HashMap<Int, String>()
    private val known = HashSet<String>(prefs.getStringSet("ble", emptySet()) ?: emptySet())
    private var running = false

    val found = ArrayList<BleFound>()
    var scanning = false
        private set
    var message = ""

    /** Nombres de los dispositivos MIDI abiertos ahora. */
    val connected: List<String> get() = names.values.toList()

    private val callback = object : MidiManager.DeviceCallback() {
        override fun onDeviceAdded(device: MidiDeviceInfo) { connect(device) }
        override fun onDeviceRemoved(device: MidiDeviceInfo) { disconnect(device.id) }
    }

    fun start() {
        val m = manager ?: run { message = "Este teléfono no tiene MIDI"; return }
        running = true
        m.registerDeviceCallback(callback, handler)
        for (info in m.devices) connect(info)
        handler.postDelayed(reconnect, 10000)
    }

    fun stop() {
        running = false
        handler.removeCallbacks(reconnect)
        try { manager?.unregisterDeviceCallback(callback) } catch (_: Exception) {}
        stopScan()
        for (id in open.keys.toList()) disconnect(id)
    }

    private fun connect(info: MidiDeviceInfo) {
        val m = manager ?: return
        if (info.outputPortCount < 1 || open.containsKey(info.id)) return
        m.openDevice(info, { device ->
            if (device == null || !running) return@openDevice
            if (open.containsKey(info.id)) { device.close(); return@openDevice }
            val name = info.properties.getString(MidiDeviceInfo.PROPERTY_NAME)
                ?: info.properties.getString(MidiDeviceInfo.PROPERTY_PRODUCT) ?: "Dispositivo MIDI"
            val receiver = Parser(name)
            val ports = ArrayList<MidiOutputPort>()
            for (p in 0 until info.outputPortCount) {
                device.openOutputPort(p)?.let { it.connect(receiver); ports.add(it) }
            }
            open[info.id] = Pair(device, ports)
            names[info.id] = name
            if (info.type == MidiDeviceInfo.TYPE_BLUETOOTH) {
                @Suppress("DEPRECATION")
                val bt = info.properties.getParcelable<BluetoothDevice>(MidiDeviceInfo.PROPERTY_BLUETOOTH_DEVICE)
                if (bt != null) remember(bt.address)
            }
            message = "Conectado: $name"
            onChange()
        }, handler)
    }

    private fun disconnect(id: Int) {
        val o = open.remove(id) ?: return
        val name = names.remove(id)
        for (p in o.second) try { p.close() } catch (_: Exception) {}
        try { o.first.close() } catch (_: Exception) {}
        message = "Desconectado: $name"
        onChange()
    }

    private fun remember(address: String) {
        if (known.add(address)) prefs.edit().putStringSet("ble", HashSet(known)).apply()
    }

    fun forget() {
        known.clear()
        prefs.edit().remove("ble").apply()
    }

    // ---------------------------------------------------------------- Bluetooth LE
    private val adapter: BluetoothAdapter?
        get() = (ctx.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager)?.adapter

    private val scanCallback = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) {
            val d = result.device
            if (found.none { it.address == d.address }) {
                @SuppressLint("MissingPermission")
                val name = try { d.name } catch (_: SecurityException) { null }
                found.add(BleFound(d.address, name ?: "Dispositivo Bluetooth MIDI"))
            }
        }

        override fun onScanFailed(errorCode: Int) {
            scanning = false
            message = "No se pudo buscar (código $errorCode)"
            onChange()
        }
    }

    /** Busca controladores BLE-MIDI durante unos segundos. Necesita los permisos de Bluetooth ya concedidos. */
    @SuppressLint("MissingPermission")
    fun startScan(done: () -> Unit) {
        val scanner = adapter?.bluetoothLeScanner
        if (scanner == null) {
            message = "Activa el Bluetooth del teléfono"
            onChange()
            done()
            return
        }
        found.clear()
        try {
            val filter = ScanFilter.Builder().setServiceUuid(ParcelUuid(MIDI_SERVICE)).build()
            scanner.startScan(listOf(filter), ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), scanCallback)
            scanning = true
            handler.postDelayed({ stopScan(); done() }, 6000)
        } catch (e: SecurityException) {
            message = "Falta el permiso de Bluetooth"
            onChange()
            done()
        }
    }

    @SuppressLint("MissingPermission")
    fun stopScan() {
        if (!scanning) return
        try { adapter?.bluetoothLeScanner?.stopScan(scanCallback) } catch (_: Exception) {}
        scanning = false
    }

    @SuppressLint("MissingPermission")
    fun connectBle(address: String) {
        val m = manager ?: return
        val bt = try { adapter?.getRemoteDevice(address) } catch (_: Exception) { null } ?: return
        try {
            m.openBluetoothDevice(bt, { device ->
                if (device == null) { message = "No se pudo conectar a $address"; onChange() }
            }, handler)
            remember(address)
        } catch (e: SecurityException) {
            message = "Falta el permiso de Bluetooth"
            onChange()
        }
    }

    /** Los controladores conocidos vuelven solos cuando están al alcance. */
    private val reconnect = object : Runnable {
        override fun run() {
            if (!running) return
            val here = HashSet<String>()
            for (info in manager?.devices ?: emptyArray()) {
                @Suppress("DEPRECATION")
                val bt = info.properties.getParcelable<BluetoothDevice>(MidiDeviceInfo.PROPERTY_BLUETOOTH_DEVICE)
                if (bt != null) here.add(bt.address)
            }
            for (a in known) if (a !in here) connectBle(a)
            handler.postDelayed(this, 10000)
        }
    }

    // ---------------------------------------------------------------- MIDI recibido
    private inner class Parser(private val name: String) : MidiReceiver() {
        override fun onSend(msg: ByteArray, offset: Int, count: Int, timestamp: Long) {
            var i = offset
            val end = offset + count
            while (i < end) {
                val status = msg[i].toInt() and 0xFF
                if (status == 0xF0) {
                    while (i < end && (msg[i].toInt() and 0xFF) != 0xF7) i++
                    i++
                    continue
                }
                if (status < 0x80) { i++; continue }
                val len = when (status and 0xF0) { 0xC0, 0xD0 -> 2; 0x80, 0x90, 0xA0, 0xB0, 0xE0 -> 3; else -> 1 }
                if (len > 1 && i + len <= end) {
                    val d1 = msg[i + 1].toInt() and 0x7F
                    val d2 = if (len > 2) msg[i + 2].toInt() and 0x7F else 0
                    send(status and 0xF0, status and 0x0F, d1, d2)
                }
                i += len
            }
        }

        private fun send(kind: Int, ch: Int, d1: Int, d2: Int) {
            when (kind) {
                0x90 -> if (d2 > 0) net.inject(name, "note_on", ch, d1, d2) else net.inject(name, "note_off", ch, d1, 0)
                0x80 -> net.inject(name, "note_off", ch, d1, 0)
                0xB0 -> net.inject(name, "cc", ch, d1, d2)
                0xC0 -> net.inject(name, "pc", ch, d1, 0)
                0xE0 -> net.inject(name, "bend", ch, 0, ((d2 shl 7) or d1) - 8192)
            }
        }
    }

    companion object {
        val MIDI_SERVICE: UUID = UUID.fromString("03b80e5a-ede8-4b33-a751-6ce34ec4c700")
    }
}
