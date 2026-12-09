package app.orcaandroid.ui.settings

import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.FolderZip
import androidx.compose.foundation.layout.size
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import app.orcaandroid.BuildConfig
import androidx.compose.ui.text.input.PasswordVisualTransformation
import app.orcaandroid.R
import app.orcaandroid.core.AppBackup
import app.orcaandroid.core.PresetType
import app.orcaandroid.core.ThemeMode
import app.orcaandroid.ui.AppViewModel
import app.orcaandroid.ui.EditorTarget
import app.orcaandroid.ui.Feature
import app.orcaandroid.ui.UiState
import app.orcaandroid.ui.edgeMenuOn
import app.orcaandroid.ui.shows
import app.orcaandroid.ui.components.SectionTitle
import app.orcaandroid.ui.prepare.CalibrationDialog
import app.orcaandroid.ui.prepare.SwitchRow

/** App settings, preset management, calibration, recent files and about. */
@Composable
fun MoreScreen(state: UiState, vm: AppViewModel) {
    var dialog by remember { mutableStateOf<String?>(null) }
    var calibStart by remember { mutableStateOf<String?>(null) }
    val importPresets = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { if (it.isNotEmpty()) vm.presets.importPresets(it) }
    // The passphrase is asked first for a backup (then the file is created), after picking the file for a restore.
    var backupPassphrase by remember { mutableStateOf<CharArray?>(null) }
    var restoreFrom by remember { mutableStateOf<Uri?>(null) }
    val saveBackup = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) { uri ->
        val pass = backupPassphrase
        backupPassphrase = null
        if (uri != null && pass != null) vm.presets.exportBackup(uri, pass) else pass?.fill(' ')
    }
    val restoreBackup = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> if (uri != null) { restoreFrom = uri; dialog = "backup_import" } }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()), horizontalAlignment = Alignment.CenterHorizontally) {
        Column(Modifier.widthIn(max = 720.dp).fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            // Collapsed by default (user 2026-10-28): File on the Prepare top bar has the same list; this stays as a fallback.
            if (state.chrome.recents.isNotEmpty()) Section(stringResource(R.string.recent), summary = state.chrome.recents.size.coerceAtMost(10).toString()) {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(vertical = 4.dp)) { state.chrome.recents.take(10).forEach { r -> RecentRow(r, { vm.files.openRecent(r) }) { vm.files.removeRecent(r) } } }
                }
            }

            // Always open (feature levels): how many tools the menus show; the first-run dialog has the same picker.
            SectionTitle(stringResource(R.string.feature_level_title))
            FeatureLevelPicker(state.chrome.featureLevel, vm::setFeatureLevel)
            Text(stringResource(R.string.feature_level_note), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)

            if (state.shows(Feature.CALIBRATION)) {
                SectionTitle(stringResource(R.string.calibration))
                Entry(stringResource(R.string.calibration_tests), stringResource(R.string.calibration_tests_text)) { dialog = "calib" }
                Entry(stringResource(R.string.print_doctor), stringResource(R.string.print_doctor_entry_text)) { dialog = "doctor" }
            }

            // Collapsed like the sections below it: open, its ~15 entries pushed AI tools ... Experimental off the screen.
            Section(stringResource(R.string.printers_and_presets), summary = stringResource(R.string.n_printers_selected, state.device.selectedPrinters.size)) {
                Entry(stringResource(R.string.manage_printers), stringResource(R.string.n_printers_selected, state.device.selectedPrinters.size)) { vm.presets.openPrinterSetup() }
                Entry(stringResource(R.string.filament_vendors), stringResource(R.string.filament_vendors_text)) { dialog = "vendors" }
                if (state.device.supportsBedTypes) Entry(stringResource(R.string.plate_types), stringResource(R.string.plate_types_text)) { dialog = "plates" }
                SwitchRow(stringResource(R.string.prefer_my_filaments), state.device.preferMyFilaments, onChange = vm.presets::setPreferMyFilaments)
                Text(stringResource(R.string.prefer_my_filaments_text), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                SwitchRow(stringResource(SettingPath.MIXED_TEMPS.label), state.device.allowMixedTemps, onChange = vm.presets::setAllowMixedTemps)
                Text(stringResource(R.string.allow_mixed_temps_text), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                SwitchRow(stringResource(R.string.match_nozzle), state.device.matchNozzle, onChange = vm.presets::setMatchNozzle)
                Text(stringResource(R.string.match_nozzle_text) + state.device.installedNozzles.entries.joinToString("") { "\n${it.key}: %.1f mm".format(it.value) },
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                // Turning it on asks first (disclaimer); off is immediate.
                SwitchRow(stringResource(R.string.expert_settings), state.device.expertSettings) { on -> if (on) dialog = "expert" else vm.presets.setExpertSettings(false) }
                Text(stringResource(R.string.expert_settings_text), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (state.device.dangerAllowed.isNotEmpty()) {
                    val names = mapOf("NOZZLE_TEMP" to R.string.danger_name_nozzle_temp, "BED_TEMP" to R.string.danger_name_bed_temp,
                        "PRINTER_GEOMETRY" to R.string.danger_name_printer_geometry)
                    val allowed = state.device.dangerAllowed.mapNotNull { names[it] }.map { stringResource(it) }.joinToString(", ")
                    Entry(stringResource(R.string.danger_reset), stringResource(R.string.danger_reset_text, allowed)) { vm.presets.resetDangerAllowed() }
                }
                Entry(stringResource(R.string.import_presets), stringResource(R.string.import_presets_text)) { importPresets.launch(arrayOf("*/*")) }
                Entry(stringResource(R.string.sync_cloud_presets), stringResource(R.string.sync_cloud_presets_text)) { vm.presets.syncCloudPresets() }
                Entry(stringResource(R.string.compare_presets), null) { vm.presets.openEditor(EditorTarget.Preset(PresetType.PRINT, pickCompare = true)) }
                Entry(stringResource(R.string.check_profile_updates), stringResource(R.string.check_profile_updates_text)) { vm.presets.checkProfileUpdates() }
                ProfileUpdatesCard(state, vm)
            }

            // Also at any level while the server is on: its off switch must stay reachable.
            if (state.shows(Feature.AI_TOOLS) || state.chrome.aiTools) {
                Section(stringResource(R.string.ai_tools), summary = stringResource(if (state.chrome.aiTools) R.string.on else R.string.off)) { AiToolsSection(state, vm) }
            }

            Section(stringResource(R.string.orca_cloud)) {
                OrcaCloudSection(showPlugins = state.shows(Feature.PYTHON_PLUGINS))
                Entry(stringResource(R.string.sync_orca_cloud_presets), stringResource(R.string.sync_orca_cloud_presets_text)) { vm.presets.syncOrcaCloudPresets() }
                Entry(stringResource(R.string.upload_orca_cloud_presets), stringResource(R.string.upload_orca_cloud_presets_text)) { vm.presets.uploadOrcaCloudPresets() }
            }

            if (state.shows(Feature.PYTHON_PLUGINS)) {
                Section("Local extensions") { LocalPluginsSection() }
            }

            Section(stringResource(R.string.backup)) {
                Entry(stringResource(R.string.backup_export), stringResource(R.string.backup_export_text)) { dialog = "backup_export" }
                Entry(stringResource(R.string.backup_import), stringResource(R.string.backup_import_text)) { restoreBackup.launch(arrayOf("*/*")) }
            }

            // Zoom speeds (user 2026-10-19: the Quest thumbstick zooms far too fast; the pinch slider came first).
            Section(stringResource(R.string.controls)) {
                ZoomSlider(R.string.lab_pinch_speed, state.workspace.pinchSpeed, app.orcaandroid.core.ViewDefaults.PINCH_SPEEDS, vm::setPinchSpeed)
                ZoomSlider(R.string.wheel_zoom_speed, state.workspace.wheelSpeed, app.orcaandroid.core.ViewDefaults.WHEEL_SPEEDS, vm::setWheelSpeed)
            }

            // Feel knobs (user 2026-10-27), also over MCP: tuning_get / tuning_set.
            if (state.shows(Feature.TUNING)) Section(stringResource(R.string.tuning), summary = stringResource(R.string.tuning_summary)) { TuningSection() }

            Section(stringResource(R.string.appearance)) {
                LayoutPrefs(state, vm)
                SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                    listOf(ThemeMode.SYSTEM to R.string.theme_system, ThemeMode.LIGHT to R.string.theme_light, ThemeMode.DARK to R.string.theme_dark)
                        .forEachIndexed { i, (mode, label) ->
                            SegmentedButton(state.chrome.themeMode == mode, { vm.setThemeMode(mode) }, SegmentedButtonDefaults.itemShape(i, 3)) { Text(stringResource(label)) }
                        }
                }
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) SwitchRow(stringResource(R.string.dynamic_color), state.chrome.dynamicColor, onChange = vm::setDynamicColor)
                ThemePresetList(state, vm)
                SwitchRow(stringResource(R.string.contact_shadows), state.workspace.contactShadows, onChange = vm::setContactShadows)
                // The desktop's View > Use Orthogonal View; a setting here since perspective is the usual look (user 2026-10-19). K toggles.
                SwitchRow(stringResource(R.string.orthographic_camera), !state.workspace.perspective, onChange = { vm.setPerspective(!it) })
                // Sharp layer lines without moire in Preview (user 2026-10-20); while moving costs GPU, so off by default.
                Text(stringResource(R.string.preview_supersample), style = MaterialTheme.typography.bodyLarge)
                SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                    listOf(R.string.supersample_off, R.string.supersample_still, R.string.supersample_always).forEachIndexed { i, label ->
                        SegmentedButton(state.workspace.supersample == i, { vm.setSupersample(i) }, SegmentedButtonDefaults.itemShape(i, 3)) { Text(stringResource(label)) }
                    }
                }
                Text(stringResource(R.string.selection_style), style = MaterialTheme.typography.bodyLarge)
                androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    val labels = listOf(R.string.selection_outline, R.string.selection_xray, R.string.selection_rim,
                        R.string.selection_wireframe, R.string.selection_box, R.string.selection_tint)
                    app.orcaandroid.render.SelectionStyle.ALL.zip(labels).forEach { (bit, label) ->
                        val on = state.workspace.selectionStyle and bit != 0
                        androidx.compose.material3.FilterChip(on, { vm.setSelectionStyle(state.workspace.selectionStyle xor bit) },
                            label = { Text(stringResource(label)) })
                    }
                }
                if (state.shows(Feature.DESIGN_MODE)) Entry(stringResource(R.string.design_mode), stringResource(R.string.design_mode_text)) { vm.setDesignMode(true) }
                val custom = state.chrome.themeSpec.customCount(true) + state.chrome.themeSpec.customCount(false)
                if (custom > 0) Entry(stringResource(R.string.reset_colors), pluralStringResource(R.plurals.n_custom_colors, custom, custom)) { dialog = "reset_colors" }
            }

            Section(stringResource(R.string.pen)) {
                val pen = state.workspace.pen
                SwitchRow(stringResource(R.string.pen_ignore_fingers), pen.ignoreFingers, onChange = { vm.setPen(pen.copy(ignoreFingers = it)) })
                PenActionRow(stringResource(R.string.pen_button1), pen.button1) { vm.setPen(pen.copy(button1 = it)) }
                PenActionRow(stringResource(R.string.pen_button2), pen.button2) { vm.setPen(pen.copy(button2 = it)) }
                PenActionRow(stringResource(R.string.pen_eraser), pen.eraser) { vm.setPen(pen.copy(eraser = it)) }
                SwitchRow(stringResource(R.string.pen_pressure), pen.pressure, onChange = { vm.setPen(pen.copy(pressure = it)) })
                if (pen.pressure) Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(stringResource(R.string.pen_curve), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                    app.orcaandroid.core.PressureCurve.entries.forEach { c ->
                        androidx.compose.material3.FilterChip(pen.curve == c, { vm.setPen(pen.copy(curve = c)) },
                            { Text(stringResource(when (c) {
                                app.orcaandroid.core.PressureCurve.SOFT -> R.string.pen_curve_soft
                                app.orcaandroid.core.PressureCurve.LINEAR -> R.string.pen_curve_linear
                                app.orcaandroid.core.PressureCurve.FIRM -> R.string.pen_curve_firm
                            })) }, Modifier.padding(start = 4.dp))
                    }
                }
                Text(stringResource(R.string.pen_text), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }

            Section(stringResource(R.string.misc)) {
                SwitchRow(stringResource(R.string.double_back_quit), state.chrome.doubleBackToQuit, onChange = vm::setDoubleBackToQuit)
                SwitchRow(stringResource(R.string.auto_slice), state.slicing.autoSlice, onChange = vm::setAutoSlice)
                Text(stringResource(R.string.auto_slice_text), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(stringResource(R.string.project_filaments), style = MaterialTheme.typography.titleSmall)
                SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                    listOf("ask" to R.string.pf_ask, "mine" to R.string.pf_mine, "project" to R.string.pf_project, "both" to R.string.pf_both).forEachIndexed { i, (mode, label) ->
                        SegmentedButton(state.device.projectFilaments == mode, { vm.setProjectFilaments(mode) }, SegmentedButtonDefaults.itemShape(i, 4)) { Text(stringResource(label), maxLines = 1) }
                    }
                }
                Text(stringResource(R.string.project_filaments_text), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                UndoLimitRow(state.chrome.undoLimit, vm::setUndoLimit)
                AutoSaveRow(state.chrome.autoSaveSeconds, vm::setAutoSave)
            }

            // Collapsed: unfinished features that are off by default.
            if (state.shows(Feature.EXPERIMENTAL)) Section(stringResource(R.string.experimental)) {
                SwitchRow(stringResource(R.string.focus_room_title), state.chrome.focusRoom, onChange = vm::setFocusRoom)
                Text(stringResource(R.string.focus_room_text), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                SwitchRow(stringResource(R.string.edge_menu_title), state.chrome.edgeMenu, onChange = vm::setEdgeMenu)
                Text(stringResource(R.string.edge_menu_text), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (state.edgeMenuOn) {
                    SwitchRow(stringResource(R.string.edge_menu_left), state.chrome.edgeMenuLeft, onChange = vm::setEdgeMenuLeft)
                    EdgeHandlePrefs(state, vm)
                }
            }

            Section(stringResource(R.string.about), summary = BuildConfig.VERSION_NAME) { About() }

            Text(stringResource(R.string.more_tools_hint), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
    when (dialog) {
        "calib" -> CalibrationDialog(vm, calibStart) { dialog = null; calibStart = null }
        "doctor" -> PrintDoctorDialog(state, vm, onCalibration = { calibStart = it; dialog = "calib" }) { dialog = null }
        "reset_colors" -> AlertDialog(
            onDismissRequest = { dialog = null },
            text = { Text(stringResource(R.string.reset_colors_confirm)) },
            confirmButton = { TextButton({ dialog = null; vm.setThemeSpec(state.chrome.themeSpec.reset(true).reset(false)) }) { Text(stringResource(R.string.reset)) } },
            dismissButton = { TextButton({ dialog = null }) { Text(stringResource(R.string.cancel)) } },
        )
        "expert" -> app.orcaandroid.ui.components.ConfirmDialog(stringResource(R.string.expert_settings), stringResource(R.string.expert_settings_warning),
            stringResource(R.string.expert_settings_enable), { vm.presets.setExpertSettings(true) }) { dialog = null }
        "vendors" -> FilamentVendorsDialog(state, vm) { dialog = null }
        "plates" -> PlateTypesDialog(state, vm) { dialog = null }
        "backup_export" -> PassphraseDialog(stringResource(R.string.backup_export), stringResource(R.string.backup_export_warning), confirm = true,
            onDismiss = { dialog = null }) { pass ->
            dialog = null
            backupPassphrase = pass
            saveBackup.launch("orcastudio-" + java.text.SimpleDateFormat("yyyyMMdd", java.util.Locale.ROOT).format(java.util.Date()) + ".osbk")
        }
        "backup_import" -> PassphraseDialog(stringResource(R.string.backup_import), stringResource(R.string.backup_import_warning), confirm = false,
            onDismiss = { dialog = null; restoreFrom = null }) { pass ->
            dialog = null
            restoreFrom?.let { vm.presets.importBackup(it, pass) }
            restoreFrom = null
        }
    }
}

/** A More section whose content folds away under its title (state kept while the screen lives). */
@Composable
private fun Section(title: String, initiallyOpen: Boolean = false, summary: String? = null, content: @Composable () -> Unit) {
    var open by androidx.compose.runtime.saveable.rememberSaveable(title) { mutableStateOf(initiallyOpen) }
    app.orcaandroid.ui.components.CollapsibleTitle(title, open, { open = !open }) {
        if (!open && summary != null) Text(summary, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = androidx.compose.ui.text.style.TextAlign.End, maxLines = 1)
    }
    if (open) Column(verticalArrangement = Arrangement.spacedBy(4.dp)) { content() }
}

/** A recent file, desktop style: file icon, name, where it lives, and when it was used. Long press: Remove from Recent files. */
@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable
private fun RecentRow(r: app.orcaandroid.core.RecentFile, onClick: () -> Unit, onRemove: () -> Unit) {
    val context = LocalContext.current
    val place = remember(r.uri) { recentPlace(context, r.uri) }
    var menu by remember { mutableStateOf(false) }
    androidx.compose.foundation.layout.Box {
        Row(Modifier.fillMaxWidth().combinedClickable(onLongClick = { menu = true }, onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Icon(if (r.isProject) Icons.Outlined.FolderZip else Icons.Outlined.Description, null, Modifier.size(18.dp),
                tint = MaterialTheme.colorScheme.onSurfaceVariant)
            Column(Modifier.weight(1f)) {
                Text(r.name, style = MaterialTheme.typography.bodyMedium, maxLines = 1,
                    overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                if (place != null) Text(place, style = MaterialTheme.typography.labelSmall, maxLines = 1,
                    overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (r.time > 0) Text(android.text.format.DateUtils.getRelativeTimeSpanString(r.time, System.currentTimeMillis(),
                android.text.format.DateUtils.MINUTE_IN_MILLIS, android.text.format.DateUtils.FORMAT_ABBREV_RELATIVE).toString(),
                style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        androidx.compose.material3.DropdownMenu(menu, { menu = false }) {
            androidx.compose.material3.DropdownMenuItem(text = { Text(stringResource(R.string.recent_remove)) },
                onClick = { menu = false; onRemove() })
        }
    }
}

/**
 * Where a recent file lives, so same-named entries can be told apart: the folder for shared storage
 * ("primary:Download/a.stl" -> "Download"), else the name of the app that provides it (Drive, Downloads, ...).
 * Null for app-internal copies and unknown providers.
 */
private fun recentPlace(context: android.content.Context, uri: String): String? = runCatching {
    val u = android.net.Uri.parse(uri)
    when {
        u.scheme == "file" -> null
        u.authority == "com.android.externalstorage.documents" ->
            android.provider.DocumentsContract.getDocumentId(u).substringAfter(':').substringBeforeLast('/', "").ifEmpty { null }
        u.authority == context.packageName + ".files" -> null
        else -> u.authority?.let { context.packageManager.resolveContentProvider(it, 0)?.loadLabel(context.packageManager)?.toString() }
    }
}.getOrNull()

/** Found profile updates with Install. */
@Composable
private fun ProfileUpdatesCard(state: UiState, vm: AppViewModel) {
    val updates = state.device.profileUpdates?.takeIf { it.isNotEmpty() } ?: return
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp)) {
            updates.forEach { Text("${it.vendor}: ${it.installed} → ${it.available}", style = MaterialTheme.typography.bodySmall) }
            val progress = state.device.profileUpdateProgress
            if (progress != null) {
                Text(progress, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.padding(top = 8.dp))
                LinearProgressIndicator(Modifier.fillMaxWidth().padding(vertical = 4.dp))
            } else {
                TextButton(onClick = vm.presets::installProfileUpdates) { Text(stringResource(R.string.install_updates)) }
            }
        }
    }
}

/** One slider per [app.orcaandroid.core.Tuning] knob, applied live, and a reset. */
@Composable
private fun TuningSection() {
    val t = app.orcaandroid.core.Tuning
    t.version.intValue
    for (k in t.knobs) {
        val v = t[k.key]
        Text("${k.label}: ${t.fmt(v)}${k.unit}" + if (kotlin.math.abs(v - k.default) > 1e-4f) "  (${t.fmt(k.default)})" else "", style = MaterialTheme.typography.bodyMedium)
        val steps = if (k.step > 0f) ((k.max - k.min) / k.step).toInt() - 1 else 0
        androidx.compose.material3.Slider(v, { t.set(k.key, if (k.step > 0f) k.min + kotlin.math.round((it - k.min) / k.step) * k.step else it) },
            valueRange = k.min..k.max, steps = steps.coerceIn(0, 200))
    }
    TextButton(onClick = { t.reset() }) { Text(stringResource(R.string.reset)) }
}

/** A zoom speed slider (in %, the label takes the formatted value), applied live. */
@Composable
private fun ZoomSlider(label: Int, value: Float, range: ClosedFloatingPointRange<Float>, onSet: (Float) -> Unit) {
    Text(stringResource(label, kotlin.math.round(value * 100).toInt().toString() + "%"), style = MaterialTheme.typography.bodyMedium)
    androidx.compose.material3.Slider(value, onSet, valueRange = range)
}

/** Asks for the backup passphrase ([confirm]: twice, for a new backup). */
@Composable
private fun PassphraseDialog(title: String, text: String, confirm: Boolean, onDismiss: () -> Unit, onDone: (CharArray) -> Unit) {
    var pass by remember { mutableStateOf("") }
    var again by remember { mutableStateOf("") }
    val tooShort = pass.length < AppBackup.MIN_PASSPHRASE
    val mismatch = confirm && again != pass
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(text, style = MaterialTheme.typography.bodyMedium)
                OutlinedTextField(pass, { pass = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text(stringResource(R.string.passphrase)) },
                    visualTransformation = PasswordVisualTransformation(),
                    supportingText = if (confirm && tooShort) { { Text(stringResource(R.string.passphrase_min, AppBackup.MIN_PASSPHRASE)) } } else null)
                if (confirm) OutlinedTextField(again, { again = it }, Modifier.fillMaxWidth(), singleLine = true,
                    label = { Text(stringResource(R.string.passphrase_repeat)) }, visualTransformation = PasswordVisualTransformation(), isError = again.isNotEmpty() && mismatch)
            }
        },
        confirmButton = {
            TextButton(onClick = { onDone(pass.toCharArray()) }, enabled = pass.isNotEmpty() && !(confirm && (tooShort || mismatch))) {
                Text(stringResource(R.string.ok))
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.cancel)) } },
    )
}

/** Undo steps to keep; applied as soon as the field holds a valid number. */
@Composable
private fun UndoLimitRow(limit: Int, onChange: (Int) -> Unit) {
    var text by remember(limit) { mutableStateOf(limit.toString()) }
    val value = text.toIntOrNull()?.takeIf { it in 1..app.orcaandroid.core.MAX_UNDO_LIMIT }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(stringResource(R.string.undo_limit), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
        OutlinedTextField(
            text,
            { t ->
                text = t.filter(Char::isDigit).take(4)
                text.toIntOrNull()?.takeIf { it in 1..app.orcaandroid.core.MAX_UNDO_LIMIT && it != limit }?.let(onChange)
            },
            Modifier.width(110.dp),
            singleLine = true,
            isError = value == null,
            keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Number),
        )
    }
}

/** The MCP server for AI clients: switch, address, token and a ready-made `claude mcp add` command. */
@Composable
private fun AiToolsSection(state: UiState, vm: AppViewModel) {
    val context = LocalContext.current
    val port = app.orcaandroid.core.AI_TOOLS_PORT
    SwitchRow(stringResource(R.string.ai_tools_switch), state.chrome.aiTools, onChange = vm::setAiTools)
    Text(stringResource(R.string.ai_tools_text, port), style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant)
    if (!state.chrome.aiTools) return
    SwitchRow(stringResource(R.string.ai_tools_lan), state.chrome.aiToolsLan, onChange = { vm.setAiTools(true, it) })
    if (state.chrome.aiToolsLan) Text(stringResource(R.string.ai_tools_lan_text, state.chrome.aiAddresses.joinToString { "http://$it:$port/mcp" }.ifEmpty { "-" }),
        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    state.chrome.aiError?.let { Text(stringResource(R.string.ai_tools_error, it), style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.error) }
    var shown by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(stringResource(R.string.ai_token) + ": " + if (shown) state.chrome.aiToken else "••••" + state.chrome.aiToken.takeLast(4),
            Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
        TextButton(onClick = { shown = !shown }) { Text(stringResource(if (shown) R.string.ai_token_hide else R.string.ai_token_show)) }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        TextButton(onClick = {
            val cmd = "claude mcp add --transport http orca http://127.0.0.1:$port/mcp --header \"Authorization: Bearer ${state.chrome.aiToken}\""
            context.getSystemService(android.content.ClipboardManager::class.java)
                .setPrimaryClip(android.content.ClipData.newPlainText("MCP setup", cmd))
            vm.toast(context.getString(R.string.ai_command_copied))
        }) { Text(stringResource(R.string.ai_copy_command)) }
        TextButton(onClick = vm::newAiToken) { Text(stringResource(R.string.ai_new_token)) }
    }
}

/** A pen button or the eraser end with the action it is mapped to, picked from a menu. */
@Composable
private fun PenActionRow(label: String, action: app.orcaandroid.core.PenAction, onChange: (app.orcaandroid.core.PenAction) -> Unit) {
    var open by remember { mutableStateOf(false) }
    @Composable fun name(a: app.orcaandroid.core.PenAction) = stringResource(when (a) {
        app.orcaandroid.core.PenAction.TIP -> R.string.pen_act_tip
        app.orcaandroid.core.PenAction.PAN -> R.string.pen_act_pan
        app.orcaandroid.core.PenAction.ORBIT -> R.string.pen_act_orbit
        app.orcaandroid.core.PenAction.SELECT_ADD -> R.string.pen_act_select_add
        app.orcaandroid.core.PenAction.SELECT_REMOVE -> R.string.pen_act_select_remove
        app.orcaandroid.core.PenAction.MENU -> R.string.pen_act_menu
        app.orcaandroid.core.PenAction.UNDO -> R.string.pen_act_undo
        app.orcaandroid.core.PenAction.REDO -> R.string.pen_act_redo
        app.orcaandroid.core.PenAction.FRAME -> R.string.pen_act_frame
    })
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
        androidx.compose.foundation.layout.Box {
            TextButton({ open = true }) { Text(name(action)) }
            androidx.compose.material3.DropdownMenu(open, { open = false }) {
                app.orcaandroid.core.PenAction.entries.forEach { a ->
                    androidx.compose.material3.DropdownMenuItem({ Text(name(a)) }, { open = false; onChange(a) })
                }
            }
        }
    }
}

/** Desktop Preferences > Backup: a switch and the period in seconds. */
@Composable
private fun AutoSaveRow(seconds: Int, onChange: (Int) -> Unit) {
    val range = app.orcaandroid.core.AUTO_SAVE_RANGE
    var last by remember { mutableIntStateOf(kotlin.math.abs(seconds).takeIf { it in range } ?: app.orcaandroid.core.DEFAULT_AUTO_SAVE_SECONDS) }
    var text by remember(seconds) { mutableStateOf(last.toString()) }
    // Off is stored as -interval, so the interval is still there when it is switched on again.
    SwitchRow(stringResource(R.string.auto_save), seconds > 0, onChange = { on -> onChange(if (on) last else -last) })
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(stringResource(R.string.auto_save_interval), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
        OutlinedTextField(
            text,
            { t ->
                text = t.filter(Char::isDigit).take(4)
                text.toIntOrNull()?.takeIf { it in range }?.let { last = it; if (seconds > 0 && it != seconds) onChange(it) }
            },
            Modifier.width(110.dp),
            enabled = seconds > 0,
            singleLine = true,
            isError = text.toIntOrNull()?.takeIf { it in range } == null,
            keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Number),
        )
    }
}

/** The colour presets with a preview of their colours in the current mode. */
@Composable
private fun ThemePresetList(state: UiState, vm: AppViewModel) {
    val dark = app.orcaandroid.ui.theme.LocalAppColors.current.dark
    Text(stringResource(R.string.color_preset), style = MaterialTheme.typography.labelLarge, modifier = Modifier.padding(top = 8.dp))
    app.orcaandroid.ui.theme.ThemePreset.entries.forEach { p ->
        val selected = !state.chrome.dynamicColor && state.chrome.themeSpec.preset == p.key
        Row(Modifier.fillMaxWidth().clickable { vm.setThemePreset(p.key) }.padding(vertical = 2.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            RadioButton(selected, { vm.setThemePreset(p.key) })
            Text(stringResource(p.label), Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
            app.orcaandroid.ui.theme.PresetSwatches(p, dark, 16)
        }
    }
}

@Composable
private fun Entry(title: String, subtitle: String?, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            subtitle?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null)
    }
}

/** Which filament brands' system presets appear in the filament lists. */
@Composable
private fun FilamentVendorsDialog(state: UiState, vm: AppViewModel, onDismiss: () -> Unit) {
    val vendors = remember(state.device.setup) {
        state.device.setup?.filaments.orEmpty().filter { it.system }.map { it.brandName }.distinct().sortedBy { it.lowercase() }
    }
    var hidden by remember { mutableStateOf(state.device.hiddenFilamentVendors) }
    var query by remember { mutableStateOf("") }
    val shown = vendors.filter { it.contains(query.trim(), ignoreCase = true) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.filament_vendors)) },
        text = {
            Column {
                if (vendors.size > 8)
                    OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), singleLine = true,
                        placeholder = { Text(stringResource(R.string.search)) })
                Row {
                    // Applies to the brands the search shows.
                    TextButton(onClick = { hidden = hidden - shown.toSet() }) { Text(stringResource(R.string.show_all)) }
                    TextButton(onClick = { hidden = hidden + shown }) { Text(stringResource(R.string.hide_all)) }
                }
                LazyColumn(Modifier.heightIn(max = 400.dp)) {
                    items(shown) { v ->
                        Row(Modifier.fillMaxWidth().clickable { hidden = if (v in hidden) hidden - v else hidden + v }, verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(v !in hidden, { hidden = if (it) hidden - v else hidden + v })
                            Text(v)
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { onDismiss(); vm.presets.setHiddenFilamentVendors(hidden) }) { Text(stringResource(R.string.ok)) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.cancel)) } },
    )
}

/** Which plate types the plate pickers offer (checkbox) and which one plates without their own use (radio). */
@Composable
private fun PlateTypesDialog(state: UiState, vm: AppViewModel, onDismiss: () -> Unit) {
    val types = state.device.setup?.bedTypes.orEmpty()
    var hidden by remember { mutableStateOf(state.device.hiddenBedTypes) }
    var preferred by remember { mutableStateOf(state.device.preferredBedType.takeIf { it in types }.orEmpty()) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.plate_types)) },
        text = {
            LazyColumn(Modifier.heightIn(max = 440.dp)) {
                item {
                    Text(stringResource(R.string.plate_types_hint), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Row(Modifier.fillMaxWidth().clickable { preferred = "" }, verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(preferred.isEmpty(), { preferred = "" })
                        Text(stringResource(R.string.plate_type_printer_default))
                    }
                    HorizontalDivider()
                }
                items(types) { t ->
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        // The default stays visible.
                        Checkbox(t !in hidden || t == preferred, { hidden = if (it) hidden - t else hidden + t }, enabled = t != preferred)
                        Text(vm.translator.plate(t), Modifier.weight(1f))
                        RadioButton(t == preferred, { preferred = t; hidden = hidden - t })
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { onDismiss(); vm.presets.setPlateTypes(hidden, preferred) }) { Text(stringResource(R.string.ok)) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.cancel)) } },
    )
}

@Composable
private fun About() {
    val context = LocalContext.current
    fun open(url: String) = runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }
    var licenses by remember { mutableStateOf(false) }
    if (licenses) LicensesScreen { licenses = false }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(R.string.app_name) + " " + BuildConfig.VERSION_NAME, style = MaterialTheme.typography.titleMedium)
            Text(stringResource(R.string.about_based_on, BuildConfig.ORCA_VERSION, BuildConfig.ORCA_COMMIT.take(10)), style = MaterialTheme.typography.bodySmall)
            Text(stringResource(R.string.about_credit), style = MaterialTheme.typography.bodyMedium)
            Text(stringResource(R.string.about_ai), style = MaterialTheme.typography.bodyMedium)
            Text(stringResource(R.string.about_license, BuildConfig.ORCA_COMMIT), style = MaterialTheme.typography.bodySmall)
            HorizontalDivider()
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                TextButton(onClick = { open("https://github.com/OrcaSlicer/OrcaSlicer") }) { Text("OrcaSlicer") }
                TextButton(onClick = { open(BuildConfig.SOURCE_URL + if ("-r" in BuildConfig.VERSION_NAME) "/tree/android-v" + BuildConfig.VERSION_NAME else "") }) { Text(stringResource(R.string.source_code)) }
                TextButton(onClick = { open("https://www.gnu.org/licenses/agpl-3.0.html") }) { Text("AGPL-3.0") }
            }
            TextButton(onClick = { licenses = true }) { Text(stringResource(R.string.licenses), maxLines = 1) }
        }
    }
}
