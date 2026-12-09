import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import types
import unittest
from unittest.mock import patch
import zipfile

from fake_host import HOST, NativeOwner, TELEMETRY, install, wait_until

install()

from flashforge_orca import FlashforgeExtension
from flashforge_orca.agent import FlashforgeAgent
from flashforge_orca.config import DEFAULT_CONFIG, Settings, endpoint
from flashforge_orca.constants import *
from flashforge_orca.files import prepared_gcode
from flashforge_orca.mapping import camera_mode, control_request, discovery_message, print_options, telemetry_message, temperature_command
from flashforge_orca.native import NativeContext


def configured(**kwargs):
    value = copy.deepcopy(DEFAULT_CONFIG)
    value.update(allow_plaintext=True, gcode_tool_count=1, poll_interval_seconds=0.2)
    value.update(kwargs)
    return value


def connection(device="fixture-serial"):
    return types.SimpleNamespace(dev_id=device, host="127.0.0.1", port="8899", username="", password="fixture-code", use_ssl=False, ca_file="")


def print_params(path="", **kwargs):
    value = dict(dev_id="fixture-serial", filename=str(path), dst_file="", plate_index=1,
                 project_name="Part 灯", dev_ip="127.0.0.1:8899", password="fixture-code",
                 use_ssl_for_ftp=False, task_use_ams=False, extra_options="")
    value.update(kwargs)
    return types.SimpleNamespace(**value)


class TranslationTests(unittest.TestCase):
    def test_registration_requests_threading_without_broad_network_grant(self):
        HOST.permissions.clear()
        HOST.capabilities.clear()
        FlashforgeExtension().register_capabilities()
        self.assertEqual(HOST.permissions, [{"threading": True}])
        from flashforge_orca.pages import FlashforgePages
        from flashforge_orca.postprocess import FlashforgeMetadata
        self.assertEqual(HOST.capabilities, [FlashforgeAgent, FlashforgePages, FlashforgeMetadata])

    def test_remaining_seconds_are_not_reduced_by_elapsed_time(self):
        message = telemetry_message(TELEMETRY)
        self.assertEqual(message["print"]["mc_remaining_time"], 2)
        self.assertEqual(message["print"]["mc_percent"], 13)
        self.assertEqual(message["print"]["nozzle_temper"], 201.5)

    def test_missing_and_unknown_measurements_remain_unavailable(self):
        message = telemetry_message({"snapshot": {"status": "future_state"}})
        self.assertEqual(message["print"]["gcode_state"], "UNKNOWN")
        for key in ("mc_percent", "nozzle_temper", "mc_remaining_time", "sdcard"):
            self.assertNotIn(key, message["print"])
        self.assertEqual(message["flashforge"]["snapshot"]["status"], "future_state")

    def test_temperature_preserves_every_other_reported_target(self):
        command = temperature_command(TELEMETRY, "platform", 65)
        self.assertEqual(command["parameters"], {"platform": 65, "right_nozzle": 205, "left_nozzle": 0, "chamber": 0, "nozzles": [205]})
        self.assertEqual(temperature_command(TELEMETRY, "right_nozzle", 220)["parameters"]["nozzles"], [220])

    def test_temperature_refuses_incomplete_or_ambiguous_targets(self):
        state = copy.deepcopy(TELEMETRY)
        state["snapshot"].pop("left_target_temperature")
        with self.assertRaises(AgentError) as error:
            temperature_command(state, "platform", 65)
        self.assertEqual(error.exception.code, NOT_AVAILABLE)
        state = copy.deepcopy(TELEMETRY)
        state["nozzles"].update(declared_count=2, target_temperatures=[205, 210])
        with self.assertRaises(AgentError):
            temperature_command(state, "right_nozzle", 220)

    def test_fractional_host_heater_target_is_not_silently_rounded(self):
        with self.assertRaises(AgentError):
            temperature_command(TELEMETRY, "right_nozzle", 220.5)

    def test_arbitrary_gcode_is_refused(self):
        with self.assertRaises(AgentError) as error:
            control_request('{"print":{"command":"gcode_line","param":"G29"}}', TELEMETRY)
        self.assertEqual(error.exception.code, NOT_SUPPORTED)

    def test_lan_job_control_uses_its_dedicated_current_job_operation(self):
        kind, command = control_request('{"print":{"command":"resume"}}', TELEMETRY)
        self.assertEqual(kind, "current_job")
        self.assertEqual(command, {"action": "continue"})

    def test_discovery_does_not_invent_a_model_or_signal(self):
        device = dict(serial_number="fixture", name="Printer", ip_address="127.0.0.1", port=8899,
                      product_id=42, vendor_id=1, connection_mode=0, binding_status=0)
        message = discovery_message(device)
        self.assertEqual(message["dev_type"], "")
        self.assertEqual(message["dev_signal"], "")
        self.assertEqual(message["dev_ip"], "127.0.0.1:8899")
        device["connection_mode"] = 99
        with self.assertRaises(AgentError):
            discovery_message(device)

    def test_camera_url_is_preserved_without_format_rewrite(self):
        url = "https://camera.invalid/live?format=original"
        self.assertEqual(camera_mode({"camera_stream_url": url, "camera_live_format": "FLV"}), ("HTTPS", url))
        self.assertEqual(camera_mode({"camera_stream_url": "file:///tmp/not-a-camera"}), ("None_", ""))

    def test_print_options_require_explicit_tool_count_and_station_mapping(self):
        with self.assertRaises(AgentError):
            print_options({}, Settings.parse("{}"))
        with self.assertRaises(AgentError):
            print_options({"task_use_ams": True}, Settings.parse(json.dumps(configured())))
        options, count, mappings = print_options({"task_bed_leveling": True}, Settings.parse(json.dumps(configured())))
        self.assertFalse(options["print_now"])
        self.assertTrue(options["leveling_before_print"])
        self.assertEqual((count, mappings), (1, []))

    def test_endpoint_rejects_credentials_routes_and_conflicting_ports(self):
        for host in ("http://printer", "user:password@printer", "printer/path", "printer?query", "printer#fragment"):
            with self.assertRaises((AgentError, ValueError)):
                endpoint(host)
        with self.assertRaises(AgentError):
            endpoint("printer:80", "443")
        self.assertEqual(endpoint("::1", "8899"), "http://[::1]:8899")

    def test_plaintext_remains_explicit(self):
        with self.assertRaises(AgentError) as error:
            Settings.parse("{}").permit_endpoint("http://127.0.0.1:8899")
        self.assertEqual(error.exception.code, NOT_AVAILABLE)


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        HOST.storage = self.temp.name
        self.owner = NativeOwner()
        self.agent = FlashforgeAgent(client_factory=self.owner.factory)
        self.agent.config = json.dumps(configured())
        self.queued = []
        self.messages = []
        self.agent.set_queue_on_main_fn(self.queued.append)
        self.agent.set_on_local_message_fn(lambda *args: self.messages.append(args))

    def tearDown(self):
        self.owner.release_upload.set()
        self.agent.on_unload()
        self.temp.cleanup()

    def connect(self, device="fixture-serial"):
        self.assertEqual(self.agent.connect_printer(connection(device)), SUCCESS)
        wait_until(lambda: self.agent.diagnostics()["telemetry"])

    def drain(self):
        while self.queued:
            self.queued.pop(0)()

    def test_connection_callbacks_and_measurement_translation(self):
        states = []
        self.agent.set_on_local_connect_fn(lambda *args: states.append(args))
        self.connect()
        self.drain()
        self.assertEqual(states[0], (CONNECTED, "fixture-serial", ""))
        self.assertEqual(json.loads(self.messages[0][1])["print"]["gcode_state"], "IDLE")

    def test_replacement_discards_queued_old_session_callbacks(self):
        self.connect("first")
        old_callbacks = list(self.queued)
        self.queued.clear()
        self.connect("second")
        for callback in old_callbacks:
            callback()
        self.assertEqual(self.messages, [])
        self.drain()
        self.assertTrue(self.messages)
        self.assertTrue(all(message[0] == "second" for message in self.messages))

    def test_detached_callback_cannot_be_invoked_from_queue(self):
        self.connect()
        self.agent.set_on_local_message_fn(None)
        self.drain()
        self.assertEqual(self.messages, [])

    def test_disconnect_closes_admission_and_joins(self):
        self.connect()
        self.assertEqual(self.agent.disconnect_printer(), SUCCESS)
        self.assertEqual(self.agent.diagnostics()["workers"], 0)
        self.drain()
        self.assertEqual(self.messages, [])
        self.assertTrue(all(client.closed for client in self.owner.clients))
        self.assertEqual(self.agent.command_set_bed("fixture-serial", 65, False, 1, True), NOT_AVAILABLE)

    def test_command_dispatch_uses_typed_codec_and_never_raw_bambu_json(self):
        self.connect()
        self.assertEqual(self.agent.command_set_bed("fixture-serial", 65, False, 1, True), SUCCESS)
        wait_until(lambda: "http.lan_control" in self.owner.operations())
        command = next(args["command"] for operation, args in self.owner.calls if operation == "http.lan_control")
        self.assertEqual(command["kind"], "temperature")
        self.assertEqual(command["parameters"]["platform"], 65)
        self.assertNotIn("print", command)

    def test_pause_uses_dedicated_lan_route_without_fabricating_a_job_identifier(self):
        self.connect()
        self.assertEqual(self.agent.send_message_to_printer("fixture-serial", '{"print":{"command":"pause"}}', 0, 0), SUCCESS)
        wait_until(lambda: "http.lan_current_job_control" in self.owner.operations())
        arguments = next(args for operation, args in self.owner.calls if operation == "http.lan_current_job_control")
        self.assertEqual(arguments["action"], "pause")
        self.assertNotIn("job_id", arguments)

    def test_back_to_back_heater_intents_preserve_the_newly_observed_target(self):
        self.connect()
        self.assertEqual(self.agent.command_set_nozzle("fixture-serial", 220, 1, True), SUCCESS)
        self.assertEqual(self.agent.command_set_bed("fixture-serial", 70, False, 2, True), SUCCESS)
        wait_until(lambda: self.owner.operations().count("http.lan_control") == 2)
        commands = [args["command"] for operation, args in self.owner.calls if operation == "http.lan_control"]
        self.assertEqual(commands[1]["parameters"]["right_nozzle"], 220)
        self.assertEqual(commands[1]["parameters"]["platform"], 70)

    def test_unconfirmed_heater_change_cannot_be_restored_by_another_heater_intent(self):
        self.owner.apply_temperature = False
        self.connect()
        self.assertEqual(self.agent.command_set_nozzle("fixture-serial", 220, 1, True), SUCCESS)
        self.assertEqual(self.agent.command_set_bed("fixture-serial", 70, False, 2, True), SUCCESS)
        wait_until(lambda: self.agent.diagnostics()["last_error"] is not None)
        self.assertEqual(self.agent.diagnostics()["last_error"]["code"], NOT_AVAILABLE)
        self.assertEqual(self.owner.operations().count("http.lan_control"), 1)

    def test_lost_heater_acknowledgement_keeps_intent_until_target_readback(self):
        self.owner.apply_temperature = False
        self.owner.temperature_error = True
        self.connect()
        self.assertEqual(self.agent.command_set_nozzle("fixture-serial", 220, 1, True), SUCCESS)
        self.assertEqual(self.agent.command_set_bed("fixture-serial", 70, False, 2, True), SUCCESS)
        wait_until(lambda: self.agent.diagnostics()["last_error"] is not None
                   and self.agent.diagnostics()["last_error"]["code"] == NOT_AVAILABLE)
        self.assertEqual(self.owner.operations().count("http.lan_control"), 1)

    def test_actual_host_access_probe_needs_no_gcode_tool_count_or_dummy_upload(self):
        self.agent.config = json.dumps(configured(gcode_tool_count=None))
        params = print_params("/host/resources/check_access_code.txt", project_name="verify_job")
        self.assertEqual(self.agent.start_send_gcode_to_sdcard(params, None, lambda: False, None), SUCCESS)
        self.assertIn("http.lan_detail", self.owner.operations())
        self.assertNotIn("http.lan_upload_gcode", self.owner.operations())
        self.assertNotIn("http.lan_print_gcode", self.owner.operations())

    def test_host_axis_direction_flag_is_preserved(self):
        self.connect()
        self.assertEqual(self.agent.command_axis_control("fixture-serial", "Y", 10, 1, 1500, False, False, 1, True), SUCCESS)
        wait_until(lambda: "http.lan_control" in self.owner.operations())
        arguments = next(args for operation, args in self.owner.calls if operation == "http.lan_control")
        self.assertEqual(arguments["command"]["parameters"]["delta_mm"], -10)

    def test_cloud_record_binding_and_bambu_default_commands_are_explicitly_unsupported(self):
        self.assertEqual(self.agent.send_message("id", "{}", 0, 0), NOT_SUPPORTED)
        self.assertEqual(self.agent.start_print(None, None, None, None), NOT_SUPPORTED)
        self.assertEqual(self.agent.start_local_print_with_record(None, None, None, None), NOT_SUPPORTED)
        self.assertEqual(self.agent.command_auto_leveling("id", 1, True), NOT_SUPPORTED)
        self.assertEqual(self.agent.command_xyz_abs("id", 1, True), NOT_SUPPORTED)
        self.assertEqual(self.agent.request_bind_ticket(), (NOT_SUPPORTED, ""))

    def test_upload_only_never_dispatches_print_start(self):
        source = Path(self.temp.name) / "source.gcode"
        source.write_text("G1 X1\n")
        updates = []
        result = self.agent.start_send_gcode_to_sdcard(print_params(source), lambda *args: updates.append(args), lambda: False, None)
        self.assertEqual(result, SUCCESS)
        self.assertIn("http.lan_upload_gcode", self.owner.operations())
        self.assertNotIn("http.lan_print_gcode", self.owner.operations())
        self.assertEqual(updates[-1], (FINISHED, 100, "0"))
        self.assertFalse(self.agent.diagnostics()["last_job"]["execution_observed"])

    def test_print_splits_upload_and_start_and_keeps_execution_unobserved(self):
        source = Path(self.temp.name) / "source.gcode"
        source.write_text("G1 X1\n")
        self.assertEqual(self.agent.start_local_print(print_params(source), None, lambda: False), SUCCESS)
        calls = self.owner.operations()
        self.assertLess(calls.index("http.lan_upload_gcode"), calls.index("http.lan_print_gcode"))
        upload = next(args["upload"] for operation, args in self.owner.calls if operation == "http.lan_upload_gcode")
        self.assertFalse(upload["options"]["print_now"])
        self.assertEqual(self.agent.diagnostics()["last_job"]["phase"], "start_acknowledged")
        self.assertFalse(self.agent.diagnostics()["last_job"]["execution_observed"])

    def test_failed_start_retains_unknown_remote_outcome(self):
        self.owner.start_error = True
        source = Path(self.temp.name) / "source.gcode"
        source.write_text("G1 X1\n")
        self.assertEqual(self.agent.start_local_print(print_params(source), None, lambda: False), SEND_FAILED)
        self.assertEqual(self.agent.diagnostics()["last_job"]["remote_outcome"], "unknown")
        self.assertEqual(self.owner.operations().count("http.lan_print_gcode"), 1)

    def test_upload_cancellation_waits_for_native_worker_and_never_starts_print(self):
        self.owner.block_upload.set()
        source = Path(self.temp.name) / "source.gcode"
        source.write_text("G1 X1\n")
        result = self.agent.start_local_print(print_params(source), None, self.owner.upload_started.is_set)
        self.assertEqual(result, CANCELLED)
        self.assertNotIn("http.lan_print_gcode", self.owner.operations())
        self.assertEqual(self.agent.diagnostics()["workers"], 0)
        self.assertFalse(any(thread.name == "flashforge-operation" for thread in threading.enumerate()))

    def test_disconnect_cancels_a_print_running_on_the_host_job_thread(self):
        self.owner.block_upload.set()
        source = Path(self.temp.name) / "source.gcode"
        source.write_text("G1 X1\n")
        result = []
        worker = threading.Thread(target=lambda: result.append(self.agent.start_local_print(print_params(source), None, lambda: False)))
        worker.start()
        self.assertTrue(self.owner.upload_started.wait(3))
        self.assertEqual(self.agent.disconnect_printer(), SUCCESS)
        worker.join(3)
        self.assertEqual(result, [CANCELLED])
        self.assertFalse(worker.is_alive())

    def test_camera_mode_tracks_current_session_and_clears_on_disconnect(self):
        self.owner.telemetry["camera_stream_url"] = "https://camera.invalid/live"
        self.connect()
        self.assertEqual(self.agent.get_camera_stream_mode(), "https")
        self.agent.disconnect_printer()
        self.assertEqual(self.agent.get_camera_url(), "")

    def test_explicit_discovery_preserves_the_advertised_endpoint(self):
        config = configured(discovery={"bind_address": "127.0.0.1:0", "targets": ["127.0.0.1:12345"],
                                      "probe_trailing_bytes": [0, 0], "timeout_ms": 100,
                                      "max_devices": 4, "max_datagrams": 8})
        self.agent.config = json.dumps(config)
        self.owner.discovery_devices = [dict(serial_number="discovered", name="Synthetic", ip_address="127.0.0.1", port=8899,
                                             vendor_id=1, product_id=42, connection_mode=0, binding_status=0)]
        announcements = []
        self.agent.set_on_ssdp_msg_fn(announcements.append)
        self.assertTrue(self.agent.start_discovery(True, True))
        wait_until(lambda: announcements)
        self.assertEqual(json.loads(announcements[0])["dev_ip"], "127.0.0.1:8899")

    def test_bind_detect_describes_only_a_configured_or_discovered_lan_endpoint(self):
        self.agent.config = json.dumps(configured(devices=[{
            "serial_number": "known-serial", "host": "127.0.0.1", "port": 8899,
            "name": "Known printer", "model": "Explicit model",
        }]))
        detect = types.SimpleNamespace()
        self.assertEqual(self.agent.bind_detect("127.0.0.1:8899", "", detect), SUCCESS)
        self.assertEqual((detect.dev_id, detect.connect_type, detect.model_id), ("known-serial", "lan", "Explicit model"))
        self.assertEqual(self.agent.bind_detect("127.0.0.1:8999", "", detect), NOT_AVAILABLE)


class PermissionTests(unittest.TestCase):
    def test_denied_native_http_audit_prevents_dispatch(self):
        owner = NativeOwner()
        native = NativeContext(owner.factory)
        native.open_http("http://127.0.0.1:8899", Settings.parse(json.dumps(configured())))
        try:
            with patch("flashforge_orca.native.sys.audit", side_effect=PermissionError("denied")):
                with self.assertRaises(PermissionError):
                    native.run("http.lan_detail", {"serial_number": "fixture", "check_code": "fixture"}, route="/detail")
            self.assertNotIn("http.lan_detail", owner.operations())
        finally:
            native.close()

    def test_native_http_file_and_discovery_events_match_host_argument_positions(self):
        owner = NativeOwner()
        native = NativeContext(owner.factory)
        native.open_http("http://127.0.0.1:8899", Settings.parse(json.dumps(configured())))
        try:
            with patch("flashforge_orca.native.sys.audit") as audit:
                native.run("http.lan_detail", {}, route="/detail", read_path="fixture.gcode")
                native.discover({"bind_address": "127.0.0.1:0", "targets": ["127.0.0.1:12345"]})
            calls = audit.call_args_list
            self.assertEqual(calls[0].args, ("urllib.Request", "http://127.0.0.1:8899/detail", None, {}, "POST"))
            self.assertEqual(calls[1].args[:3], ("open", "fixture.gcode", "r"))
            self.assertEqual(calls[2].args, ("socket.bind", None, ("127.0.0.1", 0)))
            self.assertEqual(calls[3].args, ("socket.sendto", None, ("127.0.0.1", 12345)))
        finally:
            native.close()


class FileTests(unittest.TestCase):
    def test_only_selected_plate_is_extracted_and_owned_temporary_is_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "project.3mf"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("Metadata/plate_1.gcode", "G1 X1\n")
                archive.writestr("Metadata/plate_2.gcode", "G1 X2\n")
                archive.writestr("../not-extracted", "unrelated")
            with prepared_gcode({"filename": str(source), "plate_index": 2}, temporary, 65536, lambda: False) as path:
                self.assertEqual(path.read_text(), "G1 X2\n")
                extracted = path
            self.assertFalse(extracted.exists())
            self.assertTrue(source.exists())

    def test_missing_plate_does_not_silently_print_another_plate(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "project.3mf"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("Metadata/plate_1.gcode", "G1 X1\n")
            with self.assertRaises(AgentError):
                with prepared_gcode({"filename": str(source), "plate_index": 2}, temporary, 65536, lambda: False):
                    self.fail("wrong plate was accepted")

    def test_archive_expansion_limit_is_enforced(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "project.3mf"
            with zipfile.ZipFile(source, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("Metadata/plate_1.gcode", "G" * 10000)
            with self.assertRaises(AgentError) as error:
                with prepared_gcode({"filename": str(source), "plate_index": 1}, temporary, 1000, lambda: False):
                    self.fail("oversized plate accepted")
            self.assertEqual(error.exception.code, FILE_OVER_SIZE)


if __name__ == "__main__":
    unittest.main()
