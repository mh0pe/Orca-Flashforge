package app.orcaandroid.net

import java.io.File
import org.json.JSONObject

/** The printer-host protocols the app can talk to. */
enum class HostType(val id: String, val label: String, val canUpload: Boolean, val hasWebUi: Boolean) {
    MOONRAKER("moonraker", "Klipper (Moonraker)", true, true),
    OCTOPRINT("octoprint", "OctoPrint", true, true),
    PRUSALINK("prusalink", "PrusaLink", true, true),
    DUET("duet", "Duet / RepRapFirmware", true, true),
    REPETIER("repetier", "Repetier-Server", true, true),
    ESP3D("esp3d", "ESP3D", true, true),
    MKS("mks", "MKS WiFi", true, false),
    BAMBU("bambu", "Bambu Lab (LAN)", true, false),
    BAMBU_SIGNED("bambu_signed", "Bambu Lab (signed, no LAN mode)", true, false),
    PLUGIN("plugin", "Printer extension", true, false),
    OTHER("other", "Web UI only", false, true);

    companion object {
        /** Maps both our ids and the desktop's host_type values. */
        fun fromId(id: String?): HostType = entries.firstOrNull { it.id == id } ?: when (id) {
            null, "" -> MOONRAKER
            else -> OTHER
        }
    }
}

/**
 * Network access to a physical printer. For Bambu printers [url] is the IP address, [apiKey] the
 * LAN access code and [serial] the printer's serial number.
 */
data class PrinterConnection(
    val type: HostType = HostType.MOONRAKER,
    val url: String = "",
    val apiKey: String = "",
    /** Web UI to show in the device tab; empty = [url]. */
    val webUrl: String = "",
    val serial: String = "",
    val agentId: String = "",
) {
    val isConfigured get() = url.isNotBlank() && (type != HostType.PLUGIN || (agentId.isNotBlank() && serial.isNotBlank()))

    /** API address: the typed address without web UI fragment ("/#/"), query or trailing slash. */
    fun baseUrl(): String = normalizeUrl(url).substringBefore('#').substringBefore('?').trimEnd('/')
    fun webUiUrl(): String = normalizeUrl(webUrl.ifBlank { url })

    /** Capture before suspending an export, using the same route as its upload. */
    fun exportAgentId(): String = if (type == HostType.PLUGIN && isConfigured) agentId else ""

    fun toJson(): String = JSONObject()
        .put("type", type.id).put("url", url).put("apiKey", apiKey).put("webUrl", webUrl).put("serial", serial).put("agentId", agentId).toString()

    companion object {
        fun fromJson(json: String): PrinterConnection = JSONObject(json).let {
            PrinterConnection(HostType.fromId(it.optString("type")), it.optString("url"), it.optString("apiKey"),
                it.optString("webUrl"), it.optString("serial"), it.optString("agentId"))
        }

        /** [url] with the port replaced by [port]; null if it already names a port explicitly. */
        fun withPort(url: String, port: Int): String? = runCatching {
            val u = java.net.URI(url)
            if (u.port != -1 || u.host == null) null
            else java.net.URI(u.scheme, null, u.host, port, u.path, null, null).toString().trimEnd('/')
        }.getOrNull()

        /** Adds "http://" when the user typed a bare host name or IP. */
        fun normalizeUrl(url: String): String {
            val u = url.trim().trimEnd('/')
            return if (u.isEmpty() || u.contains("://")) u else "http://$u"
        }
    }
}

/** A printer's current job state, for the device tab and the progress notification. */
data class PrinterStatus(
    val state: State,
    /** 0..1, or null when unknown. */
    val progress: Float? = null,
    val file: String? = null,
    val remainingSeconds: Long? = null,
    val nozzleTemp: Float? = null,
    val bedTemp: Float? = null,
    val message: String? = null,
    /** Bambu: what the printer currently shows (print error prompt, HMS items). */
    val alerts: List<PrinterAlert> = emptyList(),
    /** Bambu: loaded filaments (AMS slots, external spool). */
    val trays: List<PrinterTray> = emptyList(),
    val jobId: String? = null,
    val subtaskId: String? = null,
    /** Bambu: target temperatures and the current / total layer of the job. */
    val nozzleTarget: Float? = null,
    val bedTarget: Float? = null,
    val layer: Int? = null,
    val totalLayers: Int? = null,
    /** Bambu: diameter (mm) of the nozzle installed in the (first) toolhead, when reported. */
    val nozzleDiameter: Float? = null,
    /** Bambu: print speed level (1 silent .. 4 ludicrous), part fan in percent and chamber light, when reported. */
    val speedLevel: Int? = null,
    val partFan: Int? = null,
    val light: Boolean? = null,
) {
    enum class State { IDLE, PRINTING, PAUSED, FINISHED, STOPPED, ERROR, OFFLINE }

    val isActive get() = state == State.PRINTING || state == State.PAUSED
}

/** One printer-host protocol. Implementations block; call them off the main thread. */
interface PrintHost {
    /** Checks that the host answers; returns a short description. */
    fun test(): String

    /** Uploads [file] as [remoteName]; with [startPrint] the host starts printing it right away. [ams]: Bambu tray per filament. */
    fun upload(file: File, remoteName: String, startPrint: Boolean, ams: AmsMapping? = null, onProgress: (Float) -> Unit)

    /** Current job state, or null if the protocol cannot report it. */
    fun status(): PrinterStatus?

    /** Pause/resume/cancel of the running job; false if unsupported. */
    fun control(action: JobAction): Boolean = false

    /**
     * Bambu: sends one {"print": ...} command and returns the printer's reply (null if none came);
     * throws when the printer refuses it.
     */
    fun command(print: org.json.JSONObject): org.json.JSONObject? = throw UnsupportedOperationException("Not supported by this printer type")

    /** Bambu: sends one {"system": ...} command (lights); throws when the printer refuses it. */
    fun systemCommand(system: org.json.JSONObject): Unit = throw UnsupportedOperationException("Not supported by this printer type")

    /** Bambu: the status right after a full report (pushall), with the loaded filaments. */
    fun fullStatus(): PrinterStatus? = status()

    fun close() {}
    fun cancelUpload() {}

    enum class JobAction { PAUSE, RESUME, CANCEL }

    companion object {
        fun create(c: PrinterConnection): PrintHost = when (c.type) {
            HostType.MOONRAKER -> MoonrakerHost(c)
            HostType.OCTOPRINT -> OctoPrintHost(c)
            HostType.PRUSALINK -> PrusaLinkHost(c)
            HostType.DUET -> DuetHost(c)
            HostType.REPETIER -> RepetierHost(c)
            HostType.ESP3D -> Esp3dHost(c)
            HostType.MKS -> MksHost(c)
            HostType.BAMBU -> BambuHost(c)
            HostType.BAMBU_SIGNED -> ObnHost(c)
            HostType.PLUGIN -> PluginPrinterHost(c)
            HostType.OTHER -> WebOnlyHost(c)
        }
    }
}
