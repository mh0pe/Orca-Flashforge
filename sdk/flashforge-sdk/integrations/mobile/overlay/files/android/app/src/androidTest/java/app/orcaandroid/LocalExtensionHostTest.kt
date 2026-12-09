package app.orcaandroid

import android.os.Build
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import app.orcaandroid.net.HostType
import app.orcaandroid.net.PluginPrinterHost
import app.orcaandroid.net.PrinterConnection
import app.orcaandroid.core.ConnectionSecrets
import app.orcaandroid.plugins.PluginPermissions
import app.orcaandroid.plugins.Plugins
import java.io.File
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketTimeoutException
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith

/** Actual Android CPython/Orca/Rust integration. Run only on an isolated emulator.
 * Test decisions use the same permission-result route as the production dialog.
 */
@RunWith(AndroidJUnit4::class)
class LocalExtensionHostTest {
    @Test fun localWheelPermissionsTelemetryCancellationAndIndependentLeases() = runBlocking {
        assertTrue("This fixture requires an emulator", Build.FINGERPRINT.contains("generic") || Build.MODEL.contains("Emulator"))
        val app = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as OrcaApp
        val encrypted = ConnectionSecrets.protect("synthetic-device", "synthetic-pairing-\uD83D\uDD12")
        assertFalse(encrypted.toString().contains("synthetic-pairing"))
        assertEquals("synthetic-pairing-\uD83D\uDD12", ConnectionSecrets.reveal("synthetic-device", encrypted))
        assertTrue("A pairing code must be bound to its saved device", runCatching { ConnectionSecrets.reveal("another-device", encrypted) }.isFailure)
        val data = File(app.cacheDir, "extension-host-${System.nanoTime()}").apply { mkdirs() }
        app.container.resources.prepare()
        app.container.engine.init(app.container.resources.resourcesDir, data)
        Plugins.start(app, data, "")
        assertTrue("Offline runtime failed: ${Plugins.status.value}", Plugins.isStarted)
        val allow = AtomicBoolean(false)
        val decisions = CopyOnWriteArrayList<Boolean>()
        val prompts = launch(Dispatchers.Default) {
            val answered = mutableSetOf<Long>()
            while (true) {
                for (request in PluginPermissions.requests.value) if (answered.add(request.id)) {
                    val grant = allow.get() && request.pluginKey.contains("flashforge_orca-0.1.0")
                    decisions += grant
                    PluginPermissions.respond(request.id, grant)
                }
                delay(10)
            }
        }
        var host: PluginPrinterHost? = null
        var monitor: PluginPrinterHost? = null
        val peer = Peer()
        try {
            Plugins.installBundled(app)
            val denied = Plugins.plugins.value.single { it.key.contains("flashforge_orca-0.1.0") }
            assertFalse("Denied threading must not load the extension", denied.loaded)
            assertTrue(decisions.contains(false))
            Plugins.remove(denied.key)
            allow.set(true)
            Plugins.installBundled(app)
            val plugin = Plugins.plugins.value.single { it.key.contains("flashforge_orca-0.1.0") }
            assertTrue(plugin.error, plugin.loaded)
            assertTrue(plugin.capabilities.any { it.name == "Flashforge Devices" })
            assertTrue(plugin.capabilities.any { it.name == "Flashforge G-code metadata" })
            val agent = plugin.capabilities.single { it.name == "Flashforge" }
            Plugins.saveConfig(plugin.key, agent, """{"schema_version":1,"allow_plaintext":true,"poll_interval_seconds":0.2,"request_timeout_ms":10000,"gcode_tool_count":1}""")
            assertTrue(Plugins.openPage(plugin.key, "Flashforge Devices").isNotBlank())
            Plugins.closePage(plugin.key, "Flashforge Devices")
            val connection = PrinterConnection(HostType.PLUGIN, "http://127.0.0.1:${peer.server.localPort}",
                "synthetic-pairing", serial="synthetic-device", agentId="io.github.mh0pe.flashforge")
            allow.set(false)
            val rejected = withContext(Dispatchers.IO) { runCatching { PluginPrinterHost(connection) } }
            assertTrue("A denied network grant must prevent connection", rejected.isFailure)
            assertTrue(peer.paths.isEmpty())
            allow.set(true)
            host = withContext(Dispatchers.IO) { PluginPrinterHost(connection) }
            withContext(Dispatchers.IO) { host!!.test() }
            val status = withContext(Dispatchers.IO) { host!!.status() }
            assertEquals(0.5f, status.progress!!, 0.001f)
            assertEquals(210f, status.nozzleTemp!!, 0.001f)
            assertTrue(peer.paths.contains("/detail"))
            val file = File(app.cacheDir, "synthetic-extension-upload.gcode").apply { writeText("; loopback only\nG1 X1\n") }
            allow.set(false)
            val deniedUpload = withContext(Dispatchers.IO) { runCatching { host!!.upload(file, "synthetic.gcode", false, null) {} } }
            assertTrue(deniedUpload.isFailure)
            assertFalse(peer.paths.contains("/uploadGcode"))
            allow.set(true)
            val progress = CopyOnWriteArrayList<Float>()
            withContext(Dispatchers.IO) { host!!.upload(file, "synthetic.gcode", false, null) { progress += it } }
            assertTrue(peer.paths.contains("/uploadGcode"))
            assertTrue("Native upload progress did not reach its lease", progress.isNotEmpty())
            monitor = withContext(Dispatchers.IO) { PluginPrinterHost(connection) }
            withContext(Dispatchers.IO) { monitor!!.test() }
            peer.holdUpload.set(true)
            val transferOwner = host!!
            val upload = async(Dispatchers.IO) { runCatching { transferOwner.upload(file, "held.gcode", false, null) {} } }
            assertTrue("The actual native upload did not reach the loopback peer", peer.uploadHeld.await(5, TimeUnit.SECONDS))
            val leaseCloseStarted = System.nanoTime()
            withContext(Dispatchers.IO) { transferOwner.close(); transferOwner.close() }
            assertTrue("Closing one lease did not cancel and join its upload", System.nanoTime() - leaseCloseStarted < 5_000_000_000L)
            assertTrue("An interrupted upload must not claim an acknowledgment", upload.await().isFailure)
            assertTrue("The closed lease admitted another call", runCatching { transferOwner.status() }.isFailure)
            assertEquals("The monitoring lease lost its shared connection", 0.5f,
                withContext(Dispatchers.IO) { monitor!!.status() }.progress!!, 0.001f)
            peer.releaseUpload()
            host = monitor
            monitor = null
            peer.hold.set(true)
            assertTrue(peer.bodyHeld.await(5, TimeUnit.SECONDS))
            val started = System.nanoTime()
            withContext(Dispatchers.IO) { host!!.close(); host!!.close() }
            assertTrue("Disconnect did not cancel and join promptly", System.nanoTime() - started < 5_000_000_000L)
            host = null
            val requests = peer.paths.size
            delay(400)
            assertEquals("Closed generation made another request", requests, peer.paths.size)
            Plugins.remove(plugin.key)
            assertTrue(Plugins.plugins.value.none { it.key == plugin.key })
            assertTrue(decisions.contains(true))
        } finally {
            withContext(Dispatchers.IO) { runCatching { host?.close() }; runCatching { monitor?.close() } }
            peer.close()
            prompts.cancelAndJoin()
        }
    }

    private class Peer : AutoCloseable {
        val server = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1")).apply { soTimeout = 200 }
        val paths = CopyOnWriteArrayList<String>()
        val hold = AtomicBoolean(false)
        val holdUpload = AtomicBoolean(false)
        val bodyHeld = CountDownLatch(1)
        val uploadHeld = CountDownLatch(1)
        private val released = CountDownLatch(1)
        private val uploadReleased = CountDownLatch(1)
        private val stopping = AtomicBoolean(false)
        private val workers = CopyOnWriteArrayList<Thread>()
        private val thread = Thread({
            while (!stopping.get()) {
                try {
                    val socket = server.accept()
                    workers.removeAll { !it.isAlive }
                    if (workers.size >= 8) { socket.close(); continue }
                    val worker = Thread({ serve(socket) }, "extension-loopback-peer").apply { isDaemon = true }
                    workers += worker
                    worker.start()
                } catch (_: SocketTimeoutException) {} catch (_: java.io.IOException) { if (stopping.get()) break }
            }
        }, "extension-loopback-fixture").apply { isDaemon = true; start() }

        private fun serve(connection: Socket) {
            try { connection.use { socket ->
                    socket.soTimeout = 5000
                    val input = socket.getInputStream()
                    fun line(): String {
                        val bytes = ArrayList<Byte>()
                        while (bytes.size < 8192) {
                            val value = input.read()
                            if (value < 0) throw java.io.EOFException()
                            if (value == 10) return bytes.toByteArray().toString(Charsets.ISO_8859_1).trimEnd('\r')
                            bytes += value.toByte()
                        }
                        throw java.io.IOException("Fixture header exceeded its bound")
                    }
                    val path = line().split(' ')[1]
                    val headers = mutableMapOf<String, String>()
                    while (true) { val next = line(); if (next.isEmpty()) break; headers[next.substringBefore(':').lowercase()] = next.substringAfter(':').trim() }
                    var consumed = 0L
                    fun discard(size: Int) {
                        require(size >= 0 && consumed + size <= 1024 * 1024)
                        repeat(size) { if (input.read() < 0) throw java.io.EOFException() }
                        consumed += size
                    }
                    if (headers["transfer-encoding"]?.equals("chunked", true) == true) {
                        while (true) { val size = line().substringBefore(';').toInt(16); if (size == 0) { line(); break }; discard(size); require(line().isEmpty()) }
                    } else discard(headers["content-length"]?.toInt() ?: 0)
                    paths += path
                    val detail = JSONObject("""{"name":"Loopback","status":"ready","printProgress":0.5,"estimatedTime":121,"rightTemp":210,"rightTargetTemp":210,"leftTargetTemp":0,"platTemp":55,"platTargetTemp":60,"chamberTargetTemp":0,"remainingDiskSpace":2,"nozzleCnt":1,"nozzleTemps":[210],"nozzleTargetTemps":[210]}""")
                    val body = (if (path == "/detail") JSONObject().put("code", 0).put("detail", detail) else JSONObject().put("code", 0)).toString().toByteArray()
                    val output = socket.getOutputStream()
                    output.write("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: ${body.size}\r\nConnection: close\r\n\r\n".toByteArray())
                    if (holdUpload.get() && path == "/uploadGcode") { output.write(body, 0, 1); output.flush(); uploadHeld.countDown(); uploadReleased.await(10, TimeUnit.SECONDS); output.write(body, 1, body.size - 1) }
                    else if (hold.get() && path == "/detail") { output.write(body, 0, 1); output.flush(); bodyHeld.countDown(); released.await(10, TimeUnit.SECONDS); output.write(body, 1, body.size - 1) }
                    else output.write(body)
                    output.flush()
                } } catch (_: java.io.IOException) { /* A cancelled client closes its socket. */ }
        }
        fun releaseUpload() { holdUpload.set(false); uploadReleased.countDown() }
        override fun close() {
            stopping.set(true); released.countDown(); uploadReleased.countDown(); server.close(); thread.join(3000)
            workers.forEach { it.join(6000) }
            check(!thread.isAlive && workers.none { it.isAlive })
        }
    }
}
