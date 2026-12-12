package app.orcaandroid.plugins

import android.content.Intent
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import java.io.ByteArrayInputStream
import java.io.FilterInputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI

/** A page's network resources pass through the same persisted Orca grants.
 * Redirects and account headers are not forwarded. Navigations leave the privileged bridge.
 */
class PluginWebClient(private val pluginKey: String) : WebViewClient() {
    private fun denied() = WebResourceResponse("text/plain", "UTF-8", 403, "Access denied", emptyMap(), ByteArrayInputStream(byteArrayOf()))

    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
        if (request.url.toString() == "about:blank") return false
        if (request.isForMainFrame && request.hasGesture() && request.url.scheme in listOf("http", "https"))
            runCatching { view.context.startActivity(Intent(Intent.ACTION_VIEW, request.url).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
        return true
    }

    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
        if (request.url.scheme in listOf("about", "data", "blob")) return null
        if (request.isForMainFrame || request.method != "GET" || request.url.scheme !in listOf("http", "https")) return denied()
        var connection: HttpURLConnection? = null
        try {
            val uri = URI(request.url.toString())
            if (uri.host.isNullOrEmpty() || uri.userInfo != null || uri.fragment != null) return denied()
            if (!PluginNative.pageResourceAllowed(pluginKey, uri.toASCIIString())) return denied()
            val transport = uri.toURL().openConnection() as HttpURLConnection
            connection = transport
            transport.instanceFollowRedirects = false
            transport.useCaches = false
            transport.connectTimeout = 10_000
            transport.readTimeout = 10_000
            transport.setRequestProperty("Cookie", "")
            transport.setRequestProperty("Authorization", "")
            request.requestHeaders.entries.firstOrNull { it.key.equals("Range", true) }?.value
                ?.takeIf { it.length <= 100 && it.matches(Regex("bytes=[0-9]*-[0-9]*")) }
                ?.let { transport.setRequestProperty("Range", it) }
            val code = transport.responseCode
            if (code != 200 && code != 206) { transport.disconnect(); return denied() }
            val maximum = 256L * 1024 * 1024
            if (transport.contentLengthLong > maximum) { transport.disconnect(); return denied() }
            val headers = listOf("Content-Length", "Content-Range", "Accept-Ranges", "Cache-Control").mapNotNull { name ->
                transport.getHeaderField(name)?.takeIf { '\r' !in it && '\n' !in it }?.let { name to it }
            }.toMap()
            val input = object : FilterInputStream(transport.inputStream) {
                private var received = 0L
                private fun count(bytes: Int): Int {
                    if (bytes > 0) received += bytes
                    if (received > maximum) { close(); throw IOException("Plugin resource exceeds its limit") }
                    return bytes
                }
                override fun read(): Int { val value = `in`.read(); if (value >= 0) count(1); return value }
                override fun read(buffer: ByteArray, offset: Int, length: Int): Int = count(`in`.read(buffer, offset, length))
                override fun close() { try { super.close() } finally { transport.disconnect() } }
            }
            return WebResourceResponse(transport.contentType?.substringBefore(';') ?: "application/octet-stream",
                null, code, if (code == 206) "Partial Content" else "OK", headers, input)
        } catch (_: Exception) { connection?.disconnect(); return denied() }
    }
}
