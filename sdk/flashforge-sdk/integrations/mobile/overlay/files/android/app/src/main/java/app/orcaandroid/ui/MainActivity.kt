package app.orcaandroid.ui

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.KeyEvent
import android.view.MotionEvent
import androidx.activity.ComponentActivity
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
import androidx.core.content.ContextCompat
import androidx.core.content.IntentCompat
import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat
import androidx.core.view.WindowCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import app.orcaandroid.R
import app.orcaandroid.net.OrcaCloud
import app.orcaandroid.render.PlateView
import app.orcaandroid.ui.components.framePlate
import java.io.File
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()

    /** The launcher shortcut "Import": the system picker opened on Downloads. */
    private val importFromDownloads = registerForActivityResult(object : ActivityResultContracts.OpenMultipleDocuments() {
        override fun createIntent(context: android.content.Context, input: Array<String>) = super.createIntent(context, input).putExtra(
            android.provider.DocumentsContract.EXTRA_INITIAL_URI,
            android.provider.DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:Download"))
    }) { if (it.isNotEmpty()) vm.files.openModels(it) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (savedInstanceState == null) handleIntent(intent)
        publishShortcuts()
        requestNotificationPermission()
        PlateView.onKey = ::viewKey
        // FocusGuardLayout: rotating crashed in Compose's focus code (see the class).
        setContentView(FocusGuardLayout(this).apply { addView(androidx.compose.ui.platform.ComposeView(context).apply { setContent {
            val state by vm.state.collectAsStateWithLifecycle()
            app.orcaandroid.ui.theme.OrcaTheme(state.chrome.themeMode, state.chrome.dynamicColor, state.chrome.themeSpec) {
                Immersive(state.chrome.fullscreenPortrait)
                Surface(Modifier.fillMaxSize()) {
                    // Landscape hides the bars: use the camera cutout's strip too instead of leaving it empty
                    // (user, 2026-10-13); the rail goes there, other content keeps clear of it (AppScaffold).
                    // Fullscreen portrait likewise gives the top strip to the 3D view (user, 2026-10-13).
                    val landscape = androidx.compose.ui.platform.LocalConfiguration.current.orientation ==
                        android.content.res.Configuration.ORIENTATION_LANDSCAPE
                    Box(if (landscape || state.chrome.fullscreenPortrait) Modifier.windowInsetsPadding(WindowInsets.systemBars.union(WindowInsets.ime))
                        else Modifier.safeDrawingPadding()) { AppScaffold(state, vm) }
                }
                app.orcaandroid.plugins.PluginPermissionDialog()
            }
        } }) })
    }

    // High refresh while the user interacts: some systems (ColorOS) hold unlisted apps at 60 Hz. The 3D view renders
    // continuously, so ask for the display's fastest mode only during input and 2 s after, then drop the request.
    private val fastMode by lazy {
        val d = window.decorView.display ?: return@lazy 0
        val cur = d.mode
        d.supportedModes.filter { it.physicalWidth == cur.physicalWidth && it.physicalHeight == cur.physicalHeight }
            .maxByOrNull { it.refreshRate }?.takeIf { it.refreshRate > 61f }?.modeId ?: 0
    }
    private val dropFastMode = Runnable { setDisplayMode(0) }

    private fun setDisplayMode(id: Int) {
        val lp = window.attributes
        if (lp.preferredDisplayModeId == id) return
        lp.preferredDisplayModeId = id
        window.attributes = lp
    }

    private fun boostRefresh() {
        if (fastMode == 0) return
        val h = window.decorView.handler ?: return
        h.removeCallbacks(dropFastMode)
        setDisplayMode(fastMode)
        h.postDelayed(dropFastMode, 2000)
    }

    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        boostRefresh()
        return super.dispatchTouchEvent(ev)
    }

    /** Small state line for debug notes (no account or printer details). */
    private fun noteSnapshot(): String = vm.state.value.let {
        "screen=${it.chrome.screen} tool=${it.workspace.tool} plate=${it.workspace.activePlate} selection=${it.workspace.selection} objects=${it.workspace.scene.objects.size}"
    }

    override fun dispatchGenericMotionEvent(ev: MotionEvent): Boolean {
        boostRefresh()
        if (DebugNotes.onMotion(this, ev, ::noteSnapshot)) return true
        return super.dispatchGenericMotionEvent(ev)
    }

    /** Android may end the process any time after this; keep the state for the next start. */
    override fun onStop() {
        super.onStop()
        if (!isChangingConfigurations) vm.saveSession()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    /** Long-press launcher shortcuts (dynamic: the package differs between debug and release). */
    private fun publishShortcuts() {
        fun shortcut(id: String, action: String, short: Int, long: Int) = ShortcutInfoCompat.Builder(this, id)
            .setShortLabel(getString(short)).setLongLabel(getString(long))
            .setIcon(IconCompat.createWithResource(this, R.drawable.ic_notification))
            .setIntent(Intent(action).setClass(this, MainActivity::class.java)).build()
        runCatching {
            ShortcutManagerCompat.setDynamicShortcuts(this, listOf(
                shortcut("slice_plate", ACTION_SLICE, R.string.shortcut_slice_short, R.string.shortcut_slice_long),
                shortcut("import_downloads", ACTION_IMPORT_DOWNLOADS, R.string.shortcut_import_short, R.string.shortcut_import_long),
                shortcut("open_last_project", ACTION_OPEN_LAST, R.string.shortcut_last_short, R.string.shortcut_last_long)))
        }
    }

    /** Models / projects / G-code handed to the app via "open with" or "share". */
    private fun handleIntent(intent: Intent?) {
        intent ?: return
        val uris = when (intent.action) {
            // The Orca Cloud sign-in page's return link only brings the app to the front.
            Intent.ACTION_VIEW -> listOfNotNull(intent.data?.takeIf { it.scheme != OrcaCloud.RETURN_SCHEME })
            Intent.ACTION_SEND -> listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
            Intent.ACTION_SEND_MULTIPLE -> IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty()
            else -> emptyList()
        }
        // Only content:// URIs are opened: a file:// or other scheme from another app could point at private files.
        val allowed = uris.filter { it.scheme == "content" }
        if (allowed.size < uris.size) android.widget.Toast.makeText(this, R.string.import_cannot_open, android.widget.Toast.LENGTH_LONG).show()
        if (allowed.isNotEmpty()) lifecycleScope.launch {
            vm.awaitReady()
            vm.files.openModels(allowed)
        }
        when (intent.action) {
            ACTION_IMPORT_DOWNLOADS -> importFromDownloads.launch(arrayOf("*/*"))
            ACTION_SLICE -> lifecycleScope.launch {
                vm.awaitReady()
                vm.slicing.slice()
            }
            ACTION_OPEN_LAST -> lifecycleScope.launch {
                vm.awaitReady()
                vm.state.value.chrome.recents.firstOrNull { it.isProject }?.let(vm.files::openRecent)
            }
        }

        // Debug builds only: automated tests drive the app with intent extras, e.g.
        // adb shell am start -n de.cl1x.orca_android.debug/app.orcaandroid.ui.MainActivity
        //     --esa orca.printers "Qidi Q1 Pro|0.4" --es orca.model <path of a model> --ez orca.slice true
        if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE == 0) return
        val printers = intent.getStringArrayExtra("orca.printers")
        val model = intent.getStringExtra("orca.model")
        val slice = intent.getBooleanExtra("orca.slice", false)
        if (printers == null && model == null) return
        lifecycleScope.launch {
            if (printers != null) {
                vm.state.value.let { if (it.chrome.phase == Phase.LOADING) kotlinx.coroutines.delay(500) }
                while (vm.state.value.chrome.phase == Phase.LOADING || vm.state.value.device.vendors.isEmpty()) kotlinx.coroutines.delay(200)
                vm.presets.applyPrinterSelection(printers.toSet()).join()
            }
            vm.awaitReady()
            if (model != null) vm.files.openModels(listOf(Uri.fromFile(File(model))), append = false).join()
            if (slice) vm.slicing.slice()
        }
    }

    /** Notifications (Android 13+) and local network access to printers (Android 17+). */
    private fun requestNotificationPermission() {
        val wanted = buildList {
            if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
            if (Build.VERSION.SDK_INT >= 37) add(LOCAL_NETWORK_PERMISSION)
        }.filter { ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED }
        if (wanted.isNotEmpty()) requestPermissions(wanted.toTypedArray(), 1)
    }

    private companion object {
        const val ACTION_SLICE = "app.orcaandroid.action.SLICE"
        const val ACTION_IMPORT_DOWNLOADS = "app.orcaandroid.action.IMPORT_DOWNLOADS"
        const val ACTION_OPEN_LAST = "app.orcaandroid.action.OPEN_LAST_PROJECT"
        const val LOCAL_NETWORK_PERMISSION = "android.permission.ACCESS_LOCAL_NETWORK"
    }

    /** The 3D view has keyboard focus (it takes it on touch); the desktop's canvas shortcuts need it. */
    private val viewFocused get() = PlateView.active?.get()?.hasFocus() == true

    /** Hardware keyboard shortcuts with Ctrl, as on the desktop (Shortcuts.cpp defaults). */
    override fun onKeyShortcut(keyCode: Int, event: KeyEvent): Boolean {
        val s = vm.state.value
        val view = PlateView.active?.get()
        // Selection and camera shortcuts only while the 3D view has focus, so Ctrl+A/C/V keep
        // working in text fields.
        val onPlate = viewFocused && s.chrome.editor == null && s.chrome.screen == Screen.PREPARE
        val onView = viewFocused && s.chrome.editor == null && (s.chrome.screen == Screen.PREPARE || s.chrome.screen == Screen.PREVIEW)
        val shift = event.isShiftPressed
        if (android.util.Log.isLoggable("OrcaInput", android.util.Log.DEBUG))
            android.util.Log.d("OrcaInput", "shortcut $keyCode ctrl=${event.isCtrlPressed} viewFocused=$viewFocused " +
                "view=${view?.let { System.identityHashCode(it) }} focus=${window.decorView.findFocus()?.javaClass?.simpleName} screen=${s.chrome.screen} editor=${s.chrome.editor != null}")
        if (!event.isCtrlPressed) return super.onKeyShortcut(keyCode, event)
        when {
            keyCode == KeyEvent.KEYCODE_Z && shift -> vm.scene.redo()
            keyCode == KeyEvent.KEYCODE_Z -> vm.scene.undo()
            keyCode == KeyEvent.KEYCODE_Y -> vm.scene.redo()
            keyCode == KeyEvent.KEYCODE_R -> vm.slicing.slice()
            keyCode == KeyEvent.KEYCODE_N -> vm.files.newProject()
            onPlate && keyCode == KeyEvent.KEYCODE_A && shift -> vm.scene.selectAllPlates()
            onPlate && keyCode == KeyEvent.KEYCODE_A -> vm.scene.selectAll()
            onPlate && keyCode == KeyEvent.KEYCODE_C -> vm.scene.copySelected()
            onPlate && keyCode == KeyEvent.KEYCODE_V -> vm.scene.paste()
            onPlate && keyCode == KeyEvent.KEYCODE_K -> vm.scene.duplicate(1)
            onPlate && keyCode == KeyEvent.KEYCODE_D -> vm.scene.deleteAll()
            // Ctrl+T (transform, user 2026-10-19) = S: corner resizing.
            onPlate && keyCode == KeyEvent.KEYCODE_T && s.workspace.selection != null -> vm.scene.toggleResize()
            onView && view != null && keyCode in KeyEvent.KEYCODE_0..KeyEvent.KEYCODE_7 ->
                cameraView(view, keyCode - KeyEvent.KEYCODE_0, s)
            else -> return super.onKeyShortcut(keyCode, event)
        }
        return true
    }

    /** Camera views: 0 default, 1 top, 2 bottom, 3 front, 4 rear, 5 left, 6 right, 7 plate. */
    private fun cameraView(view: PlateView, n: Int, s: UiState) {
        if (n == 7) view.framePlate(s.workspace.activePlate) else view.camera.preset(listOf(0, 1, 5, 2, 6, 3, 4)[n])
    }

    /**
     * A mouse's back button arrives as Back. With nothing in the app left to go back to, Android
     * would put the app in the background, which a desktop user doesn't expect from a mouse click.
     */
    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (DebugNotes.onKey(this, event, ::noteSnapshot)) return true
        if (event.keyCode == KeyEvent.KEYCODE_BACK && event.isFromSource(android.view.InputDevice.SOURCE_MOUSE) &&
            !onBackPressedDispatcher.hasEnabledCallbacks()) return true
        // Measure: Shift held = 15° steps for the line (watched here, so it counts whatever has focus).
        if (event.keyCode == KeyEvent.KEYCODE_SHIFT_LEFT || event.keyCode == KeyEvent.KEYCODE_SHIFT_RIGHT)
            vm.scene.setMeasureShift(event.action == KeyEvent.ACTION_DOWN && vm.state.value.workspace.tool == Tool.Measure)
        if (event.isCtrlPressed && android.util.Log.isLoggable("OrcaInput", android.util.Log.DEBUG))
            android.util.Log.d("OrcaInput", "key ${event.action} ${event.keyCode} meta=${event.metaState} viewFocused=$viewFocused")
        // Android offers Ctrl keys as shortcuts only when normal dispatch leaves them unused, and
        // with the 3D view focused they never got that far: Ctrl+digit camera views did nothing.
        if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0 && event.isCtrlPressed && viewFocused &&
            onKeyShortcut(event.keyCode, event)) return true
        return super.dispatchKeyEvent(event)
    }

    // Keys nothing else used (no text field or button took them).
    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean = viewKey(keyCode, event) || super.onKeyDown(keyCode, event)

    /** Single-key shortcuts of the 3D view, as on the desktop; the view forwards its keys here first. */
    private fun viewKey(keyCode: Int, event: KeyEvent): Boolean {
        val s = vm.state.value
        if (s.chrome.editor != null || event.isCtrlPressed) return false
        // Shift+Tab: snap on / off, as in Blender.
        if (keyCode == KeyEvent.KEYCODE_TAB && event.isShiftPressed && s.chrome.screen == Screen.PREPARE) { vm.toggleSnap(); return true }
        if (keyCode == KeyEvent.KEYCODE_TAB && (s.chrome.screen == Screen.PREPARE || s.chrome.screen == Screen.PREVIEW)) {
            vm.setScreen(if (s.chrome.screen == Screen.PREPARE) Screen.PREVIEW else Screen.PREPARE)
            return true
        }
        val view = PlateView.active?.get()
        when (keyCode) {
            // Before the tools and the selection, which Esc also closes (GLCanvas3D::on_key).
            KeyEvent.KEYCODE_ESCAPE -> if (view?.section?.panelOpen == true) { view.section.panelOpen = false; return true }
            KeyEvent.KEYCODE_I -> { view?.camera?.zoom(1.15f); return true }
            KeyEvent.KEYCODE_O -> { view?.camera?.zoom(1 / 1.15f); return true }
            // As in PrusaSlicer (Orca has it only in the View menu): K switches perspective / orthographic.
            KeyEvent.KEYCODE_K -> if (s.chrome.screen == Screen.PREPARE || s.chrome.screen == Screen.PREVIEW) { vm.setPerspective(!s.workspace.perspective); return true }
            // Numpad 0-7 also pick the camera views: some systems keep Ctrl+digit as their own hotkeys.
            // Only with Num Lock on, so the numpad arrows still nudge.
            in KeyEvent.KEYCODE_NUMPAD_0..KeyEvent.KEYCODE_NUMPAD_7 -> if (view != null && event.isNumLockOn &&
                (s.chrome.screen == Screen.PREPARE || s.chrome.screen == Screen.PREVIEW)) {
                cameraView(view, keyCode - KeyEvent.KEYCODE_NUMPAD_0, s); return true
            }
        }
        return when (s.chrome.screen) {
            Screen.PREVIEW -> previewKey(keyCode, s)
            Screen.PREPARE -> prepareKey(keyCode, event, s)
            else -> false
        }
    }

    /** Single-key shortcuts of the Prepare 3D view, as on the desktop. */
    private fun prepareKey(keyCode: Int, event: KeyEvent, s: UiState): Boolean {
        val any = s.workspace.selectedItems.isNotEmpty()
        val single = s.workspace.selection != null
        val step = if (event.isShiftPressed) 1f else 10f
        fun paint(kind: String, state: Int) = if (single) vm.scene.openPaint(kind, state) else null
        when (keyCode) {
            KeyEvent.KEYCODE_FORWARD_DEL, KeyEvent.KEYCODE_DEL -> if (any) vm.scene.deleteSelected() else return false
            KeyEvent.KEYCODE_ESCAPE -> if (s.workspace.focus != null) vm.closeRoom()
            else if (s.workspace.tool != Tool.None || any || s.workspace.selectMode) {
                vm.scene.setTool(Tool.None); vm.scene.select(null); vm.scene.setSelectMode(false)
            } else return false
            KeyEvent.KEYCODE_A -> vm.scene.arrange(allPlates = !event.isShiftPressed)
            KeyEvent.KEYCODE_Q -> vm.scene.autoOrient()
            KeyEvent.KEYCODE_F -> if (single) vm.scene.setTool(Tool.LayOnFace) else return false
            KeyEvent.KEYCODE_C -> if (single) vm.scene.startCut() else return false
            KeyEvent.KEYCODE_L -> paint("support", 1) ?: return false
            KeyEvent.KEYCODE_P -> paint("seam", 1) ?: return false
            KeyEvent.KEYCODE_H -> paint("fuzzy", 1) ?: return false
            KeyEvent.KEYCODE_N -> paint("color", 2) ?: return false
            KeyEvent.KEYCODE_U -> vm.scene.setTool(Tool.Measure)
            // As on the desktop: S = scale (here the box-corner resize), R = rotate, T = text.
            KeyEvent.KEYCODE_S -> if (single) vm.scene.toggleResize() else return false
            KeyEvent.KEYCODE_R -> if (single) vm.scene.toggleRotate() else return false
            KeyEvent.KEYCODE_T -> vm.scene.openAddDialog("text")
            KeyEvent.KEYCODE_DPAD_LEFT -> if (any) vm.scene.nudge(-step, 0f) else return false
            KeyEvent.KEYCODE_DPAD_RIGHT -> if (any) vm.scene.nudge(step, 0f) else return false
            KeyEvent.KEYCODE_DPAD_UP -> if (any) vm.scene.nudge(0f, step) else return false
            KeyEvent.KEYCODE_DPAD_DOWN -> if (any) vm.scene.nudge(0f, -step) else return false
            KeyEvent.KEYCODE_PAGE_UP -> if (single) vm.scene.rotateSelected(45f) else return false
            KeyEvent.KEYCODE_PAGE_DOWN -> if (single) vm.scene.rotateSelected(-45f) else return false
            KeyEvent.KEYCODE_PLUS, KeyEvent.KEYCODE_NUMPAD_ADD -> if (any) vm.scene.duplicate(1) else return false
            KeyEvent.KEYCODE_EQUALS -> if (any && event.isShiftPressed) vm.scene.duplicate(1) else return false
            KeyEvent.KEYCODE_MINUS, KeyEvent.KEYCODE_NUMPAD_SUBTRACT -> if (single) vm.scene.removeCopy() else return false
            in KeyEvent.KEYCODE_1..KeyEvent.KEYCODE_9 -> {
                // Sets the filament of the selected objects.
                val n = keyCode - KeyEvent.KEYCODE_0
                if (any && n <= s.device.filaments.size) vm.scene.setSelectedObjectsSetting("extruder", n.toString()) else return false
            }
            else -> return false
        }
        return true
    }

    /** Preview: up / down step the layer, left / right the moves in it, Home / End the moves' ends. */
    private fun previewKey(keyCode: Int, s: UiState): Boolean {
        val layers = s.slicing.shownResult?.layers ?: return false
        if (layers.isEmpty()) return false
        val p = s.slicing.preview
        val last = layers.lastIndex
        val hi = p.layerHigh.coerceIn(0, last)
        val moves = (layers.getOrNull(hi + 1)?.extrusion ?: s.slicing.shownResult!!.extrusionCount) - layers[hi].extrusion
        val move = p.moveEnd ?: moves
        when (keyCode) {
            KeyEvent.KEYCODE_DPAD_UP -> vm.slicing.updatePreview { it.copy(layerHigh = (hi + 1).coerceAtMost(last), moveEnd = null) }
            KeyEvent.KEYCODE_DPAD_DOWN -> vm.slicing.updatePreview { it.copy(layerHigh = (hi - 1).coerceAtLeast(p.layerLow.coerceIn(0, last)), moveEnd = null) }
            KeyEvent.KEYCODE_DPAD_LEFT -> vm.slicing.updatePreview { it.copy(moveEnd = (move - 1).coerceAtLeast(1)) }
            KeyEvent.KEYCODE_DPAD_RIGHT -> vm.slicing.updatePreview { it.copy(moveEnd = (move + 1).takeIf { m -> m < moves }) }
            KeyEvent.KEYCODE_MOVE_HOME -> vm.slicing.updatePreview { it.copy(moveEnd = 1) }
            KeyEvent.KEYCODE_MOVE_END -> vm.slicing.updatePreview { it.copy(moveEnd = null) }
            else -> return false
        }
        return true
    }
}

/**
 * Landscape (and, if chosen, portrait) hides the status and navigation bars; a swipe from the edge
 * shows them for a moment (user, 2026-10-13).
 */
@Composable
private fun Immersive(portraitToo: Boolean) {
    val landscape = androidx.compose.ui.platform.LocalConfiguration.current.orientation == android.content.res.Configuration.ORIENTATION_LANDSCAPE
    val view = LocalView.current
    val hide = landscape || portraitToo
    androidx.compose.runtime.LaunchedEffect(hide) {
        val window = (view.context as Activity).window
        WindowCompat.getInsetsController(window, view).apply {
            systemBarsBehavior = androidx.core.view.WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            if (hide) hide(androidx.core.view.WindowInsetsCompat.Type.systemBars())
            else show(androidx.core.view.WindowInsetsCompat.Type.systemBars())
        }
    }
}
