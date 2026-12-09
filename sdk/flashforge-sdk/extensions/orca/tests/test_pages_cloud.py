"""Host orchestration tests; Rust and broker I/O are qualified separately."""

import copy
import json
import threading
import unittest

from fake_host import NativeFailure
from test_pages import CLOUD_DEVICE, FILE, PRODUCT, PageNative, PageOwner, RecordingPage, login_args


def target(device):
    return {"device_id": device, "file_name": FILE["file_name"], "tool_count": 1,
            "use_material_station": False, "slot_mappings": [], "leveling": False,
            "flow_calibration": False, "first_layer_inspection": False, "time_lapse_video": False}


def event(kind, data, *, epoch=1, topic="device/one"):
    return {"kind": "message", "data": {
        "connection_epoch": epoch, "topic": topic,
        "payload": list(json.dumps({"fixture_decoded": {"kind": kind, "data": data}}).encode()),
        "qos": "at_least_once", "retained": False}}


class CloudOwner(PageOwner):
    def __init__(self):
        super().__init__()
        self.devices = [dict(CLOUD_DEVICE, device_id="one", device_topic="device/one"),
                        dict(CLOUD_DEVICE, device_id="two", device_topic="device/two"),
                        dict(CLOUD_DEVICE, device_id="three", device_topic="device/three")]
        self.condition = threading.Condition()
        self.dispatched = []
        self.block_devices = set()
        self.fail_devices = set()
        self.released = set()
        self.event_batch = []
        self.epoch = 1
        self.extra_filter_matches = set()
        self.broker_server = "127.0.0.1"
        self.mqtt_config = {
            "server": self.broker_server, "username": "synthetic-broker-user",
            "password": "synthetic-broker-secret", "user_topic": "user/session",
            "common_topics": ["common/+"]}

    def factory(self):
        client = CloudNative(self)
        self.clients.append(client)
        return client

    def wait_dispatched(self, count):
        with self.condition:
            if not self.condition.wait_for(lambda: len(self.dispatched) >= count, 3):
                raise AssertionError("fleet did not reach the fixture")

    def release_device(self, device):
        with self.condition:
            self.released.add(device)
            self.condition.notify_all()


class CloudNative(PageNative):
    def _handle(self, operation, args):
        if operation == "operation.cancel":
            result = super()._handle(operation, args)
            with self.owner.condition:
                self.owner.condition.notify_all()
            return result
        if operation == "http.cloud_execute":
            request = args["request"]
            name = request["relative_path"].split("/")[-1]
            inputs = request["body_json"]
            if name == "local_file_job":
                device = inputs["job"]["device_id"]
                cancellation = self.tokens[args["operation_id"]]
                with self.owner.condition:
                    self.owner.dispatched.append(device)
                    self.owner.condition.notify_all()
                    if device in self.owner.block_devices:
                        self.owner.condition.wait_for(
                            lambda: device in self.owner.released or cancellation.is_set() or self.closed, 3)
                    if cancellation.is_set() or self.closed:
                        raise NativeFailure("cancelled")
                    if device in self.owner.fail_devices:
                        raise NativeFailure("http_error")
                return {"status": 200, "body": {"fixture": name, "device": device}}
            return {"status": 200, "body": {"fixture": name, "input": inputs}}
        if operation == "codec.decode_cloud_mqtt_config_response":
            return copy.deepcopy(self.owner.mqtt_config)
        if operation == "codec.decode_cloud_device_product_detail_response":
            detail = copy.deepcopy(self.owner.telemetry)
            detail["snapshot"]["device_id"] = args["payload"]["input"]["device_id"]
            return {"telemetry": detail, "product": copy.deepcopy(PRODUCT)}
        if operation == "codec.decode_local_job_response":
            return {"job_id": "job-" + args["payload"]["device"], "thumbnail_path": "private-signed-url"}
        if operation == "codec.connection_subscription_topics":
            return {"user_topic": args["config"]["user_topic"], "common_topics": args["config"]["common_topics"],
                    "device_topics": [{"device_id": item["device_id"], "topic": item["device_topic"]}
                                      for item in args["selected_devices"]]}
        if operation == "codec.mqtt_topic_matches_filter":
            return {"matches": args["topic"] == args["filter"]
                    or (args["topic"], args["filter"]) in self.owner.extra_filter_matches}
        if operation == "codec.decode_connection_event":
            return copy.deepcopy(args["payload"]["fixture_decoded"])
        if operation == "codec.build_sync_login_publication":
            return {"topic": args["user_topic"], "qos": 1,
                    "payload": {"fixture_sync": args["client_id"]}}
        if operation == "codec.encode_connection_command":
            if args != {"kind": "update_detail"}:
                raise AssertionError("host did not use the Rust semantic command")
            return {"fixture_command": "status"}
        if operation == "mqtt.open":
            return {"id": args["id"]}
        if operation == "mqtt.wait_connected":
            return {"connection_epoch": self.owner.epoch}
        if operation == "mqtt.publish":
            return {"locally_accepted": True, "local_message_id": "fixture-local"}
        if operation == "mqtt.events":
            result, self.owner.event_batch = self.owner.event_batch[:32], self.owner.event_batch[32:]
            return {"events": result, "status": {"connected": True, "connection_epoch": self.owner.epoch,
                                                  "stop_reason": None}, "receiver_error": None}
        return super()._handle(operation, args)


class CloudWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.owner = CloudOwner()
        self.page = RecordingPage(self.owner)
        self.page.on_load()
        self.result("cloud.login", login_args())
        self.result("cloud.devices", {"page": 1})

    def tearDown(self):
        for device in ("one", "two", "three"):
            self.owner.release_device(device)
        self.page.on_unload()
        self.assertTrue(all(client.closed for client in self.owner.clients))

    def result(self, operation, arguments=None):
        result = self.page.send(operation, arguments)
        self.assertTrue(result["ok"], result)
        return result["result"]

    def files(self, *devices):
        for device in devices:
            self.result("cloud.files", {"device_id": device})

    def connect_events(self, **overrides):
        args = {"host": "127.0.0.1", "port": 1883, "tls": False, "allow_plaintext": True,
                "device_ids": ["one", "two"], "include_common_topics": False}
        args.update(overrides)
        return self.result("cloud.events.connect", args)

    def test_event_session_uses_reported_credentials_and_selected_topics(self):
        result = self.connect_events()
        self.assertTrue(result["broker_connected"])
        self.assertFalse(result["session_authenticated_by_broker_ack"])
        opened = self.owner.calls_for("mqtt.open")[0]
        self.assertEqual(opened["credentials"], {"username": "synthetic-broker-user",
                                                "password": "synthetic-broker-secret"})
        self.assertEqual(opened["subscriptions"], [
            {"filter": "user/session", "qos": 1}, {"filter": "device/one", "qos": 1},
            {"filter": "device/two", "qos": 1}])
        self.assertEqual(opened["event_capacity"], 128)
        self.assertNotIn("synthetic-broker-secret", json.dumps(self.page.messages))
        self.assertEqual(self.owner.calls_for("mqtt.publish"), [])

    def test_broker_selection_mismatch_never_opens_a_socket_context(self):
        self.owner.mqtt_config["server"] = "other.invalid"
        response = self.page.send("cloud.events.connect", {
            "host": "127.0.0.1", "port": 1883, "tls": False, "allow_plaintext": True,
            "device_ids": ["one"], "include_common_topics": False})
        self.assertFalse(response["ok"])
        self.assertEqual(self.owner.calls_for("mqtt.open"), [])

    def test_explicit_sync_and_status_only_claim_local_publication(self):
        self.connect_events()
        sync = self.result("cloud.events.sync")
        self.assertTrue(sync["locally_accepted"])
        self.assertFalse(sync["account_authentication_observed"])
        status = self.result("cloud.events.request_status", {"device_id": "two"})
        self.assertFalse(status["response_observed"])
        publications = self.owner.calls_for("mqtt.publish")
        self.assertEqual([item["topic"] for item in publications], ["user/session", "device/two"])
        self.assertEqual([item["qos"] for item in publications], [1, 1])

    def test_event_epoch_device_and_topic_are_checked_before_ui_state(self):
        self.connect_events()
        detail = copy.deepcopy(self.owner.telemetry)
        detail["snapshot"]["device_id"] = "one"
        wrong_device = copy.deepcopy(detail)
        wrong_device["snapshot"]["device_id"] = "three"
        self.owner.event_batch = [
            event("device_detail", detail, epoch=0),
            event("device_detail", detail, topic="device/two"),
            event("device_detail", wrong_device),
            event("unknown", {"document": {"secret": "synthetic-unknown-secret"}}),
            event("device_detail", detail),
        ]
        result = self.result("cloud.events.poll")
        self.assertEqual(result["discarded_events"], 3)
        self.assertEqual([item["device_id"] for item in result["telemetry"]], ["one"])
        public = json.dumps(result)
        self.assertNotIn("synthetic-camera-secret", public)
        self.assertNotIn("synthetic-unknown-secret", public)
        self.owner.epoch = 2
        self.assertEqual(self.result("cloud.events.poll")["telemetry"], [])

    def test_wildcard_filter_matching_is_delegated_to_rust(self):
        self.connect_events(include_common_topics=True)
        self.owner.extra_filter_matches.add(("common/notice", "common/+"))
        self.owner.event_batch = [event("system_notice", {"private": "not-for-the-page"},
                                        topic="common/notice")]
        result = self.result("cloud.events.poll")
        self.assertEqual(result["events"], [{"kind": "system_notice"}])
        self.assertTrue(any(item == {"topic": "common/notice", "filter": "common/+"}
                            for item in self.owner.calls_for("codec.mqtt_topic_matches_filter")))

    def test_logout_closes_the_broker_and_forgets_event_data(self):
        self.connect_events()
        broker = self.page._events.native
        self.result("cloud.logout")
        self.assertTrue(broker._closed)
        self.assertIsNone(self.page._events.native)
        self.assertEqual(self.result("cloud.events.poll")["telemetry"], [])

    def test_fleet_requires_distinct_known_devices_and_listed_files_before_dispatch(self):
        self.files("one")
        response = self.page.send("cloud.fleet.start", {"targets": [target("one"), target("one")]})
        self.assertFalse(response["ok"])
        response = self.page.send("cloud.fleet.start", {"targets": [target("one"), target("two")]})
        self.assertFalse(response["ok"])
        self.assertEqual(self.owner.dispatched, [])

    def test_fleet_partial_failure_preserves_independent_outcomes_without_retry(self):
        self.files("one", "two")
        self.owner.fail_devices.add("two")
        result = self.result("cloud.fleet.start", {"targets": [target("one"), target("two")]})
        outcomes = {item["device_id"]: item for item in result["targets"]}
        self.assertEqual(outcomes["one"]["state"], "acknowledged")
        self.assertEqual(outcomes["one"]["job_id"], "job-one")
        self.assertEqual(outcomes["two"]["state"], "failed")
        self.assertEqual(outcomes["two"]["remote_outcome"], "unknown")
        self.assertEqual(sorted(self.owner.dispatched), ["one", "two"])
        self.assertFalse(outcomes["one"]["execution_observed"])
        self.assertNotIn("private-signed-url", json.dumps(result))

    def test_fleet_cancellation_is_independent_and_third_target_waits_for_capacity(self):
        self.files("one", "two", "three")
        self.owner.block_devices.update({"one", "two"})
        fleet = self.page.send("cloud.fleet.start",
                               {"targets": [target("one"), target("two"), target("three")]}, wait=False)
        self.owner.wait_dispatched(2)
        self.assertEqual(set(self.owner.dispatched), {"one", "two"})
        status = self.result("cloud.fleet.status")
        self.assertEqual(next(item for item in status["targets"] if item["device_id"] == "three")["state"], "queued")
        self.result("cloud.fleet.cancel", {"fleet_id": fleet, "device_id": "one"})
        self.owner.wait_dispatched(3)
        self.owner.release_device("two")
        result = self.page.reply(fleet)["result"]
        outcomes = {item["device_id"]: item for item in result["targets"]}
        self.assertEqual(outcomes["one"]["state"], "cancelled")
        self.assertEqual(outcomes["one"]["remote_outcome"], "unknown")
        self.assertEqual(outcomes["two"]["state"], "acknowledged")
        self.assertEqual(outcomes["three"]["state"], "acknowledged")
        self.assertFalse(result["remote_job_cancellation_claimed"])

    def test_global_cancel_stops_queued_fleet_targets_before_submission(self):
        self.files("one", "two", "three")
        self.owner.block_devices.update({"one", "two"})
        fleet = self.page.send("cloud.fleet.start",
                               {"targets": [target("one"), target("two"), target("three")]}, wait=False)
        self.owner.wait_dispatched(2)
        self.result("cancel")
        outcomes = {item["device_id"]: item for item in self.page.reply(fleet)["result"]["targets"]}
        self.assertEqual(outcomes["three"]["remote_outcome"], "not_sent")
        self.assertEqual(outcomes["three"]["state"], "cancelled")
        self.assertEqual(set(self.owner.dispatched), {"one", "two"})

    def test_job_events_require_an_acknowledged_job_id_and_never_imply_execution(self):
        self.files("one")
        self.result("cloud.fleet.start", {"targets": [target("one")]})
        self.connect_events(device_ids=["one"])
        self.owner.event_batch = [
            event("job_download", {"device_id": "one", "job_id": "other-job", "status": "completed", "percentage": 100}),
            event("job_download", {"device_id": "one", "job_id": "job-one", "status": "completed", "percentage": 100}),
        ]
        result = self.result("cloud.events.poll")
        self.assertFalse(result["events"][0]["correlated"])
        self.assertTrue(result["events"][1]["correlated"])
        record = self.result("cloud.fleet.status")["targets"][0]
        self.assertFalse(record["execution_observed"])
        self.assertEqual(record["last_observation"]["kind"], "job_download")


if __name__ == "__main__":
    unittest.main()
