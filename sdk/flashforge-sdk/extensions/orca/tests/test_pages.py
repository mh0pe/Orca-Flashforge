"""Pages behavior tests with a contract double; native tests are separate."""

import copy
import json
from pathlib import Path
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import types
import unittest
from unittest.mock import patch

from fake_host import Base, FakeNative, HOST, NativeFailure, NativeOwner, TELEMETRY, install

install()
if not hasattr(HOST, "pages"):
    HOST.pages = types.SimpleNamespace(PagesPluginCapabilityBase=Base)

from flashforge_orca.constants import CANCELLED, INVALID_RESULT, NOT_AVAILABLE
from flashforge_orca.pages import FlashforgePages, MAX_MESSAGE_BYTES


PRODUCT = {
    "nozzle_temperature_control": 1, "chamber_temperature_control": 0,
    "bed_temperature_control": 1, "light_control": 1,
    "internal_fan_control": 1, "external_fan_control": 1,
}
FILE = {
    "file_name": "Fixture 灯.gcode", "printing_time": 70, "total_filament_weight_grams": 2.5,
    "uses_material_station": True, "tool_count": 1,
    "tools": [{"tool_id": 7, "slot_id": 8, "material_name": "PLA", "material_color": "#112233",
               "filament_weight_grams": 2.5}],
}
CLOUD_DEVICE = {
    "device_id": "cloud-id", "name": "Fixture", "model": "reported-model", "status": "online",
    "location": "Desk", "serial_number": "fixture-serial", "device_topic": "private-device-topic",
    "image_url": "https://image.invalid/?secret=image-token",
}
VIDEO = {
    "job_id": "video-id", "file_name": "fixture.mp4",
    "video_url": "https://storage.invalid/video.mp4?signature=synthetic-signed-secret",
    "thumbnail_url": "https://storage.invalid/preview?signature=synthetic-thumbnail-secret",
    "reported_resolution": "1920x1080", "resolution": {"width": 1920, "height": 1080},
}


def lan_args():
    return {"host": "127.0.0.1", "port": 8899, "use_ssl": False, "allow_plaintext": True,
            "serial_number": "fixture-serial", "check_code": "synthetic-pairing-secret"}


def login_args():
    return {"auth_origin": "https://auth.invalid", "device_origin": "https://devices.invalid",
            "profile_origin": "https://profile.invalid", "binding_origin": "https://binding.invalid",
            "oauth_client_id": "fixture-oauth", "client_id": "fixture-device-client",
            "app_id": 42, "platform_id": 17, "user_name": "fixture-user",
            "password": "synthetic-password-secret", "allow_plaintext": False}


class PageOwner(NativeOwner):
    def __init__(self):
        super().__init__()
        self.telemetry = copy.deepcopy(TELEMETRY)
        self.telemetry["snapshot"]["device_id"] = "fixture-serial"
        self.telemetry.update(
            has_material_station=True,
            material_station={"declared_slot_count": 1, "slots": [
                {"slot_id": 8, "has_filament": True, "material_name": "PLA", "material_color": "#abcdef"}]},
            independent_material={"material_name": "PLA", "material_color": "#ffffff"},
            print_speed_percent=100, cooling_fan=0.2, cooling_left_fan=0.3, chamber_fan=0.4,
            z_axis_compensation_mm=0.1, clear_fan_status="close",
            camera_stream_url="https://camera.invalid/?password=synthetic-camera-secret",
        )
        self.product = copy.deepcopy(PRODUCT)
        self.files = [copy.deepcopy(FILE)]
        self.devices = [copy.deepcopy(CLOUD_DEVICE)]
        self.videos = [copy.deepcopy(VIDEO)]
        self.token_rejected = False
        self.fail_operation = None
        self.block_operation = None
        self.blocked = threading.Event()
        self.release = threading.Event()
        self.downloads = []

    def factory(self):
        client = PageNative(self)
        self.clients.append(client)
        return client

    def calls_for(self, name):
        with self.lock:
            return [copy.deepcopy(args) for operation, args in self.calls if operation == name]


class PageNative(FakeNative):
    def _handle(self, operation, args):
        if self.closed:
            raise NativeFailure("client_closed")
        if operation == self.owner.block_operation:
            self.owner.blocked.set()
            token = self.tokens[args["operation_id"]]
            while not self.owner.release.wait(0.005):
                if token.is_set() or self.closed:
                    raise NativeFailure("cancelled")
        if operation == self.owner.fail_operation:
            raise NativeFailure("http_error")
        if operation == "http.lan_product_typed":
            return copy.deepcopy(self.owner.product)
        if operation == "http.lan_gcode_list_typed":
            return {"format": "detailed", "files": copy.deepcopy(self.owner.files)}
        if operation == "http.lan_gcode_thumbnail_typed":
            return {"image_data_base64": "iVBORw0KGgo=", "byte_length": 8}
        if operation in {"http.cloud_password_token", "http.cloud_refresh_token"}:
            if self.owner.token_rejected:
                return {"status": 401, "outcome": {"outcome": "rejected", "data": {"error": "invalid", "message": "synthetic-server-secret"}}}
            return {"status": 200, "outcome": {"outcome": "granted", "data": {"access_token": "synthetic-access-secret",
                    "refresh_token": "synthetic-refresh-secret", "expires_in_seconds": 60}}}
        if operation.startswith("codec.build_cloud_"):
            name = operation.removeprefix("codec.build_cloud_").removesuffix("_request")
            method = "delete" if name in {"unbind_device", "time_lapse_delete"} else "post" if name in {"bind_device", "account_relationship"} else "get"
            return {"method": method, "relative_path": "/fixture/" + name,
                    "headers": {"Authorization": "Bearer synthetic-access-secret"}, "body_json": args}
        if operation == "http.cloud_execute":
            name = args["request"]["relative_path"].split("/")[-1]
            return {"status": 200, "body": {"fixture": name}}
        if operation.startswith("codec.decode_cloud_"):
            name = operation.removeprefix("codec.decode_cloud_")
            if name == "device_list_response":
                return {"has_next": True, "devices": copy.deepcopy(self.owner.devices)}
            if name == "time_lapse_list_response":
                return copy.deepcopy(self.owner.videos)
            if name == "gcode_list_response":
                return [{"file": copy.deepcopy(FILE), "thumbnail_url": "https://secret.invalid/?token=secret"}]
            if name == "device_product_detail_response":
                return {"product": copy.deepcopy(PRODUCT), "telemetry": copy.deepcopy(self.owner.telemetry)}
            if name == "creator_profile_response":
                return {"user_id": "user-id", "nickname": "Fixture", "email": "fixture@example.invalid",
                        "head_image_url": "https://image.invalid/?signature=private"}
            if name == "bind_device_response":
                return {"device_id": "bound-id", "serial_number": "new-serial"}
            if name == "account_relationship_response":
                return {"show_user_points": False}
            if name == "service_acknowledgement":
                return {"code": 0}
        if operation == "http.download_signed_file":
            self.owner.downloads.append(copy.deepcopy(args))
            return {"bytes": 3}
        return super()._handle(operation, args)


class RecordingPage(FlashforgePages):
    def __init__(self, owner):
        self.messages = []
        self.received = threading.Condition()
        self.request_id = 0
        super().__init__(client_factory=owner.factory)

    def post_message(self, message):
        with self.received:
            self.messages.append(copy.deepcopy(message))
            self.received.notify_all()

    def send(self, operation, args=None, *, wait=True, request_id=None):
        if request_id is None:
            self.request_id += 1
            request_id = self.request_id
        self.on_message({"v": 1, "session": self._session_id, "id": request_id,
                         "op": operation, "args": args or {}})
        return self.reply(request_id) if wait else request_id

    def reply(self, request_id):
        with self.received:
            if not self.received.wait_for(lambda: any(item["id"] == request_id for item in self.messages), timeout=4):
                raise AssertionError(f"page response {request_id} did not arrive")
            return next(item for item in reversed(self.messages) if item["id"] == request_id)


class PagesTests(unittest.TestCase):
    def setUp(self):
        self.owner = PageOwner()
        self.page = RecordingPage(self.owner)
        self.page.on_load()

    def tearDown(self):
        self.owner.release.set()
        self.page.on_unload()
        self.assertTrue(all(client.closed for client in self.owner.clients))

    def connect(self):
        result = self.page.send("lan.connect", lan_args())
        self.assertTrue(result["ok"], result)
        return result["result"]

    def login(self):
        result = self.page.send("cloud.login", login_args())
        self.assertTrue(result["ok"], result)
        return result["result"]

    def test_page_uses_host_json_bridge_and_self_contained_assets(self):
        html = self.page.get_ui()
        self.assertIn(self.page._session_id, html)
        self.assertNotIn("@@BOOTSTRAP@@", html)
        self.assertIn("window.orca.postMessage", html)
        self.assertIn("window.orca.onMessage", html)
        self.assertIn("connect-src 'none'", html)
        self.assertNotRegex(html, r'<script[^>]+src=')
        self.assertNotIn("innerHTML", html)

    def test_inline_script_has_valid_javascript_syntax(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node is not available; browser execution is a separate qualification")
        script = re.search(r'<script nonce="flashforge-page">(.*?)</script>', self.page.get_ui(), re.S).group(1)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "pages.js"
            path.write_text(script, encoding="utf-8")
            result = subprocess.run([node, "--check", str(path)], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_connect_checks_identity_and_reports_unknown_values_without_secrets(self):
        result = self.connect()
        self.assertTrue(result["connected"])
        self.assertEqual(result["serial_number"], "fixture-serial")
        self.assertNotIn("camera_stream_url", result["telemetry"])
        self.assertNotIn("synthetic-pairing-secret", json.dumps(self.page.messages))
        self.assertNotIn("synthetic-camera-secret", json.dumps(self.page.messages))
        self.assertEqual(len(self.owner.calls_for("http.lan_detail")), 1)
        self.assertEqual(len(self.owner.calls_for("http.lan_product_typed")), 1)

    def test_identity_mismatch_closes_connection(self):
        self.owner.telemetry["snapshot"]["device_id"] = "different-printer"
        result = self.page.send("lan.connect", lan_args())
        self.assertFalse(result["ok"])
        self.assertIsNone(self.page._lan)
        self.assertTrue(all(client.closed for client in self.owner.clients))

    def test_plaintext_requires_explicit_configuration(self):
        args = lan_args()
        args["allow_plaintext"] = False
        result = self.page.send("lan.connect", args)
        self.assertFalse(result["ok"])
        self.assertEqual(self.owner.calls_for("http.lan_detail"), [])

    def test_duplicate_request_id_never_replays_a_mutation(self):
        self.connect()
        response = self.page.send("lan.light", {"status": "open"})
        self.assertTrue(response["ok"])
        self.page.send("lan.light", {"status": "open"}, request_id=response["id"])
        self.assertEqual(len(self.owner.calls_for("http.lan_control")), 1)
        self.assertFalse(self.page.messages[-1]["ok"])

    def test_raw_operations_and_oversized_messages_are_refused(self):
        self.assertFalse(self.page.send("http.post_json", {"route": "/arbitrary"})["ok"])
        result = self.page.send("state", {"value": "x" * MAX_MESSAGE_BYTES})
        self.assertFalse(result["ok"])
        self.assertEqual(self.owner.calls, [])

    def test_file_browser_uses_reported_tool_and_slot_ids(self):
        self.connect()
        self.assertTrue(self.page.send("lan.files")["ok"])
        result = self.page.send("lan.start_file", {
            "file_name": FILE["file_name"], "tool_count": 1, "use_material_station": True,
            "slot_mappings": [{"tool_id": 7, "slot_id": 8}], "leveling": False,
            "flow_calibration": False, "first_layer_inspection": False, "time_lapse_video": True,
        })
        self.assertTrue(result["ok"], result)
        self.assertFalse(result["result"]["execution_observed"])
        job = self.owner.calls_for("http.lan_print_gcode")[0]["job"]
        self.assertEqual(job["material_mappings"], [{"tool_id": 7, "slot_id": 8, "material_name": "PLA",
                                                    "tool_material_color": "#112233", "slot_material_color": "#abcdef"}])

    def test_unknown_file_and_incomplete_station_mapping_do_not_start(self):
        self.connect()
        self.page.send("lan.files")
        base = {"file_name": "not-listed.gcode", "tool_count": 1, "use_material_station": True,
                "slot_mappings": [], "leveling": False, "flow_calibration": False,
                "first_layer_inspection": False, "time_lapse_video": False}
        self.assertFalse(self.page.send("lan.start_file", base)["ok"])
        base["file_name"] = FILE["file_name"]
        self.assertFalse(self.page.send("lan.start_file", base)["ok"])
        self.assertEqual(self.owner.calls_for("http.lan_print_gcode"), [])

    def test_material_editor_uses_typed_commands_and_validates_reported_slot(self):
        self.connect()
        self.assertFalse(self.page.send("lan.material.load", {"slot_id": 0})["ok"])
        result = self.page.send("lan.material.configure", {"slot_id": 8, "material_name": "PETG", "material_color": "#123456"})
        self.assertTrue(result["ok"])
        command = self.owner.calls_for("http.lan_control")[0]["command"]
        self.assertEqual(command, {"kind": "configure_material_station",
                                  "parameters": {"slot_id": 8, "material_name": "PETG", "material_color": "#123456"}})

    def test_unknown_product_capability_does_not_enable_a_control(self):
        self.owner.product["light_control"] = 2
        self.connect()
        self.assertFalse(self.page.send("lan.light", {"status": "open"})["ok"])
        self.assertEqual(self.owner.calls_for("http.lan_control"), [])

    def test_lost_heater_acknowledgement_blocks_stale_cross_heater_payload(self):
        self.connect()
        self.owner.fail_operation = "http.lan_control"
        response = self.page.send("lan.temperature", {"heater": "right_nozzle", "value": 220})
        self.assertFalse(response["ok"])
        self.assertEqual(response["error"]["remote_outcome"], "unknown")
        self.owner.fail_operation = None
        response = self.page.send("lan.temperature", {"heater": "platform", "value": 70})
        self.assertFalse(response["ok"])
        self.assertEqual(len(self.owner.calls_for("http.lan_control")), 1)
        self.owner.telemetry["snapshot"]["right_target_temperature"] = 220
        self.owner.telemetry["nozzles"]["target_temperatures"] = [220]
        self.assertTrue(self.page.send("lan.temperature", {"heater": "platform", "value": 70})["ok"])
        self.assertEqual(self.owner.calls_for("http.lan_control")[-1]["command"]["parameters"]["right_nozzle"], 220)

    def test_adjustments_preserve_every_other_reported_field(self):
        self.connect()
        result = self.page.send("lan.adjust", {"field": "speed_percent", "value": 125})
        self.assertTrue(result["ok"])
        command = self.owner.calls_for("http.lan_control")[-1]["command"]
        self.assertEqual(command["parameters"], {"z_axis_compensation_mm": 0.1, "speed_percent": 125,
                         "cooling_fan_percent": 20, "cooling_left_fan_percent": 30, "chamber_fan_percent": 40})
        self.assertFalse(self.page.send("lan.adjust", {"field": "chamber_fan_percent", "value": 80})["ok"])

    def test_cancel_reports_unknown_active_mutation_and_does_not_replay(self):
        self.connect()
        self.owner.block_operation = "http.lan_control"
        active = self.page.send("lan.light", {"status": "open"}, wait=False)
        self.assertTrue(self.owner.blocked.wait(3))
        queued = self.page.send("lan.light", {"status": "close"}, wait=False)
        self.assertTrue(self.page.send("cancel")["ok"])
        self.assertEqual(self.page.reply(active)["error"]["remote_outcome"], "unknown")
        self.assertEqual(self.page.reply(queued)["error"]["remote_outcome"], "not_sent")
        self.assertEqual(len(self.owner.calls_for("http.lan_control")), 1)

    def test_queue_has_a_finite_admission_limit(self):
        self.connect()
        self.owner.block_operation = "http.lan_detail"
        self.page.send("lan.refresh", wait=False)
        self.assertTrue(self.owner.blocked.wait(3))
        for _ in range(32):
            self.page.send("state", wait=False)
        rejected = self.page.send("state")
        self.assertFalse(rejected["ok"])
        self.assertEqual(rejected["error"]["code"], NOT_AVAILABLE)
        self.page.send("cancel")

    def test_cancellation_closes_dequeue_before_active_admission_gap(self):
        popped, release = threading.Event(), threading.Event()
        class GapQueue(queue.Queue):
            def get(self, block=True, timeout=None):
                item = super().get(block, timeout)
                if block:
                    popped.set()
                    if not release.wait(3):
                        raise AssertionError("fixture did not release dequeue")
                return item
        self.page._queue = GapQueue(maxsize=32)
        request_id = self.page.send("lan.connect", lan_args(), wait=False)
        self.assertTrue(popped.wait(3))
        self.page.send("cancel")
        release.set()
        response = self.page.reply(request_id)
        self.assertEqual(response["error"]["code"], CANCELLED)
        self.assertEqual(self.owner.calls, [])

    def test_unload_cancels_and_joins_without_late_page_callbacks(self):
        self.connect()
        self.owner.block_operation = "http.lan_detail"
        self.page.send("lan.refresh", wait=False)
        self.assertTrue(self.owner.blocked.wait(3))
        count = len(self.page.messages)
        self.page.on_unload()
        self.assertFalse(self.page._worker.is_alive())
        self.assertEqual(len(self.page.messages), count)

    def test_cloud_login_keeps_credentials_and_tokens_out_of_page_messages(self):
        result = self.login()
        self.assertTrue(result["authenticated"])
        encoded = json.dumps(self.page.messages)
        for secret in ("synthetic-password-secret", "synthetic-access-secret", "synthetic-refresh-secret"):
            self.assertNotIn(secret, encoded)
        self.page.send("cloud.logout")
        self.assertIsNone(self.page._cloud)

    def test_cloud_devices_use_one_explicit_page_and_hide_transport_metadata(self):
        self.login()
        result = self.page.send("cloud.devices", {"page": 4})["result"]
        request = self.owner.calls_for("codec.build_cloud_device_list_request")[0]
        self.assertEqual(request["query"], {"current_page": 4, "app_id": 42, "platform_id": 17})
        self.assertEqual(len(self.owner.calls_for("http.cloud_execute")), 1)
        self.assertNotIn("device_topic", result["devices"][0])
        self.assertNotIn("image_url", result["devices"][0])

    def test_cloud_actions_require_current_reported_device_identity(self):
        self.login()
        self.assertFalse(self.page.send("cloud.unbind", {"device_id": "not-listed"})["ok"])
        self.assertEqual(self.owner.calls_for("codec.build_cloud_unbind_device_request"), [])

    def test_binding_uses_explicit_binding_origin(self):
        self.login()
        with patch("flashforge_orca.pages.sys.audit") as audit:
            result = self.page.send("cloud.bind", {"serial_number": "new-serial", "product_id": 42, "name": "New"})
        self.assertTrue(result["ok"])
        destinations = [call.args[1] for call in audit.call_args_list if call.args[0] == "urllib.Request"]
        self.assertEqual(destinations, ["https://binding.invalid:443/fixture/bind_device"])

    def test_video_selection_download_audits_new_origin_and_explicit_write(self):
        self.login()
        self.page.send("cloud.devices", {"page": 1})
        result = self.page.send("cloud.videos", {"device_id": "cloud-id"})["result"]
        self.assertNotIn("video_url", result["videos"][0])
        with tempfile.TemporaryDirectory() as temporary:
            destination = str(Path(temporary) / "new.mp4")
            with patch("flashforge_orca.pages.sys.audit") as audit:
                result = self.page.send("cloud.video_download", {"job_id": "video-id", "destination": destination})
        self.assertTrue(result["ok"])
        network = [call.args[1] for call in audit.call_args_list if call.args[0] == "urllib.Request"]
        writes = [call.args for call in audit.call_args_list if call.args[0] == "open"]
        self.assertEqual(network, ["https://storage.invalid:443/video.mp4"])
        self.assertTrue(any(call[1] == destination and call[2] == "w" for call in writes))
        self.assertNotIn("synthetic-signed-secret", json.dumps(self.page.messages))
        self.assertEqual(self.owner.calls_for("http.set_bearer"), [])
        self.assertEqual(self.owner.downloads[0]["max_bytes"], 1024 * 1024 * 1024)

    def test_video_deletion_uses_only_selected_reported_job_id(self):
        self.login()
        self.page.send("cloud.devices", {"page": 1})
        self.page.send("cloud.videos", {"device_id": "cloud-id"})
        self.assertFalse(self.page.send("cloud.video_delete", {"job_id": "not-listed"})["ok"])
        self.assertTrue(self.page.send("cloud.video_delete", {"job_id": "video-id"})["ok"])
        request = self.owner.calls_for("codec.build_cloud_time_lapse_delete_request")[0]
        self.assertEqual(request["job_ids"], ["video-id"])
        self.assertNotIn("video-id", self.page._videos)

    def test_refresh_rejection_clears_local_session_without_echoing_server_error(self):
        self.login()
        self.owner.token_rejected = True
        self.assertFalse(self.page.send("cloud.refresh")["ok"])
        self.assertIsNone(self.page._cloud)
        self.assertNotIn("synthetic-server-secret", json.dumps(self.page.messages))


if __name__ == "__main__":
    unittest.main()
