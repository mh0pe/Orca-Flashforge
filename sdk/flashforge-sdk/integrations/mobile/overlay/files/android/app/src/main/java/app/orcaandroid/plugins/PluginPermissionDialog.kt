package app.orcaandroid.plugins

import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
fun PluginPermissionDialog() {
    val pending by PluginPermissions.requests.collectAsStateWithLifecycle()
    val notice by PluginPermissions.notice.collectAsStateWithLifecycle()
    val request = pending.firstOrNull()
    if (request != null) {
        AlertDialog(
            onDismissRequest = { PluginPermissions.respond(request.id, false) },
            title = { Text("Extension permission") },
            text = { Text("${request.pluginKey}\n\n${request.message}", Modifier.verticalScroll(rememberScrollState())) },
            confirmButton = { TextButton(onClick = { PluginPermissions.respond(request.id, true) }) { Text("Allow") } },
            dismissButton = { TextButton(onClick = { PluginPermissions.respond(request.id, false) }) { Text("Deny") } },
        )
    } else if (notice != null) {
        AlertDialog(onDismissRequest = PluginPermissions::dismissNotice,
            title = { Text("Extension access denied") },
            text = { Text(notice!!, Modifier.verticalScroll(rememberScrollState())) },
            confirmButton = { TextButton(onClick = PluginPermissions::dismissNotice) { Text("Close") } })
    }
}
