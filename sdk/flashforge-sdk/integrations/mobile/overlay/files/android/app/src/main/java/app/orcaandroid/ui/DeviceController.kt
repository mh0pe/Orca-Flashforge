package app.orcaandroid.ui

import app.orcaandroid.R
import app.orcaandroid.core.PresetType
import app.orcaandroid.core.PrintHistoryEntry
import app.orcaandroid.net.AmsMapping
import app.orcaandroid.net.BambuReport
import app.orcaandroid.net.Discovery
import app.orcaandroid.net.HmsCatalog
import app.orcaandroid.net.HostType
import app.orcaandroid.net.PrintHost
import app.orcaandroid.net.PrinterAlert
import app.orcaandroid.net.PrinterConnection
import app.orcaandroid.net.PrinterControl
import app.orcaandroid.net.PrinterModel
import app.orcaandroid.net.PrinterTray
import app.orcaandroid.service.PrintMonitorService
import java.io.File
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

/** The connection to the physical printer: setup, discovery, upload, job status and control. */
class DeviceController(private val store: Store) {
    private val settings = store.settings
    @Volatile private var transferHost: PrintHost? = null

    fun cancelUpload() {
        runCatching { transferHost?.cancelUpload() }.onFailure { store.toast("Transfer cancellation could not be confirmed") }
    }

    /** Set by the view model; builds the file name and the .gcode.3mf for uploads. */
    lateinit var files: FileController

    fun setConnection(connection: PrinterConnection?) {
        val printer = store.value.device.printer ?: return
        settings.setConnection(printer, connection)
        store.update { it.copy(device = it.device.copy(connection = connection)) }
    }

    /** Loads the saved connection of the printer and the print host its preset names, if any. */
    fun refreshConnection() = store.update { s ->
        val values = s.device.presetValues[PresetType.PRINTER].orEmpty()
        val host = values["print_host"].orEmpty().trim('"')
        val suggested = if (host.isBlank()) null else PrinterConnection(
            type = HostType.fromId(values["host_type"]),
            url = host,
            apiKey = values["printhost_apikey"].orEmpty().trim('"'),
            webUrl = values["print_host_webui"].orEmpty().trim('"'),
        )
        s.copy(device = s.device.copy(connection = s.device.printer?.let(settings::connection), suggestedConnection = suggested))
    }

    suspend fun testConnection(connection: PrinterConnection): String = withHost(connection) { it.test() }

    private var discoveryJob: Job? = null

    fun startDiscovery() {
        if (discoveryJob?.isActive == true) return
        store.update { it.copy(device = it.device.copy(discovered = emptyList(), discovering = true)) }
        discoveryJob = store.scope.launch {
            withTimeoutOrNull(DISCOVERY_MS) {
                Discovery(store.app).scan().collect { p -> store.update { it.copy(device = it.device.copy(discovered = it.device.discovered + p)) } }
            }
            store.update { it.copy(device = it.device.copy(discovering = false)) }
        }
    }

    fun stopDiscovery() {
        discoveryJob?.cancel()
        store.update { it.copy(device = it.device.copy(discovering = false)) }
    }

    /**
     * Sends the shown G-code to the connected printer, optionally starting the print. A Bambu print
     * with an AMS first asks which tray each used filament prints from ([UiState.amsPrompt]), as the
     * desktop's print dialog does; [confirmPrint] then starts it.
     */
    fun upload(startPrint: Boolean, confirmed: Boolean = false) = store.launch {
        val s = store.value
        val result = s.slicing.shownResult ?: return@launch
        val connection = s.device.connection ?: return@launch
        if (s.device.upload is UploadState.Running) return@launch
        if (!confirmed && !result.external) {
            PrinterModel.mismatch(s.device.printer, connection.serial)?.let { (sliced, connected) ->
                store.update { it.copy(device = it.device.copy(mismatchPrompt = MismatchPrompt(sliced, connected, startPrint))) }
                return@launch
            }
        }
        store.update { it.copy(device = it.device.copy(upload = UploadState.Running(0f, startPrint), amsPrompt = null)) }
        try {
            val bambu = (connection.type == HostType.BAMBU || connection.type == HostType.BAMBU_SIGNED) && !result.external
            // Bambu printers print .gcode.3mf archives.
            val (file, name) = if (bambu) {
                files.exportGcode3mf(connection.type.name, connection.exportAgentId())!! to files.gcodeFileName().removeSuffix(".gcode") + ".gcode.3mf"
            } else {
                files.exportedGcode(connection.type.name, printerAgent = connection.exportAgentId())!! to files.gcodeFileName()
            }
            dispatch(connection, file, name, startPrint, bambu)
        } catch (e: Exception) {
            store.update { it.copy(device = it.device.copy(upload = null)) }
            throw e
        }
    }

    /** Sends [file] (a Bambu print first asks for the trays, see [confirmPrint]). Returns after the send or the tray prompt. */
    private suspend fun dispatch(connection: PrinterConnection, file: File, name: String, startPrint: Boolean, bambu: Boolean) {
        if (startPrint && bambu) {
            val used = withContext(Dispatchers.IO) { AmsMapping.usedFilaments(file) }
            val trays = if (used.isEmpty()) emptyList() else try {
                withHost(connection) { it.fullStatus()?.trays.orEmpty() }
            } catch (e: IOException) { throw PrinterFailure(e) }
            if (trays.isNotEmpty()) {
                pendingPrint = file to name
                val count = maxOf(store.value.device.filaments.size, used.maxOf { it.id } + 1)
                store.update { it.copy(device = it.device.copy(upload = null, amsPrompt = AmsPrompt(used, trays, AmsMapping.auto(used, trays), count))) }
                return
            }
        }
        send(connection, file, name, startPrint, null)
    }

    /** Sends a file of the print history again and starts it. */
    fun reprint(entry: PrintHistoryEntry) = store.launch {
        val connection = store.value.device.connection ?: return@launch
        if (store.value.device.upload is UploadState.Running) return@launch
        val file = store.printHistory.file(entry) ?: return@launch store.toast(store.str(R.string.history_file_missing))
        store.update { it.copy(device = it.device.copy(upload = UploadState.Running(0f, true), amsPrompt = null)) }
        try {
            dispatch(connection, file, entry.sentName, true, entry.sentName.endsWith(".3mf"))
        } catch (e: Exception) {
            store.update { it.copy(device = it.device.copy(upload = null)) }
            throw e
        }
    }

    fun historyThumbnail(entry: PrintHistoryEntry): File? = store.printHistory.thumbnail(entry)

    fun removeHistory(entry: PrintHistoryEntry) = store.update { it.copy(device = it.device.copy(printHistory = store.printHistory.remove(entry))) }

    /** Logs what was just sent, with the sent file for a reprint (reprints themselves are not logged again). */
    private suspend fun logSent(file: File, name: String, startPrint: Boolean) {
        val s = store.value
        val r = s.slicing.shownResult ?: return
        if (r.external || file.parentFile?.name == "history") return
        val entry = PrintHistoryEntry(
            id = System.currentTimeMillis().toString(), time = System.currentTimeMillis(), name = files.gcodeFileName().removeSuffix(".gcode"),
            printer = s.device.printer.orEmpty(), started = startPrint, seconds = r.printTimeSeconds, grams = r.filamentGrams, cost = r.cost,
            filaments = s.device.filaments.map { it.preset }, fileName = "", sentName = name, thumbnail = null,
        )
        val all = withContext(Dispatchers.IO) { runCatching { store.printHistory.add(entry, file) }.getOrNull() } ?: return
        store.update { it.copy(device = it.device.copy(printHistory = all)) }
    }

    fun dismissMismatch() = store.update { it.copy(device = it.device.copy(mismatchPrompt = null)) }

    /** Sends anyway after the user confirmed the model warning. */
    fun confirmMismatch() {
        val prompt = store.value.device.mismatchPrompt ?: return
        dismissMismatch()
        upload(prompt.startPrint, confirmed = true)
    }

    /** The exported archive waiting for the user's tray choice. */
    private var pendingPrint: Pair<File, String>? = null

    /** Starts the print waiting in [UiState.amsPrompt] with [choice] (filament slot → tray). */
    fun confirmPrint(choice: Map<Int, PrinterTray>) = store.launch {
        val prompt = store.value.device.amsPrompt ?: return@launch
        val connection = store.value.device.connection ?: return@launch
        val (file, name) = pendingPrint ?: return@launch
        pendingPrint = null
        store.update { it.copy(device = it.device.copy(amsPrompt = null, upload = UploadState.Running(0f, true))) }
        try {
            send(connection, file, name, true, AmsMapping(prompt.filamentCount, choice))
        } catch (e: Exception) {
            store.update { it.copy(device = it.device.copy(upload = null)) }
            throw e
        }
    }

    fun cancelPrint() {
        pendingPrint = null
        store.update { it.copy(device = it.device.copy(amsPrompt = null)) }
    }

    private suspend fun send(connection: PrinterConnection, file: File, name: String, startPrint: Boolean, ams: AmsMapping?) {
        try {
            withHost(connection) { host ->
                transferHost = host
                try { host.upload(file, name, startPrint, ams) { p -> store.update { it.copy(device = it.device.copy(upload = UploadState.Running(p, startPrint))) } } }
                finally { transferHost = null }
            }
        } catch (e: IOException) {
            throw PrinterFailure(e)
        }
        logSent(file, name, startPrint)
        if (!store.value.chrome.coachDismissed) { store.settings.coachDismissed = true; store.update { it.copy(chrome = it.chrome.copy(coachDismissed = true)) } }
        store.update { it.copy(device = it.device.copy(upload = UploadState.Done(store.str(if (startPrint) R.string.print_started else R.string.sent_to_printer)))) }
        if (startPrint) monitorPrinter()
    }

    /** Shows the print progress as a notification (foreground service). */
    fun monitorPrinter() = store.value.device.printer?.let { runCatching { PrintMonitorService.start(store.app, it) } }

    fun controlJob(action: PrintHost.JobAction) = store.launch {
        val connection = store.value.device.connection ?: return@launch
        withHost(connection) { it.control(action) }
        refreshStatus()
    }

    /** Sends a manual control (temperature, speed, fan, light, jog); the status poll shows the printer's report of it. */
    fun sendControl(control: PrinterControl) = store.launch {
        val connection = store.value.device.connection ?: return@launch
        val result = runCatching {
            withHost(connection) { host ->
                control.print?.let { host.command(it) }
                control.system?.let { host.systemCommand(it) }
            }
        }
        store.update { it.copy(device = it.device.copy(printerStatusError = result.exceptionOrNull()?.let { e -> e.message ?: e.toString() })) }
    }

    /** Answers the printer's prompt for [alert] with one of its buttons, as the desktop's error dialog does. */
    fun answerAlert(alert: PrinterAlert, button: Int) = store.launch {
        val connection = store.value.device.connection ?: return@launch
        val status = store.value.device.printerStatus ?: return@launch
        val command = BambuReport.alertCommand(button, alert, status) ?: return@launch
        withHost(connection) { it.command(command) }
        refreshStatus()
    }

    /** Refreshes the printer status once (device tab). */
    fun refreshStatus() = store.launch { refreshNow() }

    /**
     * Polls the status while the Device tab shows its printer. One host stays open meanwhile, so the controls
     * and the polls reuse its connection instead of connecting (TLS + MQTT) for each, and the printer's
     * changes are not missed between polls.
     */
    suspend fun pollStatus() {
        polling = true
        try {
            while (true) {
                refreshNow()
                delay(POLL_MS)
            }
        } finally {
            withContext(NonCancellable + Dispatchers.IO) {
                liveLock.withLock {
                    polling = false
                    live?.second?.close()
                    live = null
                }
            }
        }
    }

    private suspend fun refreshNow() {
        val connection = store.value.device.connection ?: return
        val result = withHost(connection) { host -> runCatching { host.status()?.let { HmsCatalog.describe(store.app, connection.serial, it) } } }
        store.container.printerStatus.value = result.getOrNull()
        store.update { it.copy(device = it.device.copy(printerStatusError = result.exceptionOrNull()?.let { e -> e.message ?: e.toString() })) }
    }

    /** The filaments loaded in the connected printer (AMS slots, external spool), from a full report. */
    suspend fun loadedFilaments(): List<PrinterTray> {
        val connection = store.value.device.connection?.takeIf { it.type == HostType.BAMBU || it.type == HostType.BAMBU_SIGNED }
            ?: throw IOException(store.str(R.string.sync_filaments_no_bambu))
        return withHost(connection) { it.fullStatus()?.trays.orEmpty() }
    }

    @Volatile private var polling = false
    private val liveLock = Mutex()
    private var live: Pair<PrinterConnection, PrintHost>? = null

    private suspend fun <T> withHost(connection: PrinterConnection, block: (PrintHost) -> T): T = withContext(Dispatchers.IO) {
        if (!polling) {
            val host = PrintHost.create(connection)
            try { block(host) } finally { host.close() }
        } else liveLock.withLock {
            val held = live?.takeIf { it.first == connection }?.second ?: run {
                live?.second?.close()
                PrintHost.create(connection).also { live = connection to it }
            }
            block(held)
        }
    }

    private companion object {
        const val DISCOVERY_MS = 20_000L
        const val POLL_MS = 1_000L
    }
}

/**
 * A print / send that failed. [unreachable]: the printer could not be reached at all (off, on another network), so the UI
 * shows "The printer did not answer" and the Wi-Fi hint. Any other cause keeps its own sentence (a refused access code, a
 * missing serial number), unless that holds raw text ([hasRawNetworkText]): then a plain sentence, the text under "Details".
 */
class PrinterFailure(cause: IOException) : Exception(cause.message ?: cause.toString(), cause) {
    val unreachable = printerUnreachable(cause)
}

/** Whether [e] (or what caused it) says that nothing answered at the printer's address: no route, refused, timed out. */
internal fun printerUnreachable(e: Throwable): Boolean {
    var t: Throwable? = e
    repeat(5) {
        val x = t ?: return false
        if (x is java.net.ConnectException || x is java.net.NoRouteToHostException || x is java.net.SocketTimeoutException ||
            x is java.net.UnknownHostException || x is java.net.PortUnreachableException) return true
        val m = x.message.orEmpty()
        if (UNREACHABLE_MARKS.any { m.contains(it, ignoreCase = true) }) return true
        t = x.cause
    }
    return false
}

private val UNREACHABLE_MARKS = listOf("did not answer", "EHOSTUNREACH", "ENETUNREACH", "ECONNREFUSED", "ETIMEDOUT", "failed to connect", "timed out")

/** Text that belongs under "Details", not in a sentence: an address, a URL, a port, an errno name, a library or protocol code. */
internal fun hasRawNetworkText(text: String) = RAW_NETWORK_TEXT.containsMatchIn(text)

private val RAW_NETWORK_TEXT = Regex("""\d+\.\d+\.\d+|://|:\d{2,5}\b|\bE[A-Z]{5,}\b|\(obn |\bFTP: |\bHTTP \d""")
