package app.orcaandroid.ui.device

import android.annotation.SuppressLint
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.ui.platform.LocalContext
import app.orcaandroid.net.ObnCredentials
import android.webkit.WebView
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Cancel
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import app.orcaandroid.R
import app.orcaandroid.net.BambuReport
import app.orcaandroid.net.HostType
import app.orcaandroid.net.PrintHost
import app.orcaandroid.net.PrinterAlert
import app.orcaandroid.net.PrinterConnection
import app.orcaandroid.net.PrinterStatus
import app.orcaandroid.ui.AppViewModel
import app.orcaandroid.ui.UiState
import app.orcaandroid.ui.WIDE_LAYOUT
import app.orcaandroid.ui.components.ConfirmDialog
import app.orcaandroid.ui.components.PickerField
import app.orcaandroid.ui.components.PickerItem
import app.orcaandroid.ui.components.formatDuration
import app.orcaandroid.ui.prepare.ColorDot
import app.orcaandroid.ui.prepare.SwitchRow
import java.util.Locale
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import app.orcaandroid.ui.prepare.Tip

/** Device tab: printer status and job control, plus the printer's own web UI (Mainsail, Fluidd, ...). */
@Composable
fun DeviceScreen(state: UiState, vm: AppViewModel) {
    var editing by remember { mutableStateOf(false) }
    val connection = state.device.connection
    if (connection == null || !connection.isConfigured) {
        NotConnected(state, vm) { editing = true }
    } else {
        LaunchedEffect(connection) {
            vm.device.pollStatus()
        }
        // A slim bar above the web UI, so Mainsail/Fluidd keep the full width.
        Column(Modifier.fillMaxSize()) {
            StatusBar(state, vm, connection) { editing = true }
            if (connection.type.hasWebUi) WebUi(connection, Modifier.weight(1f).fillMaxWidth())
            else PrinterPanel(state, vm, Modifier.weight(1f).fillMaxWidth())
        }
    }
    if (editing) ConnectionDialog(state, vm) { editing = false }
}

@Composable
private fun NotConnected(state: UiState, vm: AppViewModel, onSetup: () -> Unit) {
    Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Text(stringResource(R.string.no_connection_title), style = MaterialTheme.typography.titleLarge)
        Text(stringResource(R.string.no_connection_text, state.device.printer.orEmpty()), style = MaterialTheme.typography.bodyMedium)
        state.device.suggestedConnection?.let { s ->
            Button(onClick = { vm.device.setConnection(s) }) { Text(stringResource(R.string.use_preset_host, s.url)) }
        }
        OutlinedButton(onClick = onSetup) { Text(stringResource(R.string.set_up_connection)) }
    }
}

/** Printer, state, temperatures and progress in one line; job controls and settings on the right. */
@Composable
private fun StatusBar(state: UiState, vm: AppViewModel, connection: PrinterConnection, onEdit: () -> Unit) {
    val status = state.device.printerStatus
    val error = state.device.printerStatusError
    var confirmCancel by remember { mutableStateOf(false) }
    var showAlerts by remember { mutableStateOf(false) }
    var dismissedPrompt by rememberSaveable { mutableStateOf<String?>(null) }
    val line = when {
        !connection.type.canUpload -> stringResource(R.string.web_ui_only_short)
        status != null -> listOfNotNull(
            stateLabel(status.state),
            status.nozzleTemp?.let { "🔥 %.0f°".format(Locale.ROOT, it) },
            status.bedTemp?.let { "▭ %.0f°".format(Locale.ROOT, it) },
            status.progress?.takeIf { status.isActive }?.let { p ->
                "${(p * 100).toInt()} %" + (status.remainingSeconds?.let { " · " + formatDuration(it.toDouble()) } ?: "")
            },
            status.file?.takeIf { status.isActive },
        ).joinToString("  ·  ")
        error != null -> stringResource(R.string.status_failed, error)
        else -> stringResource(R.string.status_unknown)
    }
    Surface(tonalElevation = 2.dp) {
        Column(Modifier.fillMaxWidth()) {
            Row(Modifier.padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f).padding(vertical = 6.dp)) {
                    Text("${state.device.printer.orEmpty()}  ·  ${connection.url}", style = MaterialTheme.typography.labelMedium,
                        maxLines = 1, overflow = TextOverflow.Ellipsis, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(line, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        color = if (status == null && error != null) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurface)
                }
                if (status?.isActive == true) {
                    if (status.state == PrinterStatus.State.PAUSED)
                        Tip(stringResource(R.string.resume)) { IconButton(onClick = { vm.device.controlJob(PrintHost.JobAction.RESUME) }) { Icon(Icons.Default.PlayArrow, stringResource(R.string.resume)) } }
                    else
                        Tip(stringResource(R.string.pause)) { IconButton(onClick = { vm.device.controlJob(PrintHost.JobAction.PAUSE) }) { Icon(Icons.Default.Pause, stringResource(R.string.pause)) } }
                    Tip(stringResource(R.string.cancel_print)) { IconButton(onClick = { confirmCancel = true }) { Icon(Icons.Default.Cancel, stringResource(R.string.cancel_print)) } }
                    Tip(stringResource(R.string.notify_progress)) { IconButton(onClick = vm.device::monitorPrinter) { Icon(Icons.Default.Notifications, stringResource(R.string.notify_progress)) } }
                }
                Tip(stringResource(R.string.refresh)) { IconButton(onClick = vm.device::refreshStatus) { Icon(Icons.Default.Refresh, stringResource(R.string.refresh)) } }
                Tip(stringResource(R.string.connection)) { IconButton(onClick = onEdit) { Icon(Icons.Default.Settings, stringResource(R.string.connection)) } }
            }
            status?.progress?.takeIf { status.isActive }?.let { p -> LinearProgressIndicator(progress = { p }, modifier = Modifier.fillMaxWidth()) }
            status?.alerts?.firstOrNull()?.let { first ->
                Row(Modifier.fillMaxWidth().clickable { showAlerts = true }.padding(horizontal = 16.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Default.Warning, null, Modifier.size(18.dp), tint = MaterialTheme.colorScheme.error)
                    Text(alertText(first) + if (status.alerts.size > 1) "  (+${status.alerts.size - 1})" else "",
                        Modifier.padding(start = 8.dp).weight(1f), style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.error, maxLines = 2, overflow = TextOverflow.Ellipsis)
                }
            }
        }
    }
    // The printer's prompt pops up like the desktop's error dialog, once per error until it changes.
    val prompt = status?.alerts?.firstOrNull { it.isPrintError }
    LaunchedEffect(prompt?.code) { if (prompt?.code != dismissedPrompt) dismissedPrompt = null }
    if (prompt != null && prompt.code != dismissedPrompt) AlertPrompt(prompt, vm) { dismissedPrompt = prompt.code }
    if (showAlerts && status != null) AlertList(status.alerts, { showAlerts = false }) { dismissedPrompt = null; showAlerts = false }
    if (confirmCancel) ConfirmDialog(stringResource(R.string.cancel_print), stringResource(R.string.cancel_print_text), stringResource(R.string.cancel_print),
        { vm.device.controlJob(PrintHost.JobAction.CANCEL) }) { confirmCancel = false }
}

@Composable
private fun alertText(a: PrinterAlert) = a.text ?: stringResource(R.string.printer_error_code, a.display)

/** A print error the printer waits on, with the desktop's buttons for it (DeviceErrorDialog). */
@Composable
private fun AlertPrompt(alert: PrinterAlert, vm: AppViewModel, onClose: () -> Unit) {
    val buttons = alert.buttons.filter { it in BambuReport.SUPPORTED_BUTTONS }
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(stringResource(R.string.printer_message)) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(alertText(alert))
                Text("[${alert.display}]", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (alert.buttons.any { it !in BambuReport.SUPPORTED_BUTTONS })
                    Text(stringResource(R.string.printer_message_unsupported), style = MaterialTheme.typography.bodySmall)
            }
        },
        confirmButton = {
            Column(horizontalAlignment = Alignment.End) {
                buttons.forEach { b ->
                    TextButton(onClick = {
                        if (b != BambuReport.ALERT_CANCEL) vm.device.answerAlert(alert, b)
                        // "Not Extruded Yet, Retry" keeps the prompt open, as in the desktop app.
                        if (b != BambuReport.ALERT_RETRY_EXTRUDED) onClose()
                    }) { Text(alertButtonLabel(b)) }
                }
            }
        },
        dismissButton = { TextButton(onClick = onClose) { Text(stringResource(R.string.close)) } },
    )
}

/** Everything the printer currently reports; a print error can be answered from here again. */
@Composable
private fun AlertList(alerts: List<PrinterAlert>, onClose: () -> Unit, onAnswer: () -> Unit) {
    AlertDialog(
        onDismissRequest = onClose,
        title = { Text(stringResource(R.string.printer_messages)) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                alerts.forEach { a ->
                    Column(Modifier.fillMaxWidth().then(if (a.isPrintError) Modifier.clickable(onClick = onAnswer) else Modifier)) {
                        Text(alertText(a), style = MaterialTheme.typography.bodyMedium)
                        Text("[${a.display}]", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onClose) { Text(stringResource(R.string.close)) } },
    )
}

@Composable
private fun alertButtonLabel(id: Int) = stringResource(
    when (id) {
        2 -> R.string.alert_btn_resume_printing
        3 -> R.string.alert_btn_resume_defects
        4 -> R.string.alert_btn_resume_solved
        5 -> R.string.alert_btn_stop
        7 -> R.string.alert_btn_extruded
        8 -> R.string.alert_btn_retry_extruded
        9 -> R.string.alert_btn_finished_continue
        11 -> R.string.ok
        12 -> R.string.alert_btn_loaded_resume
        23 -> R.string.alert_btn_no_reminder
        25 -> R.string.alert_btn_ignore_no_reminder
        27 -> R.string.alert_btn_ignore_resume
        28 -> R.string.alert_btn_solved_resume
        29 -> R.string.alert_btn_fire_alarm
        34 -> R.string.alert_btn_retry_solved
        35 -> R.string.alert_btn_stop_drying
        51 -> R.string.alert_btn_abort
        else -> R.string.cancel
    }
)

@Composable
private fun stateLabel(s: PrinterStatus.State) = stringResource(
    when (s) {
        PrinterStatus.State.IDLE -> R.string.state_idle
        PrinterStatus.State.PRINTING -> R.string.state_printing
        PrinterStatus.State.PAUSED -> R.string.state_paused
        PrinterStatus.State.FINISHED -> R.string.state_finished
        PrinterStatus.State.STOPPED -> R.string.state_stopped
        PrinterStatus.State.ERROR -> R.string.state_error
        PrinterStatus.State.OFFLINE -> R.string.state_offline
    }
)

/** The printer at a glance for hosts without a web UI (Bambu): job, temperatures, loaded filaments, messages. */
@Composable
private fun PrinterPanel(state: UiState, vm: AppViewModel, modifier: Modifier) {
    val status = state.device.printerStatus
    if (status == null) {
        val error = state.device.printerStatusError
        if (error == null) {
            // Hosts without a status (MKS) wait here for good, so the history stays reachable beside the spinner.
            Column(modifier.verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(Modifier.fillMaxWidth().padding(8.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
                PrintHistoryCard(state, vm, canReprint = true)
            }
        } else {
            // The error wraps and scrolls instead of being cut off, and the rest of the page stays usable.
            Column(modifier.verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                PanelCard(stringResource(R.string.device_status)) {
                    Text(stringResource(R.string.status_failed, error), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error)
                    OutlinedButton(onClick = vm.device::refreshStatus) { Text(stringResource(R.string.retry)) }
                }
                val bambu = state.device.connection?.type.let { it == HostType.BAMBU || it == HostType.BAMBU_SIGNED }
                if (bambu) state.device.connection?.let { CameraCard(it) }
                PrintHistoryCard(state, vm, canReprint = true)
            }
        }
        return
    }
    val jobAndTemps: @Composable () -> Unit = {
        PanelCard(stringResource(R.string.device_job)) {
            Text(stateLabel(status.state), style = MaterialTheme.typography.titleMedium)
            status.file?.let { Text(it, style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis) }
            if (status.isActive) {
                status.progress?.let { p -> LinearProgressIndicator(progress = { p }, modifier = Modifier.fillMaxWidth()) }
                val layer = status.layer
                val total = status.totalLayers
                Text(listOfNotNull(
                    status.progress?.let { "${(it * 100).toInt()} %" },
                    if (layer != null && total != null) stringResource(R.string.layer_of, layer, total) else null,
                    status.remainingSeconds?.let { stringResource(R.string.remaining_fmt, formatDuration(it.toDouble())) },
                ).joinToString("  ·  "), style = MaterialTheme.typography.bodySmall)
            }
        }
        val bambuHost = state.device.connection?.takeIf { it.type == HostType.BAMBU || it.type == HostType.BAMBU_SIGNED }
        PrintHistoryCard(state, vm, canReprint = !status.isActive)
        if (bambuHost != null) PrinterControlCard(status, bambuHost.serial, vm) else PanelCard(stringResource(R.string.device_temperatures)) {
            Row(horizontalArrangement = Arrangement.spacedBy(32.dp)) {
                Temperature(stringResource(R.string.device_nozzle), status.nozzleTemp, status.nozzleTarget)
                Temperature(stringResource(R.string.device_bed), status.bedTemp, status.bedTarget)
            }
        }
    }
    val traysAndAlerts: @Composable () -> Unit = {
        val bambu = state.device.connection?.type.let { it == HostType.BAMBU || it == HostType.BAMBU_SIGNED }
        if (bambu) state.device.connection?.let { CameraCard(it) }
        if (bambu || status.trays.isNotEmpty()) {
            PanelCard(stringResource(R.string.loaded_filaments)) {
                if (status.trays.isEmpty())
                    Text(stringResource(R.string.no_filaments_reported), style = MaterialTheme.typography.bodySmall)
                status.trays.forEach { t ->
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        ColorDot(t.color, 22)
                        Text(t.name, style = MaterialTheme.typography.labelLarge, modifier = Modifier.width(36.dp))
                        Text(t.subBrand.ifEmpty { t.type }, style = MaterialTheme.typography.bodyMedium)
                    }
                }
                if (status.trays.isNotEmpty())
                    OutlinedButton(onClick = vm.presets::syncFilamentsFromPrinter) { Text(stringResource(R.string.sync_filaments)) }
            }
        }
        if (status.alerts.isNotEmpty()) {
            PanelCard(stringResource(R.string.printer_messages)) {
                status.alerts.forEach { a ->
                    Text(alertText(a), style = MaterialTheme.typography.bodyMedium)
                    Text("[${a.display}]", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
    // Wide screens: two columns, so the cards don't stretch across the whole window.
    BoxWithConstraints(modifier) {
        val scroll = Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp)
        val gap = Arrangement.spacedBy(12.dp)
        if (maxWidth >= WIDE_LAYOUT) Row(scroll, horizontalArrangement = gap) {
            Column(Modifier.weight(1f), verticalArrangement = gap) { jobAndTemps() }
            Column(Modifier.weight(1f), verticalArrangement = gap) { traysAndAlerts() }
        } else Column(scroll, verticalArrangement = gap) { jobAndTemps(); traysAndAlerts() }
    }
}

@Composable
internal fun PanelCard(title: String, content: @Composable () -> Unit) {
    Surface(tonalElevation = 1.dp, shape = MaterialTheme.shapes.medium, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(title, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary)
            content()
        }
    }
}

/** "215° / 220°" (current / target); the target is left out while it is off. */
@Composable
private fun Temperature(label: String, current: Float?, target: Float?) {
    Column {
        Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text((current?.let { "%.0f°".format(Locale.ROOT, it) } ?: "—") +
            (target?.takeIf { it > 0f }?.let { " / %.0f°".format(Locale.ROOT, it) } ?: ""),
            style = MaterialTheme.typography.titleLarge)
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
private fun WebUi(connection: PrinterConnection, modifier: Modifier) {
    if (!connection.type.hasWebUi) {
        Box(modifier.padding(24.dp), contentAlignment = Alignment.Center) {
            Text(stringResource(R.string.no_web_ui), style = MaterialTheme.typography.bodyMedium)
        }
        return
    }
    val url = connection.webUiUrl()
    var web by remember { mutableStateOf<WebView?>(null) }
    var loadError by remember(url) { mutableStateOf<String?>(null) }
    Surface(modifier) {
        Box {
            val dark = app.orcaandroid.ui.components.appIsDark()
            AndroidView(
                factory = { ctx ->
                    app.orcaandroid.ui.components.themedWebView(ctx, dark).apply {
                        // AndroidView's default WRAP_CONTENT makes WebView lay pages out with height 0 (CSS 100vh = 0).
                        layoutParams = android.view.ViewGroup.LayoutParams(android.view.ViewGroup.LayoutParams.MATCH_PARENT, android.view.ViewGroup.LayoutParams.MATCH_PARENT)
                        settings.javaScriptEnabled = true
                        settings.domStorageEnabled = true
                        settings.mediaPlaybackRequiresUserGesture = false
                        webViewClient = object : app.orcaandroid.net.AdBlock.Client() {
                            override fun onReceivedError(view: WebView, request: android.webkit.WebResourceRequest, error: android.webkit.WebResourceError) {
                                if (request.isForMainFrame) loadError = "${error.description} (${error.errorCode})"
                            }
                            override fun onPageFinished(view: WebView, pageUrl: String?) {
                                super.onPageFinished(view, pageUrl)
                                if (loadError != null && view.progress == 100 && view.title?.isNotBlank() == true) loadError = null
                            }
                        }
                        loadUrl(url)
                        web = this
                    }
                },
                update = { v -> if (v.url?.startsWith(url) != true && v.tag != url) { v.tag = url; v.loadUrl(url) } },
                modifier = Modifier.fillMaxSize(),
            )
            loadError?.let { err ->
                Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically),
                    horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(stringResource(R.string.web_ui_error, url), style = MaterialTheme.typography.titleMedium)
                    Text(err, style = MaterialTheme.typography.bodySmall)
                    OutlinedButton(onClick = { loadError = null; web?.loadUrl(url) }) { Text(stringResource(R.string.retry)) }
                }
            }
        }
    }
    DisposableEffect(Unit) { onDispose { web?.destroy() } }
}

@Composable
private fun ConnectionDialog(state: UiState, vm: AppViewModel, onDismiss: () -> Unit) {
    // A Bambu Lab printer is only offered its own connection types (and discovered Bambu printers).
    val bambuPrinter = state.device.printerInfo?.isBambu == true
    val types = if (bambuPrinter) listOf(HostType.BAMBU, HostType.BAMBU_SIGNED) else HostType.entries
    val initial = state.device.connection ?: state.device.suggestedConnection ?: PrinterConnection()
    var type by remember { mutableStateOf(initial.type.takeIf { it in types } ?: types.first()) }
    var url by remember { mutableStateOf(initial.url) }
    var apiKey by remember { mutableStateOf(initial.apiKey) }
    var webUrl by remember { mutableStateOf(initial.webUrl) }
    var serial by remember { mutableStateOf(initial.serial) }
    var agentId by remember { mutableStateOf(initial.agentId) }
    var agents by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
    var testResult by remember { mutableStateOf<String?>(null) }
    var testing by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val current = PrinterConnection(type, url.trim(), apiKey.trim(), webUrl.trim(), serial.trim(), agentId)
    LaunchedEffect(type) {
        if (type == HostType.PLUGIN) agents = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
            runCatching { app.orcaandroid.net.PluginPrinterHost.available() }.getOrDefault(emptyList())
        }
    }
    val permissionHint = stringResource(R.string.local_network_hint)

    DisposableEffect(Unit) { onDispose { vm.device.stopDiscovery() } }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(stringResource(R.string.connection)) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                PickerField(stringResource(R.string.host_type), type.id, types.map { PickerItem(it.id, it.label) },
                    { type = HostType.fromId(it) })
                val bambu = type == HostType.BAMBU || type == HostType.BAMBU_SIGNED
                if (type == HostType.PLUGIN) {
                    PickerField("Printer extension", agentId, agents.map { PickerItem(it.first, it.second) }, { agentId = it })
                    if (agents.isEmpty()) Text("Install and enable a local printer extension in Settings.")
                }
                OutlinedTextField(url, { url = it }, label = { Text(stringResource(if (bambu) R.string.ip_address else R.string.host_url)) },
                    singleLine = true, modifier = Modifier.fillMaxWidth())
                if (type != HostType.OTHER && type != HostType.MKS) {
                    OutlinedTextField(apiKey, { apiKey = it }, label = { Text(stringResource(if (bambu) R.string.access_code else R.string.api_key)) },
                        singleLine = true, visualTransformation = PasswordVisualTransformation(), modifier = Modifier.fillMaxWidth())
                }
                if (bambu || type == HostType.PLUGIN) OutlinedTextField(serial, { serial = it }, label = { Text(stringResource(R.string.serial_number)) }, singleLine = true,
                    modifier = Modifier.fillMaxWidth())
                if (type.hasWebUi) OutlinedTextField(webUrl, { webUrl = it }, label = { Text(stringResource(R.string.web_ui_url)) },
                    placeholder = { Text(url) }, singleLine = true, modifier = Modifier.fillMaxWidth())
                if (type == HostType.BAMBU) Text(stringResource(R.string.bambu_lan_hint), style = MaterialTheme.typography.bodySmall)
                if (type == HostType.BAMBU_SIGNED) { ObnCredentialsSection(); CloudSection() }
                if (bambu) BambuAccountSection { p ->
                    // A cloud-bound printer prints only with signed commands; the IP comes from discovery when found.
                    type = HostType.BAMBU_SIGNED
                    serial = p.serial
                    if (p.accessCode.isNotEmpty()) apiKey = p.accessCode
                    state.device.discovered.firstOrNull { it.serial == p.serial }?.let { url = it.address }
                    if (state.device.discovered.none { it.serial == p.serial } && !state.device.discovering) vm.device.startDiscovery()
                }

                HorizontalDivider()
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(stringResource(R.string.discovered_printers), Modifier.weight(1f), style = MaterialTheme.typography.labelLarge)
                    if (state.device.discovering) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                    else TextButton(onClick = vm.device::startDiscovery) { Text(stringResource(R.string.search)) }
                }
                state.device.discovered.filter { !bambuPrinter || it.type == HostType.BAMBU }.forEach { d ->
                    Text("${d.name} · ${d.type.label}\n${d.address}", style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.fillMaxWidth().clickable {
                            // A discovered Bambu printer keeps the signed mode if the user chose it.
                            type = if (d.type == HostType.BAMBU && type == HostType.BAMBU_SIGNED) type else d.type; url = d.address; if (d.serial.isNotEmpty()) serial = d.serial
                        }.padding(vertical = 6.dp))
                }
                testResult?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
            }
        },
        confirmButton = {
            Row {
                TextButton(onClick = {
                    testing = true
                    testResult = null
                    scope.launch {
                        testResult = runCatching { vm.device.testConnection(current) }.fold({ "✓ $it" }, { e ->
                            val msg = e.message ?: e.toString()
                            // Blocked local network access (Android 17 permission, work profile, VPN rules).
                            if (msg.contains("EPERM") || msg.contains("not permitted", true)) "✗ $msg\n$permissionHint" else "✗ $msg"
                        })
                        testing = false
                    }
                }, enabled = current.isConfigured && !testing) { Text(stringResource(R.string.test)) }
                TextButton(onClick = { onDismiss(); vm.device.setConnection(current) }, enabled = current.isConfigured) { Text(stringResource(R.string.save)) }
            }
        },
        dismissButton = {
            Row {
                if (state.device.connection != null) TextButton(onClick = { onDismiss(); vm.device.setConnection(null) }) { Text(stringResource(R.string.remove)) }
                TextButton(onClick = onDismiss) { Text(stringResource(R.string.cancel)) }
            }
        },
    )
}

/**
 * The user's opt-in to the Bambu cloud for [HostType.BAMBU_SIGNED] (kept in obn.conf, both off by
 * default): status, prompts and filament sync through the account when the LAN does not reach the
 * printer, and printing through Bambu's cloud in that case.
 */
@Composable
private fun CloudSection() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var settings by remember { mutableStateOf<ObnCredentials.CloudSettings?>(null) }
    LaunchedEffect(Unit) { settings = withContext(Dispatchers.IO) { runCatching { ObnCredentials.cloudSettings(context) }.getOrNull() } }
    val current = settings ?: return
    fun save(new: ObnCredentials.CloudSettings) {
        settings = new
        scope.launch(Dispatchers.IO) { runCatching { ObnCredentials.setCloudSettings(context, new) } }
    }
    Text(stringResource(R.string.bambu_cloud_hint), style = MaterialTheme.typography.bodySmall)
    SwitchRow(stringResource(R.string.bambu_cloud), current.cloud) { on -> save(current.copy(cloud = on, cloudPrint = on && current.cloudPrint)) }
    SwitchRow(stringResource(R.string.bambu_cloud_print), current.cloudPrint, enabled = current.cloud) { on -> save(current.copy(cloudPrint = on)) }
}

/** Import of the user's own slicer credentials for [HostType.BAMBU_SIGNED] (open-bamboo-networking). */
@Composable
private fun ObnCredentialsSection() {
    val context = LocalContext.current
    var missing by remember { mutableStateOf(ObnCredentials.missing(context)) }
    var message by remember { mutableStateOf<String?>(null) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isEmpty()) return@rememberLauncherForActivityResult
        message = runCatching { ObnCredentials.import(context, uris) }.fold(
            { context.getString(R.string.obn_imported, it.joinToString()) },
            { "✗ ${it.message}" })
        missing = ObnCredentials.missing(context)
    }
    Text(stringResource(R.string.obn_hint), style = MaterialTheme.typography.bodySmall)
    Text(
        if (missing.isEmpty()) stringResource(R.string.obn_credentials_ok)
        else stringResource(R.string.obn_credentials_missing, missing.joinToString()),
        style = MaterialTheme.typography.bodySmall,
    )
    // Own rows: side by side in the narrow dialog, "Remove" wrapped letter by letter.
    OutlinedButton(onClick = { pick.launch(arrayOf("*/*")) }) { Text(stringResource(R.string.obn_import)) }
    if (missing.size < 3) TextButton(onClick = { ObnCredentials.clear(context); missing = ObnCredentials.missing(context); message = null }) {
        Text(stringResource(R.string.remove))
    }
    message?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
}

/** Files sent from this app, newest first, each with a one-tap reprint (not while the printer is busy). */
@Composable
private fun PrintHistoryCard(state: UiState, vm: AppViewModel, canReprint: Boolean) {
    if (state.device.printHistory.isEmpty()) return
    PanelCard(stringResource(R.string.print_history)) {
        val fmt = remember { java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT) }
        state.device.printHistory.forEach { e ->
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                val thumb = remember(e.id) { vm.device.historyThumbnail(e)?.let { android.graphics.BitmapFactory.decodeFile(it.path)?.asImageBitmap() } }
                if (thumb != null) androidx.compose.foundation.Image(thumb, null, Modifier.size(48.dp))
                Column(Modifier.weight(1f)) {
                    Text(e.name, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(listOfNotNull(
                        fmt.format(java.util.Date(e.time)), formatDuration(e.seconds), "%.0f g".format(e.grams),
                        e.cost.takeIf { it > 0 }?.let { "%.2f".format(it) },
                    ).joinToString("  ·  "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                OutlinedButton(onClick = { vm.device.reprint(e) }, enabled = canReprint) { Text(stringResource(R.string.reprint)) }
                androidx.compose.material3.IconButton(onClick = { vm.device.removeHistory(e) }) {
                    androidx.compose.material3.Icon(Icons.Filled.Cancel, stringResource(R.string.history_remove))
                }
            }
        }
    }
}
