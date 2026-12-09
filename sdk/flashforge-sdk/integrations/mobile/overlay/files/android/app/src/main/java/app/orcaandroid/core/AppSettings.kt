package app.orcaandroid.core

import android.content.Context
import android.content.SharedPreferences
import app.orcaandroid.net.PrinterConnection
import app.orcaandroid.ui.FeatureLevel
import org.json.JSONArray
import org.json.JSONObject

enum class ThemeMode { SYSTEM, LIGHT, DARK }

/** A recently opened or saved file. */
data class RecentFile(val uri: String, val name: String, val isProject: Boolean, val time: Long)

/** Persists app-wide settings, remembered selections and per-printer connections. */
class AppSettings(context: Context) {
    private val prefs = context.getSharedPreferences("app_settings", Context.MODE_PRIVATE)
    /** Printer connection keys and the MCP token live here, excluded from cloud backup and device transfer. */
    private val secure = context.getSharedPreferences("secure_settings", Context.MODE_PRIVATE)

    // Before migrateSecrets: a file that held only ai_token would look empty after that move and read as a new install.
    init { migrateFeatureLevelPrefs(prefs); migrateSecrets() }

    /** One-way move of secrets from app_settings to secure_settings: copy when missing there, then remove the old copy. */
    private fun migrateSecrets() {
        val old = prefs.all.filter { (k, v) -> v is String && (k == "ai_token" || k.startsWith("conn:")) }
        if (old.isEmpty()) return
        secure.edit().apply { old.forEach { (k, v) -> if (!secure.contains(k)) putString(k, v as String) } }.commit()
        prefs.edit().apply { old.keys.forEach { remove(it) } }.apply()
    }

    var themeMode: ThemeMode
        get() = runCatching { ThemeMode.valueOf(prefs.getString("theme", null)!!) }.getOrDefault(ThemeMode.SYSTEM)
        set(value) = prefs.edit().putString("theme", value.name).apply()

    var dynamicColor: Boolean
        get() = prefs.getBoolean("dynamic_color", false)
        set(value) = prefs.edit().putBoolean("dynamic_color", value).apply()

    /** Colour preset and the user's own colours (More > Appearance, design mode). */
    var themeSpec: ThemeSpec
        get() = ThemeSpec.fromJson(prefs.getString("theme_spec", null))
        set(value) = prefs.edit().putString("theme_spec", value.toJson()).apply()

    /** Undo steps the engine keeps. */
    var undoLimit: Int
        get() = prefs.getInt("undo_limit", DEFAULT_UNDO_LIMIT)
        set(value) = prefs.edit().putInt("undo_limit", value).apply()

    /** Saves the session this often (seconds) while the plate has unsaved changes; 0 or less = only when the app goes to the background
     *  (switched off keeps the interval as -seconds, for switching it on again). */
    var autoSaveSeconds: Int
        get() = prefs.getInt("auto_save_seconds", DEFAULT_AUTO_SAVE_SECONDS)
        set(value) = prefs.edit().putInt("auto_save_seconds", value).apply()

    /**
     * One-time move of the retired Layout lab's JSON (and the retired Add-menu split switch) into the individual keys below.
     * Called from the Store before the first settings read. A restored old backup brings `layout_lab` back, but a restore
     * restarts the process, so the next start migrates it again.
     */
    fun migrateOldLayout() = migrateOldLayoutPrefs(prefs)

    /** Interface size, one of [ViewDefaults.INTERFACE_SIZES]: scales buttons, icons, spacing and text together. */
    var interfaceSize: Float
        get() = ViewDefaults.snapInterfaceSize(prefs.getFloat("interface_size", ViewDefaults.INTERFACE_SIZE))
        set(value) = prefs.edit().putFloat("interface_size", ViewDefaults.snapInterfaceSize(value)).apply()

    /** Pinch zoom speed: exponent on the fingers' gap ratio (1 = 1:1). */
    var pinchSpeed: Float
        get() = prefs.getFloat("pinch_speed", ViewDefaults.PINCH_SPEED).coerceIn(ViewDefaults.PINCH_SPEEDS)
        set(value) = prefs.edit().putFloat("pinch_speed", value.coerceIn(ViewDefaults.PINCH_SPEEDS)).apply()

    /** Mouse wheel / touchpad / thumbstick zoom speed: exponent on the 15 % per wheel notch. */
    var wheelSpeed: Float
        get() = prefs.getFloat("wheel_speed", ViewDefaults.WHEEL_SPEED).coerceIn(ViewDefaults.WHEEL_SPEEDS)
        set(value) = prefs.edit().putFloat("wheel_speed", value.coerceIn(ViewDefaults.WHEEL_SPEEDS)).apply()

    /** The plate switcher shows over the 3D view. */
    var showPlates: Boolean
        get() = prefs.getBoolean("show_plates", true)
        set(value) = prefs.edit().putBoolean("show_plates", value).apply()

    /** Plates drawn dark with upstream's bed-type decals. */
    var plateHd: Boolean
        get() = prefs.getBoolean("plate_hd", false)
        set(value) = prefs.edit().putBoolean("plate_hd", value).apply()

    /** Wide layouts: the settings panel is tucked away to a thin edge. */
    var panelTucked: Boolean
        get() = prefs.getBoolean("panel_tucked", false)
        set(value) = prefs.edit().putBoolean("panel_tucked", value).apply()

    /** Wide layouts: the settings panel's width in dp, set by dragging its edge (0 = default). */
    var panelWidth: Float
        get() = prefs.getFloat("panel_width", 0f).coerceAtLeast(0f)
        set(value) = prefs.edit().putFloat("panel_width", value.coerceAtLeast(0f)).apply()

    /** The floating Slice button's spot as fractions (0-1) of the free room; -1 = bottom right. */
    var sliceX: Float
        get() = prefs.getFloat("slice_x", -1f).coerceAtMost(1f)
        set(value) = prefs.edit().putFloat("slice_x", value.coerceAtMost(1f)).apply()
    var sliceY: Float
        get() = prefs.getFloat("slice_y", -1f).coerceAtMost(1f)
        set(value) = prefs.edit().putFloat("slice_y", value.coerceAtMost(1f)).apply()

    /** Opacity of the control backgrounds over the 3D view. */
    var overlayAlpha: Float
        get() = prefs.getFloat("overlay_alpha", ViewDefaults.OVERLAY_ALPHA).coerceIn(ViewDefaults.OVERLAY_ALPHAS)
        set(value) = prefs.edit().putFloat("overlay_alpha", value.coerceIn(ViewDefaults.OVERLAY_ALPHAS)).apply()

    /** Opacity of the detailed plate seen from below (0 = invisible from underneath). */
    var plateUnderAlpha: Float
        get() = prefs.getFloat("plate_under_alpha", ViewDefaults.PLATE_UNDER_ALPHA).coerceIn(ViewDefaults.PLATE_UNDER_ALPHAS)
        set(value) = prefs.edit().putFloat("plate_under_alpha", value.coerceIn(ViewDefaults.PLATE_UNDER_ALPHAS)).apply()

    /** Size of the plate switcher alone. */
    var plateScale: Float
        get() = prefs.getFloat("plate_scale", ViewDefaults.PLATE_SCALE).coerceIn(ViewDefaults.PLATE_SCALES)
        set(value) = prefs.edit().putFloat("plate_scale", value.coerceIn(ViewDefaults.PLATE_SCALES)).apply()

    /** Size of the controls floating over the 3D view, on top of the interface size. */
    var overlayScale: Float
        get() = prefs.getFloat("overlay_scale", ViewDefaults.OVERLAY_SCALE).coerceIn(ViewDefaults.OVERLAY_SCALES)
        set(value) = prefs.edit().putFloat("overlay_scale", value.coerceIn(ViewDefaults.OVERLAY_SCALES)).apply()

    /** Size of the Slice button, on top of the interface size. */
    var sliceScale: Float
        get() = prefs.getFloat("slice_scale", ViewDefaults.SLICE_SCALE).coerceIn(ViewDefaults.SLICE_SCALES)
        set(value) = prefs.edit().putFloat("slice_scale", value.coerceIn(ViewDefaults.SLICE_SCALES)).apply()

    /** Text size on top of the system font size. */
    var textScale: Float
        get() = prefs.getFloat("text_scale", ViewDefaults.TEXT_SCALE).coerceIn(ViewDefaults.TEXT_SCALES)
        set(value) = prefs.edit().putFloat("text_scale", value.coerceIn(ViewDefaults.TEXT_SCALES)).apply()

    /** Hide the status and navigation bars in portrait too. */
    var fullscreenPortrait: Boolean
        get() = prefs.getBoolean("fullscreen_portrait", ViewDefaults.FULLSCREEN_PORTRAIT)
        set(value) = prefs.edit().putBoolean("fullscreen_portrait", value).apply()

    /** How the plates are switched; a stored CHIPS (retired) reads as TABS. */
    var plates: PlateSwitcher
        get() = parsePlateSwitcher(prefs.getString("plate_switcher", null))
        set(value) = prefs.edit().putString("plate_switcher", if (value == PlateSwitcher.CHIPS) PlateSwitcher.TABS.name else value.name).apply()

    /** Portrait: the plate switcher sits on the grip above the settings panel. */
    var platesOnHandle: Boolean
        get() = prefs.getBoolean("plates_on_handle", ViewDefaults.PLATES_ON_HANDLE)
        set(value) = prefs.edit().putBoolean("plates_on_handle", value).apply()

    /** Portrait: the tool buttons in a column on the left instead of a row at the bottom. */
    var toolsLeft: Boolean
        get() = prefs.getBoolean("tools_left", ViewDefaults.TOOLS_LEFT)
        set(value) = prefs.edit().putBoolean("tools_left", value).apply()

    /** Portrait tool row: collapsed into just the + button, and its dragged offset in dp (-1 = default). Set by gestures. */
    var toolsCollapsed: Boolean
        get() = prefs.getBoolean("tools_collapsed", ViewDefaults.TOOLS_COLLAPSED)
        set(value) = prefs.edit().putBoolean("tools_collapsed", value).apply()
    var toolsRowX: Float
        get() = prefs.getFloat("tools_row_x", ViewDefaults.TOOLS_ROW_X)
        set(value) = prefs.edit().putFloat("tools_row_x", value).apply()
    var toolsRowY: Float
        get() = prefs.getFloat("tools_row_y", ViewDefaults.TOOLS_ROW_Y)
        set(value) = prefs.edit().putFloat("tools_row_y", value).apply()

    /** Key light direction of the 3D models, set by the view menu's light ball (removable after lighting review, UA-7). */
    var lightAzimuth: Float
        get() = prefs.getFloat("light_azimuth", ViewDefaults.LIGHT_AZIMUTH).coerceIn(ViewDefaults.LIGHT_AZIMUTHS)
        set(value) = prefs.edit().putFloat("light_azimuth", value.coerceIn(ViewDefaults.LIGHT_AZIMUTHS)).apply()
    var lightElevation: Float
        get() = prefs.getFloat("light_elevation", ViewDefaults.LIGHT_ELEVATION).coerceIn(ViewDefaults.LIGHT_ELEVATIONS)
        set(value) = prefs.edit().putFloat("light_elevation", value.coerceIn(ViewDefaults.LIGHT_ELEVATIONS)).apply()

    var pen: PenConfig
        get() = PenConfig.fromJson(prefs.getString("pen", null))
        set(value) = prefs.edit().putString("pen", value.toJson()).apply()

    /** When profile updates were last looked for (ms); the automatic check runs at most once a day. */
    var lastProfileCheck: Long
        get() = prefs.getLong("last_profile_check", 0L)
        set(value) = prefs.edit().putLong("last_profile_check", value).apply()

    /** Back on the home screen quits after pressing it twice instead of asking. */
    var doubleBackToQuit: Boolean
        get() = prefs.getBoolean("double_back_quit", false)
        set(value) = prefs.edit().putBoolean("double_back_quit", value).apply()

    /** Experimental: the focus room ("Edit shape"), one place for every shape tool (docs/design/FOCUS-ROOM.md). */
    var focusRoom: Boolean
        get() = prefs.getBoolean("focus_room", true)
        set(value) = prefs.edit().putBoolean("focus_room", value).apply()

    /** Experimental: tools in the edge menu and the hold menu instead of the button column (docs/design/EDGE-MENU.md). */
    var edgeMenu: Boolean
        get() = prefs.getBoolean("edge_menu", false)
        set(value) = prefs.edit().putBoolean("edge_menu", value).apply()

    /** The edge menu's handle and panel on the left edge instead of the right. */
    var edgeMenuLeft: Boolean
        get() = prefs.getBoolean("edge_menu_left", false)
        set(value) = prefs.edit().putBoolean("edge_menu_left", value).apply()

    /** The edge menu's handle: tab width and height in dp, opacity (More > Experimental and the design panel's Layout tab). */
    var edgeHandleWidth: Float
        get() = prefs.getFloat("edge_handle_width", ViewDefaults.EDGE_HANDLE_WIDTH).coerceIn(ViewDefaults.EDGE_HANDLE_WIDTHS)
        set(value) = prefs.edit().putFloat("edge_handle_width", value.coerceIn(ViewDefaults.EDGE_HANDLE_WIDTHS)).apply()
    var edgeHandleHeight: Float
        get() = prefs.getFloat("edge_handle_height", ViewDefaults.EDGE_HANDLE_HEIGHT).coerceIn(ViewDefaults.EDGE_HANDLE_HEIGHTS)
        set(value) = prefs.edit().putFloat("edge_handle_height", value.coerceIn(ViewDefaults.EDGE_HANDLE_HEIGHTS)).apply()
    var edgeHandleAlpha: Float
        get() = prefs.getFloat("edge_handle_alpha", ViewDefaults.EDGE_HANDLE_ALPHA).coerceIn(ViewDefaults.EDGE_HANDLE_ALPHAS)
        set(value) = prefs.edit().putFloat("edge_handle_alpha", value.coerceIn(ViewDefaults.EDGE_HANDLE_ALPHAS)).apply()

    /** The one-time hint beside the edge handle was closed (or the panel was opened once). */
    var edgeHintSeen: Boolean
        get() = prefs.getBoolean("edge_hint_seen", false)
        set(value) = prefs.edit().putBoolean("edge_hint_seen", value).apply()

    /** The edge menu's shortcuts: stable menu node ids joined with "," (docs/design/EDGE-MENU.md section 7). */
    var shortcuts: String
        get() = prefs.getString("menu_shortcuts", "") ?: ""
        set(value) = prefs.edit().putString("menu_shortcuts", value).apply()

    /**
     * How many tools the UI shows (More > Tools to show). An unknown stored value reads as EVERYTHING: never hide by accident.
     * [migrateFeatureLevelPrefs] always writes a real value, so the fallback only covers a corrupt file.
     */
    var featureLevel: FeatureLevel
        get() = readFeatureLevel(prefs)
        set(value) = prefs.edit().putString("feature_level", value.name).apply()

    /** The one-time level picker was answered. The migration sets it on an install that existed before feature levels; a new install starts unasked. */
    var featureLevelAsked: Boolean
        get() = prefs.getBoolean("feature_level_asked", false)
        set(value) = prefs.edit().putBoolean("feature_level_asked", value).apply()

    /** The first-run "print in 3 taps" strip on Prepare was closed (or the first print was sent). */
    var coachDismissed: Boolean
        get() = prefs.getBoolean("coach_dismissed", false)
        set(value) = prefs.edit().putBoolean("coach_dismissed", value).apply()

    var autoSlice: Boolean
        get() = prefs.getBoolean("auto_slice", true)
        set(value) = prefs.edit().putBoolean("auto_slice", value).apply()

    /** Filaments of an opened project: "ask" (default), "project" (use its filaments) or "mine" (keep the app's). */
    var projectFilaments: String
        get() = prefs.getString("project_filaments", "ask") ?: "ask"
        set(value) = prefs.edit().putString("project_filaments", value).apply()


    /** Soft shadow under the objects on the bed (Prepare). */
    var contactShadows: Boolean
        get() = prefs.getBoolean("contact_shadows", true)
        set(value) = prefs.edit().putBoolean("contact_shadows", value).apply()

    /** Realistic shading of the models in the 3D view (physically based, studio lighting); off = the plain look. */
    var realistic: Boolean
        get() = prefs.getBoolean("realistic_render", false)
        set(value) = prefs.edit().putBoolean("realistic_render", value).apply()

    /** Printed layer lines on the models in the 3D view (from the print preset's layer heights). */
    var layerLines: Boolean
        get() = prefs.getBoolean("layer_lines", false)
        set(value) = prefs.edit().putBoolean("layer_lines", value).apply()
    var edgeOutline: Boolean
        get() = prefs.getBoolean("edge_outline", false)
        set(value) = prefs.edit().putBoolean("edge_outline", value).apply()

    /** How the selection shows in the 3D view ([app.orcaandroid.render.SelectionStyle] bits). */
    var selectionStyle: Int
        get() = prefs.getInt("selection_style", app.orcaandroid.render.SelectionStyle.DEFAULT)
        set(value) = prefs.edit().putInt("selection_style", value).apply()

    /** Preview supersampling ([app.orcaandroid.render.Supersample]): off, when the camera is still (default), always. */
    var supersample: Int
        get() = prefs.getInt("preview_supersample", app.orcaandroid.render.Supersample.STILL)
        set(value) = prefs.edit().putInt("preview_supersample", value).apply()

    /** Body drags snap to edges and middles: on the plate (Prepare, off by default) and in the Build workspace (on). */
    var snapPrepare: Boolean
        get() = prefs.getBoolean("snap_prepare", false)
        set(value) = prefs.edit().putBoolean("snap_prepare", value).apply()
    /** The Reshape (sculpt) brush used last; the first use is Grab. */
    var sculptBrush: String
        get() = prefs.getString("sculpt_brush", null) ?: DEFAULT_SCULPT_BRUSH
        set(value) = prefs.edit().putString("sculpt_brush", value).apply()
    /** The Reshape brush radius (mm) used last; the first use is 30 mm. */
    var sculptRadius: Float
        get() = prefs.getFloat("sculpt_radius", DEFAULT_SCULPT_RADIUS)
        set(value) = prefs.edit().putFloat("sculpt_radius", value).apply()

    var snapBuild: Boolean
        get() = prefs.getBoolean("snap_build", true)
        set(value) = prefs.edit().putBoolean("snap_build", value).apply()

    /** The plate's other objects in the Build workspace: 0 ghosted (default), 1 shown solid, 2 hidden. */
    var buildOthers: Int
        get() = prefs.getInt("build_others", 0)
        set(value) = prefs.edit().putInt("build_others", value).apply()

    /** Build workspace: the printer's volume drawn as a ghost under the object, for scale (on by default). */
    var buildPrinter: Boolean
        get() = prefs.getBoolean("build_printer", true)
        set(value) = prefs.edit().putBoolean("build_printer", value).apply()

    /** 3D view projection: perspective (default) or orthographic, the desktop's use_perspective_camera. */
    var perspective: Boolean
        get() = prefs.getBoolean("perspective_camera", true)
        set(value) = prefs.edit().putBoolean("perspective_camera", value).apply()

    /** The local MCP server for AI clients (see `docs/mcp-tool-layer.md`); off by default. */
    var aiTools: Boolean
        get() = prefs.getBoolean("ai_tools", false)
        set(value) = prefs.edit().putBoolean("ai_tools", value).apply()

    /** The MCP server also listens on the local network (all interfaces), not only on 127.0.0.1. */
    var aiToolsLan: Boolean
        get() = prefs.getBoolean("ai_tools_lan", false)
        set(value) = prefs.edit().putBoolean("ai_tools_lan", value).apply()

    /** Bearer token AI clients must send; made on first use, replaced by [newAiToken]. */
    val aiToken: String
        get() = secure.getString("ai_token", null) ?: newAiToken()

    fun newAiToken(): String {
        val bytes = ByteArray(24).also { java.security.SecureRandom().nextBytes(it) }
        val token = bytes.joinToString("") { "%02x".format(it) }
        secure.edit().putString("ai_token", token).apply()
        return token
    }

    /** Printers chosen in the setup, as printerKey(model, nozzle). */
    var selectedPrinters: Set<String>
        get() = prefs.getStringSet("selected_printers", emptySet()).orEmpty()
        set(value) = prefs.edit().putStringSet("selected_printers", value).apply()

    /** Filament vendors/types hidden from the filament lists (like the desktop's filament selection). */
    var hiddenFilamentVendors: Set<String>
        get() = prefs.getStringSet("hidden_filament_vendors", emptySet()).orEmpty()
        set(value) = prefs.edit().putStringSet("hidden_filament_vendors", value).apply()

    /** Plate types hidden from the plate type pickers (like [hiddenFilamentVendors]). */
    var hiddenBedTypes: Set<String>
        get() = prefs.getStringSet("hidden_bed_types", emptySet()).orEmpty()
        set(value) = prefs.edit().putStringSet("hidden_bed_types", value).apply()

    /** Plate type of plates without their own; "" = the printer's default. */
    var preferredBedType: String
        get() = prefs.getString("preferred_bed_type", null).orEmpty()
        set(value) = prefs.edit().putString("preferred_bed_type", value).apply()

    /** Filaments with far apart nozzle temperatures may share a print. */
    var allowMixedTemps: Boolean
        get() = prefs.getBoolean("allow_mixed_temps", false)
        set(value) = prefs.edit().putBoolean("allow_mixed_temps", value).apply()

    /** Risky-setting rules the user allowed for good ("Always"), app-wide; reset in More. */
    var dangerAllowed: Set<String>
        get() = prefs.getStringSet("danger_allowed", emptySet()).orEmpty()
        set(value) = prefs.edit().putStringSet("danger_allowed", value).remove("danger_mutes").apply()

    /** Every slicer option shows, including Expert/develop ones and vendor printers' fixed hardware. */
    var expertSettings: Boolean
        get() = prefs.getBoolean("expert_settings", false)
        set(value) = prefs.edit().putBoolean("expert_settings", value).apply()

    /** Process option keys pinned to the main view under the process picker, in pin order. */
    var pinnedSettings: List<String>
        get() = prefs.getString("pinned_settings", null)?.split(',')?.filter { it.isNotEmpty() }.orEmpty()
        set(value) = prefs.edit().putString("pinned_settings", value.joinToString(",")).apply()

    /** AMS sync keeps the filament presets the user picked for its trays ([trayPicks]). */
    var preferMyFilaments: Boolean
        get() = prefs.getBoolean("prefer_my_filaments", true)
        set(value) = prefs.edit().putBoolean("prefer_my_filaments", value).apply()

    /** Presets the user picked for AMS trays: [TraySource.key] -> (what the tray reported then, the preset). */
    var trayPicks: Map<String, Pair<String, String>>
        get() = runCatching { JSONObject(prefs.getString("tray_picks", null) ?: "{}") }.getOrNull()
            ?.let { o -> o.keys().asSequence().associateWith { k -> o.getJSONObject(k).let { it.getString("loaded") to it.getString("preset") } } }.orEmpty()
        set(value) = prefs.edit().putString("tray_picks",
            JSONObject(value.mapValues { (_, p) -> JSONObject().put("loaded", p.first).put("preset", p.second) }).toString()).apply()

    /** Filament slots as AMS-style tiles, two per line (false = the older one-row-per-slot list). */
    var filamentTiles: Boolean
        get() = prefs.getBoolean("filament_tiles", true)
        set(value) = prefs.edit().putBoolean("filament_tiles", value).apply()

    /** Hide printer presets whose nozzle differs from the one the connected printer reports. */
    var matchNozzle: Boolean
        get() = prefs.getBoolean("match_nozzle", true)
        set(value) = prefs.edit().putBoolean("match_nozzle", value).apply()

    /** Last nozzle diameter (mm) each printer model reported, by printer_model. */
    var installedNozzles: Map<String, Float>
        get() = runCatching { JSONObject(prefs.getString("installed_nozzles", null) ?: "{}") }.getOrNull()
            ?.let { o -> o.keys().asSequence().associateWith { o.getDouble(it).toFloat() } }.orEmpty()
        set(value) = prefs.edit().putString("installed_nozzles", JSONObject(value.mapValues { it.value.toDouble() }).toString()).apply()

    var lastPrinter: String?
        get() = prefs.getString("printer", null)
        set(value) = prefs.edit().putString("printer", value).apply()

    fun lastPrint(printer: String): String? = prefs.getString("print:$printer", null)
    fun setLastPrint(printer: String, print: String) = prefs.edit().putString("print:$printer", print).apply()

    /**
     * The system preset a user printer preset inherits: both stand for the same physical printer, so
     * they share its connection and loaded filaments (kept under the base preset's name).
     */
    fun setPrinterBase(printer: String, base: String) = prefs.edit().apply {
        if (base.isEmpty() || base == printer) remove("base:$printer") else putString("base:$printer", base)
    }.apply()

    private fun family(printer: String) = prefs.getString("base:$printer", null) ?: printer

    fun lastFilaments(printer: String): List<FilamentSlot> =
        filaments(family(printer)).ifEmpty { filaments(printer) }

    private fun filaments(key: String): List<FilamentSlot> = prefs.getString("filaments:$key", null)?.let { json ->
        runCatching {
            JSONArray(json).map {
                val o = it as JSONObject
                FilamentSlot(o.getString("preset"), o.optString("color").ifEmpty { null },
                    overrides = o.optJSONObject("mix")?.let { m -> m.keys().asSequence().associateWith { k -> m.getString(k) } }.orEmpty(),
                    source = o.optJSONObject("source")?.let { s -> TraySource(s.getString("key"), s.getString("loaded"), s.getString("synced")) },
                    look = o.optString("look").ifEmpty { null })
            }
        }.getOrNull()
    }.orEmpty()


    fun setLastFilaments(printer: String, slots: List<FilamentSlot>) = prefs.edit().putString(
        "filaments:${family(printer)}",
        JSONArray(slots.map { f ->
            JSONObject().put("preset", f.preset).put("color", f.color ?: "").apply {
                f.look?.let { put("look", it) }
                // Only the mix recipe outlives a restart; other per-slot edits are session-only.
                if (f.overrides[Mix.IS_MIXED] == "1") put("mix", JSONObject(f.overrides.filterKeys { it in Mix.KEYS }))
                f.source?.let { put("source", JSONObject().put("key", it.key).put("loaded", it.loaded).put("synced", it.synced)) }
            }
        }).toString(),
    ).apply()

    fun connection(printer: String): PrinterConnection? {
        val key = if (secure.contains("conn:${family(printer)}")) family(printer) else printer
        return secure.getString("conn:$key", null)?.let { raw -> runCatching {
            val json = JSONObject(raw)
            val connection = PrinterConnection.fromJson(raw)
            val secret = json.optJSONObject("protectedApiKey")
            if (connection.type == app.orcaandroid.net.HostType.PLUGIN && secret != null)
                connection.copy(apiKey = ConnectionSecrets.reveal(key, secret)) else connection
        }.getOrNull() }
    }

    fun setConnection(printer: String, connection: PrinterConnection?) {
        val key = family(printer)
        val encoded = connection?.let { current ->
            val value = JSONObject(current.toJson())
            if (current.type == app.orcaandroid.net.HostType.PLUGIN) {
                value.put("apiKey", "").put("protectedApiKey", ConnectionSecrets.protect(key, current.apiKey))
            }
            value.toString()
        }
        secure.edit().apply {
            if (key != printer) remove("conn:$printer")
            if (encoded == null) remove("conn:$key") else putString("conn:$key", encoded)
        }.apply()
    }

    var recents: List<RecentFile>
        get() = runCatching {
            JSONArray(prefs.getString("recents", "[]")).map {
                val o = it as JSONObject
                RecentFile(o.getString("uri"), o.getString("name"), o.optBoolean("project"), o.optLong("time"))
            }
        }.getOrDefault(emptyList())
        set(value) = prefs.edit().putString("recents", JSONArray(value.map {
            JSONObject().put("uri", it.uri).put("name", it.name).put("project", it.isProject).put("time", it.time)
        }).toString()).apply()

    fun addRecent(file: RecentFile) {
        recents = (listOf(file) + recents.filter { it.uri != file.uri }).take(12)
    }
}

const val DEFAULT_SCULPT_BRUSH = "grab"
const val DEFAULT_SCULPT_RADIUS = 30f
const val DEFAULT_UNDO_LIMIT = 200
const val MAX_UNDO_LIMIT = 5000
const val DEFAULT_AUTO_SAVE_SECONDS = 60
val AUTO_SAVE_RANGE = 10..3600
const val AI_TOOLS_PORT = 8765

/** A stored plate switcher name; unknown or the retired CHIPS give TABS. */
internal fun parsePlateSwitcher(name: String?): PlateSwitcher =
    runCatching { PlateSwitcher.valueOf(name!!) }.getOrNull()?.takeIf { it != PlateSwitcher.CHIPS } ?: ViewDefaults.PLATES

/** The stored feature level; an unknown or missing value reads as EVERYTHING (never hide by accident). */
internal fun readFeatureLevel(prefs: SharedPreferences): FeatureLevel =
    runCatching { FeatureLevel.valueOf(prefs.getString("feature_level", null)!!) }.getOrDefault(FeatureLevel.EVERYTHING)

/**
 * One-time choice of the starting feature level. Nothing to do once `feature_level` exists. Else an empty file is a new install:
 * Standard, and the picker still has to be asked. Any other file is an install from before feature levels (or a restored old
 * backup): Everything, so nothing it already shows disappears, and no picker. Runs first in [AppSettings] init.
 */
internal fun migrateFeatureLevelPrefs(prefs: SharedPreferences) {
    if (prefs.contains("feature_level")) return
    val edit = prefs.edit()
    if (prefs.all.isEmpty()) {
        edit.putString("feature_level", FeatureLevel.STANDARD.name)
    } else {
        edit.putString("feature_level", FeatureLevel.EVERYTHING.name).putBoolean("feature_level_asked", true)
    }
    edit.apply()
}

/**
 * [AppSettings.migrateOldLayout] on any preferences file: the retired Layout lab's `layout_lab` JSON becomes the individual
 * keys (clamped as the lab's own parser did), every other lab field is dropped (its value is a constant now), and the
 * lab key and the retired `builder_entries_split` key are removed, so this runs only once. A JSON that does not parse
 * writes nothing but is removed too. With neither key present nothing is written.
 */
internal fun migrateOldLayoutPrefs(prefs: SharedPreferences) {
    if (!prefs.contains("layout_lab") && !prefs.contains("builder_entries_split")) return
    val edit = prefs.edit()
    val o = prefs.getString("layout_lab", null)?.let { runCatching { JSONObject(it) }.getOrNull() }
    if (o != null) {
        fun num(name: String) = if (o.has(name)) o.optDouble(name).takeUnless { it.isNaN() }?.toFloat() else null
        fun bool(name: String) = if (o.has(name) && o.opt(name) is Boolean) o.optBoolean(name) else null
        num("uiScale")?.let { edit.putFloat("interface_size", ViewDefaults.snapInterfaceSize(it)) }
        num("pinchSpeed")?.let { edit.putFloat("pinch_speed", it.coerceIn(ViewDefaults.PINCH_SPEEDS)) }
        num("wheelSpeed")?.let { edit.putFloat("wheel_speed", it.coerceIn(ViewDefaults.WHEEL_SPEEDS)) }
        bool("showPlates")?.let { edit.putBoolean("show_plates", it) }
        bool("plateHd")?.let { edit.putBoolean("plate_hd", it) }
        bool("panelTucked")?.let { edit.putBoolean("panel_tucked", it) }
        num("panelWidth")?.let { edit.putFloat("panel_width", it.coerceAtLeast(0f)) }
        num("sliceX")?.let { edit.putFloat("slice_x", it.coerceAtMost(1f)) }
        num("sliceY")?.let { edit.putFloat("slice_y", it.coerceAtMost(1f)) }
        num("lightAzimuth")?.let { edit.putFloat("light_azimuth", it.coerceIn(ViewDefaults.LIGHT_AZIMUTHS)) }
        num("lightElevation")?.let { edit.putFloat("light_elevation", it.coerceIn(ViewDefaults.LIGHT_ELEVATIONS)) }
        num("overlayAlpha")?.let { edit.putFloat("overlay_alpha", it.coerceIn(ViewDefaults.OVERLAY_ALPHAS)) }
        num("plateUnderAlpha")?.let { edit.putFloat("plate_under_alpha", it.coerceIn(ViewDefaults.PLATE_UNDER_ALPHAS)) }
        num("plateScale")?.let { edit.putFloat("plate_scale", it.coerceIn(ViewDefaults.PLATE_SCALES)) }
        num("overlayScale")?.let { edit.putFloat("overlay_scale", it.coerceIn(ViewDefaults.OVERLAY_SCALES)) }
        num("sliceScale")?.let { edit.putFloat("slice_scale", it.coerceIn(ViewDefaults.SLICE_SCALES)) }
        num("textScale")?.let { edit.putFloat("text_scale", it.coerceIn(ViewDefaults.TEXT_SCALES)) }
        bool("fullscreenPortrait")?.let { edit.putBoolean("fullscreen_portrait", it) }
        bool("platesOnHandle")?.let { edit.putBoolean("plates_on_handle", it) }
        bool("toolsLeft")?.let { edit.putBoolean("tools_left", it) }
        bool("toolsCollapsed")?.let { edit.putBoolean("tools_collapsed", it) }
        num("toolsRowX")?.let { edit.putFloat("tools_row_x", it) }
        num("toolsRowY")?.let { edit.putFloat("tools_row_y", it) }
        if (o.has("plates")) runCatching { PlateSwitcher.valueOf(o.getString("plates")) }.getOrNull()?.let {
            edit.putString("plate_switcher", parsePlateSwitcher(it.name).name)
        }
    }
    edit.remove("layout_lab").remove("builder_entries_split").apply()
}
