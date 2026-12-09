"""Actual installed Rust module plus loopback I/O; Orca host remains a contract double.

Run separately after installing the self-contained platform wheel. The actual
embedded Orca loader is covered by the companion C++ integration fixture.
"""

import argparse
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest

from fake_host import HOST, install, wait_until
install()

import flashforge_sdk_native
import flashforge_orca
from flashforge_orca.agent import FlashforgeAgent
from flashforge_orca.constants import SUCCESS, CANCELLED, NOT_AVAILABLE
from test_adapter import configured, connection, print_params


DETAIL = {"name": "Loopback printer", "status": "ready", "printProgress": 0.5,
          "printDuration": 7200, "estimatedTime": 121, "rightTemp": 210,
          "rightTargetTemp": 210, "leftTargetTemp": 0, "platTemp": 55,
          "platTargetTemp": 60, "chamberTargetTemp": 0, "remainingDiskSpace": 2,
          "nozzleCnt": 1, "nozzleTemps": [210], "nozzleTargetTemps": [210], "moveCtrl": 1}


class PrinterFixture:
    def __init__(self):
        self.requests = []
        self.detail = copy.deepcopy(DETAIL)
        self.lock = threading.Lock()
        self.slow_detail = False
        self.slow_upload = False
        self.started = threading.Event()
        self.release = threading.Event()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def _body(self):
                if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
                    result = bytearray()
                    while True:
                        size = int(self.rfile.readline().strip().split(b";", 1)[0], 16)
                        if not size:
                            self.rfile.readline()
                            break
                        if len(result) + size > 1024 * 1024:
                            raise ValueError("fixture request too large")
                        result += self.rfile.read(size)
                        if self.rfile.read(2) != b"\r\n":
                            raise ValueError("invalid fixture body")
                    return bytes(result)
                length = int(self.headers.get("Content-Length", "0"))
                if length > 1024 * 1024:
                    raise ValueError("fixture request too large")
                return self.rfile.read(length)

            def do_POST(self):
                body = self._body()
                parsed = body if self.path == "/uploadGcode" else json.loads(body)
                with owner.lock:
                    owner.requests.append((self.path, parsed, dict(self.headers)))
                    if (self.path == "/control"
                            and parsed.get("payload", {}).get("cmd") == "temperatureCtl_cmd"):
                        targets = parsed["payload"]["args"]
                        owner.detail.update(rightTargetTemp=targets["rightNozzle"],
                                            platTargetTemp=targets["platform"],
                                            nozzleTargetTemps=targets["nozzles"])
                    response = {"code": 0, "detail": copy.deepcopy(owner.detail)} if self.path == "/detail" else {"code": 0}
                encoded = json.dumps(response).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.send_header("Connection", "close")
                self.end_headers()
                if (self.path == "/detail" and owner.slow_detail) or (self.path == "/uploadGcode" and owner.slow_upload):
                    self.wfile.write(encoded[:1])
                    self.wfile.flush()
                    owner.started.set()
                    owner.release.wait(5)
                    encoded = encoded[1:]
                try:
                    self.wfile.write(encoded)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        if self.thread.is_alive():
            raise AssertionError("fixture did not stop")

    def paths(self):
        with self.lock:
            return [path for path, _, _ in self.requests]


class NativeAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        HOST.storage = self.temporary.name
        self.agent = FlashforgeAgent()
        self.agent.config = json.dumps(configured())
        self.queued = []
        self.messages = []
        self.agent.set_queue_on_main_fn(self.queued.append)
        self.agent.set_on_local_message_fn(lambda *args: self.messages.append(args))

    def tearDown(self):
        self.agent.on_unload()
        self.temporary.cleanup()

    def _connect(self, fixture):
        params = connection()
        params.port = str(fixture.server.server_port)
        self.assertEqual(self.agent.connect_printer(params), SUCCESS)
        wait_until(lambda: self.agent.diagnostics()["telemetry"])

    def _params(self, fixture):
        path = Path(self.temporary.name) / "native.gcode"
        path.write_text("; synthetic loopback fixture\nG1 X1\n")
        return print_params(path, dev_ip=f"127.0.0.1:{fixture.server.server_port}")

    def test_installed_native_module_reports_new_lan_operation(self):
        client = flashforge_sdk_native.Client()
        try:
            info = json.loads(client.dispatch('{"api_version":1,"operation":"sdk.info","args":{}}'))
            self.assertTrue(info["result"]["network_enabled"])
            self.assertIn("http.lan_current_job_control", info["result"]["operations"])
        finally:
            client.close()

    def test_native_http_telemetry_reaches_host_conversion(self):
        with PrinterFixture() as fixture:
            self._connect(fixture)
            while self.queued:
                self.queued.pop(0)()
            message = json.loads(self.messages[0][1])
            self.assertEqual(message["print"]["mc_percent"], 50)
            self.assertEqual(message["print"]["mc_remaining_time"], 3)
            self.assertEqual(message["print"]["nozzle_temper"], 210)
            self.assertEqual(self.agent.disconnect_printer(), SUCCESS)

    def test_native_pause_serializes_proven_empty_current_job_id(self):
        with PrinterFixture() as fixture:
            self._connect(fixture)
            self.assertEqual(self.agent.send_message_to_printer("fixture-serial", '{"print":{"command":"pause"}}', 0, 0), SUCCESS)
            wait_until(lambda: "/control" in fixture.paths())
            body = next(body for path, body, _ in fixture.requests if path == "/control")
            self.assertEqual(body["payload"], {"cmd": "jobCtl_cmd", "args": {"jobID": "", "action": "pause"}})
            self.assertEqual(self.agent.disconnect_printer(), SUCCESS)

    def test_actual_upload_and_start_are_separate_requests(self):
        with PrinterFixture() as fixture:
            self.assertEqual(self.agent.start_local_print(self._params(fixture), None, lambda: False), SUCCESS)
            self.assertEqual(fixture.paths(), ["/uploadGcode", "/printGcode"])
            path, body, headers = fixture.requests[0]
            lowered = {key.lower(): value for key, value in headers.items()}
            self.assertEqual(lowered["printnow"], "false")
            self.assertIn(b"G1 X1", body)
            self.assertFalse(self.agent.diagnostics()["last_job"]["execution_observed"])

    def test_actual_host_access_probe_does_not_upload_or_require_print_options(self):
        with PrinterFixture() as fixture:
            self.agent.config = json.dumps(configured(gcode_tool_count=None))
            params = self._params(fixture)
            params.project_name = "verify_job"
            params.filename = str(Path(self.temporary.name) / "check_access_code.txt")
            params.dst_file = ""
            self.assertEqual(self.agent.start_send_gcode_to_sdcard(params, None, lambda: False, None), SUCCESS)
            self.assertEqual(fixture.paths(), ["/detail"])
            self.assertEqual(fixture.requests[0][1], {"serialNumber": "fixture-serial", "checkCode": "fixture-code"})

    def test_native_heater_intents_preserve_the_previous_confirmed_target(self):
        with PrinterFixture() as fixture:
            self._connect(fixture)
            self.assertEqual(self.agent.command_set_nozzle("fixture-serial", 220, 1, True), SUCCESS)
            self.assertEqual(self.agent.command_set_bed("fixture-serial", 70, False, 2, True), SUCCESS)
            wait_until(lambda: fixture.paths().count("/control") == 2)
            commands = [body["payload"]["args"] for path, body, _ in fixture.requests if path == "/control"]
            self.assertEqual(commands[1]["rightNozzle"], 220)
            self.assertEqual(commands[1]["nozzles"], [220])
            self.assertEqual(commands[1]["platform"], 70)
            self.assertEqual(self.agent.disconnect_printer(), SUCCESS)

    def test_native_upload_cancellation_does_not_dispatch_start(self):
        with PrinterFixture() as fixture:
            fixture.slow_upload = True
            result = self.agent.start_local_print(self._params(fixture), None, fixture.started.is_set)
            self.assertEqual(result, CANCELLED)
            self.assertEqual(fixture.paths(), ["/uploadGcode"])
            self.assertEqual(self.agent.diagnostics()["last_job"]["remote_outcome"], "unknown")
            self.assertEqual(self.agent.diagnostics()["workers"], 0)

    def test_disconnect_cancels_a_native_inflight_response(self):
        with PrinterFixture() as fixture:
            fixture.slow_detail = True
            params = connection()
            params.port = str(fixture.server.server_port)
            self.assertEqual(self.agent.connect_printer(params), SUCCESS)
            self.assertTrue(fixture.started.wait(3))
            self.assertEqual(self.agent.disconnect_printer(), SUCCESS)
            self.assertEqual(self.agent.diagnostics()["workers"], 0)
            self.assertEqual(self.messages, [])

    def test_real_audit_hook_denial_prevents_native_request(self):
        gate = {"deny": False, "url": ""}

        def audit(event, arguments):
            if gate["deny"] and event == "urllib.Request" and arguments[0] == gate["url"]:
                raise PermissionError("synthetic denied native destination")

        sys.addaudithook(audit)
        try:
            with PrinterFixture() as fixture:
                gate.update(deny=True, url=f"http://127.0.0.1:{fixture.server.server_port}/detail")
                params = connection()
                params.port = str(fixture.server.server_port)
                self.assertEqual(self.agent.connect_printer(params), SUCCESS)
                wait_until(lambda: self.agent.diagnostics()["last_error"] is not None)
                self.assertEqual(self.agent.diagnostics()["last_error"]["code"], NOT_AVAILABLE)
                self.assertEqual(fixture.paths(), [])
                self.assertEqual(self.agent.disconnect_printer(), SUCCESS)
        finally:
            gate["deny"] = False

    def test_native_udp_discovery_is_bounded_and_explicit(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
            receiver.bind(("127.0.0.1", 0))
            receiver.settimeout(3)
            probes = []

            def reply():
                probe, sender = receiver.recvfrom(64)
                probes.append(probe)
                packet = bytearray(276)
                packet[:len(b"Loopback\0")] = b"Loopback\0"
                packet[140:144] = b"\x5a\x02" + (8899).to_bytes(2, "big")
                packet[146:146 + len(b"udp-fixture\0")] = b"udp-fixture\0"
                receiver.sendto(packet, sender)

            worker = threading.Thread(target=reply)
            worker.start()
            self.agent.config = json.dumps(configured(discovery={
                "bind_address": "127.0.0.1:0", "targets": [f"127.0.0.1:{receiver.getsockname()[1]}"],
                "probe_trailing_bytes": [0, 0], "timeout_ms": 150, "max_devices": 2, "max_datagrams": 4,
            }))
            announcements = []
            self.agent.set_on_ssdp_msg_fn(announcements.append)
            self.assertTrue(self.agent.start_discovery(True, True))
            wait_until(lambda: announcements)
            self.assertEqual(json.loads(announcements[0])["dev_id"], "udp-fixture")
            self.assertEqual(len(probes[0]), 8)
            self.assertEqual(probes[0][6:], b"\0\0")
            worker.join(3)
            self.assertFalse(worker.is_alive())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", "--output", dest="receipt", type=Path)
    args, remaining = parser.parse_known_args()
    program = unittest.main(argv=[sys.argv[0], *remaining], exit=False, verbosity=2)
    result = program.result
    receipt = {"schema_version": 1, "suite": "installed_native_adapter_loopback",
               "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
               "python_version": sys.version, "adapter_module": flashforge_orca.__file__,
               "native_package": flashforge_sdk_native.__file__,
               "actual_orca_loader": False, "physical_printer": False, "vendor_backend": False}
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))
    raise SystemExit(0 if result.wasSuccessful() else 1)
