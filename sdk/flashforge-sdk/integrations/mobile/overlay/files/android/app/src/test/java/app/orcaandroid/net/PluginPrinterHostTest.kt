package app.orcaandroid.net

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class PluginPrinterHostTest {
    @Test fun disconnectedTelemetryDoesNotLookCurrent() {
        val response = JSONObject("""{"connected":false,"message":{"print":{"gcode_state":"RUNNING","mc_print_percent":80}}}""")
        val status = decodeAgentStatus(response)
        assertEquals(PrinterStatus.State.OFFLINE, status.state)
        assertNull(status.progress)
    }
    @Test fun nativeProgressTakesPrecedenceAndInvalidValuesStayUnknown() {
        fun status(percent: Any) = decodeAgentStatus(JSONObject().put("connected", true).put("message",
            JSONObject().put("print", JSONObject().put("mc_percent", percent).put("mc_print_percent", 20))))
        assertEquals(0.5f, status(50).progress!!, 0.001f)
        assertEquals(0f, status(0).progress!!, 0.001f)
        assertEquals(1f, status(100).progress!!, 0.001f)
        for (value in listOf(-1, 101, "50", JSONObject.NULL)) assertNull(status(value).progress)
    }
    @Test fun reportedHostUnitsRemainExplicit() {
        val response = JSONObject("""{"connected":true,"message":{"print":{"gcode_state":"RUNNING","mc_print_percent":12.5,"mc_remaining_time":2.5,"nozzle_temper":201.5,"bed_target_temper":60,"layer_num":3,"total_layer_num":12,"subtask_name":"試験😀.gcode"}}}""")
        val status = decodeAgentStatus(response)
        assertEquals(PrinterStatus.State.PRINTING, status.state)
        assertEquals(0.125f, status.progress!!, 0.0001f)
        assertEquals(150L, status.remainingSeconds)
        assertEquals("試験😀.gcode", status.file)
        assertEquals(201.5f, status.nozzleTemp!!, 0.001f)
        assertNull(status.bedTemp)
        assertEquals(3, status.layer)
    }
    @Test fun unsupportedStateAndOutOfRangeProgressStayUnknown() {
        val value = decodeAgentStatus(JSONObject("""{"connected":true,"message":{"print":{"gcode_state":"VENDOR_FUTURE","mc_print_percent":500}}}"""))
        assertEquals(PrinterStatus.State.OFFLINE, value.state)
        assertNull(value.progress)
    }
    @Test fun connectionIdentityRoundTripsWithoutLosingAgent() {
        val source = PrinterConnection(HostType.PLUGIN, "https://printer.example", "session-code", serial="synthetic", agentId="example.agent")
        assertEquals(source, PrinterConnection.fromJson(source.toJson()))
        assertFalse(source.copy(agentId="").isConfigured)
        assertFalse(source.copy(serial="").isConfigured)
    }
}
