"""Bounded account event sessions and independently cancellable fleet admission.

Rust owns every wire command and response codec. This module owns only host
selection, correlation, operation scheduling and public presentation.
"""

from concurrent.futures import ThreadPoolExecutor
import copy
import json
import sys
import threading
from urllib.parse import urlsplit

from .config import endpoint, integer, text
from .constants import AgentError, CANCELLED, INVALID_RESULT, NOT_AVAILABLE
from .native import NativeContext


MAX_SELECTED_DEVICES = 8
MAX_COMMON_TOPICS = 16


class CloudEvents:
    def __init__(self, page):
        self.page = page
        self.native = None
        self.selected = {}
        self.topics = {}
        self.user_topic = None
        self.allowed_topics = set()
        self.epoch = None
        self.telemetry = {}

    def close(self):
        native, self.native = self.native, None
        self.selected = {}
        self.topics = {}
        self.user_topic = None
        self.allowed_topics = set()
        self.epoch = None
        self.telemetry = {}
        if native is not None:
            self.page._close_context(native)

    def _run(self, work, operation, arguments):
        self.page._check_cancel(work)
        if self.native is None:
            raise AgentError(NOT_AVAILABLE, "connect the event session first")
        return self.native.run(operation, dict(arguments, client_id="events"),
                               cancelled=lambda: self.page._is_cancelled(work))

    def connect(self, work):
        from .pages import fields, boolean
        page = self.page
        args = fields(work.arguments, ("host", "port", "tls", "allow_plaintext",
                                       "device_ids", "include_common_topics"))
        tls = boolean(args["tls"], "TLS")
        settings = page._settings(boolean(args["allow_plaintext"], "plaintext option"))
        port = integer(args["port"], "broker port", 1, 65535)
        url = endpoint(args["host"], str(port), tls)
        settings.permit_endpoint(url)
        host = urlsplit(url).hostname
        ids = args["device_ids"]
        if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_SELECTED_DEVICES or len(set(ids)) != len(ids):
            raise AgentError(INVALID_RESULT, "choose one to eight distinct devices")
        selected = {page._known_device(value): copy.deepcopy(page._cloud_devices[value]) for value in ids}
        common = boolean(args["include_common_topics"], "common topics")
        self.close()
        config = page._cloud_request(work, "mqtt_config", page._cloud_session(), "mqtt_config_response")
        server = text(config["server"], "reported broker", maximum=2048)
        parsed = urlsplit(server if "://" in server else "//" + server)
        if (parsed.hostname is None or parsed.hostname.lower() != host.lower()
                or parsed.username or parsed.password or parsed.path not in {"", "/"}
                or parsed.query or parsed.fragment or parsed.port not in {None, port}
                or parsed.scheme not in {"", "mqtt", "mqtts"}
                or (parsed.scheme and (parsed.scheme == "mqtts") != tls)):
            raise AgentError(INVALID_RESULT, "broker selection differs from the reported server")
        native = NativeContext(page._client_factory)
        try:
            topics = native.call("codec.connection_subscription_topics",
                                 config=config, selected_devices=list(selected.values()))
            if common and len(topics.get("common_topics") or []) > MAX_COMMON_TOPICS:
                raise AgentError(INVALID_RESULT, "common topic list exceeds its limit")
            filters = [topics["user_topic"]] + [item["topic"] for item in topics["device_topics"]]
            if common:
                filters.extend(topics.get("common_topics") or [])
            filters = list(dict.fromkeys(filters))
            page._check_cancel(work)
            sys.audit("socket.connect", None, (host, port))
            with page._lock:
                page._check_cancel(work)
                if page._closed:
                    raise AgentError(CANCELLED, "page closed during event connection")
                native.call("mqtt.open", id="events", host=host, port=port, tls=tls,
                            client_id="flashforge-orca-" + page._session_id,
                            credentials={"username": config["username"], "password": config["password"]},
                            subscriptions=[{"filter": topic, "qos": 1} for topic in filters],
                            event_capacity=128, request_capacity=32, max_packet_bytes=65536,
                            command_timeout_ms=min(settings["request_timeout_ms"], 3000),
                            connection_timeout_ms=min(settings["request_timeout_ms"], 5000),
                            shutdown_timeout_ms=1500, keep_alive_secs=30,
                            reconnect_initial_ms=250, reconnect_maximum_ms=5000,
                            reconnect_maximum_attempts=5)
                page._contexts[native] = "mqtts://" + host if tls else "mqtt://" + host
                self.native = native
                self.selected = selected
                self.user_topic = topics["user_topic"]
                self.topics = {item["device_id"]: item["topic"] for item in topics["device_topics"]}
                self.allowed_topics = set(filters)
            connected = self._run(work, "mqtt.wait_connected",
                                  {"timeout_ms": min(settings["request_timeout_ms"], 5000)})
            self.epoch = connected["connection_epoch"]
            return {"broker_connected": True, "connection_epoch": self.epoch,
                    "selected_device_count": len(selected), "subscriptions_requested": len(filters),
                    "session_authenticated_by_broker_ack": False}
        except BaseException:
            if self.native is native:
                self.close()
            else:
                page._close_context(native)
            raise

    def sync(self, work):
        from .pages import fields
        fields(work.arguments)
        if self.native is None:
            raise AgentError(NOT_AVAILABLE, "connect the event session first")
        plan = self.native.call("codec.build_sync_login_publication",
                                client_id=self.page._cloud_session()["client_id"],
                                user_topic=self.user_topic)
        work.mutation_started = True
        result = self._run(work, "mqtt.publish", plan)
        return dict(result, account_authentication_observed=False, execution_observed=False)

    def request_status(self, work):
        from .pages import fields
        args = fields(work.arguments, ("device_id",))
        device = text(args["device_id"], "device ID")
        if self.native is None or device not in self.selected:
            raise AgentError(NOT_AVAILABLE, "select this device in the event session")
        payload = self.native.call("codec.encode_connection_command", kind="update_detail")
        result = self._run(work, "mqtt.publish", {"topic": self.topics[device], "qos": 1, "payload": payload})
        return dict(result, device_id=device, response_observed=False)

    def poll(self, work):
        from .pages import fields
        fields(work.arguments)
        self.page._check_cancel(work)
        if self.native is None:
            return {"connected": False, "events": [], "telemetry": []}
        result = self.native.call("mqtt.events", client_id="events", max_events=32)
        status = result["status"]
        current = status["connection_epoch"]
        if current != self.epoch:
            self.telemetry = {}
            self.epoch = current
        output, discarded = [], 0
        for event in result["events"]:
            kind, data = event["kind"], event.get("data") or {}
            if kind != "message":
                if data.get("connection_epoch") not in {None, current}:
                    discarded += 1
                    continue
                output.append({key: value for key, value in event.items()})
                continue
            if data["connection_epoch"] != current:
                discarded += 1
                continue
            try:
                if not any(self.native.call("codec.mqtt_topic_matches_filter",
                                            topic=data["topic"], filter=topic_filter)["matches"]
                           for topic_filter in self.allowed_topics):
                    discarded += 1
                    continue
                payload = bytes(data["payload"])
                if len(payload) > 65536:
                    raise ValueError("oversized event")
                decoded = self.native.call("codec.decode_connection_event", payload=json.loads(payload))
                public = self._public_event(decoded, data["topic"])
            except (AgentError, UnicodeDecodeError, ValueError, TypeError):
                discarded += 1
                continue
            if public is None:
                discarded += 1
            else:
                output.append(public)
        return {"connected": status["connected"], "connection_epoch": current,
                "stop_reason": status["stop_reason"], "events": output, "discarded_events": discarded,
                "telemetry": [{"device_id": device, "detail": copy.deepcopy(value)}
                              for device, value in sorted(self.telemetry.items())]}

    def _public_event(self, event, topic):
        kind, data = event["kind"], event.get("data")
        if kind == "device_detail":
            device = data.get("snapshot", {}).get("device_id")
        elif kind == "device_keep_alive":
            device = data
        elif kind in {"device_bound", "device_unbound", "device_online", "device_offline",
                      "slice_state", "job_download", "job_unzip"}:
            device = data.get("device_id")
        else:
            device = None
        if device is not None:
            if device not in self.selected:
                return None
            direct = {value for value in self.topics.values()}
            if topic in direct and topic != self.topics[device]:
                return None
        if kind == "device_detail":
            if device is None:
                return None
            self.telemetry[device] = self.page._public_telemetry(data)
            return {"kind": kind, "device_id": device}
        if kind in {"job_download", "job_unzip"}:
            if not self.page._fleet.observe_job(device, data["job_id"], kind, data):
                return {"kind": kind, "device_id": device, "correlated": False}
            return {"kind": kind, "device_id": device, "job_id": data["job_id"],
                    "status": data["status"], "percentage": data["percentage"],
                    "correlated": True, "execution_observed": False}
        if kind == "slice_state":
            return {"kind": kind, "device_id": device, "status": data["status"],
                    "progress": data["progress"], "waiting_count": data["waiting_count"]}
        if kind == "session_sync":
            return {"kind": kind, "same_client": data["client_id"] == self.page._cloud_session()["client_id"],
                    "account_authentication_observed": False}
        if device is not None:
            return {"kind": kind, "device_id": device}
        # Notice and future-event payloads may contain credentials or signed
        # links. Preserve the event category, never the raw document.
        return {"kind": kind}


class FleetJobs:
    def __init__(self, page):
        self.page = page
        self.lock = threading.RLock()
        self.fleet_id = None
        self.children = {}
        self.records = {}

    def status(self, arguments):
        from .pages import fields
        fields(arguments)
        with self.lock:
            return {"fleet_id": self.fleet_id, "targets": copy.deepcopy(list(self.records.values())),
                    "remote_job_cancellation_claimed": False}

    def cancel(self, arguments):
        from .pages import fields
        args = fields(arguments, ("fleet_id", "device_id"))
        fleet_id = integer(args["fleet_id"], "fleet ID", 1, 9007199254740991)
        device = text(args["device_id"], "device ID")
        with self.lock:
            if self.fleet_id != fleet_id or device not in self.children:
                raise AgentError(NOT_AVAILABLE, "fleet target is not active")
            active = self.records[device]["state"] in {"queued", "preparing", "dispatching"}
            if active:
                self.children[device].cancel.set()
            return {"cancellation_requested": active, "device_id": device,
                    "remote_job_cancellation_claimed": False}

    def forget(self):
        with self.lock:
            self.fleet_id = None
            self.children = {}
            self.records = {}

    def observe_job(self, device, job_id, kind, data):
        with self.lock:
            record = self.records.get(device)
            if record is None or record.get("job_id") != job_id:
                return False
            record["last_observation"] = {"kind": kind, "status": data["status"],
                                          "percentage": data["percentage"]}
            return True

    def start(self, work):
        from .pages import PageWork, fields, filename
        args = fields(work.arguments, ("targets",))
        targets = args["targets"]
        if not isinstance(targets, list) or not 1 <= len(targets) <= MAX_SELECTED_DEVICES:
            raise AgentError(INVALID_RESULT, "choose one to eight fleet targets")
        prepared = {}
        required = ("device_id", "file_name", "tool_count", "use_material_station", "slot_mappings",
                    "leveling", "flow_calibration", "first_layer_inspection", "time_lapse_video")
        for target in targets:
            fields(target, required)
            device = self.page._known_device(target["device_id"])
            if device in prepared:
                raise AgentError(INVALID_RESULT, "fleet targets must be distinct devices")
            name = filename(target["file_name"])
            if name not in self.page._cloud_files.get(device, {}):
                raise AgentError(NOT_AVAILABLE, "list and select a file on each fleet device")
            integer(target["tool_count"], "tool count", 1, 16)
            prepared[device] = copy.deepcopy(target)
        with self.lock:
            self.fleet_id = work.request_id
            self.children = {device: PageWork(work.request_id, "cloud.fleet.target", target,
                                              parent_cancel=work.cancel)
                             for device, target in prepared.items()}
            self.records = {device: {"device_id": device, "file_name": target["file_name"],
                                     "state": "queued", "remote_outcome": "not_sent",
                                     "execution_observed": False}
                            for device, target in prepared.items()}
        # The queue has at most eight tasks and at most two workers. The owning
        # Pages worker joins this executor before reporting completion/unload.
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="flashforge-fleet") as executor:
            futures = [executor.submit(self._submit, device, child)
                       for device, child in self.children.items()]
            for future in futures:
                future.result()
        return self.status({})

    def _update(self, device, **values):
        with self.lock:
            self.records[device].update(values)

    def _submit(self, device, work):
        page = self.page
        try:
            page._check_cancel(work)
            self._update(device, state="preparing")
            session = page._cloud_session()
            detail = page._cloud_request(work, "device_product_detail",
                                         {"session": session, "device_id": device},
                                         "device_product_detail_response")["telemetry"]
            reported = detail.get("snapshot", {}).get("device_id")
            if reported is not None and reported != device:
                raise AgentError(INVALID_RESULT, "reported device identity differs from the target")
            page._ready(detail)
            target = work.arguments
            record = page._cloud_files[device][target["file_name"]]
            job = page._cloud_local_job(target, record, detail)
            native = page._cloud_client("device")
            plan = native.call("codec.build_cloud_local_file_job_request", session=session, job=job)
            page._check_cancel(work)
            self._update(device, state="dispatching")
            response = page._run(work, native, "http.cloud_execute", {"request": plan},
                                 plan["relative_path"], method=plan["method"].upper(), mutation=True)
            acknowledgement = native.call("codec.decode_local_job_response", payload=response["body"])
            self._update(device, state="acknowledged", remote_outcome="acknowledged",
                         job_id=acknowledgement["job_id"])
        except Exception as error:
            cancelled = page._is_cancelled(work) or (isinstance(error, AgentError) and error.code == CANCELLED)
            self._update(device, state="cancelled" if cancelled else "failed",
                         remote_outcome="unknown" if work.mutation_started else "not_sent")
        finally:
            work.arguments.clear()
