"""Installed Pages wheel and actual Rust I/O against bounded loopback fixtures.

The Orca capability base is a contract double here. The real embedded loader is
qualified independently by the C++ fixture. No provider or printer is contacted.
"""

import argparse
import copy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit

from fake_host import HOST, install
install()

import flashforge_sdk_native
import flashforge_orca
from flashforge_orca import pages, pages_ui
from flashforge_orca.pages import FlashforgePages
from flashforge_orca.config import DEFAULT_CONFIG
from flashforge_orca.constants import CANCELLED


FILE_NAME = "Fixture 灯.gcode"
DETAIL = {
    "name": "Loopback printer", "status": "ready", "printProgress": 0.5,
    "printDuration": 7200, "estimatedTime": 121, "rightTemp": 210,
    "rightTargetTemp": 210, "leftTargetTemp": 0, "platTemp": 55,
    "platTargetTemp": 60, "chamberTargetTemp": 0, "remainingDiskSpace": 2,
    "nozzleCnt": 1, "nozzleTemps": [210], "nozzleTargetTemps": [210],
    "moveCtrl": 1, "hasMatlStation": True,
    "matlStationInfo": {"slotCnt": 1, "slotInfos": [{
        "slotId": 8, "hasFilament": True, "materialName": "PLA", "materialColor": "#abcdef"}]},
    "indepMatlInfo": {"materialName": "PLA", "materialColor": "#ffffff"},
    "cameraStreamUrl": "https://camera.invalid/?token=synthetic-camera-secret",
    "printFileThumbUrl": "https://image.invalid/?token=synthetic-image-secret",
}
PRODUCT = {
    "nozzleTempCtrlState": 1, "chamberTempCtrlState": 0,
    "platformTempCtrlState": 1, "lightCtrlState": 1,
    "internalFanCtrlState": 1, "externalFanCtrlState": 1,
}
FILE_DETAIL = {
    "gcodeFileName": FILE_NAME, "printingTime": 70, "totalFilamentWeight": 2.5,
    "useMatlStation": True, "gcodeToolCnt": 1,
    "gcodeToolDatas": [{"toolId": 7, "slotId": 8, "materialName": "PLA",
                        "materialColor": "#112233", "filamentWeight": 2.5}],
}
DEVICE_ROOT = "/api/v2/external/truck/device"
VIDEO_BYTES = b"synthetic timelapse payload\n"


class ServiceFixture:
    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []
        self.fail_path = None
        self.block_path = None
        self.started = threading.Event()
        self.release = threading.Event()
        self.video_origin = None
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def handle_request(self):
                length = int(self.headers.get("Content-Length", "0"))
                if length > 1024 * 1024:
                    self.send_error(413)
                    return
                raw = self.rfile.read(length)
                body = json.loads(raw) if raw else None
                split = urlsplit(self.path)
                entry = {"method": self.command, "path": split.path,
                         "query": parse_qs(split.query), "body": body,
                         "headers": {key.lower(): value for key, value in self.headers.items()}}
                with owner.lock:
                    owner.requests.append(entry)
                value, status = owner.response(split.path)
                encoded = value if isinstance(value, bytes) else json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/octet-stream" if isinstance(value, bytes) else "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    if split.path == owner.block_path:
                        self.wfile.write(encoded[:1])
                        self.wfile.flush()
                        owner.started.set()
                        owner.release.wait(5)
                        encoded = encoded[1:]
                    self.wfile.write(encoded)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            do_GET = handle_request
            do_POST = handle_request
            do_DELETE = handle_request

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.02}, daemon=True)

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def response(self, path):
        if path == self.fail_path:
            return {"code": 37, "message": "synthetic-remote-error-secret"}, 200
        if path == "/detail":
            return {"code": 0, "detail": copy.deepcopy(DETAIL)}, 200
        if path == "/product":
            return {"code": 0, "product": PRODUCT}, 200
        if path == "/gcodeList":
            return {"code": 0, "gcodeListDetail": [FILE_DETAIL]}, 200
        if path == "/gcodeThumb":
            return {"code": 0, "imageData": "iVBORw0KGgo="}, 200
        if path in {"/control", "/printGcode", DEVICE_ROOT + "/delete",
                    DEVICE_ROOT + "/batch/delay_video"}:
            return {"code": 0}, 200
        if path == "/oauth/token":
            return {"access_token": "synthetic-access-secret",
                    "refresh_token": "synthetic-refresh-secret", "expires_in": 60}, 200
        if path == "/api/v3/creator/self/profile":
            return {"id": "fixture-user-id", "nickname": "Fixture",
                    "email": "fixture@example.invalid",
                    "headImg": "https://image.invalid/?signature=synthetic-profile-secret"}, 200
        if path == DEVICE_ROOT + "/list":
            return {"code": 0, "data": {"next": True, "detail": [{
                "deviceID": "cloud-id", "name": "Fixture", "model": "reported-model",
                "image": "https://image.invalid/?signature=synthetic-device-secret",
                "status": "online", "location": "Desk", "sn": "fixture-serial",
                "gTopic": "private-fixture-topic"}]}}, 200
        if path == DEVICE_ROOT + "/details":
            return {"code": 0, "data": {
                "pid": "002a", "product": {
                    "nozzle_temperature": 1, "calibration_temperature": 0,
                    "platform_temperature": 1, "light_ctl": 1, "circulate": 1},
                "detail": {"name": "Fixture", "status": "ready",
                           "hlsStream": "https://camera.invalid/?signature=synthetic-cloud-camera",
                           "thumbnailPath": "https://image.invalid/?signature=synthetic-cloud-thumbnail"}}}, 200
        if path == DEVICE_ROOT + "/local_files":
            return {"code": 0, "data": [{
                "file_name": FILE_NAME, "file_obj": {"url": "https://image.invalid/?signature=synthetic-file-secret"},
                "file_detail": {"printingTime": 70, "gcodeToolCnt": 1}}]}, 200
        if path == DEVICE_ROOT + "/delay_video/list":
            return {"code": 0, "data": {"videos": [{
                "jobID": "video-id", "filename": "fixture.mp4", "resolution": "1920x1080",
                "videoUrl": (self.video_origin or self.origin) + "/video?signature=synthetic-signed-secret",
                "thumbnail": "https://image.invalid/?signature=synthetic-video-thumbnail"}]}}, 200
        if path == DEVICE_ROOT + "/create":
            return {"code": 0, "data": {"id": "bound-id", "sn": "new-serial"}}, 200
        if path == "/api/v2/external/shop-center/apps/user_relation":
            return {"code": 0, "data": {"rewards_3d": False}}, 200
        if path == "/video":
            return VIDEO_BYTES, 200
        return {"fixture_error": "unexpected route"}, 404

    def matching(self, path):
        with self.lock:
            return copy.deepcopy([entry for entry in self.requests if entry["path"] == path])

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


class RecordingPage(FlashforgePages):
    def __init__(self):
        super().__init__()
        self.condition = threading.Condition()
        self.responses = []
        self.sequence = 0

    def post_message(self, message):
        with self.condition:
            self.responses.append(copy.deepcopy(message))
            self.condition.notify_all()

    def send(self, operation, arguments=None, *, wait=True, request_id=None):
        if request_id is None:
            self.sequence += 1
            request_id = self.sequence
        self.on_message({"v": 1, "session": self._session_id, "id": request_id,
                         "op": operation, "args": arguments or {}})
        return self.reply(request_id) if wait else request_id

    def reply(self, request_id):
        with self.condition:
            if not self.condition.wait_for(
                    lambda: any(item["id"] == request_id for item in self.responses), timeout=5):
                raise AssertionError("bounded Pages reply did not arrive")
            return next(item for item in self.responses if item["id"] == request_id)


class NativePagesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        HOST.storage = self.temporary.name
        self.page = RecordingPage()
        self.page.config = json.dumps(dict(DEFAULT_CONFIG, request_timeout_ms=3000))
        self.page.on_load()

    def tearDown(self):
        self.page.on_unload()
        self.temporary.cleanup()

    def result(self, operation, arguments=None):
        response = self.page.send(operation, arguments)
        self.assertTrue(response["ok"], response)
        return response["result"]

    def connect(self, service):
        return self.result("lan.connect", {
            "host": "127.0.0.1", "port": service.server.server_port, "use_ssl": False,
            "allow_plaintext": True, "serial_number": "fixture-serial",
            "check_code": "synthetic-pairing-secret"})

    def login(self, auth, device, profile=None, binding=None):
        return self.result("cloud.login", {
            "auth_origin": auth.origin, "device_origin": device.origin,
            "profile_origin": (profile or device).origin,
            "binding_origin": (binding or device).origin,
            "oauth_client_id": "fixture-oauth", "client_id": "fixture-device-client",
            "app_id": 42, "platform_id": 17, "user_name": "fixture-user",
            "password": "synthetic-password-secret", "allow_plaintext": True})

    def list_video(self, auth, device, storage):
        device.video_origin = storage.origin
        self.login(auth, device)
        self.result("cloud.devices", {"page": 1})
        return self.result("cloud.videos", {"device_id": "cloud-id"})

    def test_installed_native_module_has_all_pages_bridge_methods(self):
        client = flashforge_sdk_native.Client()
        try:
            info = json.loads(client.dispatch(json.dumps({
                "api_version": 1, "operation": "sdk.info", "args": {}})))["result"]
            self.assertTrue(info["network_enabled"])
            required = {
                "http.cloud_password_token", "http.cloud_refresh_token", "http.cloud_execute",
                "http.lan_product_typed", "http.lan_gcode_list_typed", "http.download_signed_file",
                "codec.build_cloud_time_lapse_list_request", "codec.decode_cloud_time_lapse_list_response",
                "codec.build_cloud_bind_device_request", "codec.decode_cloud_gcode_list_response",
            }
            self.assertEqual(required - set(info["operations"]), set())
        finally:
            client.close()

    def test_native_file_and_material_workflow_preserves_wire_tool_and_slot_ids(self):
        with ServiceFixture() as service:
            status = self.connect(service)
            self.assertEqual(status["telemetry"]["snapshot"]["print_progress"], 0.5)
            self.assertNotIn("camera_stream_url", status["telemetry"])
            self.assertNotIn("print_file_thumbnail_url", status["telemetry"])
            files = self.result("lan.files")["files"]
            self.assertEqual(files[0]["tools"][0]["tool_id"], 7)
            self.assertEqual(self.result("lan.thumbnail", {"file_name": FILE_NAME})["byte_length"], 8)
            self.result("lan.material.configure", {
                "slot_id": 8, "material_name": "PLA", "material_color": "#abcdef"})
            self.assertEqual(service.matching("/control")[0]["body"]["payload"],
                             {"cmd": "msConfig_cmd", "args": {"slot": 8, "mt": "PLA", "rgb": "#abcdef"}})
            result = self.result("lan.start_file", {
                "file_name": FILE_NAME, "tool_count": 1, "use_material_station": True,
                "slot_mappings": [{"tool_id": 7, "slot_id": 8}], "leveling": False,
                "flow_calibration": False, "first_layer_inspection": False, "time_lapse_video": True})
            self.assertTrue(result["acknowledged"])
            self.assertFalse(result["execution_observed"])
            body = service.matching("/printGcode")[0]["body"]
            self.assertEqual(body["materialMappings"], [{
                "toolId": 7, "slotId": 8, "materialName": "PLA",
                "toolMaterialColor": "#112233", "slotMaterialColor": "#abcdef"}])
            self.assertEqual(body["fileName"], FILE_NAME)
            self.assertNotIn("synthetic-pairing-secret", json.dumps(self.page.responses))
            self.result("lan.disconnect")

    def test_native_mutation_cancellation_has_unknown_outcome_and_no_replay(self):
        with ServiceFixture() as service:
            self.connect(service)
            service.block_path = "/control"
            active = self.page.send("lan.light", {"status": "open"}, wait=False)
            self.assertTrue(service.started.wait(3))
            queued = self.page.send("lan.light", {"status": "close"}, wait=False)
            self.result("cancel")
            response = self.page.reply(active)
            self.assertEqual(response["error"]["code"], CANCELLED)
            self.assertEqual(response["error"]["remote_outcome"], "unknown")
            self.assertEqual(self.page.reply(queued)["error"]["remote_outcome"], "not_sent")
            self.assertEqual(len(service.matching("/control")), 1)
            self.assertEqual(service.matching("/control")[0]["body"]["payload"]["args"]["status"], "open")

    def test_native_business_failure_is_not_reported_as_acknowledged(self):
        with ServiceFixture() as service:
            self.connect(service)
            service.fail_path = "/control"
            response = self.page.send("lan.light", {"status": "open"})
            self.assertFalse(response["ok"])
            self.assertNotIn("synthetic-remote-error-secret", json.dumps(response))
            self.assertEqual(len(service.matching("/control")), 1)

    def test_native_cloud_services_use_separate_origins_and_bounded_pages(self):
        with ServiceFixture() as auth, ServiceFixture() as device, ServiceFixture() as profile, ServiceFixture() as binding:
            self.assertTrue(self.login(auth, device, profile, binding)["authenticated"])
            token = auth.matching("/oauth/token")[0]
            self.assertEqual(token["method"], "POST")
            self.assertEqual(token["query"]["password"], ["synthetic-password-secret"])
            self.assertNotIn("token", token["headers"])
            self.result("cloud.refresh")
            self.assertEqual(auth.matching("/oauth/token")[1]["query"]["refresh_token"], ["synthetic-refresh-secret"])
            self.assertEqual(self.result("cloud.profile")["nickname"], "Fixture")
            self.assertEqual(profile.matching("/api/v3/creator/self/profile")[0]["headers"]["authorization"],
                             "Bearer synthetic-access-secret")
            devices = self.result("cloud.devices", {"page": 4})
            self.assertTrue(devices["has_next"])
            listing = device.matching(DEVICE_ROOT + "/list")
            self.assertEqual(len(listing), 1)
            self.assertEqual(listing[0]["query"], {"currentPage": ["4"], "pageSize": ["100"],
                                                 "appId": ["42"], "platform": ["17"]})
            self.assertEqual(listing[0]["headers"]["token"], "synthetic-access-secret")
            detail = self.result("cloud.detail", {"device_id": "cloud-id"})
            self.assertNotIn("camera_stream_url", detail["telemetry"])
            self.assertEqual(self.result("cloud.files", {"device_id": "cloud-id"})["files"][0]["file_name"], FILE_NAME)
            self.assertFalse(self.result("cloud.relationship", {"email": "fixture@example.invalid"})["show_user_points"])
            self.assertEqual(self.result("cloud.bind", {"serial_number": "new-serial", "product_id": 42,
                                                       "name": "New"})["device_id"], "bound-id")
            self.assertEqual(binding.matching(DEVICE_ROOT + "/create")[0]["body"],
                             {"sn": "new-serial", "pid": "002a", "name": "New", "modelName": ""})
            self.result("cloud.unbind", {"device_id": "cloud-id"})
            self.assertEqual(device.matching(DEVICE_ROOT + "/delete")[0]["body"], {"id": "cloud-id"})
            self.assertEqual(device.matching(DEVICE_ROOT + "/delete")[0]["method"], "DELETE")
            self.assertFalse(self.result("cloud.logout")["authenticated"])
            public = json.dumps(self.page.responses)
            for secret in ("synthetic-password-secret", "synthetic-access-secret", "synthetic-refresh-secret",
                           "synthetic-device-secret", "synthetic-cloud-camera", "synthetic-cloud-thumbnail",
                           "synthetic-profile-secret", "synthetic-file-secret", "private-fixture-topic"):
                self.assertNotIn(secret, public)

    def test_native_video_download_has_no_account_headers_and_preserves_existing_files(self):
        with ServiceFixture() as auth, ServiceFixture() as device, ServiceFixture() as storage:
            videos = self.list_video(auth, device, storage)
            self.assertEqual(videos["videos"][0]["resolution"], {"width": 1920, "height": 1080})
            destination = Path(self.temporary.name) / "new.mp4"
            result = self.result("cloud.video_download", {"job_id": "video-id", "destination": str(destination)})
            self.assertEqual(result["bytes"], len(VIDEO_BYTES))
            self.assertEqual(destination.read_bytes(), VIDEO_BYTES)
            download = storage.matching("/video")[0]
            for header in ("authorization", "token", "clientid", "client_id"):
                self.assertNotIn(header, download["headers"])
            self.assertEqual(download["query"], {"signature": ["synthetic-signed-secret"]})
            self.assertFalse(self.page.send("cloud.video_download", {
                "job_id": "video-id", "destination": str(destination)})["ok"])
            self.assertEqual(destination.read_bytes(), VIDEO_BYTES)
            self.result("cloud.video_delete", {"job_id": "video-id"})
            delete = device.matching(DEVICE_ROOT + "/batch/delay_video")[0]
            self.assertEqual(delete["method"], "DELETE")
            self.assertEqual(delete["body"], {"ids": ["video-id"]})
            self.assertNotIn("synthetic-signed-secret", json.dumps(self.page.responses))

    def test_native_video_download_cancellation_removes_partial_output(self):
        with ServiceFixture() as auth, ServiceFixture() as device, ServiceFixture() as storage:
            self.list_video(auth, device, storage)
            storage.block_path = "/video"
            destination = Path(self.temporary.name) / "cancelled.mp4"
            active = self.page.send("cloud.video_download", {"job_id": "video-id",
                                                           "destination": str(destination)}, wait=False)
            self.assertTrue(storage.started.wait(3))
            self.result("cancel")
            self.assertEqual(self.page.reply(active)["error"]["code"], CANCELLED)
            self.assertFalse(destination.exists())
            self.assertEqual(list(Path(self.temporary.name).iterdir()), [])
            self.assertEqual(len(storage.matching("/video")), 1)

    def test_real_write_audit_denial_prevents_native_download(self):
        gate = {"deny": False, "path": ""}

        def audit(event, arguments):
            if (gate["deny"] and event == "open" and arguments[0] == gate["path"]
                    and len(arguments) > 1 and arguments[1] == "w"):
                raise PermissionError("synthetic denied download destination")

        sys.addaudithook(audit)
        try:
            with ServiceFixture() as auth, ServiceFixture() as device, ServiceFixture() as storage:
                self.list_video(auth, device, storage)
                destination = Path(self.temporary.name) / "denied.mp4"
                gate.update(deny=True, path=str(destination))
                response = self.page.send("cloud.video_download", {"job_id": "video-id",
                                                                   "destination": str(destination)})
                self.assertFalse(response["ok"])
                self.assertFalse(destination.exists())
                self.assertEqual(storage.matching("/video"), [])
        finally:
            gate["deny"] = False

    def test_native_unload_cancels_worker_without_late_callbacks_or_session_cache(self):
        with ServiceFixture() as service:
            self.connect(service)
            self.result("lan.files")
            service.block_path = "/detail"
            self.page.send("lan.refresh", wait=False)
            self.assertTrue(service.started.wait(3))
            count = len(self.page.responses)
            self.page.on_unload()
            self.assertFalse(self.page._worker.is_alive())
            self.assertEqual(len(self.page.responses), count)
            self.assertEqual(self.page._files, {})
            self.assertEqual(self.page._telemetry, {})
            self.assertIsNone(self.page._lan)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path)
    args, remaining = parser.parse_known_args()
    program = unittest.main(argv=[sys.argv[0], *remaining], exit=False, verbosity=2)
    result = program.result
    receipt = {"schema_version": 1, "suite": "installed_native_pages_loopback",
               "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
               "python_version": sys.version, "adapter_module": flashforge_orca.__file__,
               "native_package": flashforge_sdk_native.__file__,
               "actual_orca_loader": False, "physical_printer": False, "vendor_backend": False}
    receipt["source_hashes"] = {
        "pages.py": hashlib.sha256(Path(pages.__file__).read_bytes()).hexdigest(),
        "pages_ui.py": hashlib.sha256(Path(pages_ui.__file__).read_bytes()).hexdigest(),
        "fixture": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    native_libraries = list(Path(flashforge_sdk_native.__file__).parent.glob("*.so"))
    native_libraries += list(Path(flashforge_sdk_native.__file__).parent.glob("*.pyd"))
    receipt["native_libraries"] = [
        {"file_name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for path in sorted(native_libraries)
    ]
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))
    raise SystemExit(0 if result.wasSuccessful() else 1)
