package app.orcaandroid.ui

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import app.orcaandroid.CrashReport
import app.orcaandroid.R
import app.orcaandroid.ai.McpServer
import app.orcaandroid.ai.McpTools
import app.orcaandroid.core.AI_TOOLS_PORT
import app.orcaandroid.core.ThemeMode
import app.orcaandroid.core.Translator
import app.orcaandroid.scad.ScadDesign
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Entry point of the UI to the app's state and actions. The native engine keeps the scene and
 * presets; [state] mirrors what the UI needs. Actions are grouped by topic into controllers that
 * share one [Store].
 */
class AppViewModel(app: Application) : AndroidViewModel(app) {

    private val store = Store(app, viewModelScope)

    val state: StateFlow<UiState> = store.state.asStateFlow()

    val device = DeviceController(store)
    val presets = PresetController(store, device)
    val scene = SceneController(store, presets)
    val slicing = SliceController(store, presets)
    val files = FileController(store, presets, scene, slicing)
    val scad = ScadController(store)
    val shapes = ShapeController(store, scad)

    /** MCP server for AI clients (Settings > AI tools); runs while this view model lives and the switch is on. */
    private val aiTools = McpTools(store, scad, shapes, presets, slicing)
    private val mcp = McpServer(AI_TOOLS_PORT, { store.settings.aiToken }, aiTools)

    /** Desktop translations of option labels for the device language. */
    var translator: Translator = Translator.NONE
        private set

    init {
        device.files = files
        files.scad = scad
        scene.freezeObject = ::freezeObject
        viewModelScope.launch {
            runCatching { start() }
                .onFailure { e -> store.update { it.copy(chrome = it.chrome.copy(phase = Phase.SETUP, error = e.message ?: e.toString())) } }
        }
        viewModelScope.launch { autoSave() }
        viewModelScope.launch { slicing.autoSlice() }
        viewModelScope.launch { awaitReady(); if (store.settings.aiTools) setAiTools(true) }
        viewModelScope.launch {
            store.container.printerStatus.collect { s ->
                store.update { it.copy(device = it.device.copy(printerStatus = s)) }
                s?.nozzleDiameter?.let(presets::recordNozzle)
            }
        }
        // The Build workspace's object, for the engine's per-volume selection ids; the focus room's mesh tools use it too (isolate view).
        viewModelScope.launch {
            store.state.map { it.isolated }.distinctUntilChanged().collect { scad.showBuild(it) }
        }
        watchRoom()
        viewModelScope.launch {
            val report = withContext(Dispatchers.IO) { runCatching { CrashReport.pending(store.app) }.getOrNull() }
            if (report != null) store.update { it.copy(chrome = it.chrome.copy(crashReport = report)) }
        }
    }

    fun dismissCrashReport() {
        CrashReport.clear(store.app)
        store.update { it.copy(chrome = it.chrome.copy(crashReport = null)) }
    }

    /** Unpacks the resources, starts the engine and loads the printers chosen before (or asks for them). */
    private suspend fun start() {
        val resources = store.resources
        translator = withContext(Dispatchers.IO) { Translator.load(store.app) }
        resources.prepare()
        store.engine.init(resources.resourcesDir, resources.dataDir)
        runCatching { store.engine.setUndoLimit(store.settings.undoLimit) }
        val vendors = withContext(Dispatchers.IO) { resources.availableVendors() }
        val selected = store.settings.selectedPrinters
        store.update { it.copy(device = it.device.copy(vendors = vendors, selectedPrinters = selected)) }
        val installed = resources.installedVendorIds()
        if (selected.isEmpty() || installed.none { id -> vendors.any { v -> v.id == id && !v.required } }) {
            store.update { it.copy(chrome = it.chrome.copy(phase = Phase.SETUP)) }
        } else {
            presets.reloadPresets(emptySet())
            runCatching { files.restoreSession() }.onFailure { android.util.Log.w("Orca", "session not restored", it) }
            store.update { it.copy(chrome = it.chrome.copy(phase = Phase.READY)) }
            startPlugins()
            presets.autoCheckProfileUpdates()
        }
    }

    /** Local extension hosting does not depend on an Orca Cloud account. */
    private fun startPlugins() = store.container.appScope.launch {
        val user = withContext(Dispatchers.IO) { runCatching { app.orcaandroid.net.OrcaCloud.user(store.app) }.getOrNull() }
        app.orcaandroid.plugins.Plugins.start(store.app, store.resources.dataDir, user?.id.orEmpty())
    }

    /** Waits until startup has finished (intents that arrive while the app starts). */
    suspend fun awaitReady() = state.first { it.chrome.phase == Phase.READY }

    // --- App-wide UI state ---------------------------------------------------------------------------

    fun dismissCoach() {
        store.settings.coachDismissed = true
        store.update { it.copy(chrome = it.chrome.copy(coachDismissed = true)) }
    }

    fun setScreen(screen: Screen) {
        if (screen != Screen.PREPARE && state.value.workspace.focus != null) closeRoom()
        store.update { it.copy(workspace = it.workspace.copy(tool = toolAfterScreenChange(it.chrome.screen, screen, it.workspace.tool)), chrome = it.chrome.copy(screen = screen)) }
    }

    // --- Focus room (docs/design/FOCUS-ROOM.md) ---------------------------------------------------------------------

    /** An entry's roomBegin is on its way: a second tap does not open the room twice. */
    private var roomOpening = false

    /**
     * "Edit shape": the engine's roomBegin first (the visit becomes one plate step), then the room on object [obj] with the
     * default tool, which today's calls open (the builder for a design, Push / pull for a mesh). Below the level that shows
     * Push / pull a mesh opens on Shapes through the toolbar's own wrap ([setRoomTool]); a visit that only wrapped is
     * discarded at Done ([leavesNothing]), so the mesh stays as it was unless shapes were added.
     */
    fun openRoom(obj: Int) {
        val s = state.value
        if (!s.chrome.focusRoom || !s.shows(Feature.SHAPE_BUILDER) || s.workspace.focus != null || roomOpening) return
        val o = s.workspace.scene.objects.getOrNull(obj)?.takeIf(::hasRoom) ?: return
        val kind = roomKind(o)
        roomOpening = true
        store.launch {
            try {
                store.applyScene(store.engine.roomBegin(), dirty = false)
            } finally {
                roomOpening = false
            }
            val tool = defaultRoomTool(kind, store.value.chrome.featureLevel)
            store.update { st ->
                st.copy(workspace = st.workspace.copy(
                    focus = FocusRoom(obj, o.name, tool, wrapOnly = kind == RoomKind.MESH),
                    selection = st.workspace.selection?.takeIf { it.obj == obj }?.copy(volume = -1) ?: Selection(obj),
                    multiSelection = emptyList(), contextMenu = null))
            }
            when {
                kind == RoomKind.DESIGN -> scad.editObject(obj)
                tool == RoomTool.PUSH_PULL -> scene.setTool(Tool.MeshEdit(kind = "face"))
                // The focus is set above, so the wrap runs in the room (its own plate step, then roomFloor) and Done waits for it.
                else -> setRoomTool(RoomTool.SHAPES)
            }
        }
    }

    /** "+ > Make a part": roomBegin, then a new design as today, inside a room that adopts its object once the first shape is on the plate. */
    fun makePart() {
        if (state.value.workspace.focus != null || roomOpening) return
        roomOpening = true
        store.launch {
            try {
                store.applyScene(store.engine.roomBegin(), dirty = false)
            } finally {
                roomOpening = false
            }
            store.update { st ->
                // No object of the plate stays selected: the room has none until its first shape is placed (watchRoom).
                st.copy(workspace = st.workspace.copy(focus = FocusRoom(-1, store.str(R.string.shape_new_name), RoomTool.SHAPES, created = true),
                    tool = Tool.None, contextMenu = null, selection = null, multiSelection = emptyList()))
            }
            scad.newShapes()
        }
    }

    /**
     * Done, the room's one exit (the strip's button, Back, Esc, a switch to another screen): lets the builder's pending render
     * land and closes the builder if open, drops the tool, then roomEnd (the visit is one plate step), and leaves the object
     * selected. Always keeps the work. A tool switch on its way (a wrap reading a big mesh) is finished first, so it can't land
     * after the visit ended; the builder's close renders an edit not on the plate yet ([ScadController.close]).
     */
    fun closeRoom(): Job = store.launch {
        if (state.value.workspace.focus == null) return@launch
        roomRoute?.join()
        if (state.value.workspace.focus == null) return@launch
        if (state.value.design.scad != null) scad.close()?.join()
        scene.setTool(Tool.None).join()
        scad.awaitIdle()
        // A visit that only wrapped a mesh (still a plain wrap) leaves nothing: the mesh as at entry, no plate step.
        val focus = state.value.workspace.focus
        val plain = ScadDesign.of(state.value.workspace.scene.objects.getOrNull(focus?.obj ?: -1))?.shapes?.isPlainWrap() == true
        val discard = focus?.leavesNothing(plain) == true
        try {
            store.applyScene(store.engine.roomEnd(discard), dirty = false)
        } finally {
            store.update { it.copy(workspace = it.workspace.copy(focus = null)) }
        }
    }

    /** A room tool switch is on its way (conversions take a moment): taps on the toolbar meanwhile are ignored; the toolbar shows a busy bar. */
    var roomRouting by androidx.compose.runtime.mutableStateOf(false)
        private set

    /** The running tool switch ([roomRouting]); [closeRoom] waits for it. */
    private var roomRoute: Job? = null

    /**
     * Section 5's routing table: the toolbar's tap on [tool]. A tool of the other family converts the object first.
     * A tool the feature level hides does nothing.
     */
    fun setRoomTool(tool: RoomTool) {
        if (state.value.workspace.focus == null || roomRouting || !state.value.shows(tool.feature())) return
        roomRouting = true
        roomRoute = store.launch {
            try {
                routeRoomTool(tool, confirmed = false)
            } finally {
                roomRouting = false
            }
        }
    }

    private suspend fun routeRoomTool(tool: RoomTool, confirmed: Boolean) {
        val f = state.value.workspace.focus ?: return
        val obj = store.value.workspace.scene.objects.getOrNull(f.obj)
        // A visit that has no object on the plate yet is a design in the builder.
        val design = f.obj < 0 || roomKind(obj) == RoomKind.DESIGN
        var wrapped = false
        // Steps already made in this visit (Undo is live above the floor): the visit is then more than a wrap.
        val dirtyBeforeWrap = store.value.workspace.scene.canUndo
        when (tool) {
            RoomTool.SHAPES, RoomTool.SKETCH, RoomTool.PUSH_PULL ->
                if (tool == RoomTool.PUSH_PULL && !design) scene.setTool(Tool.MeshEdit(kind = "face")).join()
                else {
                    if (!design) {
                        // Wrap (mesh -> design): lossless, no question; the builder's own history starts here.
                        scene.setTool(Tool.None).join()
                        scad.editMesh(f.obj).join()
                        if (roomKind(store.value.workspace.scene.objects.getOrNull(f.obj)) != RoomKind.DESIGN) return
                        store.applyScene(store.engine.roomFloor(), dirty = false)
                        wrapped = true
                    } else if (state.value.design.scad == null && f.obj >= 0) scad.editObject(f.obj).join()
                    shapes.setPushPull(tool == RoomTool.PUSH_PULL)
                    if (tool == RoomTool.SKETCH) shapes.addSketch()
                }
            RoomTool.RESHAPE, RoomTool.MESH_EDIT -> {
                if (f.obj < 0 || obj == null) return
                if (design) {
                    // Freeze (design -> mesh) is the one conversion that loses something: ask first, once per freeze.
                    if (!confirmed && ScadDesign.of(obj)?.shapes?.isPlainWrap() != true) {
                        store.update { it.copy(workspace = it.workspace.copy(freezeAsk = FreezeAsk(f.obj, obj.name, room = tool))) }
                        return
                    }
                    freezeObject(f.obj)
                }
                if (tool == RoomTool.RESHAPE) scene.openReshape().join() else scene.setTool(Tool.MeshEdit()).join()
            }
        }
        store.update { st ->
            val cur = st.workspace.focus ?: return@update st
            st.copy(workspace = st.workspace.copy(focus = cur.copy(tool = tool,
                wrapNote = wrapped && !cur.wrapNoted, wrapNoted = cur.wrapNoted || wrapped,
                wrapped = cur.wrapped || wrapped, wrapOnly = cur.wrapOnly && !(wrapped && dirtyBeforeWrap))))
        }
    }

    /**
     * Design -> mesh: closes the builder (its last render first) and clears the design tag as one undoable plate step; in a
     * room the plate history then starts here ([roomFloor]).
     */
    private suspend fun freezeObject(obj: Int) {
        if (state.value.design.scad != null) {
            scad.awaitIdle()
            scad.close()?.join()
        }
        store.applyScene(store.engine.setObjectModule(obj, "", undo = true))
        if (state.value.workspace.focus != null) {
            // A freeze is a change of the visit: it no longer ends as "nothing happened".
            store.update { it.copy(workspace = it.workspace.copy(focus = it.workspace.focus?.copy(wrapOnly = false))) }
            store.applyScene(store.engine.roomFloor(), dirty = false)
        }
    }

    /** "Keep as a fixed shape": freezes the object and opens the tool that was asked for. */
    fun confirmFreeze() {
        val ask = state.value.workspace.freezeAsk ?: return
        store.update { it.copy(workspace = it.workspace.copy(freezeAsk = null)) }
        roomRouting = true
        roomRoute = store.launch {
            try {
                if (ask.room != null) routeRoomTool(ask.room, confirmed = true)
                else {
                    freezeObject(ask.obj)
                    ask.tool?.let { scene.setTool(it).join() }
                }
            } finally {
                roomRouting = false
            }
        }
    }

    /** Cancel: the tool stays as it was. */
    fun cancelFreeze() = store.update { it.copy(workspace = it.workspace.copy(freezeAsk = null)) }

    /** The room follows its object: a scene whose object has another name (or none) closes it; a made part is adopted once it is on the plate. */
    private fun watchRoom() {
        viewModelScope.launch {
            store.state.map { s ->
                s.workspace.focus?.let { f ->
                    when {
                        roomGone(f, s.workspace.scene.objects) -> f to ROOM_GONE
                        f.created && f.obj < 0 -> s.buildObject?.let { f to it }
                        else -> null
                    }
                }
            }.distinctUntilChanged().collect { m ->
                val (f, obj) = m ?: return@collect
                if (obj == ROOM_GONE) closeRoom()
                else store.update { s ->
                    if (s.workspace.focus != f) s
                    else s.copy(workspace = s.workspace.copy(focus = f.copy(obj = obj, name = s.workspace.scene.objects.getOrNull(obj)?.name ?: f.name),
                        selection = Selection(obj), multiSelection = emptyList()))
                }
            }
        }
    }

    /** Shows [url] in the Models tab's browser. */
    fun openInModels(url: String) {
        if (state.value.workspace.focus != null) closeRoom()
        store.update { it.copy(workspace = it.workspace.copy(tool = Tool.None), chrome = it.chrome.copy(modelsUrl = url, screen = Screen.MODELS)) }
    }

    fun modelsUrlOpened() = store.update { it.copy(chrome = it.chrome.copy(modelsUrl = null)) }

    fun setThemeMode(mode: ThemeMode) {
        store.settings.themeMode = mode
        store.update { it.copy(chrome = it.chrome.copy(themeMode = mode)) }
    }

    fun setDynamicColor(on: Boolean) {
        store.settings.dynamicColor = on
        store.update { it.copy(chrome = it.chrome.copy(dynamicColor = on)) }
    }

    /** New colours; [persist] = false while a slider is still moving (saved when it's let go). */
    fun setThemeSpec(spec: app.orcaandroid.core.ThemeSpec, persist: Boolean = true) {
        if (persist) store.settings.themeSpec = spec
        store.update { it.copy(chrome = it.chrome.copy(themeSpec = spec)) }
    }

    /** Picks a colour preset; wallpaper colours would hide it, so they go off. */
    fun setThemePreset(key: String) {
        if (state.value.chrome.dynamicColor) setDynamicColor(false)
        setThemeSpec(state.value.chrome.themeSpec.copy(preset = key))
    }

    /** Design mode: the colour panel floats over the app; opened from More, it starts on Prepare. */
    fun setDesignMode(on: Boolean) = store.update {
        it.copy(chrome = it.chrome.copy(designMode = on, screen = if (on && it.chrome.screen == Screen.MORE) Screen.PREPARE else it.chrome.screen))
    }

    fun setUndoLimit(limit: Int) {
        store.settings.undoLimit = limit
        store.update { it.copy(chrome = it.chrome.copy(undoLimit = limit)) }
        store.sceneOp { store.engine.setUndoLimit(limit) }
    }

    fun setInterfaceSize(size: Float) {
        val snapped = app.orcaandroid.core.ViewDefaults.snapInterfaceSize(size)
        store.settings.interfaceSize = snapped
        store.update { it.copy(chrome = it.chrome.copy(interfaceSize = snapped)) }
    }

    fun setShowPlates(on: Boolean) {
        store.settings.showPlates = on
        store.update { it.copy(chrome = it.chrome.copy(showPlates = on)) }
    }

    fun setPanelTucked(on: Boolean) {
        store.settings.panelTucked = on
        store.update { it.copy(chrome = it.chrome.copy(panelTucked = on)) }
    }

    /** The settings panel's width in dp (0 = default). */
    fun setPanelWidth(dp: Float) {
        val w = dp.coerceAtLeast(0f)
        store.settings.panelWidth = w
        store.update { it.copy(chrome = it.chrome.copy(panelWidth = w)) }
    }

    /** The floating Slice button's spot as fractions of the free room (-1 = bottom right). */
    fun setSliceSpot(x: Float, y: Float) {
        store.settings.sliceX = x
        store.settings.sliceY = y
        store.update { it.copy(chrome = it.chrome.copy(sliceSpot = x.coerceAtMost(1f) to y.coerceAtMost(1f))) }
    }

    fun setPinchSpeed(speed: Float) {
        val v = speed.coerceIn(app.orcaandroid.core.ViewDefaults.PINCH_SPEEDS)
        store.settings.pinchSpeed = v
        store.update { it.copy(workspace = it.workspace.copy(pinchSpeed = v)) }
    }

    fun setWheelSpeed(speed: Float) {
        val v = speed.coerceIn(app.orcaandroid.core.ViewDefaults.WHEEL_SPEEDS)
        store.settings.wheelSpeed = v
        store.update { it.copy(workspace = it.workspace.copy(wheelSpeed = v)) }
    }

    fun setPlateHd(on: Boolean) {
        store.settings.plateHd = on
        store.update { it.copy(workspace = it.workspace.copy(plateHd = on)) }
    }

    fun setPlateUnderAlpha(v: Float) {
        val a = v.coerceIn(app.orcaandroid.core.ViewDefaults.PLATE_UNDER_ALPHAS)
        store.settings.plateUnderAlpha = a
        store.update { it.copy(workspace = it.workspace.copy(plateUnderAlpha = a)) }
    }

    fun setOverlayAlpha(v: Float) {
        val a = v.coerceIn(app.orcaandroid.core.ViewDefaults.OVERLAY_ALPHAS)
        store.settings.overlayAlpha = a
        store.update { it.copy(chrome = it.chrome.copy(overlayAlpha = a)) }
    }

    fun setPlateScale(v: Float) {
        val s = v.coerceIn(app.orcaandroid.core.ViewDefaults.PLATE_SCALES)
        store.settings.plateScale = s
        store.update { it.copy(chrome = it.chrome.copy(plateScale = s)) }
    }

    fun setOverlayScale(v: Float) {
        val s = v.coerceIn(app.orcaandroid.core.ViewDefaults.OVERLAY_SCALES)
        store.settings.overlayScale = s
        store.update { it.copy(chrome = it.chrome.copy(overlayScale = s)) }
    }

    fun setSliceScale(v: Float) {
        val s = v.coerceIn(app.orcaandroid.core.ViewDefaults.SLICE_SCALES)
        store.settings.sliceScale = s
        store.update { it.copy(chrome = it.chrome.copy(sliceScale = s)) }
    }

    fun setTextScale(v: Float) {
        val s = v.coerceIn(app.orcaandroid.core.ViewDefaults.TEXT_SCALES)
        store.settings.textScale = s
        store.update { it.copy(chrome = it.chrome.copy(textScale = s)) }
    }

    fun setFullscreenPortrait(on: Boolean) {
        store.settings.fullscreenPortrait = on
        store.update { it.copy(chrome = it.chrome.copy(fullscreenPortrait = on)) }
    }

    /** The plate switcher style; the retired chips style is stored as tabs. */
    fun setPlates(style: app.orcaandroid.core.PlateSwitcher) {
        store.settings.plates = style
        store.update { it.copy(chrome = it.chrome.copy(plates = store.settings.plates)) }
    }

    fun setPlatesOnHandle(on: Boolean) {
        store.settings.platesOnHandle = on
        store.update { it.copy(chrome = it.chrome.copy(platesOnHandle = on)) }
    }

    fun setToolsLeft(on: Boolean) {
        store.settings.toolsLeft = on
        store.update { it.copy(chrome = it.chrome.copy(toolsLeft = on)) }
    }

    /** The portrait tool row collapsed to the + button (long press on it). */
    fun setToolsCollapsed(on: Boolean) {
        store.settings.toolsCollapsed = on
        store.update { it.copy(chrome = it.chrome.copy(toolsCollapsed = on)) }
    }

    /** The portrait tool row's offset in dp (-1 = default), set by dragging it. */
    fun setToolsRow(x: Float, y: Float) {
        store.settings.toolsRowX = x
        store.settings.toolsRowY = y
        store.update { it.copy(chrome = it.chrome.copy(toolsRow = x to y)) }
    }

    /** The key light's direction (view menu > Light), in degrees; clamped to the allowed ranges. */
    fun setLight(azimuth: Float, elevation: Float) {
        val az = azimuth.coerceIn(app.orcaandroid.core.ViewDefaults.LIGHT_AZIMUTHS)
        val el = elevation.coerceIn(app.orcaandroid.core.ViewDefaults.LIGHT_ELEVATIONS)
        store.settings.lightAzimuth = az
        store.settings.lightElevation = el
        store.update { it.copy(workspace = it.workspace.copy(lightAzimuth = az, lightElevation = el)) }
    }

    fun setPen(pen: app.orcaandroid.core.PenConfig) {
        store.settings.pen = pen
        store.update { it.copy(workspace = it.workspace.copy(pen = pen)) }
    }

    fun setDoubleBackToQuit(on: Boolean) {
        store.settings.doubleBackToQuit = on
        store.update { it.copy(chrome = it.chrome.copy(doubleBackToQuit = on)) }
    }

    fun setFocusRoom(on: Boolean) {
        store.settings.focusRoom = on
        store.update { it.copy(chrome = it.chrome.copy(focusRoom = on)) }
    }

    fun setEdgeMenu(on: Boolean) {
        store.settings.edgeMenu = on
        store.update { it.copy(chrome = it.chrome.copy(edgeMenu = on)) }
    }

    fun setEdgeMenuLeft(on: Boolean) {
        store.settings.edgeMenuLeft = on
        store.update { it.copy(chrome = it.chrome.copy(edgeMenuLeft = on)) }
    }

    /** The edge handle's tab size in dp (whole dp, clamped to the ranges in ViewDefaults). */
    fun setEdgeHandleSize(width: Float, height: Float) {
        store.settings.edgeHandleWidth = kotlin.math.round(width)
        store.settings.edgeHandleHeight = kotlin.math.round(height)
        store.update { it.copy(chrome = it.chrome.copy(edgeHandleWidth = store.settings.edgeHandleWidth, edgeHandleHeight = store.settings.edgeHandleHeight)) }
    }

    fun setEdgeHandleAlpha(v: Float) {
        store.settings.edgeHandleAlpha = v
        store.update { it.copy(chrome = it.chrome.copy(edgeHandleAlpha = store.settings.edgeHandleAlpha)) }
    }

    /** The one-time hint beside the edge handle goes for good (closed, or the panel opened). */
    fun dismissEdgeHint() {
        if (store.value.chrome.edgeHintSeen) return
        store.settings.edgeHintSeen = true
        store.update { it.copy(chrome = it.chrome.copy(edgeHintSeen = true)) }
    }

    private fun saveShortcuts(ids: List<String>) {
        store.settings.shortcuts = app.orcaandroid.ui.prepare.Shortcuts.join(ids)
        store.update { it.copy(chrome = it.chrome.copy(shortcuts = ids)) }
    }

    /** The pin button of a menu row (spec section 7): adds or removes the shortcut, with a snackbar Undo; refused when full. */
    fun toggleShortcut(id: String) {
        val sc = app.orcaandroid.ui.prepare.Shortcuts
        val cur = store.value.chrome.shortcuts
        if (id in sc.clean(cur)) removeShortcut(id)
        else {
            val next = sc.add(cur, id)
            if (next == null) { if (sc.known(id)) store.toast(store.str(R.string.shortcut_full)); return }
            saveShortcuts(next)
            store.toast(store.str(R.string.shortcut_added), MessageAction(store.str(R.string.undo)) { saveShortcuts(sc.remove(store.value.chrome.shortcuts, id)) })
        }
    }

    /** Takes [id] out of the shortcuts; Undo puts it back where it was. */
    fun removeShortcut(id: String) {
        val sc = app.orcaandroid.ui.prepare.Shortcuts
        val cur = sc.clean(store.value.chrome.shortcuts)
        val at = cur.indexOf(id)
        if (at < 0) return
        saveShortcuts(sc.remove(cur, id))
        store.toast(store.str(R.string.shortcut_removed), MessageAction(store.str(R.string.undo)) {
            sc.insert(store.value.chrome.shortcuts, id, at)?.let(::saveShortcuts)
        })
    }

    /** The dock's [visible] shortcuts in their new order. */
    fun reorderShortcuts(visible: List<String>) {
        saveShortcuts(app.orcaandroid.ui.prepare.Shortcuts.reorder(store.value.chrome.shortcuts, visible))
    }

    /**
     * Feature level (docs/design/FEATURE-LEVELS.md section 4): stores it, then lets go of whatever the lower level hides.
     * A room whose tool is hidden closes (the work stays); else a hidden plate tool is dropped through [SceneController.setTool];
     * a pending "Keep as a fixed shape?" for a hidden tool is cleared; the builder's Push / pull mode ends when it is hidden.
     */
    fun setFeatureLevel(level: FeatureLevel) {
        store.settings.featureLevel = level
        store.update { it.copy(chrome = it.chrome.copy(featureLevel = level)) }
        store.launch {
            val s = store.value
            val focus = s.workspace.focus
            if (focus != null && !s.shows(focus.tool.feature())) closeRoom().join()
            else if (toolAfterLevelChange(s.workspace.tool, level) == Tool.None && s.workspace.tool != Tool.None) scene.setTool(Tool.None).join()
            val ask = store.value.workspace.freezeAsk
            if (ask != null && (ask.tool?.let { !store.value.shows(it) } == true || ask.room?.let { !store.value.shows(it.feature()) } == true)) {
                store.update { it.copy(workspace = it.workspace.copy(freezeAsk = null)) }
            }
            if (shapes.faceMode && !store.value.shows(Feature.PUSH_PULL)) shapes.setPushPull(false)
        }
    }

    /** The onboarding picker's Continue: sets the level and records that the picker was answered, so it never comes back. */
    fun chooseFeatureLevel(level: FeatureLevel) {
        store.settings.featureLevelAsked = true
        store.update { it.copy(chrome = it.chrome.copy(featureLevelAsked = true)) }
        setFeatureLevel(level)
    }

    fun setAutoSlice(on: Boolean) {
        store.settings.autoSlice = on
        store.update { it.copy(slicing = it.slicing.copy(autoSlice = on)) }
        if (!on) slicing.stopAutoSlice()
    }

    fun setProjectFilaments(mode: String) {
        store.settings.projectFilaments = mode
        store.update { it.copy(device = it.device.copy(projectFilaments = mode)) }
    }

    fun setContactShadows(on: Boolean) {
        store.settings.contactShadows = on
        store.update { it.copy(workspace = it.workspace.copy(contactShadows = on)) }
    }

    fun setSelectionStyle(style: Int) {
        store.settings.selectionStyle = style
        store.update { it.copy(workspace = it.workspace.copy(selectionStyle = style)) }
    }

    fun setSupersample(mode: Int) {
        store.settings.supersample = mode
        store.update { it.copy(workspace = it.workspace.copy(supersample = mode)) }
    }

    fun setRealistic(on: Boolean) {
        store.settings.realistic = on
        store.update { it.copy(workspace = it.workspace.copy(realistic = on)) }
    }

    fun setLightPanel(on: Boolean) = store.update { it.copy(workspace = it.workspace.copy(lightPanel = on)) }
    fun setDimensions(on: Boolean) = store.update { it.copy(workspace = it.workspace.copy(dimensions = on)) }

    fun setWireframe(on: Boolean) = store.update { it.copy(workspace = it.workspace.copy(wireframe = on)) }

    fun setEdgeOutline(on: Boolean) {
        store.settings.edgeOutline = on
        store.update { it.copy(workspace = it.workspace.copy(edgeOutline = on)) }
    }

    fun setLayerLines(on: Boolean) {
        store.settings.layerLines = on
        store.update { it.copy(workspace = it.workspace.copy(layerLines = on)) }
    }

    /** Snap on or off where the user is: the Build workspace when it is open, else the plate. */
    fun toggleSnap() {
        val s = state.value
        if (s.buildObject != null) { store.settings.snapBuild = !s.design.snapBuild; store.update { it.copy(design = it.design.copy(snapBuild = !s.design.snapBuild)) } }
        else { store.settings.snapPrepare = !s.workspace.snapPrepare; store.update { it.copy(workspace = it.workspace.copy(snapPrepare = !s.workspace.snapPrepare)) } }
    }

    /** Build workspace: the plate's other objects cycle ghosted -> solid -> hidden. */
    fun cycleBuildOthers() {
        val next = (state.value.design.buildOthers + 1) % 3
        store.settings.buildOthers = next
        store.update { it.copy(design = it.design.copy(buildOthers = next)) }
    }

    /** Build workspace: the printer volume ghost on or off. */
    fun toggleBuildPrinter() {
        val next = !state.value.design.buildPrinter
        store.settings.buildPrinter = next
        store.update { it.copy(design = it.design.copy(buildPrinter = next)) }
    }

    /** The move lock button: free -> X -> Y -> free. */
    fun cycleMoveLock() = store.update { it.copy(workspace = it.workspace.copy(moveLock = if (it.workspace.moveLock >= 1) -1 else it.workspace.moveLock + 1)) }

    fun setPerspective(on: Boolean) {
        store.settings.perspective = on
        store.update { it.copy(workspace = it.workspace.copy(perspective = on)) }
    }

    fun setAutoSave(seconds: Int) {
        store.settings.autoSaveSeconds = seconds
        store.update { it.copy(chrome = it.chrome.copy(autoSaveSeconds = seconds)) }
    }

    /** Switches the MCP server for AI clients on or off (and remembers it). */
    fun setAiTools(on: Boolean, lan: Boolean = store.settings.aiToolsLan) {
        store.settings.aiTools = on
        store.settings.aiToolsLan = lan
        store.update { it.copy(chrome = it.chrome.copy(aiTools = on, aiToolsLan = lan, aiToken = store.settings.aiToken, aiError = null)) }
        viewModelScope.launch {
            val (error, addresses) = withContext(Dispatchers.IO) {
                mcp.stop()
                val error = if (!on) null else runCatching { mcp.start(viewModelScope, lan) }.exceptionOrNull()?.let { it.message ?: it.toString() }
                error to if (on && lan) lanAddresses() else emptyList()
            }
            store.update { it.copy(chrome = it.chrome.copy(aiError = error, aiAddresses = addresses)) }
        }
    }

    /** This device's IPv4 addresses other than loopback (where LAN clients reach the AI tools). */
    private fun lanAddresses(): List<String> = runCatching {
        java.net.NetworkInterface.getNetworkInterfaces().toList().filter { it.isUp && !it.isLoopback }
            .flatMap { it.inetAddresses.toList() }.filterIsInstance<java.net.Inet4Address>()
            .filter { !it.isLinkLocalAddress }.map { it.hostAddress.orEmpty() }
    }.getOrDefault(emptyList())

    /** The user's Allow / Deny for an AI tool waiting on screen ([UiState.aiConfirm]). */
    fun answerAi(allow: Boolean) = aiTools.answer(allow)

    /** A new token for AI clients: the old one stops working at once. */
    fun newAiToken() {
        val token = store.settings.newAiToken()
        store.update { it.copy(chrome = it.chrome.copy(aiToken = token)) }
    }

    override fun onCleared() {
        mcp.stop()
        // The notification's Cancel must not reach this cleared controller.
        if (store.container.cancelSlice == slicing::cancelSlice) store.container.cancelSlice = null
        super.onCleared()
    }

    /** Keeps the current state for the next start; runs outside the view model so it survives the activity. */
    fun saveSession() = store.container.appScope.launch {
        runCatching { files.saveSession() }.onFailure { android.util.Log.w("Orca", "session not saved", it) }
    }

    /** What the session file holds; a change of any of it makes the session stale. */
    private data class SessionKey(
        val scene: app.orcaandroid.core.Scene, val printer: String?, val print: String?, val filaments: List<app.orcaandroid.core.FilamentSlot>,
        val overrides: Map<app.orcaandroid.core.PresetType, Map<String, String>>, val projectName: String?, val activePlate: Int,
    )

    private fun sessionKey(s: UiState) = SessionKey(s.workspace.scene, s.device.printer, s.device.print, s.device.filaments, s.device.overrides, s.workspace.projectName, s.workspace.activePlate)

    /**
     * Saves the session every [UiState.autoSaveSeconds] while it has changed, so a crash or a killed
     * process loses at most that much (like the desktop's Preferences > Backup, `MainFrame.cpp:755`).
     * Waits while the app is busy or slicing; the engine thread serializes it with other engine calls.
     */
    private suspend fun autoSave() {
        awaitReady()
        var saved = sessionKey(state.value)
        while (true) {
            val seconds = state.value.chrome.autoSaveSeconds
            delay(if (seconds > 0) seconds * 1000L else 5_000L)
            val s = state.value
            if (seconds <= 0 || s.chrome.phase != Phase.READY || s.chrome.busy != null || s.slicing.slice != SliceStatus.Idle) continue
            val key = sessionKey(s)
            if (key == saved) continue
            runCatching { files.saveSession() }
                .onSuccess { saved = key }
                .onFailure { android.util.Log.w("Orca", "auto-save failed", it) }
        }
    }

    fun dismissError() = store.update { it.copy(chrome = it.chrome.copy(error = null, errorHint = null, errorDetails = null)) }
    fun dismissSliceError() = store.update { it.copy(slicing = it.slicing.copy(sliceError = null)) }
    fun dismissFit() = store.update { it.copy(slicing = it.slicing.copy(fitIssue = null)) }
    fun dismissMessage() = store.update { it.copy(chrome = it.chrome.copy(message = null, messageAction = null)) }
    fun setScadHidden(hidden: Boolean) = store.update { it.copy(design = it.design.copy(scadHidden = hidden)) }
    fun setScadOnPlate(onPlate: Boolean) = store.update { it.copy(design = it.design.copy(scadOnPlate = onPlate)) }
    fun toast(message: String) = store.toast(message)
    fun showError(message: String) = store.update { it.copy(chrome = it.chrome.copy(error = message)) }
}

/** [AppViewModel.watchRoom]: the room's object is gone. */
private const val ROOM_GONE = -2
