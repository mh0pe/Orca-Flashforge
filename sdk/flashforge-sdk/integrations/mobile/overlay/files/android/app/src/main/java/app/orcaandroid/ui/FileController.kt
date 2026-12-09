package app.orcaandroid.ui

import android.content.Intent
import android.net.Uri
import app.orcaandroid.R
import app.orcaandroid.core.FilamentSlot
import app.orcaandroid.core.Mix
import app.orcaandroid.core.PresetType
import app.orcaandroid.ui.FilamentChoice
import app.orcaandroid.core.Scene
import app.orcaandroid.core.RecentFile
import app.orcaandroid.core.SessionFiles
import app.orcaandroid.net.FilamentProfiles
import app.orcaandroid.net.ModelDownloads
import app.orcaandroid.plugins.Plugins
import java.io.File
import java.util.zip.ZipFile
import org.json.JSONObject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

/** Opening models, projects and G-code, saving and exporting, and the recent files. */
/** Mesh files a zip with an OpenSCAD design ships as pre-rendered variants of it. */
private val VARIANT_EXTENSIONS = setOf("stl", "obj", "3mf", "step", "stp", "amf")

class FileController(
    private val store: Store,
    private val presets: PresetController,
    private val scene: SceneController,
    private val slicing: SliceController,
) {
    private val engine = store.engine
    private val settings = store.settings
    private val resources = store.resources
    var scad: ScadController? = null
    private val outDir get() = File(store.app.cacheDir, "out").apply { mkdirs() }

    /** Opens models (appended to the plate), a project (replacing the scene) or a G-code file (preview). */
    fun openModels(uris: List<Uri>, append: Boolean = true) = store.launch(store.str(R.string.loading_model)) {
        if (uris.isEmpty()) return@launch
        val imported = uris.map { resources.importFile(it) }
        // A zip (a model site's download, "open with") opens the model files inside it.
        val unpacked = withContext(Dispatchers.IO) { imported.map { ModelDownloads.modelFiles(it) } }
        // glTF / GLB / PLY / OFF are converted to a 3MF, with colors snapped to the filament slots.
        val slotColors = store.value.device.filaments.map { app.orcaandroid.core.MeshConvert.parseColor(it.color) }
        var failedConvert = 0
        var tooLarge: Long? = null
        val all = withContext(Dispatchers.IO) {
            unpacked.flatten().mapNotNull { f ->
                if (f.extension.lowercase() !in app.orcaandroid.core.MeshConvert.EXTENSIONS) f
                else try {
                    app.orcaandroid.core.MeshConvert.convert(f, slotColors) ?: run { failedConvert++; null }
                } catch (e: app.orcaandroid.core.MeshConvert.TooManyTrianglesException) {
                    tooLarge = e.triangles
                    null
                }
            }
        }
        val tooLargeCount = tooLarge
        if (tooLargeCount != null) store.toast(store.str(R.string.mesh_too_large, String.format(java.util.Locale.US, "%.1f", tooLargeCount / 1e6)))
        else if (failedConvert > 0) store.toast(store.str(R.string.mesh_convert_failed))
        if (all.isEmpty()) {
            // A conversion message above already says why nothing opened.
            if (tooLarge == null && failedConvert == 0) store.toast(store.str(R.string.models_no_files))
            return@launch
        }
        // OpenSCAD sources open in the editor; with several (a design and its libraries), the one no other includes.
        val sources = all.filter { it.name.endsWith(".scad", true) }
        if (sources.isNotEmpty()) {
            val texts = sources.associateWith { runCatching { it.readText() }.getOrDefault("") }
            val main = sources.firstOrNull { f -> texts.none { (o, t) -> o != f && Regex("""(include|use)\s*<([^>]*/)?${Regex.escape(f.name)}\s*>""").containsMatchIn(t) } }
            scad?.openFile(main ?: sources.first())
        }
        // A zip with a design (Thingiverse's Customizer things) ships pre-rendered variants of it: those stay off
        // the plate (the editor places the design), behind an Add button on the message bar.
        val variants = unpacked.filterIndexed { i, list -> imported[i].name.endsWith(".zip", true) && list.any { it in sources } }
            .flatten().filter { it !in sources && it.extension.lowercase() in VARIANT_EXTENSIONS }
        if (variants.isNotEmpty()) store.toast(store.app.resources.getQuantityString(R.plurals.scad_zip_variants, variants.size, variants.size),
            MessageAction(store.str(R.string.add)) { addVariants(variants) })
        val files = all - sources.toSet() - variants.toSet()
        if (files.isEmpty()) return@launch
        files.firstOrNull { it.name.endsWith(".gcode", true) || it.name.endsWith(".gco", true) }?.let {
            slicing.viewGcodeFile(it)
            return@launch
        }
        val project = files.singleOrNull()?.takeIf { it.name.endsWith(".3mf", true) && isProject(it) }
        // A project onto a plate with objects: open it as a project (its plates, settings, filaments) or import its models.
        if (project != null && (!append || store.value.workspace.scene.isEmpty || askOpenAsProject(project.name))) {
            openProjectFile(project, uris.first())
            return@launch
        }
        val s = if (store.value.workspace.scene.isEmpty) engine.loadModels(files.map { it.path }, append = append, plate = store.value.workspace.activePlate).also { store.applyScene(it) }
        else {
            // Objects already in the project stay where they are: each new file gets a plate of its own (user, 2026-10-14).
            var last = store.value.workspace.scene
            for (f in files) {
                useEmptyPlate()
                last = engine.loadModels(listOf(f.path), append = true, plate = store.value.workspace.activePlate)
                store.applyScene(last)
            }
            last
        }
        uris.forEachIndexed { i, u -> if (unpacked[i].any { it in files }) rememberRecent(u, imported[i].name, false) }
        store.update { it.copy(workspace = it.workspace.copy(selection = Selection(s.objects.lastIndex), multiSelection = emptyList()), chrome = it.chrome.copy(screen = Screen.PREPARE)) }
    }

    private fun Scene.plateEmpty(plate: Int) = objects.none { o -> o.instances.any { it.plate == plate } }

    /** The plate a new file goes on: the active plate if it is empty, else the first empty one, else a new one. */
    private suspend fun useEmptyPlate() {
        val s = store.value.workspace.scene
        if (s.plates.isEmpty() || s.plateEmpty(store.value.workspace.activePlate)) return
        val free = s.plates.indices.firstOrNull { s.plateEmpty(it) }
        if (free != null) { store.update { it.copy(workspace = it.workspace.copy(activePlate = free)) }; return }
        // At the plate limit the file stays on the active plate.
        val added = runCatching { engine.addPlate() }.getOrNull() ?: return
        store.applyScene(added)
        store.update { it.copy(workspace = it.workspace.copy(activePlate = added.plates.lastIndex)) }
    }

    private fun addVariants(files: List<File>) = store.launch(store.str(R.string.loading_model)) {
        val s = engine.loadModels(files.map { it.path }, append = true, plate = store.value.workspace.activePlate)
        store.applyScene(s)
        store.update { it.copy(workspace = it.workspace.copy(selection = Selection(s.objects.lastIndex), multiSelection = emptyList()), design = it.design.copy(scadHidden = true), chrome = it.chrome.copy(screen = Screen.PREPARE)) }
    }

    /**
     * Opens a file a model site hands over: [fetch] downloads or saves it (off the main thread);
     * a zip opens the model files inside it.
     */
    fun openDownloaded(busy: String, fetch: () -> File) = store.launch(busy) {
        val file = withContext(Dispatchers.IO) { fetch() }
        // Filament profiles (3D Filament Profiles and the like) go to the preset import instead.
        if (withContext(Dispatchers.IO) { ModelDownloads.isPresetFile(file) }) {
            val (printers, setup) = engine.importPresets(listOf(file.path))
            store.update { it.copy(device = it.device.copy(printers = printers, setup = setup)) }
            store.toast(store.app.resources.getQuantityString(R.plurals.presets_imported, 1, 1))
            return@launch
        }
        openModels(listOf(Uri.fromFile(file)))
    }

    /** 3MF files with a desktop project config are opened as projects (with plates and settings). */
    private fun isProject(file: File): Boolean = runCatching {
        ZipFile(file).use { z -> z.getEntry("Metadata/project_settings.config") != null }
    }.getOrDefault(false)

    fun openProject(uri: Uri) = store.launch(store.str(R.string.opening_project)) { openProjectFile(resources.importFile(uri), uri) }

    private suspend fun openProjectFile(file: File, uri: Uri?) {
        val (loaded, info) = engine.loadProject(file.path)
        val s = store.value
        // Use the project's presets where they exist here, with its setting changes on top.
        // A file the user opens or downloads never switches the printer (a MakerWorld project for another printer
        // or nozzle would slice for the wrong machine; user 2026-10-15). Only the session restore brings its printer back.
        val projectPrinter = s.device.printers.firstOrNull { it.name == info.printer }?.name
        val printer = if (uri == null) projectPrinter ?: s.device.printer else s.device.printer ?: projectPrinter
        if (uri != null && info.printer.isNotBlank() && s.device.printer != null && info.printer != s.device.printer)
            store.toast(store.str(R.string.project_printer_kept, info.printer, s.device.printer))
        var filaments = PresetController.withColors(info.filaments.mapIndexed { i, name ->
            FilamentSlot(name, info.filamentColors.getOrNull(i)?.ifBlank { null }, info.filamentOverrides.getOrNull(i).orEmpty())
        })
        // A project the user opens may bring its own filaments, which would undo their syncs and edits: they choose.
        val mine = s.device.filaments
        if (uri != null && filaments.isNotEmpty() && mine.isNotEmpty() && filaments.map { it.preset to it.color } != mine.map { it.preset to it.color }) {
            val mode = s.device.projectFilaments.takeIf { it != "ask" } ?: askFilaments(mine, filaments)
            filaments = when (mode) {
                "mine" -> List(filaments.size) { mine.getOrNull(it) ?: mine.last() }
                // Both: the project's slots stay where its objects use them; mine that it lacks come after.
                "both" -> filaments + mine.filter { m -> filaments.none { it.preset == m.preset && it.color.equals(m.color, true) } }
                else -> filaments
            }
        }
        if (printer != null) presets.selectPrinterNow(printer, info.print, filaments.ifEmpty { null })
        store.update { st ->
            val slots = if (filaments.isEmpty()) st.device.filaments
            else filaments.mapIndexed { i, f ->
                // Keep the AMS tray, surface look and mix selectPrinterNow found for the slot.
                val same = st.device.filaments.getOrNull(i)?.takeIf { it.preset == f.preset }
                if (st.device.setup?.filaments?.any { it.name == f.preset } == true) f.copy(source = same?.source, look = same?.look, overrides = Mix.carry(f, same))
                else f.copy(preset = st.device.filaments.first().preset)
            }
            st.copy(device = st.device.copy(filaments = slots, overrides = if (info.printOverrides.isEmpty()) st.device.overrides else st.device.overrides + (PresetType.PRINT to info.printOverrides)))
        }
        presets.refreshPresetValues(listOf(PresetType.FILAMENT, PresetType.PRINT))
        store.applyScene(loaded, dirty = false)
        uri?.let { rememberRecent(it, file.name, true) }
        store.update { it.copy(workspace = it.workspace.copy(selection = null, multiSelection = emptyList(), projectName = file.name.removeSuffix(".3mf"), projectDirty = false), chrome = it.chrome.copy(screen = Screen.PREPARE)) }
    }

    private var filamentAnswer: kotlinx.coroutines.CompletableDeferred<String>? = null

    /** Asks whether to keep the app's filaments ("mine"), take the project's ("project") or both; waits for the answer. */
    private suspend fun askFilaments(mine: List<FilamentSlot>, project: List<FilamentSlot>): String {
        val answer = kotlinx.coroutines.CompletableDeferred<String>()
        filamentAnswer = answer
        store.update { it.copy(chrome = it.chrome.copy(filamentChoice = FilamentChoice(mine, project))) }
        return answer.await()
    }

    private var openAnswer: kotlinx.coroutines.CompletableDeferred<Boolean>? = null

    /** Asks whether a project file replaces the current project (true) or only adds its models; waits for the answer. */
    private suspend fun askOpenAsProject(name: String): Boolean {
        val answer = kotlinx.coroutines.CompletableDeferred<Boolean>()
        openAnswer = answer
        store.update { it.copy(chrome = it.chrome.copy(projectOrImport = name)) }
        return answer.await()
    }

    fun answerOpenAsProject(asProject: Boolean) {
        store.update { it.copy(chrome = it.chrome.copy(projectOrImport = null)) }
        openAnswer?.complete(asProject)
        openAnswer = null
    }

    /** The dialog's answer; [remember] makes it the standing choice. */
    fun answerFilaments(mode: String, remember: Boolean) {
        if (remember) {
            store.settings.projectFilaments = mode
            store.update { it.copy(device = it.device.copy(projectFilaments = mode)) }
        }
        store.update { it.copy(chrome = it.chrome.copy(filamentChoice = null)) }
        filamentAnswer?.complete(mode)
        filamentAnswer = null
    }

    // --- Session: the app comes back as it was left, even after Android ended the process ---------------

    private val session by lazy { SessionFiles(File(store.app.filesDir, "session").apply { mkdirs() }) }
    /** Auto-save and the save on going to the background share the temporary file. */
    private val sessionLock = Mutex()
    /**
     * True once the session restore has run to an end: it succeeded, found no session, or failed and quarantined the
     * bad pair (the current session is then absent and the pair is safe in `session.bad.*`). An empty plate deletes
     * the saved session only then; before the restore has run, or while it is cancelled, an empty plate is not the
     * user's doing.
     */
    @Volatile private var sessionLoadedOrAbsent = false

    /** Saves the scene, presets and setting changes as a project (called when the app goes to the background). */
    suspend fun saveSession() = sessionLock.withLock {
        val s = store.value
        if (s.chrome.phase != Phase.READY) return
        // A calibration test cannot be resumed from a project; an empty plate needs no session.
        if (s.workspace.scene.isEmpty || s.workspace.calibration != null) {
            if (sessionLoadedOrAbsent) withContext(Dispatchers.IO) { session.clear() }
            return@withLock
        }
        presets.syncSelection()
        engine.saveProject(session.tmpProject.path)
        val info = JSONObject().apply {
            put("projectName", s.workspace.projectName ?: "")
            put("projectDirty", s.workspace.projectDirty)
            put("activePlate", s.workspace.activePlate)
        }.toString()
        val saved = withContext(Dispatchers.IO) { session.commit(info) }
        if (!saved) noteCrashReport("Session save failed: the new session could not replace the old one (the old one was kept).")
    }

    /** Restores the last session if the engine has no scene (a fresh start of the process). */
    suspend fun restoreSession() {
        if (!store.value.workspace.scene.isEmpty) return
        withContext(Dispatchers.IO) { session.recoverInterrupted() }
        if (!session.project.exists()) {
            sessionLoadedOrAbsent = true
            // A pair kept from an earlier failed restore is still offered.
            if (session.hasBad()) store.update { it.copy(chrome = it.chrome.copy(sessionBad = true)) }
            return
        }
        val info = runCatching { JSONObject(session.info.readText()) }.getOrNull()
        try {
            openProjectFile(session.project, null)
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (e: Exception) {
            android.util.Log.w("Orca", "session not restored", e)
            withContext(Dispatchers.IO) { session.quarantine() }
            sessionLoadedOrAbsent = true
            store.update { it.copy(chrome = it.chrome.copy(sessionBad = true)) }
            return
        }
        sessionLoadedOrAbsent = true
        store.update {
            it.copy(
                workspace = it.workspace.copy(activePlate = (info?.optInt("activePlate") ?: 0).coerceIn(0, (it.workspace.scene.plates.size - 1).coerceAtLeast(0)), projectName = info?.optString("projectName")?.ifBlank { null }, projectDirty = info?.optBoolean("projectDirty") ?: true),
            )
        }
    }

    /** "Try again" on the notice: the kept session becomes the session again and is restored. */
    fun retryBadSession() = store.launch(store.str(R.string.loading_model)) {
        // Reopening replaces the scene, so it only runs on an empty plate; the notice stays until then.
        if (!store.value.workspace.scene.isEmpty) {
            store.toast(store.str(R.string.session_retry_empty_plate))
            return@launch
        }
        store.update { it.copy(chrome = it.chrome.copy(sessionBad = false)) }
        sessionLock.withLock {
            if (!withContext(Dispatchers.IO) { session.restoreBad() }) return@launch
            sessionLoadedOrAbsent = false
            restoreSession()
        }
    }

    /** "Discard" on the notice: the kept session is deleted. */
    fun discardBadSession() {
        store.update { it.copy(chrome = it.chrome.copy(sessionBad = false)) }
        store.launch { sessionLock.withLock { withContext(Dispatchers.IO) { session.discardBad() } } }
    }

    /** Adds a line to the crash report file the app shows on the next start. */
    private suspend fun noteCrashReport(text: String) = withContext(Dispatchers.IO) {
        runCatching { File(store.app.filesDir, "crash_report.txt").appendText(text + "\n") }
    }

    fun newProject() = store.launch {
        scene.deleteAll()?.join()
        if (store.value.workspace.calibration != null) store.applyScene(engine.calibStop())
        // Like the desktop, a new project starts with one plate.
        val extra = (1 until store.value.workspace.scene.plates.size).toList()
        if (extra.isNotEmpty()) store.applyScene(engine.deletePlates(extra))
        store.update { it.copy(workspace = it.workspace.copy(activePlate = 0, projectName = null, projectDirty = false, calibration = null), slicing = it.slicing.copy(results = emptyMap(), external = null, sliceError = null, fitIssue = null)) }
    }

    fun saveProject(target: Uri) = store.launch(store.str(R.string.saving_project)) {
        presets.syncSelection()
        val tmp = File(outDir, "project.3mf")
        engine.saveProject(tmp.path)
        if (!copyTo(tmp, target)) return@launch
        val name = resources.displayName(target).removeSuffix(".3mf")
        rememberRecent(target, "$name.3mf", true)
        store.update { it.copy(workspace = it.workspace.copy(projectName = name, projectDirty = false)) }
        store.toast(store.str(R.string.project_saved))
    }

    fun exportStl(target: Uri, plate: Int) = store.launch(store.str(R.string.saving)) {
        val tmp = File(outDir, "export.stl")
        engine.exportStl(tmp.path, plate)
        if (!copyTo(tmp, target)) return@launch
        store.toast(store.str(R.string.saved))
    }

    /** File name for the G-code of [plate]: project or first object name, with the plate if there are several. */
    fun gcodeFileName(plate: Int = store.value.slicing.previewPlate): String {
        val s = store.value
        val base = s.workspace.projectName ?: s.workspace.scene.objectsOn(plate).firstOrNull()?.name?.substringBeforeLast('.') ?: "plate"
        return if (s.workspace.scene.plates.size > 1) "${base}_plate${plate + 1}.gcode" else "$base.gcode"
    }

    fun saveGcode(target: Uri) = store.launch(store.str(R.string.saving)) {
        val file = exportedGcode("File") ?: return@launch
        if (!copyTo(file, target)) return@launch
        toastSaved()
    }

    /**
     * The shown G-code as it leaves the app: a working copy with the G-code step of the
     * slicing-pipeline plugins applied, as the desktop's PostProcessor does on each export and
     * upload. [host] is "File" for files, else the printer type. Null without a result.
     */
    suspend fun exportedGcode(host: String, outputName: String = gcodeFileName(), printerAgent: String? = null): File? {
        val s = store.value
        // A caller uploading to a captured connection supplies its route. File
        // exports capture the current selection once, before the first await.
        val resolvedAgent = printerAgent ?: s.device.connection?.exportAgentId().orEmpty()
        pluginMessages = emptyList()
        val r = s.slicing.shownResult ?: return null
        if (r.external) return File(r.gcodeFile)
        val copy = File(outDir, "export.gcode")
        withContext(Dispatchers.IO) { File(r.gcodeFile).copyTo(copy, overwrite = true) }
        pluginMessages = Plugins.postProcess(s.slicing.previewPlate, copy, host, outputName, resolvedAgent)
        pluginMessages.forEach { store.toast(it) }
        return copy
    }

    /** Opens the shown slice result in 3D Filament Profiles' print log (pick spools, subtract). */
    fun logPrintToFilamentProfiles() = store.launch {
        val s = store.value
        val r = s.slicing.shownResult ?: return@launch
        val url = withContext(Dispatchers.IO) { FilamentProfiles.printLogUrl(File(r.gcodeFile), gcodeFileName(), s.slicing.previewPlate + 1) }
            ?: return@launch store.toast(store.str(R.string.fp_no_usage))
        store.update { it.copy(workspace = it.workspace.copy(tool = Tool.None), chrome = it.chrome.copy(modelsUrl = url, screen = Screen.MODELS)) }
    }

    /** Messages of the slicing-pipeline plugins from the last [exportedGcode]. */
    private var pluginMessages = emptyList<String>()

    /** "Saved", keeping the plugins' messages of that export visible below it. */
    private fun toastSaved() = store.toast((listOf(store.str(R.string.saved)) + pluginMessages).joinToString("\n"))

    /** Saves the preview plate as a sliced-plate archive (.gcode.3mf, as Bambu printers and the desktop use). */
    fun saveGcode3mf(target: Uri) = store.launch(store.str(R.string.saving)) {
        val archive = exportGcode3mf() ?: return@launch
        if (!copyTo(archive, target)) return@launch
        toastSaved()
    }

    /** Writes the shown slice result as .gcode.3mf into the cache; null without a result. */
    suspend fun exportGcode3mf(host: String = "File", printerAgent: String? = null): File? {
        val plate = store.value.slicing.previewPlate
        val gcode = exportedGcode(host, gcodeFileName().removeSuffix(".gcode") + ".gcode.3mf", printerAgent) ?: return null
        val sliced = store.value.slicing.shownResult?.gcodeFile ?: gcode.path
        return File(outDir, "export.gcode.3mf").also { engine.exportGcode3mf(plate, gcode.path, it.path, sliced) }
    }

    fun openRecent(recent: RecentFile) = store.launch {
        val uri = Uri.parse(recent.uri)
        val readable = withContext(Dispatchers.IO) { runCatching { store.app.contentResolver.openInputStream(uri)?.use { true } ?: false }.getOrDefault(false) }
        if (!readable) {  // moved, deleted, cache purged or access revoked: drop the entry instead of an error dialog
            removeRecent(recent)
            store.toast(store.str(R.string.recent_missing, recent.name))
            return@launch
        }
        if (recent.isProject) openProject(uri) else openModels(listOf(uri))
    }

    fun removeRecent(recent: RecentFile) {
        settings.recents = settings.recents.filter { it.uri != recent.uri }
        store.update { it.copy(chrome = it.chrome.copy(recents = settings.recents)) }
    }

    private fun rememberRecent(uri: Uri, name: String, project: Boolean) {
        // Keep access to documents across restarts where the provider allows it.
        runCatching { store.app.contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION) }
        settings.addRecent(RecentFile(uri.toString(), name, project, System.currentTimeMillis()))
        store.update { it.copy(chrome = it.chrome.copy(recents = settings.recents)) }
    }

    /** Copies [file] to [target]; false (with a "Not saved" toast) when the bytes written differ from the source length. */
    private suspend fun copyTo(file: File, target: Uri): Boolean {
        val written = withContext(Dispatchers.IO) {
            store.app.contentResolver.openOutputStream(target, "wt")!!.use { out -> file.inputStream().use { it.copyTo(out) } }
        }
        if (written == file.length()) return true
        store.toast(store.str(R.string.not_saved))
        return false
    }
}
