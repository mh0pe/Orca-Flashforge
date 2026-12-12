"""Installed Pages cloud/fleet workflows with real Rust HTTP and MQTT I/O."""

import argparse
import copy
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit

from fake_host import HOST, install
install()
import flashforge_sdk_native
import flashforge_orca
from flashforge_orca import pages, pages_cloud, pages_ui
from flashforge_orca.config import DEFAULT_CONFIG
from pages_native_smoke import RecordingPage, FILE_NAME, DEVICE_ROOT


class CloudHttpFixture:
    def __init__(self):
        self.condition = threading.Condition()
        self.requests = []
        self.blocked = set()
        self.released = set()
        self.rejected = set()
        self.closing = False
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def handle_request(self):
                length = int(self.headers.get("Content-Length", "0"))
                if length > 65536:
                    self.send_error(413)
                    return
                raw = self.rfile.read(length)
                split = urlsplit(self.path)
                entry = {"method": self.command, "path": split.path,
                         "query": parse_qs(split.query), "body": json.loads(raw) if raw else None}
                with owner.condition:
                    owner.requests.append(entry)
                    owner.condition.notify_all()
                value = owner.response(entry)
                encoded = json.dumps(value).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    if entry["path"] == DEVICE_ROOT + "/localJob":
                        device = entry["body"]["deviceID"]
                        if device in owner.blocked:
                            self.wfile.write(encoded[:1])
                            self.wfile.flush()
                            with owner.condition:
                                owner.condition.wait_for(
                                    lambda: device in owner.released or owner.closing, 5)
                            encoded = encoded[1:]
                    self.wfile.write(encoded)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            do_GET = handle_request
            do_POST = handle_request

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.02}, daemon=True)

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def response(self, entry):
        path = entry["path"]
        if path == "/oauth/token":
            return {"access_token": "synthetic-access-secret", "refresh_token": "synthetic-refresh-secret",
                    "expires_in": 60}
        if path == DEVICE_ROOT + "/list":
            return {"code": 0, "data": {"next": False, "detail": [{
                "deviceID": device, "name": device, "model": "fixture-model", "image": "",
                "status": "online", "location": "", "sn": "serial-" + device, "gTopic": "device/" + device}
                for device in ("one", "two", "three")]}}
        if path == DEVICE_ROOT + "/local_files":
            return {"code": 0, "data": [{
                "file_name": FILE_NAME, "file_obj": {"url": "https://image.invalid/?signature=private"},
                "file_detail": {"gcodeToolCnt": 1, "useMatlStation": False}}]}
        if path == DEVICE_ROOT + "/details":
            return {"code": 0, "data": {"pid": "002a", "product": {
                "nozzle_temperature": 1, "calibration_temperature": 0, "platform_temperature": 1,
                "light_ctl": 1, "circulate": 1},
                "detail": {"deviceID": entry["query"]["id"][0], "status": "ready"}}}
        if path == DEVICE_ROOT + "/localJob":
            device = entry["body"]["deviceID"]
            if device in self.rejected:
                return {"code": 37}
            return {"code": 0, "data": {"jobID": "job-" + device,
                                        "thumbPath": "https://image.invalid/?signature=private-job"}}
        if path == DEVICE_ROOT + "/mqtt/config":
            return {"code": 0, "data": {"server": "127.0.0.1",
                "username": "synthetic-broker-user", "password": "synthetic-broker-secret",
                "uTopic": "user/session", "commonTopics": ["common/+"]}}
        return {"code": 999}

    def jobs(self):
        with self.condition:
            return copy.deepcopy([entry["body"] for entry in self.requests
                                  if entry["path"] == DEVICE_ROOT + "/localJob"])

    def wait_jobs(self, count):
        with self.condition:
            if not self.condition.wait_for(lambda: len(self.jobs()) >= count, 3):
                raise AssertionError("fleet requests did not reach the HTTP fixture")

    def release(self, device):
        with self.condition:
            self.released.add(device)
            self.condition.notify_all()

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        with self.condition:
            self.closing = True
            self.condition.notify_all()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        if self.thread.is_alive():
            raise AssertionError("HTTP fixture did not stop")


def mqtt_string(value):
    encoded = value.encode()
    return len(encoded).to_bytes(2, "big") + encoded


def mqtt_packet(header, body):
    length, remaining = len(body), bytearray()
    while True:
        value = length % 128
        length //= 128
        remaining.append(value | (128 if length else 0))
        if not length:
            break
    return bytes([header]) + remaining + body


class BrokerFixture:
    def __init__(self):
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(2)
        self.server.settimeout(3)
        self.condition = threading.Condition()
        self.write_lock = threading.Lock()
        self.peer = None
        self.stop = threading.Event()
        self.connections = []
        self.subscriptions = []
        self.publications = []
        self.received_acknowledgements = set()
        self.errors = []
        self.thread = threading.Thread(target=self.run, name="pages-mqtt-fixture")

    @property
    def port(self):
        return self.server.getsockname()[1]

    @staticmethod
    def read_exact(peer, count):
        output = bytearray()
        while len(output) < count:
            block = peer.recv(count - len(output))
            if not block:
                raise EOFError()
            output.extend(block)
        return bytes(output)

    @classmethod
    def read_packet(cls, peer):
        header = cls.read_exact(peer, 1)[0]
        count, multiplier = 0, 1
        for _ in range(4):
            value = cls.read_exact(peer, 1)[0]
            count += (value & 127) * multiplier
            if count > 65536:
                raise ValueError("fixture packet exceeds bound")
            if not value & 128:
                return header, cls.read_exact(peer, count)
            multiplier *= 128
        raise ValueError("invalid remaining length")

    @staticmethod
    def read_string(data, offset):
        size = int.from_bytes(data[offset:offset + 2], "big")
        start = offset + 2
        return data[start:start + size].decode(), start + size

    def write(self, packet):
        with self.write_lock:
            if self.peer is None:
                raise AssertionError("fixture broker is not connected")
            self.peer.sendall(packet)

    def run(self):
        try:
            while not self.stop.is_set():
                try:
                    peer, _ = self.server.accept()
                except socket.timeout:
                    if self.stop.is_set():
                        break
                    raise AssertionError("bounded broker accept timed out")
                with self.write_lock:
                    self.peer = peer
                peer.settimeout(3)
                try:
                    header, body = self.read_packet(peer)
                    if header != 0x10:
                        raise AssertionError("expected CONNECT")
                    protocol, offset = self.read_string(body, 0)
                    level, flags = body[offset], body[offset + 1]
                    offset += 4
                    client, offset = self.read_string(body, offset)
                    username, offset = self.read_string(body, offset)
                    password, offset = self.read_string(body, offset)
                    with self.condition:
                        self.connections.append({"protocol": protocol, "level": level, "flags": flags,
                                                 "client": client, "username": username, "password": password})
                        epoch = len(self.connections)
                        self.condition.notify_all()
                    self.write(b"\x20\x02\x00\x00")
                    while not self.stop.is_set():
                        header, body = self.read_packet(peer)
                        kind = header >> 4
                        if kind == 8:
                            packet_id, offset, topics = body[:2], 2, []
                            while offset < len(body):
                                topic, offset = self.read_string(body, offset)
                                qos = body[offset]
                                offset += 1
                                topics.append((topic, qos))
                            self.write(mqtt_packet(0x90, packet_id + bytes(qos for _, qos in topics)))
                            with self.condition:
                                self.subscriptions.append((epoch, topics))
                                self.condition.notify_all()
                        elif kind == 3:
                            topic, offset = self.read_string(body, 0)
                            qos = (header >> 1) & 3
                            if qos:
                                packet_id, offset = body[offset:offset + 2], offset + 2
                            payload = json.loads(body[offset:])
                            if qos:
                                self.write(b"\x40\x02" + packet_id)
                            with self.condition:
                                self.publications.append((epoch, topic, payload, qos))
                                self.condition.notify_all()
                        elif kind == 4:
                            with self.condition:
                                self.received_acknowledgements.add(int.from_bytes(body, "big"))
                                self.condition.notify_all()
                        elif kind == 12:
                            self.write(b"\xd0\x00")
                        elif kind == 14:
                            break
                        else:
                            raise AssertionError("unexpected fixture packet kind")
                except (EOFError, ConnectionResetError, BrokenPipeError):
                    pass
                finally:
                    with self.write_lock:
                        self.peer = None
                    peer.close()
        except (OSError, AssertionError, ValueError) as error:
            if not self.stop.is_set():
                self.errors.append(type(error).__name__)

    def wait_subscriptions(self, epoch, count):
        with self.condition:
            if not self.condition.wait_for(
                lambda: sum(len(topics) for connection, topics in self.subscriptions if connection == epoch) >= count, 3):
                raise AssertionError("subscription handshake did not finish")

    def wait_publications(self, count):
        with self.condition:
            if not self.condition.wait_for(lambda: len(self.publications) >= count, 3):
                raise AssertionError("publication did not reach the broker")

    def send_json(self, topic, payload, packet_id):
        body = mqtt_string(topic) + packet_id.to_bytes(2, "big") + json.dumps(payload).encode()
        self.write(mqtt_packet(0x32, body))
        with self.condition:
            if not self.condition.wait_for(lambda: packet_id in self.received_acknowledgements, 3):
                raise AssertionError("incoming fixture publication was not acknowledged")

    def drop_connection(self):
        with self.write_lock:
            self.peer.shutdown(socket.SHUT_RDWR)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        with self.write_lock:
            if self.peer is not None:
                try:
                    self.peer.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        self.server.close()
        self.thread.join(4)
        if self.thread.is_alive() or self.errors:
            raise AssertionError("MQTT fixture did not stop cleanly: " + repr(self.errors))


class NativeCloudPagesTests(unittest.TestCase):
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

    def login(self, service):
        self.result("cloud.login", {"auth_origin": service.origin, "device_origin": service.origin,
            "oauth_client_id": "fixture-oauth", "client_id": "fixture-device-client",
            "app_id": 42, "platform_id": 17, "user_name": "fixture-user",
            "password": "synthetic-password-secret", "allow_plaintext": True})
        self.result("cloud.devices", {"page": 1})

    def target(self, device):
        self.result("cloud.files", {"device_id": device})
        return {"device_id": device, "file_name": FILE_NAME, "tool_count": 1,
                "use_material_station": False, "slot_mappings": [], "leveling": False,
                "flow_calibration": False, "first_layer_inspection": False, "time_lapse_video": True}

    def connect_events(self, broker, *, common=False):
        return self.result("cloud.events.connect", {"host": "127.0.0.1", "port": broker.port,
            "tls": False, "allow_plaintext": True, "device_ids": ["one"],
            "include_common_topics": common})

    def test_actual_broker_auth_subscriptions_status_sync_and_typed_events(self):
        with CloudHttpFixture() as service, BrokerFixture() as broker:
            self.login(service)
            self.connect_events(broker, common=True)
            broker.wait_subscriptions(1, 3)
            self.assertEqual(broker.connections[0]["username"], "synthetic-broker-user")
            self.assertEqual(broker.connections[0]["password"], "synthetic-broker-secret")
            self.assertEqual(broker.connections[0]["protocol"], "MQTT")
            self.assertEqual(broker.connections[0]["level"], 4)
            self.result("cloud.events.sync")
            self.result("cloud.events.request_status", {"device_id": "one"})
            broker.wait_publications(2)
            self.assertEqual(broker.publications[0][1], "user/session")
            self.assertEqual(broker.publications[0][2],
                             {"eventType": "kickoff", "payload": {"clientType": "pc", "clientId": "fixture-device-client"}})
            self.assertEqual(broker.publications[1][1], "device/one")
            self.assertEqual(broker.publications[1][2]["cmd"], "deviceUpdateDetail_cmd")
            broker.send_json("device/one", {"eventType": "device_action", "payload": {
                "action_type": "device_status", "data": {"deviceID": "one", "status": "ready",
                    "progress": 0.5, "hlsStream": "https://camera.invalid/?signature=private"}}}, 100)
            broker.send_json("common/notice", {"eventType": "system_notice_message",
                                               "payload": {"private": "synthetic-notice-secret"}}, 101)
            result = self.result("cloud.events.poll")
            self.assertEqual(result["telemetry"][0]["device_id"], "one")
            self.assertEqual(result["telemetry"][0]["detail"]["snapshot"]["print_progress"], 0.5)
            self.assertTrue(any(item["kind"] == "system_notice" for item in result["events"]))
            self.assertNotIn("synthetic-notice-secret", json.dumps(result))
            self.assertNotIn("signature=private", json.dumps(result))
            self.result("cloud.events.close")

    def test_actual_reconnect_restores_subscriptions_without_replaying_publications(self):
        with CloudHttpFixture() as service, BrokerFixture() as broker:
            self.login(service)
            self.connect_events(broker)
            broker.wait_subscriptions(1, 2)
            self.result("cloud.events.request_status", {"device_id": "one"})
            broker.wait_publications(1)
            broker.drop_connection()
            broker.wait_subscriptions(2, 2)
            result = self.result("cloud.events.poll")
            self.assertEqual(result["connection_epoch"], 2)
            self.assertEqual(len(broker.publications), 1)
            self.result("cloud.logout")
            self.assertIsNone(self.page._events.native)

    def test_actual_fleet_partial_failure_is_independent_and_not_replayed(self):
        with CloudHttpFixture() as service:
            self.login(service)
            service.rejected.add("two")
            result = self.result("cloud.fleet.start", {"targets": [self.target("one"), self.target("two")]})
            outcomes = {target["device_id"]: target for target in result["targets"]}
            self.assertEqual(outcomes["one"]["state"], "acknowledged")
            self.assertEqual(outcomes["one"]["job_id"], "job-one")
            self.assertFalse(outcomes["one"]["execution_observed"])
            self.assertEqual(outcomes["two"]["state"], "failed")
            self.assertEqual(len(service.jobs()), 2)
            self.assertEqual({job["deviceID"] for job in service.jobs()}, {"one", "two"})
            self.assertNotIn("private-job", json.dumps(self.page.responses))

    def test_actual_fleet_has_two_workers_and_per_target_unknown_cancel_outcome(self):
        with CloudHttpFixture() as service:
            self.login(service)
            targets = [self.target(device) for device in ("one", "two", "three")]
            service.blocked.update({"one", "two"})
            fleet = self.page.send("cloud.fleet.start", {"targets": targets}, wait=False)
            service.wait_jobs(2)
            self.assertEqual({job["deviceID"] for job in service.jobs()}, {"one", "two"})
            self.result("cloud.fleet.cancel", {"fleet_id": fleet, "device_id": "one"})
            service.wait_jobs(3)
            service.release("two")
            outcomes = {target["device_id"]: target for target in self.page.reply(fleet)["result"]["targets"]}
            self.assertEqual(outcomes["one"]["state"], "cancelled")
            self.assertEqual(outcomes["one"]["remote_outcome"], "unknown")
            self.assertEqual(outcomes["two"]["state"], "acknowledged")
            self.assertEqual(outcomes["three"]["state"], "acknowledged")

    def test_actual_global_cancel_does_not_dispatch_queued_fleet_target(self):
        with CloudHttpFixture() as service:
            self.login(service)
            targets = [self.target(device) for device in ("one", "two", "three")]
            service.blocked.update({"one", "two"})
            fleet = self.page.send("cloud.fleet.start", {"targets": targets}, wait=False)
            service.wait_jobs(2)
            self.result("cancel")
            outcomes = {target["device_id"]: target for target in self.page.reply(fleet)["result"]["targets"]}
            self.assertEqual(outcomes["three"]["state"], "cancelled")
            self.assertEqual(outcomes["three"]["remote_outcome"], "not_sent")
            self.assertEqual(len(service.jobs()), 2)

    def test_actual_job_events_correlate_admission_without_claiming_print_execution(self):
        with CloudHttpFixture() as service, BrokerFixture() as broker:
            self.login(service)
            self.result("cloud.fleet.start", {"targets": [self.target("one")]})
            self.connect_events(broker)
            broker.wait_subscriptions(1, 2)
            broker.send_json("device/one", {"eventType": "job_download", "payload": {
                "jobId": "job-one", "deviceId": "one", "status": "completed", "percentage": 100}}, 102)
            result = self.result("cloud.events.poll")
            job = next(item for item in result["events"] if item["kind"] == "job_download")
            self.assertTrue(job["correlated"])
            self.assertFalse(job["execution_observed"])
            self.assertEqual(self.result("cloud.fleet.status")["targets"][0]["last_observation"]["percentage"], 100)
            self.result("cloud.events.close")

    def test_actual_unload_joins_broker_and_concurrent_fleet_without_late_callbacks(self):
        with CloudHttpFixture() as service, BrokerFixture() as broker:
            self.login(service)
            targets = [self.target(device) for device in ("one", "two")]
            self.connect_events(broker)
            broker.wait_subscriptions(1, 2)
            service.blocked.update({"one", "two"})
            self.page.send("cloud.fleet.start", {"targets": targets}, wait=False)
            service.wait_jobs(2)
            before = len(self.page.responses)
            self.page.on_unload()
            self.assertFalse(self.page._worker.is_alive())
            self.assertIsNone(self.page._events.native)
            self.assertEqual(self.page._fleet.status({})["targets"], [])
            self.assertEqual(self.page._contexts, {})
            self.assertEqual(len(self.page.responses), before)
            self.assertFalse(any(worker.name.startswith("flashforge-fleet")
                                 for worker in threading.enumerate()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path)
    args, remaining = parser.parse_known_args()
    program = unittest.main(argv=[sys.argv[0], *remaining], exit=False, verbosity=2)
    result = program.result
    receipt = {"schema_version": 1, "suite": "installed_native_pages_cloud_loopback",
               "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
               "adapter_module": flashforge_orca.__file__, "native_package": flashforge_sdk_native.__file__,
               "actual_orca_loader": False, "physical_printer": False, "vendor_backend": False,
               "source_hashes": {module.__name__: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
                                 for module in (pages, pages_cloud, pages_ui)}}
    receipt["fixture_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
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
