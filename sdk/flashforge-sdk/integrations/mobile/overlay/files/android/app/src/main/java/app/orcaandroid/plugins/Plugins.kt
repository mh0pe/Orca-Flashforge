package app.orcaandroid.plugins

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.util.Log
import java.io.File
import java.io.IOException
import java.util.Locale
import java.util.concurrent.Executors
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArrayList
import java.util.zip.ZipInputStream
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.withContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/**
 * The Orca plugin runtime: OrcaSlicer plugins (Python) installed from Orca Cloud, run by the
 * embedded CPython in the native core. Python starts once with the bundled offline runtime; local and subscribed
 * plugins share the actual Orca host.
 */
object Plugins {
    data class Capability(val name: String, val type: String, val enabled: Boolean, val configUi: Boolean)
    data class Plugin(
        val key: String, val name: String, val version: String, val cloudUuid: String,
        val loaded: Boolean, val error: String, val capabilities: List<Capability>,
    )
    data class PageMessage(val pluginKey: String, val capability: String, val json: String)

    private val thread = Executors.newSingleThreadExecutor { r -> Thread(r, "orca-plugins") }.asCoroutineDispatcher()
    private val lifetime = CoroutineScope(SupervisorJob() + thread)
    private val main = Handler(Looper.getMainLooper())
    private val agentListeners = ConcurrentHashMap<Long, CopyOnWriteArrayList<(String) -> Unit>>()

    fun observeAgent(handle: Long, listener: (String) -> Unit): AutoCloseable {
        agentListeners.compute(handle) { _, current ->
            (current ?: CopyOnWriteArrayList()).apply { add(listener) }
        }
        return AutoCloseable { agentListeners.computeIfPresent(handle) { _, list ->
            list.remove(listener)
            list.takeUnless { it.isEmpty() }
        } }
    }

    private val _plugins = MutableStateFlow<List<Plugin>>(emptyList())
    val plugins: StateFlow<List<Plugin>> = _plugins

    private val _status = MutableStateFlow<String?>(null)
    /** Why the runtime is not running (start error), or null. */
    val status: StateFlow<String?> = _status

    private val _pageMessages = MutableSharedFlow<PageMessage>(extraBufferCapacity = 256)
    val pageMessages: SharedFlow<PageMessage> = _pageMessages

    @Volatile private var started = false
    private lateinit var appContext: Context

    private val listener = object : PluginNative.Listener {
        override fun onPermissionRequest(id: Long, pluginKey: String, message: String) = PluginPermissions.request(id, pluginKey, message)
        override fun onPermissionDenied(pluginKey: String, message: String) = PluginPermissions.notice(pluginKey, message)
        override fun isUiThread() = Looper.myLooper() == Looper.getMainLooper()
        override fun onMainTask(task: Long) = main.post { PluginNative.agentMainTask(task) }
        override fun onAgentEvent(handle: Long, json: String) {
            agentListeners[handle]?.forEach { callback -> runCatching { callback(json) } }
        }
        override fun onPageMessage(pluginKey: String, capability: String, json: String) {
            _pageMessages.tryEmit(PageMessage(pluginKey, capability, json))
        }

        override fun onOpenUrl(url: String) {
            runCatching {
                appContext.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }.onFailure { Log.w(TAG, "cannot open $url", it) }
        }
    }

    val isStarted get() = started

    /**
     * Starts Python and loads local plugins plus those for an optional Orca Cloud user.
     * Runtime dependencies come from checksum-verified APK assets.
     */
    suspend fun start(context: Context, dataDir: File, cloudUserId: String) = withContext(thread) {
        appContext = context.applicationContext
        val result = runCatching {
            preparePythonHome(context, dataDir)
            JSONObject(PluginNative.start(cloudUserId, Locale.getDefault().toString(), listener))
        }.getOrElse { JSONObject().put("error", it.message ?: it.toString()) }
        apply(result)
        started = !result.has("error")
    }

    /** Installs a downloaded package and loads it; needs [start] first. */
    suspend fun install(file: File, cloudUuid: String, name: String, version: String) = withContext(thread) {
        check(started) { _status.value ?: "The plugin runtime is not running" }
        val result = JSONObject(PluginNative.install(file.path, cloudUuid, name, version))
        apply(result)
        result.optString("error").takeIf { it.isNotEmpty() }?.let { throw IOException(it) }
        Unit
    }

    /** Installs a user-selected offline wheel through Orca's normal local loader. */
    suspend fun installLocal(file: File) = withContext(thread) {
        check(started) { _status.value ?: "The plugin runtime is not running" }
        require(file.isFile && file.length() in 1..(128L * 1024 * 1024)) { "Invalid extension package size" }
        val result = JSONObject(PluginNative.installLocal(file.path))
        apply(result)
        result.optString("error").takeIf { it.isNotEmpty() }?.let { throw IOException(it) }
        Unit
    }

    /** A bundled package is still installed only by an explicit user action. */
    suspend fun installBundled(context: Context) {
        val temporary = withContext(Dispatchers.IO) {
            val manifest = JSONObject(context.assets.open("extensions/manifest.json").bufferedReader().use { it.readText() })
            require(manifest.getInt("schema_version") == 1)
            val name = manifest.getString("filename")
            require(name.endsWith(".whl") && name.length <= 240 && '/' !in name && '\\' !in name)
            val folder = java.nio.file.Files.createTempDirectory(context.cacheDir.toPath(), "orca-bundled-").toFile()
            val file = File(folder, name)
            try {
                copyAsset(context, "extensions/$name", manifest.getString("sha256"), file)
                require(file.length() == manifest.getLong("bytes")) { "Bundled extension size differs from its manifest" }
                file
            } catch (error: Exception) { folder.deleteRecursively(); throw error }
        }
        try {
            if (!isStarted) start(context, File(context.filesDir, "data"), "")
            installLocal(temporary)
        } finally { withContext(Dispatchers.IO) { temporary.parentFile?.deleteRecursively() } }
    }

    /** Unloads a plugin and deletes its package; its settings stay, as on the desktop. */
    suspend fun remove(pluginKey: String) = withContext(thread) {
        check(started) { _status.value ?: "The plugin runtime is not running" }
        val result = JSONObject(PluginNative.remove(pluginKey))
        apply(result)
        result.optString("error").takeIf { it.isNotEmpty() }?.let { throw IOException(it) }
        Unit
    }

    suspend fun openPage(pluginKey: String, capability: String): String = withContext(thread) {
        val result = JSONObject(PluginNative.pageOpen(pluginKey, capability))
        result.optString("error").takeIf { it.isNotEmpty() }?.let { throw IOException(it) }
        result.getString("html")
    }

    /** A window.orca.postMessage() from the page; runs the plugin's on_message off the caller's thread. */
    suspend fun pageMessage(pluginKey: String, capability: String, json: String) = withContext(thread) {
        val result = JSONObject(PluginNative.pageMessage(pluginKey, capability, json))
        result.optString("error").takeIf { it.isNotEmpty() }?.let { Log.w(TAG, "page message: $it") }
        Unit
    }

    /** A capability's stored settings and its own settings page (empty when it has none). */
    data class Config(val config: String, val customHtml: String, val error: String)

    suspend fun openConfig(pluginKey: String, capability: Capability): Config = withContext(thread) {
        val r = JSONObject(PluginNative.configOpen(pluginKey, capability.name, capability.type))
        if (!r.has("config")) throw IOException(r.optString("error"))
        Config(r.get("config").toString(), r.optString("custom_html"), r.optString("error"))
    }

    /** Saves [config] (JSON text), or restores the plugin's defaults when null; returns what was stored. */
    suspend fun saveConfig(pluginKey: String, capability: Capability, config: String?): String = withContext(thread) {
        val r = JSONObject(
            if (config == null) PluginNative.configRestore(pluginKey, capability.name, capability.type)
            else PluginNative.configSave(pluginKey, capability.name, capability.type, config),
        )
        if (!r.optBoolean("ok")) throw IOException(r.optString("error"))
        r.get("config").toString()
    }

    suspend fun closePage(pluginKey: String, capability: String) = withContext(thread) { PluginNative.pageClose(pluginKey, capability) }

    /** Composition disposal cancels its own scope; the runtime owns this join. */
    fun closeDisposedPage(pluginKey: String, capability: String) = lifetime.launch {
        runCatching { PluginNative.pageClose(pluginKey, capability) }
            .onFailure { Log.w(TAG, "Plugin page cleanup did not complete", it) }
    }

    /**
     * Runs the slicing-pipeline plugins the sliced config selects on an exported G-code file, in
     * place (desktop: PostProcessor run_post_process_plugins). Returns the plugins' messages.
     */
    suspend fun postProcess(plate: Int, gcode: File, host: String, outputName: String, printerAgent: String): List<String> = withContext(thread) {
        if (!started) return@withContext emptyList()
        val result = JSONObject(PluginNative.postProcess(plate, gcode.path, host, outputName, printerAgent))
        result.optString("error").takeIf { it.isNotEmpty() }?.let { throw IOException(it) }
        val messages = result.optJSONArray("messages") ?: JSONArray()
        (0 until messages.length()).mapNotNull { i ->
            val m = messages.getJSONObject(i)
            val r = m.optJSONObject("result")
            Log.i(TAG, "post-process ${m.optString("capability")}: ${r?.optString("status")} ${r?.optString("message").orEmpty()}")
            r?.optString("message")?.takeIf { it.isNotEmpty() }
        }
    }

    private fun apply(result: JSONObject) {
        _status.value = result.optString("error").takeIf { it.isNotEmpty() }
        val arr = result.optJSONArray("plugins") ?: return
        _plugins.value = (0 until arr.length()).map { i ->
            val p = arr.getJSONObject(i)
            val caps = p.optJSONArray("capabilities") ?: JSONArray()
            Plugin(
                p.optString("key"), p.optString("name"), p.optString("version"), p.optString("cloud_uuid"),
                p.optBoolean("loaded"), p.optString("error"),
                (0 until caps.length()).map { j ->
                    val c = caps.getJSONObject(j)
                    Capability(c.optString("name"), c.optString("type"), c.optBoolean("enabled"), c.optBoolean("config_ui"))
                },
            )
        }
    }

    /** Extracts the pinned APK runtime assets, then loads their native dependencies. */
    private fun preparePythonHome(context: Context, dataDir: File) {
        val manifest = context.assets.open("python/runtime").bufferedReader().use { it.readText() }
        val lines = manifest.lines().map { it.trim().split(' ') }.filter { it.size > 1 }
        if (lines.none { it[0] == "asset" } || lines.any { it[0] == "fetch" })
            throw IOException("This build lacks the offline Python runtime assets")
        val home = File(dataDir, "python")
        val stamp = File(home, ".runtime")
        if (!(stamp.exists() && stamp.readText() == manifest)) {
            val staging = File(dataDir, "python.part")
            staging.deleteRecursively()
            val root = staging.canonicalPath + File.separator
            for (asset in lines.filter { it[0] == "asset" }) {
                val (_, key, assetPath, sha256) = asset
                // "file <key> <entry> <dest>" and "dir <key> <prefix> <dest prefix>" pick what to keep.
                val files = lines.filter { it[0] == "file" && it[1] == key }.associate { it[2] to it[3] }
                val dirs = lines.filter { it[0] == "dir" && it[1] == key }.map { it[2] to it[3] }
                val zipFile = File(dataDir, "python-$key.zip")
                try {
                    copyAsset(context, assetPath, sha256, zipFile)
                    ZipInputStream(zipFile.inputStream().buffered()).use { zip ->
                        while (true) {
                            val entry = zip.nextEntry ?: break
                            if (entry.isDirectory) continue
                            val dest = files[entry.name]
                                ?: dirs.firstOrNull { entry.name.startsWith(it.first) }?.let { it.second + entry.name.removePrefix(it.first) }
                                ?: continue
                            val out = File(staging, dest)
                            if (!out.canonicalPath.startsWith(root)) throw IOException("Bad entry ${entry.name}")
                            out.parentFile?.mkdirs()
                            out.outputStream().use { zip.copyTo(it) }
                        }
                    }
                } finally {
                    zipFile.delete()
                }
            }
            File(staging, ".runtime").writeText(manifest)
            home.deleteRecursively()
            if (!staging.renameTo(home)) throw IOException("Cannot install the Python runtime in $home")
        }
        for (load in lines.filter { it[0] == "load" }) System.load(File(home, load[1]).path)
    }

    /** Verifies a pinned APK asset before extraction. No runtime download fallback. */
    private fun copyAsset(context: Context, path: String, sha256: String, out: File) {
        val digest = java.security.MessageDigest.getInstance("SHA-256")
        context.assets.open(path).use { input -> out.outputStream().use { output ->
            val buffer = ByteArray(65536)
            var total = 0L
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                total += count
                if (total > 64L * 1024 * 1024) throw IOException("Python runtime asset exceeds its limit")
                digest.update(buffer, 0, count)
                output.write(buffer, 0, count)
            }
        } }
        val actual = digest.digest().joinToString("") { "%02x".format(it) }
        if (actual != sha256) throw IOException("Python runtime asset checksum failed")
    }

    private const val TAG = "OrcaPlugins"
}
