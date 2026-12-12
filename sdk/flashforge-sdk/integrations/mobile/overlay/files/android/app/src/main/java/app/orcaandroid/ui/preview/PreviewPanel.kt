package app.orcaandroid.ui.preview

import android.content.Intent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Code
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Save
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Visibility
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import app.orcaandroid.ui.SliceStatus
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import app.orcaandroid.R
import app.orcaandroid.core.SliceResult
import app.orcaandroid.render.PreviewData
import app.orcaandroid.render.Shaders
import app.orcaandroid.ui.AppViewModel
import app.orcaandroid.ui.Feature
import app.orcaandroid.ui.shows
import app.orcaandroid.ui.Screen
import app.orcaandroid.ui.UiState
import app.orcaandroid.ui.UploadState
import app.orcaandroid.ui.components.LabeledValue
import app.orcaandroid.ui.components.SectionTitle
import app.orcaandroid.ui.components.formatDuration
import app.orcaandroid.ui.components.previewRange
import app.orcaandroid.ui.components.schemeKey
import app.orcaandroid.ui.prepare.ColorDot
import app.orcaandroid.ui.prepare.LayerGcodeDialog
import java.io.File
import java.io.RandomAccessFile
import java.util.Locale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import app.orcaandroid.ui.prepare.Tip

/** Extrusion role names as the desktop shows them, by ExtrusionRole value. */
internal val ROLE_NAMES = listOf(
    "Undefined", "Inner wall", "Outer wall", "Overhang wall", "Sparse infill", "Internal solid infill", "Top surface",
    "Bottom surface", "Ironing", "Bridge", "Internal Bridge", "Gap infill", "Skirt", "Brim", "Support", "Support interface",
    "Support transition", "Prime tower", "Custom", "Multiple",
)

private fun roleColor(role: Int): Color {
    val c = Shaders.ROLE_COLORS
    val i = role.coerceIn(0, c.size / 3 - 1) * 3
    return Color(c[i], c[i + 1], c[i + 2])
}

/** Summary, legend and actions of the sliced plate. */
@Composable
fun PreviewPanel(state: UiState, vm: AppViewModel, wide: Boolean) {
    val result = state.slicing.shownResult
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (result == null) {
            Text(stringResource(if (state.workspace.scene.isEmpty) R.string.no_objects_hint else R.string.not_sliced), style = MaterialTheme.typography.bodyMedium)
            // G4: the background slice of this plate shows up here by itself; Slice makes it a normal one.
            (state.slicing.slice as? SliceStatus.Running)?.takeIf { it.background && it.plate == state.slicing.previewPlate }?.let {
                Text("${stringResource(R.string.auto_slicing)} ${it.percent} %", style = MaterialTheme.typography.bodySmall)
                LinearProgressIndicator(progress = { it.percent / 100f }, modifier = Modifier.fillMaxWidth())
            }
            if (!state.workspace.scene.isEmpty) Button(onClick = { vm.slicing.slice(state.slicing.previewPlate) }, enabled = !state.slicing.isSlicing) {
                Text(stringResource(R.string.slice_plate_n, state.slicing.previewPlate + 1))
            }
            OutlinedButton(onClick = { vm.setScreen(Screen.PREPARE) }) { Text(stringResource(R.string.tab_prepare)) }
            return@Column
        }
        Summary(state, vm, result)
        Actions(state, vm, result)
        if (state.slicing.preview.showGcode) GcodeView(state, result)
        Legend(state, vm, result)
        if (!result.external) LayerTools(state, vm, result)
    }
}

@Composable
private fun Summary(state: UiState, vm: AppViewModel, r: SliceResult) {
    Card(shape = RoundedCornerShape(12.dp)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(formatDuration(r.printTimeSeconds), style = MaterialTheme.typography.headlineSmall)
            LabeledValue(stringResource(R.string.filament), "%.2f m · %.1f g".format(Locale.ROOT, r.filamentMm / 1000, r.filamentGrams))
            if (r.cost > 0) LabeledValue(stringResource(R.string.cost), "%.2f".format(Locale.ROOT, r.cost))
            LabeledValue(stringResource(R.string.layers), r.layers.size.toString())
            // Task 11: the sliced plate's colour changes and prime-tower waste, once the
            // off-main-thread parse of the G-code attached them; hidden when there are none.
            if (ColourChangeLine.visible(r.toolChanges)) LabeledValue(stringResource(R.string.colour_changes), ColourChangeLine.value(r.toolChanges!!, ColourChangeLine.densityOf(r)))
            if (r.filamentUse.size > 1) {
                r.filamentUse.forEachIndexed { i, (m, g) ->
                    if (m > 0f) Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        ColorDot(state.device.filaments.getOrNull(i)?.color)
                        LabeledValue("${i + 1}", "%.2f m · %.1f g".format(Locale.ROOT, m, g))
                    }
                }
            }
            // Mixed temperatures the user has allowed are only a heads-up (upstream returns it as a warning), not an error.
            r.warnings.forEach {
                val allowed = state.device.allowMixedTemps && it.startsWith("Selected nozzle temperatures are incompatible")
                Text(vm.translator.tr(it), color = if (allowed) MaterialTheme.colorScheme.tertiary else MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@Composable
private fun Actions(state: UiState, vm: AppViewModel, r: SliceResult) {
    val context = LocalContext.current
    val shareScope = rememberCoroutineScope()
    val saveGcode = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/x.gcode")) { it?.let(vm.files::saveGcode) }
    val save3mf = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("model/3mf")) { it?.let(vm.files::saveGcode3mf) }
    var menu by remember { mutableStateOf(false) }
    val connection = state.device.connection
    val upload = state.device.upload

    if (connection?.isConfigured == true && connection.type.canUpload) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { vm.device.upload(true) }, enabled = upload !is UploadState.Running, modifier = Modifier.weight(1f)) {
                Icon(Icons.Default.PlayArrow, null); Text(stringResource(R.string.print))
            }
            FilledTonalButton(onClick = { vm.device.upload(false) }, enabled = upload !is UploadState.Running, modifier = Modifier.weight(1f)) {
                Icon(Icons.AutoMirrored.Filled.Send, null); Text(stringResource(R.string.send))
            }
        }
    } else {
        // A "web UI only" connection cannot receive files; say so instead of asking to connect.
        val label = if (connection?.isConfigured == true) stringResource(R.string.connection_cannot_upload, connection.type.label)
        else stringResource(R.string.connect_printer)
        OutlinedButton(onClick = { vm.setScreen(Screen.DEVICE) }, modifier = Modifier.fillMaxWidth()) { Text(label) }
    }
    state.device.amsPrompt?.let { AmsMappingDialog(it, vm) }
    state.device.mismatchPrompt?.let { MismatchDialog(it, vm) }
    when (upload) {
        is UploadState.Running -> {
            LinearProgressIndicator(progress = { upload.progress }, modifier = Modifier.fillMaxWidth())
            if (state.device.connection?.type == app.orcaandroid.net.HostType.PLUGIN)
                TextButton(onClick = vm.device::cancelUpload) { Text("Cancel transfer") }
        }
        is UploadState.Done -> {
            Text(upload.message, color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.bodySmall)
            // Like the site's slicer logger, which asks after each slice: log what was just sent.
            TextButton(onClick = vm.files::logPrintToFilamentProfiles) { Text(stringResource(R.string.fp_log_print)) }
        }
        null -> {}
    }
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
        OutlinedButton(onClick = { saveGcode.launch(vm.files.gcodeFileName()) }) { Icon(Icons.Default.Save, null); Text(" G-code") }
        Tip(stringResource(R.string.share)) { IconButton(onClick = {
            val name = vm.files.gcodeFileName()
            shareScope.launch {
                // Receivers show the file's own name, so share a copy named like "Save G-code" would.
                val exported = runCatching { vm.files.exportedGcode("File", name) }
                    .onFailure { vm.showError(it.message ?: it.toString()) }.getOrNull() ?: return@launch
                val file = withContext(Dispatchers.IO) {
                    File(context.cacheDir, "out/share").let { dir ->
                        dir.deleteRecursively(); dir.mkdirs()
                        exported.copyTo(File(dir, name), overwrite = true)
                    }
                }
                val uri = FileProvider.getUriForFile(context, context.packageName + ".files", file)
                val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_STREAM, uri)
                    .putExtra(Intent.EXTRA_TITLE, name).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                context.startActivity(Intent.createChooser(send, null))
            }
        }) { Icon(Icons.Default.Share, stringResource(R.string.share)) } }
        Tip(stringResource(R.string.show_gcode)) { IconButton(onClick = { vm.slicing.updatePreview { it.copy(showGcode = !it.showGcode) } }) {
            Icon(Icons.Default.Code, stringResource(R.string.show_gcode), tint = if (state.slicing.preview.showGcode) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
        } }
        Box {
            Tip(stringResource(R.string.more)) { IconButton(onClick = { menu = true }) { Icon(Icons.Default.MoreVert, stringResource(R.string.more)) } }
            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                if (!r.external) DropdownMenuItem(text = { Text(stringResource(R.string.save_gcode_3mf)) },
                    onClick = { menu = false; save3mf.launch(vm.files.gcodeFileName().removeSuffix(".gcode") + ".gcode.3mf") })
                DropdownMenuItem(text = { Text(stringResource(R.string.fp_log_print)) }, onClick = { menu = false; vm.files.logPrintToFilamentProfiles() })
                if (!r.external && state.workspace.scene.plates.size > 1)
                    DropdownMenuItem(text = { Text(stringResource(R.string.slice_all)) }, onClick = { menu = false; vm.slicing.sliceAll() })
                if (r.external) DropdownMenuItem(text = { Text(stringResource(R.string.close)) }, onClick = { menu = false; vm.slicing.closeExternal() })
            }
        }
    }
}

@Composable
private fun Legend(state: UiState, vm: AppViewModel, r: SliceResult) {
    val p = state.slicing.preview
    SectionTitle(stringResource(SCHEMES[p.scheme]))
    when (p.scheme) {
        0 -> {
            val total = r.roles.sumOf { it.time.toDouble() }.coerceAtLeast(1.0)
            r.roles.sortedBy { it.role }.forEach { role ->
                val hidden = p.hiddenRoles and (1 shl role.role) != 0
                Row(Modifier.fillMaxWidth().clickable { vm.slicing.updatePreview { it.copy(hiddenRoles = it.hiddenRoles xor (1 shl role.role)) } }.padding(vertical = 2.dp),
                    verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Box(Modifier.size(14.dp).background(roleColor(role.role), RoundedCornerShape(3.dp)))
                    Text(vm.translator.tr(ROLE_NAMES.getOrElse(role.role) { "?" }), Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis,
                        style = MaterialTheme.typography.bodySmall, color = if (hidden) MaterialTheme.colorScheme.outline else MaterialTheme.colorScheme.onSurface)
                    Text("${formatDuration(role.time.toDouble())} · ${(role.time / total * 100).toInt()} %", style = MaterialTheme.typography.bodySmall)
                    Icon(if (hidden) Icons.Default.VisibilityOff else Icons.Default.Visibility, null, Modifier.size(16.dp))
                }
            }
        }
        7 -> state.device.filaments.forEachIndexed { i, f ->
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                ColorDot(f.color); Text("${i + 1}: ${f.preset}", style = MaterialTheme.typography.bodySmall)
            }
        }
        else -> {
            val (lo, hi) = r.ranges[schemeKey(p.scheme)] ?: (0f to 0f)
            Box(Modifier.fillMaxWidth().height(12.dp).background(
                Brush.horizontalGradient(listOf(Color(0xFF0B2C7A), Color(0xFF1C9E9E), Color(0xFF4FC34F), Color(0xFFF2E81A), Color(0xFFE33E1F))),
                RoundedCornerShape(6.dp)))
            Row { Text("%.2f".format(Locale.ROOT, lo), Modifier.weight(1f), style = MaterialTheme.typography.labelSmall)
                Text("%.2f".format(Locale.ROOT, hi), style = MaterialTheme.typography.labelSmall) }
        }
    }
    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        FilterChip(p.showTravels, { vm.slicing.updatePreview { it.copy(showTravels = !it.showTravels) } }, label = { Text(stringResource(R.string.travels)) })
        FilterChip(p.showRetracts, { vm.slicing.updatePreview { it.copy(showRetracts = !it.showRetracts) } }, label = { Text(stringResource(R.string.retractions)) })
        FilterChip(p.showSeams, { vm.slicing.updatePreview { it.copy(showSeams = !it.showSeams) } }, label = { Text(stringResource(R.string.seams)) })
    }
    if (r.travelTime > 0) LabeledValue(stringResource(R.string.travels), formatDuration(r.travelTime.toDouble()))
}

/** Pause / colour change / custom G-code at the top shown layer (desktop: the "+" on the layer slider). */
@Composable
private fun LayerTools(state: UiState, vm: AppViewModel, r: SliceResult) {
    var dialog by remember { mutableStateOf(false) }
    val layer = r.layers.getOrNull(state.slicing.preview.layerHigh) ?: return
    val count = state.workspace.scene.plates.getOrNull(state.slicing.previewPlate)?.layerGcodes?.size ?: 0
    // G-codes the plate already holds are project data: the button stays while there are any.
    if (count == 0 && !state.shows(Feature.LAYER_GCODES)) return
    HorizontalDivider()
    TextButton(onClick = { dialog = true }) {
        Text(stringResource(R.string.add_gcode_at_layer, layer.z) + if (count > 0) " ($count)" else "")
    }
    if (dialog) LayerGcodeDialog(state, vm, state.slicing.previewPlate, layer.z) { dialog = false }
}

/**
 * The G-code around the last shown move. Line offsets are indexed once per file so that even
 * large files scroll instantly.
 */
@Composable
private fun GcodeView(state: UiState, r: SliceResult) {
    var index by remember { mutableStateOf<LongArray?>(null) }
    var lines by remember { mutableStateOf<List<String>>(emptyList()) }
    var current by remember { mutableIntStateOf(-1) }
    var data by remember { mutableStateOf<PreviewData?>(null) }
    LaunchedEffect(r.gcodeFile) {
        index = withContext(Dispatchers.IO) { indexLines(r.gcodeFile) }
        data = withContext(Dispatchers.IO) { PreviewData.load(r.previewDir) }
    }
    val p = state.slicing.preview
    LaunchedEffect(index, data, p.layerLow, p.layerHigh, p.moveEnd) {
        val idx = index ?: return@LaunchedEffect
        val d = data ?: return@LaunchedEffect
        val range = previewRange(r, p.layerLow, p.layerHigh, p.moveEnd, Triple(d.extrusions.count, d.travels.count, d.markers.count))
        val move = (range.extrusions.last).coerceAtLeast(0)
        val line = d.gcodeLine(move).coerceAtLeast(0)
        current = line
        lines = withContext(Dispatchers.IO) { readLines(r.gcodeFile, idx, (line - 12).coerceAtLeast(0), 25) }
    }
    Card(shape = RoundedCornerShape(8.dp)) {
        Column(Modifier.padding(8.dp).horizontalScroll(rememberScrollState())) {
            val first = (current - 12).coerceAtLeast(0)
            lines.forEachIndexed { i, text ->
                val n = first + i
                Text("%6d  %s".format(Locale.ROOT, n + 1, text), fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.labelSmall,
                    color = if (n == current) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface, maxLines = 1)
            }
        }
    }
}

private fun indexLines(path: String): LongArray {
    val offsets = ArrayList<Long>(1 shl 16)
    offsets.add(0L)
    File(path).inputStream().buffered(1 shl 16).use { input ->
        var pos = 0L
        val buf = ByteArray(1 shl 16)
        while (true) {
            val n = input.read(buf)
            if (n < 0) break
            for (i in 0 until n) if (buf[i] == '\n'.code.toByte()) offsets.add(pos + i + 1)
            pos += n
        }
    }
    return offsets.toLongArray()
}

private fun readLines(path: String, index: LongArray, first: Int, count: Int): List<String> {
    if (first >= index.size) return emptyList()
    val end = minOf(index.size - 1, first + count)
    RandomAccessFile(path, "r").use { f ->
        val start = index[first]
        val stop = if (end < index.size) index[end] else f.length()
        val bytes = ByteArray((stop - start).toInt().coerceAtLeast(0))
        f.seek(start)
        f.readFully(bytes)
        return String(bytes).split('\n').take(count)
    }
}
