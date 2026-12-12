package app.orcaandroid.plugins

import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import java.util.concurrent.Executors
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/** UI transport for the unchanged Orca permission policy. No decision is automatic. */
object PluginPermissions {
    data class Request(val id: Long, val pluginKey: String, val message: String, val deadline: Long)
    private val main = Handler(Looper.getMainLooper())
    // Grant persistence may perform filesystem I/O. This executor must be distinct
    // from the plugin worker, which can be waiting for the user's decision.
    private val responses = Executors.newSingleThreadExecutor { Thread(it, "orca-permission-response") }
    private val pending = MutableStateFlow<List<Request>>(emptyList())
    val requests: StateFlow<List<Request>> = pending
    private val denied = MutableStateFlow<String?>(null)
    val notice: StateFlow<String?> = denied

    fun request(id: Long, pluginKey: String, message: String): Boolean = main.post {
        if (pending.value.size >= 32 || pending.value.any { it.id == id }) {
            responses.execute { PluginNative.permissionResult(id, false) }
        } else {
            pending.value += Request(id, pluginKey, message, SystemClock.elapsedRealtime() + 45_000)
            main.postDelayed({ respond(id, false) }, 45_000)
        }
    }

    fun respond(id: Long, granted: Boolean) {
        if (Looper.myLooper() != Looper.getMainLooper()) {
            main.post { respond(id, granted) }
            return
        }
        val request = pending.value.firstOrNull { it.id == id } ?: return
        pending.value = pending.value.filterNot { it.id == id }
        val accepted = granted && SystemClock.elapsedRealtime() < request.deadline
        responses.execute { PluginNative.permissionResult(id, accepted) }
    }

    fun notice(pluginKey: String, message: String) {
        main.post { denied.value = "$pluginKey\n$message" }
    }

    fun dismissNotice() { denied.value = null }
}
