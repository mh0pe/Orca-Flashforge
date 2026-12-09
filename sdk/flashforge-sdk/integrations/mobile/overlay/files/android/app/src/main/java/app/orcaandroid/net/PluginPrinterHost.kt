package app.orcaandroid.net

import app.orcaandroid.plugins.PluginNative
import app.orcaandroid.plugins.Plugins
import java.io.File
import java.io.IOException
import java.net.URI
import java.util.concurrent.atomic.AtomicBoolean
import org.json.JSONObject

/** Generic transport over the real Orca IPrinterAgent. Protocols remain in the extension. */
class PluginPrinterHost(private val connection: PrinterConnection) : PrintHost {
    private val closed = AtomicBoolean(false)
    private var closeError: Exception? = null
    private val handle: Long
    private val lease: Long
    private val transferLock = Any()
    private var preparingTransfer = false
    private var transfer: Long? = null
    private var transferCancelled = false

    init {
        check(Plugins.isStarted) { "Start the local extension runtime in Settings first" }
        require(connection.agentId.isNotBlank() && connection.serial.isNotBlank()) { "Select an extension and device serial number" }
        val uri = URI(connection.baseUrl())
        require(uri.scheme in listOf("http", "https") && uri.host != null && uri.userInfo == null
            && uri.path.orEmpty() in listOf("", "/")) { "Use a printer host address without a path or embedded credentials" }
        val opened = dispatch("open", JSONObject().put("agent_id", connection.agentId).put("dev_id", connection.serial)
            .put("host", uri.host).put("port", if (uri.port < 0) "" else uri.port.toString())
            .put("password", connection.apiKey).put("use_ssl", uri.scheme == "https"))
        handle = opened.getLong("handle")
        lease = opened.getLong("lease")
    }

    private fun call(operation: String, arguments: JSONObject = JSONObject()): JSONObject {
        if (closed.get()) throw IOException("Printer extension connection is closed")
        return dispatch(operation, arguments.put("handle", handle).put("lease", lease))
    }

    override fun test(): String {
        val until = System.nanoTime() + 10_000_000_000L
        do {
            val response = call("state", JSONObject().put("wait_ms", 1000))
            if (response.optBoolean("connected") && response.optJSONObject("message")?.has("print") == true)
                return "Printer extension reported device telemetry"
            if (Thread.currentThread().isInterrupted) throw IOException("Connection test cancelled")
        } while (System.nanoTime() < until)
        throw IOException("Printer extension did not report telemetry before the deadline")
    }

    override fun upload(file: File, remoteName: String, startPrint: Boolean, ams: AmsMapping?, onProgress: (Float) -> Unit) {
        require(ams == null) { "Configure material mapping in the extension settings" }
        synchronized(transferLock) {
            if (closed.get()) throw IOException("Printer extension connection is closed")
            check(!preparingTransfer && transfer == null) { "This printer lease already has an active transfer" }
            preparingTransfer = true
            transferCancelled = false
        }
        var owned: Long? = null
        try {
            val id = call("upload_prepare").getLong("transfer")
            owned = id
            val cancelled = synchronized(transferLock) {
                transfer = id
                preparingTransfer = false
                transferCancelled || closed.get()
            }
            if (cancelled) {
                dispatch("cancel", ownedArguments(id))
                throw IOException("Printer extension upload was cancelled before dispatch")
            }
            Plugins.observeAgent(handle) { raw ->
                val event = JSONObject(raw)
                if (!closed.get() && event.optLong("lease", -1) == lease && event.optLong("transfer", -1) == id
                    && event.optString("kind") == "progress" && event.optInt("stage", -1) == 1)
                    event.optInt("code", -1).takeIf { it in 0..100 }?.let { onProgress(it / 100f) }
            }.use {
                call("upload", JSONObject().put("transfer", id).put("filename", file.absolutePath).put("remote_name", remoteName)
                    .put("start_print", startPrint).put("plate_index", 1))
            }
        } finally {
            owned?.let { runCatching { dispatch("upload_release", ownedArguments(it)) } }
            synchronized(transferLock) { preparingTransfer = false; transfer = null }
        }
    }

    private fun ownedArguments(id: Long): JSONObject = JSONObject().put("handle", handle).put("lease", lease).put("transfer", id)

    override fun cancelUpload() {
        val id = synchronized(transferLock) {
            if (!preparingTransfer && transfer == null) return
            transferCancelled = true
            transfer
        }
        if (!closed.get() && id != null) dispatch("cancel", ownedArguments(id))
    }

    override fun status(): PrinterStatus = decodeAgentStatus(call("state", JSONObject().put("wait_ms", 500)))

    override fun control(action: PrintHost.JobAction): Boolean {
        val command = when (action) {
            PrintHost.JobAction.PAUSE -> "pause"
            PrintHost.JobAction.RESUME -> "resume"
            PrintHost.JobAction.CANCEL -> "stop"
        }
        call("job", JSONObject().put("action", command))
        return true
    }

    @Synchronized override fun close() {
        if (closed.get()) { closeError?.let { throw it }; return }
        closed.set(true)
        try { dispatch("close", JSONObject().put("handle", handle).put("lease", lease)) }
        catch (error: Exception) { closeError = error; throw error }
    }

    companion object {
        internal fun dispatch(operation: String, arguments: JSONObject = JSONObject()): JSONObject {
            val result = JSONObject(PluginNative.agentCall(operation, arguments.toString()))
            result.optString("error").takeIf { it.isNotEmpty() }?.let { throw IOException(it) }
            return result
        }
        fun available(): List<Pair<String, String>> {
            if (!Plugins.isStarted) return emptyList()
            val agents = dispatch("list").getJSONArray("agents")
            return (0 until agents.length()).map { agents.getJSONObject(it).let { a -> a.getString("id") to a.getString("name") } }
        }
    }
}

/** Decodes Orca's host telemetry envelope, without a vendor wire schema or invented readings. */
internal fun decodeAgentStatus(response: JSONObject): PrinterStatus {
    if (!response.optBoolean("connected") || response.optBoolean("closing"))
        return PrinterStatus(PrinterStatus.State.OFFLINE)
    val print = response.optJSONObject("message")?.optJSONObject("print")
        ?: return PrinterStatus(PrinterStatus.State.OFFLINE, message = "Waiting for printer telemetry")
    fun number(key: String): Double? = (print.opt(key) as? Number)?.toDouble()?.takeIf { it.isFinite() }
    fun positiveInt(key: String): Int? = number(key)?.takeIf { it >= 0 && it <= Int.MAX_VALUE && it % 1 == 0.0 }?.toInt()
    val state = when (print.optString("gcode_state")) {
        "IDLE", "READY" -> PrinterStatus.State.IDLE
        "RUNNING", "PREPARE" -> PrinterStatus.State.PRINTING
        "PAUSE" -> PrinterStatus.State.PAUSED
        "FINISH" -> PrinterStatus.State.FINISHED
        "FAILED" -> PrinterStatus.State.ERROR
        "STOPPED" -> PrinterStatus.State.STOPPED
        else -> PrinterStatus.State.OFFLINE
    }
    return PrinterStatus(state,
        progress = number("mc_print_percent")?.takeIf { it in 0.0..100.0 }?.div(100)?.toFloat(),
        file = print.optString("subtask_name").takeIf { it.isNotBlank() },
        remainingSeconds = number("mc_remaining_time")?.takeIf { it in 0.0..(Long.MAX_VALUE / 60.0) }?.times(60)?.toLong(),
        nozzleTemp = number("nozzle_temper")?.toFloat(), bedTemp = number("bed_temper")?.toFloat(),
        nozzleTarget = number("nozzle_target_temper")?.toFloat(), bedTarget = number("bed_target_temper")?.toFloat(),
        layer = positiveInt("layer_num"), totalLayers = positiveInt("total_layer_num"))
}
