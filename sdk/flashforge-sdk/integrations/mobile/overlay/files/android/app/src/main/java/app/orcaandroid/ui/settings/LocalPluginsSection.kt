package app.orcaandroid.ui.settings

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import app.orcaandroid.plugins.Plugins
import java.io.File
import java.io.IOException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Local packages use the same loader and permission policy without account sign-in. */
@Composable
internal fun LocalPluginsSection() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val installed by Plugins.plugins.collectAsState()
    val runtimeError by Plugins.status.collectAsState()
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var page by remember { mutableStateOf<Pair<String, String>?>(null) }
    var config by remember { mutableStateOf<Pair<String, Plugins.Capability>?>(null) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            busy = true
            scope.launch {
                message = runCatching {
                    val temporary = withContext(Dispatchers.IO) {
                        val name = context.contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
                            if (it.moveToFirst()) it.getString(0) else null
                        } ?: throw IOException("The selected package has no file name")
                        require(name.endsWith(".whl", true) && name.length <= 240 && '/' !in name && '\\' !in name) { "Select a wheel package (.whl)" }
                        val directory = java.nio.file.Files.createTempDirectory(context.cacheDir.toPath(), "orca-extension-").toFile()
                        val output = File(directory, name)
                        try {
                            context.contentResolver.openInputStream(uri)?.use { input -> output.outputStream().use { target ->
                                val buffer = ByteArray(65536)
                                var total = 0L
                                while (true) {
                                    val count = input.read(buffer)
                                    if (count < 0) break
                                    total += count
                                    if (total > 128L * 1024 * 1024) throw IOException("Extension package exceeds 128 MiB")
                                    target.write(buffer, 0, count)
                                }
                            } } ?: throw IOException("Cannot read the selected package")
                            output
                        } catch (error: Exception) { directory.deleteRecursively(); throw error }
                    }
                    try {
                        if (!Plugins.isStarted) Plugins.start(context, File(context.filesDir, "data"), "")
                        Plugins.installLocal(temporary)
                    } finally { withContext(Dispatchers.IO) { temporary.parentFile?.deleteRecursively() } }
                    "Extension installed. Review its settings before connecting a printer."
                }.getOrElse { it.message ?: "Extension installation failed" }
                busy = false
            }
        }
    }
    Text("Install an offline wheel. The extension asks for access to each network destination and file scope it uses.", style = MaterialTheme.typography.bodySmall)
    OutlinedButton(onClick = { picker.launch(arrayOf("*/*")) }, enabled = !busy) { Text(if (busy) "Installing…" else "Install local extension") }
    OutlinedButton(enabled = !busy, onClick = {
        busy = true
        scope.launch {
            message = runCatching { Plugins.installBundled(context); "Bundled Flashforge extension installed" }
                .getOrElse { it.message ?: "Bundled extension is unavailable" }
            busy = false
        }
    }) { Text("Install bundled Flashforge extension") }
    runtimeError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    message?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
    installed.filter { it.cloudUuid.isEmpty() }.forEach { plugin ->
        Column(Modifier.fillMaxWidth()) {
            Text("${plugin.name} ${plugin.version}")
            if (plugin.error.isNotEmpty()) Text(plugin.error, color = MaterialTheme.colorScheme.error)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                plugin.capabilities.filter { it.type == "pages" && it.enabled }.forEach { capability ->
                    OutlinedButton(onClick = { page = plugin.key to capability.name }) { Text(capability.name) }
                }
                plugin.capabilities.forEach { capability ->
                    TextButton(onClick = { config = plugin.key to capability }) { Text("${capability.name} settings") }
                }
                TextButton(enabled = !busy, onClick = {
                    busy = true
                    scope.launch {
                        message = runCatching { Plugins.remove(plugin.key); "Extension removed" }.getOrElse { it.message }
                        busy = false
                    }
                }) { Text("Remove") }
            }
        }
    }
    page?.let { (key, capability) -> PluginPageDialog(key, capability) { page = null } }
    config?.let { (key, capability) -> PluginConfigDialog(key, capability) { config = null } }
}
