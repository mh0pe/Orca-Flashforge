"""Typed device workflows for Orca's actual Pages capability.

The page contains no wire protocol and accepts no raw SDK operation, route or
credential-bearing request plan. All network work runs on one bounded worker.
"""

from dataclasses import dataclass, field
import copy
import json
import os
from pathlib import Path
import queue
import sys
import threading
import time
from urllib.parse import urlsplit
import uuid

import orca

from .config import DEFAULT_CONFIG, Settings, endpoint, finite_number, integer, text
from .constants import AgentError, CANCELLED, INVALID_RESULT, NOT_AVAILABLE
from .mapping import temperature_command
from .native import NativeContext
from .migration import MAX_IMPORT_BYTES, SavedDeviceImport
from .pages_ui import PAGE_HTML


MAX_MESSAGE_BYTES = 65536
MAX_IMPORT_MESSAGE_BYTES = 2 * MAX_IMPORT_BYTES + 4096
MAX_RESULT_BYTES = 1500000
MAX_FILES = 1000
MAX_VIDEOS = 100
MAX_DOWNLOAD_BYTES = 1024 * 1024 * 1024
OPERATIONS = frozenset({
    "state", "cancel", "lan.connect", "lan.disconnect", "lan.refresh", "lan.files",
    "lan.thumbnail", "lan.start_file", "lan.job", "lan.light", "lan.filter",
    "lan.clear_fan", "lan.temperature", "lan.adjust", "lan.material.configure",
    "lan.material.load", "lan.material.unload", "lan.independent.configure",
    "lan.independent.load", "lan.independent.unload",
    "cloud.login", "cloud.refresh", "cloud.logout", "cloud.profile", "cloud.devices",
    "cloud.detail", "cloud.files", "cloud.bind", "cloud.unbind", "cloud.relationship",
    "cloud.videos", "cloud.video_delete", "cloud.video_download",
    "cloud.events.connect", "cloud.events.close", "cloud.events.poll",
    "cloud.events.sync", "cloud.events.request_status",
    "cloud.fleet.start", "cloud.fleet.status", "cloud.fleet.cancel",
    "saved.list", "saved.preview", "saved.apply",
})


def fields(value, required=(), optional=()):
    if not isinstance(value, dict) or set(value) - set(required) - set(optional) or set(required) - set(value):
        raise AgentError(INVALID_RESULT, "invalid page request fields")
    return value


def boolean(value, name):
    if not isinstance(value, bool):
        raise AgentError(INVALID_RESULT, name + " must be a boolean")
    return value


def choice(value, options):
    if not isinstance(value, str) or value not in options:
        raise AgentError(INVALID_RESULT, "unsupported selection")
    return value


def origin(value):
    value = text(value, "service origin", maximum=2048)
    parsed = urlsplit(value)
    if (parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username
            or parsed.password or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
        raise AgentError(INVALID_RESULT, "service origin must contain only scheme, host and port")
    return endpoint(parsed.hostname, str(parsed.port or ""), parsed.scheme == "https")


def filename(value):
    value = text(value, "file name", maximum=1024)
    if "/" in value or "\\" in value or value in {".", ".."}:
        raise AgentError(INVALID_RESULT, "file name must not contain a path")
    return value


@dataclass
class PageWork:
    request_id: int
    operation: str
    arguments: dict = field(repr=False)
    cancel: threading.Event = field(default_factory=threading.Event, repr=False)
    mutation_started: bool = False
    epoch: int = 0
    parent_cancel: threading.Event | None = field(default=None, repr=False)


class FlashforgePages(orca.pages.PagesPluginCapabilityBase):
    def __init__(self, *, client_factory=None):
        super().__init__()
        self._lock = threading.RLock()
        self._queue = queue.Queue(maxsize=32)
        self._stop = threading.Event()
        self._worker = None
        self._active = None
        self._closed = False
        self._shutdown_error = False
        self._session_id = uuid.uuid4().hex
        self._last_id = 0
        self._cancel_epoch = 0
        self._client_factory = client_factory
        self._contexts = {}
        self._lan = None
        self._cloud = None
        self._telemetry = {}
        self._product = {}
        self._files = {}
        self._cloud_devices = {}
        self._cloud_files = {}
        self._videos = {}
        self._pending_temperature = None
        self._pending_adjustment = None
        from .pages_cloud import CloudEvents, FleetJobs
        self._events = CloudEvents(self)
        self._fleet = FleetJobs(self)
        self._saved_import = SavedDeviceImport(self)

    def get_name(self):
        return "Flashforge Devices"

    def get_default_config(self):
        return copy.deepcopy(DEFAULT_CONFIG)

    def get_ui(self):
        with self._lock:
            bootstrap = {"session": self._session_id, "next_id": self._last_id + 1}
        return PAGE_HTML.replace("@@BOOTSTRAP@@", json.dumps(bootstrap, separators=(",", ":")))

    def on_load(self):
        Settings.parse(self.get_config())

    def _emit(self, work, *, result=None, error=None):
        response = {"v": 1, "session": self._session_id, "id": work.request_id,
                    "op": work.operation, "ok": error is None}
        if error is None:
            response["result"] = result
        else:
            code = error.code if isinstance(error, AgentError) else INVALID_RESULT
            response["error"] = {
                "code": code,
                "message": "Request cancelled" if code == CANCELLED else "The requested operation could not complete",
                "remote_outcome": "unknown" if work.mutation_started else "not_sent",
            }
        if len(json.dumps(response, ensure_ascii=False, allow_nan=False).encode()) > MAX_RESULT_BYTES:
            response = {"v": 1, "session": self._session_id, "id": work.request_id,
                        "op": work.operation, "ok": False,
                        "error": {"code": INVALID_RESULT, "message": "Response exceeds the page limit",
                                  "remote_outcome": "unknown" if work.mutation_started else "not_sent"}}
        with self._lock:
            if not self._closed:
                self.post_message(response)

    def on_message(self, message):
        # The actual trampoline passes parsed JSON, not a JSON string.
        work = PageWork(0, "invalid", {})
        try:
            fields(message, ("v", "session", "id", "op", "args"))
            if message["v"] != 1 or isinstance(message["v"], bool) or message["session"] != self._session_id:
                raise AgentError(INVALID_RESULT, "page session does not match")
            request_id = integer(message["id"], "request ID", 1, 9007199254740991)
            work = PageWork(request_id, "invalid", {})
            operation = choice(message["op"], OPERATIONS)
            fields(message["args"], optional=tuple(message["args"]) if isinstance(message["args"], dict) else ())
            maximum = MAX_IMPORT_MESSAGE_BYTES if operation == "saved.preview" else MAX_MESSAGE_BYTES
            if len(json.dumps(message, ensure_ascii=False, allow_nan=False).encode()) > maximum:
                raise AgentError(INVALID_RESULT, "page request exceeds its limit")
            work = PageWork(request_id, operation, copy.deepcopy(message["args"]))
            with self._lock:
                if self._closed:
                    raise AgentError(CANCELLED, "page is closed")
                if request_id <= self._last_id:
                    raise AgentError(INVALID_RESULT, "request ID has already been admitted")
                self._last_id = request_id
                if operation not in {"cancel", "cloud.fleet.status", "cloud.fleet.cancel"}:
                    if self._worker is None:
                        self._worker = threading.Thread(target=self._run_worker, name="flashforge-pages", daemon=False)
                        try:
                            self._worker.start()
                        except BaseException:
                            self._worker = None
                            raise
                    work.epoch = self._cancel_epoch
                    self._queue.put_nowait(work)
            if operation == "cancel":
                fields(work.arguments)
                self._cancel_pending()
                self._emit(work, result={"cancellation_requested": True})
            elif operation == "cloud.fleet.status":
                self._emit(work, result=self._fleet.status(work.arguments))
            elif operation == "cloud.fleet.cancel":
                self._emit(work, result=self._fleet.cancel(work.arguments))
        except queue.Full:
            self._emit(work, error=AgentError(NOT_AVAILABLE, "page queue is full"))
        except Exception as error:
            self._emit(work, error=error)

    def _cancel_pending(self):
        self._saved_import.forget()
        with self._lock:
            self._cancel_epoch += 1
            if self._active is not None:
                self._active.cancel.set()
            contexts = tuple(self._contexts)
        while True:
            try:
                pending = self._queue.get_nowait()
            except queue.Empty:
                break
            pending.cancel.set()
            pending.arguments.clear()
            self._emit(pending, error=AgentError(CANCELLED, "queued request cancelled"))
            self._queue.task_done()
        for native in contexts:
            native.cancel()

    def on_cancelled(self):
        self._cancel_pending()

    def on_unload(self):
        with self._lock:
            self._closed = True
            self._stop.set()
        self._cancel_pending()
        with self._lock:
            contexts = tuple(self._contexts)
            worker = self._worker
        for native in contexts:
            try:
                native.close()
            except Exception:
                self._shutdown_error = True
        if worker is not None and worker is not threading.current_thread():
            worker.join(2.0)
        if worker is not None and worker.is_alive():
            raise RuntimeError("Flashforge Pages worker has not finished shutdown")
        self._forget_state()
        if self._shutdown_error:
            raise RuntimeError("Flashforge Pages native shutdown did not complete")

    def _run_worker(self):
        try:
            while not self._stop.is_set():
                try:
                    work = self._queue.get(timeout=0.05)
                except queue.Empty:
                    continue
                with self._lock:
                    self._active = work
                    if work.epoch != self._cancel_epoch:
                        work.cancel.set()
                try:
                    self._check_cancel(work)
                    self._emit(work, result=self._execute(work))
                except Exception as error:
                    self._emit(work, error=error)
                finally:
                    work.arguments.clear()
                    with self._lock:
                        self._active = None
                    self._queue.task_done()
        finally:
            with self._lock:
                contexts = tuple(self._contexts)
            for native in contexts:
                self._close_context(native)
            self._forget_state()

    def _forget_state(self):
        self._saved_import.forget()
        self._events.close()
        self._fleet.forget()
        self._lan = None
        self._cloud = None
        self._telemetry = {}
        self._product = {}
        self._files = {}
        self._cloud_devices = {}
        self._cloud_files = {}
        self._videos = {}
        self._pending_temperature = None
        self._pending_adjustment = None

    def _check_cancel(self, work):
        if self._is_cancelled(work):
            raise AgentError(CANCELLED, "request cancelled")

    def _is_cancelled(self, work):
        return (self._stop.is_set() or work.cancel.is_set()
                or (work.parent_cancel is not None and work.parent_cancel.is_set()))

    def _settings(self, allow_plaintext=False):
        settings = Settings.parse(self.get_config())
        if allow_plaintext:
            values = copy.deepcopy(settings.values)
            values["allow_plaintext"] = True
            settings = Settings.parse(json.dumps(values))
        return settings

    def _open_context(self, base_url, settings):
        native = NativeContext(self._client_factory)
        try:
            native.open_http(base_url, settings)
            with self._lock:
                if self._closed:
                    raise AgentError(CANCELLED, "page closed during connection")
                self._contexts[native] = base_url
            return native
        except BaseException:
            native.close()
            raise

    def _close_context(self, native):
        if native is None:
            return
        try:
            native.close()
        except Exception:
            self._shutdown_error = True
        finally:
            with self._lock:
                self._contexts.pop(native, None)

    def _run(self, work, native, operation, arguments, route, *, method="POST", mutation=False):
        self._check_cancel(work)
        with self._lock:
            base = self._contexts.get(native)
        if base is None:
            raise AgentError(CANCELLED, "native context was closed")
        parsed = urlsplit(route)
        if not route.startswith("/") or route.startswith("//") or parsed.scheme or parsed.netloc or parsed.fragment:
            raise AgentError(INVALID_RESULT, "invalid service route")
        # Audit the exact origin/path while withholding OAuth/signed query data.
        # Rust separately rejects redirects and any cross-origin route.
        sys.audit("urllib.Request", base + parsed.path, None, {}, method)
        self._check_cancel(work)
        if mutation:
            work.mutation_started = True
        return native.run(operation, dict(arguments, client_id="lan"),
                          cancelled=lambda: self._is_cancelled(work))

    def _lan_call(self, work, operation, route, *, mutation=False, **arguments):
        if self._lan is None:
            raise AgentError(NOT_AVAILABLE, "connect a LAN device first")
        pairing = {"serial_number": self._lan["serial_number"], "check_code": self._lan["check_code"]}
        return self._run(work, self._lan["native"], operation, dict(pairing, **arguments), route, mutation=mutation)

    def _fresh_detail(self, work):
        detail = self._lan_call(work, "http.lan_detail", "/detail")
        reported = detail.get("snapshot", {}).get("device_id")
        if reported is not None and reported != self._lan["serial_number"]:
            raise AgentError(INVALID_RESULT, "selected device identity changed")
        self._telemetry = detail
        return detail

    def _public_lan(self):
        if self._lan is None:
            return {"connected": False}
        return {"connected": True, "serial_number": self._lan["serial_number"],
                "telemetry": self._public_telemetry(self._telemetry), "product": copy.deepcopy(self._product)}

    @staticmethod
    def _public_telemetry(telemetry):
        result = copy.deepcopy(telemetry)
        # Signed thumbnail/camera URLs are metadata, not navigation or a
        # credential-bearing URL to echo into a page/diagnostic object.
        for key in ("camera_stream_url", "print_file_thumbnail_url"):
            result.pop(key, None)
        return result

    def _disconnect_lan(self):
        if self._lan is not None:
            self._close_context(self._lan["native"])
        self._lan = None
        self._telemetry = {}
        self._product = {}
        self._files = {}
        self._pending_temperature = None
        self._pending_adjustment = None

    def _ready(self, detail):
        if detail.get("snapshot", {}).get("status") != "ready":
            raise AgentError(NOT_AVAILABLE, "the device has not reported ready")

    def _slot(self, detail, slot_id):
        integer(slot_id, "slot", 0, 2147483647)
        station = detail.get("material_station") or {}
        if detail.get("has_material_station") is not True or station.get("slots") is None:
            raise AgentError(NOT_AVAILABLE, "material station data is unavailable")
        matches = [slot for slot in station["slots"] if slot.get("slot_id") == slot_id]
        if len(matches) != 1:
            raise AgentError(NOT_AVAILABLE, "slot identity is unavailable or ambiguous")
        return matches[0]

    def _acknowledge(self):
        return {"acknowledged": True, "execution_observed": False}

    def _execute(self, work):
        op, args = work.operation, work.arguments
        if op == "saved.list":
            fields(args)
            return {"devices": self._saved_import.current()}
        if op == "saved.preview":
            fields(args, ("payload",))
            result = self._saved_import.preview(args["payload"])
            try:
                self._check_cancel(work)
            except BaseException:
                self._saved_import.forget()
                raise
            return result
        if op == "saved.apply":
            fields(args, ("preview_id",))
            self._check_cancel(work)
            return dict(self._saved_import.apply(args["preview_id"]), saved=True)
        if op == "state":
            fields(args)
            return {"lan": self._public_lan(), "cloud": self._public_cloud()}
        if op == "lan.connect":
            fields(args, ("host", "port", "use_ssl", "allow_plaintext", "serial_number", "check_code"))
            tls = boolean(args["use_ssl"], "TLS")
            settings = self._settings(boolean(args["allow_plaintext"], "plaintext option"))
            url = endpoint(args["host"], str(integer(args["port"], "port", 1, 65535)), tls)
            serial = text(args["serial_number"], "serial number")
            code = text(args["check_code"], "pairing code")
            self._disconnect_lan()
            native = self._open_context(url, settings)
            self._lan = {"native": native, "serial_number": serial, "check_code": code}
            try:
                self._fresh_detail(work)
                self._product = self._lan_call(work, "http.lan_product_typed", "/product")
            except BaseException:
                self._disconnect_lan()
                raise
            return self._public_lan()
        if op == "lan.disconnect":
            fields(args)
            self._disconnect_lan()
            return {"connected": False}
        if op == "lan.refresh":
            fields(args)
            self._fresh_detail(work)
            return self._public_lan()
        if op == "lan.files":
            fields(args)
            listing = self._lan_call(work, "http.lan_gcode_list_typed", "/gcodeList")
            records = listing["files"]
            if len(records) > MAX_FILES or len({item["file_name"] for item in records}) != len(records):
                raise AgentError(INVALID_RESULT, "file list is too large or ambiguous")
            self._files = {item["file_name"]: item for item in records}
            return listing
        if op == "lan.thumbnail":
            fields(args, ("file_name",))
            name = filename(args["file_name"])
            if name not in self._files:
                raise AgentError(NOT_AVAILABLE, "refresh and select an available file")
            return self._lan_call(work, "http.lan_gcode_thumbnail_typed", "/gcodeThumb", file_name=name)
        if op == "lan.start_file":
            return self._start_file(work)
        if op.startswith("lan."):
            return self._control(work)
        return self._execute_cloud(work)

    def _start_file(self, work):
        args = fields(work.arguments, ("file_name", "tool_count", "use_material_station", "slot_mappings",
                                      "leveling", "flow_calibration", "first_layer_inspection", "time_lapse_video"))
        name = filename(args["file_name"])
        record = self._files.get(name)
        if record is None:
            raise AgentError(NOT_AVAILABLE, "refresh and select an available file")
        detail = self._fresh_detail(work)
        job = self._file_job(args, record, detail)
        self._lan_call(work, "http.lan_print_gcode", "/printGcode", mutation=True, job=job)
        return self._acknowledge()

    def _file_job(self, args, record, detail):
        name = filename(args["file_name"])
        count = integer(args["tool_count"], "tool count", 1, 16)
        if record.get("tool_count") is not None and record["tool_count"] != count:
            raise AgentError(INVALID_RESULT, "tool count differs from reported file metadata")
        station = boolean(args["use_material_station"], "material station")
        mappings = args["slot_mappings"]
        if not isinstance(mappings, list) or len(mappings) > 16:
            raise AgentError(INVALID_RESULT, "invalid tool mappings")
        self._ready(detail)
        selected = {}
        for mapping in mappings:
            fields(mapping, ("tool_id", "slot_id"))
            tool = integer(mapping["tool_id"], "tool ID", 0, 2147483647)
            if tool in selected:
                raise AgentError(INVALID_RESULT, "duplicate tool mapping")
            selected[tool] = self._slot(detail, mapping["slot_id"])
        output = []
        if station:
            tools = record.get("tools")
            if tools is None or len(tools) != count or len({item["tool_id"] for item in tools}) != count:
                raise AgentError(NOT_AVAILABLE, "complete file tool metadata is required for station printing")
            if set(selected) != {item["tool_id"] for item in tools}:
                raise AgentError(INVALID_RESULT, "map each reported G-code tool exactly once")
            for tool in tools:
                slot = selected[tool["tool_id"]]
                output.append({"tool_id": tool["tool_id"], "slot_id": slot["slot_id"],
                               "material_name": text(tool["material_name"], "tool material"),
                               "tool_material_color": text(tool["material_color"], "tool color"),
                               "slot_material_color": text(slot.get("material_color"), "slot color")})
        elif mappings:
            raise AgentError(INVALID_RESULT, "station mappings require station printing")
        job = {"file_name": name, "gcode_tool_count": count, "use_material_station": station,
               "material_mappings": output, "leveling_before_print": boolean(args["leveling"], "leveling")}
        for key in ("flow_calibration", "first_layer_inspection", "time_lapse_video"):
            job[key] = boolean(args[key], key)
        return job

    def _cloud_local_job(self, args, record, detail):
        job = self._file_job(args, record, detail)
        return {"device_id": args["device_id"], "file_name": job["file_name"],
                "gcode_tool_count": job["gcode_tool_count"], "material_mappings": job["material_mappings"],
                "options": dict(print_now=True, **{key: job[key] for key in (
                    "use_material_station", "leveling_before_print", "flow_calibration",
                    "first_layer_inspection", "time_lapse_video")})}

    def _control(self, work):
        op, args = work.operation, work.arguments
        detail = self._fresh_detail(work)
        if op == "lan.job":
            fields(args, ("action",))
            action = choice(args["action"], {"pause", "continue", "cancel"})
            self._lan_call(work, "http.lan_current_job_control", "/control", mutation=True, action=action)
            return self._acknowledge()
        if op == "lan.temperature":
            fields(args, ("heater", "value"))
            heater = choice(args["heater"], {"platform", "right_nozzle"})
            value = integer(args["value"], "whole-degree target", 0, 500)
            product_key = "bed_temperature_control" if heater == "platform" else "nozzle_temperature_control"
            if self._product.get(product_key) != 1:
                raise AgentError(NOT_AVAILABLE, "heater control is not enabled")
            if self._pending_temperature is not None:
                previous, target = self._pending_temperature
                key = {"platform": "bed_target_temperature", "right_nozzle": "right_target_temperature"}[previous]
                if previous != heater and detail.get("snapshot", {}).get(key) != target:
                    raise AgentError(NOT_AVAILABLE, "previous heater target has not been observed")
            command = temperature_command(detail, heater, value)
            self._pending_temperature = (heater, value)
        elif op == "lan.light":
            fields(args, ("status",))
            if self._product.get("light_control") != 1:
                raise AgentError(NOT_AVAILABLE, "light control is not enabled")
            command = {"kind": "light", "parameters": {"status": choice(args["status"], {"open", "close"})}}
        elif op == "lan.filter":
            fields(args, ("internal", "external"))
            if self._product.get("internal_fan_control") != 1 or self._product.get("external_fan_control") != 1:
                raise AgentError(NOT_AVAILABLE, "both filter controls are required")
            command = {"kind": "air_filter", "parameters": {
                "internal": choice(args["internal"], {"open", "close"}),
                "external": choice(args["external"], {"open", "close"})}}
        elif op == "lan.clear_fan":
            fields(args, ("status",))
            if detail.get("clear_fan_status") not in {"open", "close"}:
                raise AgentError(NOT_AVAILABLE, "clear-fan state is unavailable")
            command = {"kind": "clear_fan", "parameters": {"status": choice(args["status"], {"open", "close"})}}
        elif op == "lan.adjust":
            fields(args, ("field", "value"))
            command = self._adjustment(detail, args["field"], args["value"])
        elif op.startswith("lan.material.") or op.startswith("lan.independent."):
            independent = op.startswith("lan.independent.")
            action = op.rsplit(".", 1)[1]
            required = ("material_name", "material_color") if action == "configure" else ()
            fields(args, required + (() if independent else ("slot_id",)))
            self._ready(detail)
            if independent:
                if detail.get("independent_material") is None:
                    raise AgentError(NOT_AVAILABLE, "independent material data is unavailable")
            else:
                self._slot(detail, args["slot_id"])
            parameters = {} if independent else {"slot_id": args["slot_id"]}
            if action == "configure":
                parameters.update(material_name=text(args["material_name"], "material name", maximum=128),
                                  material_color=text(args["material_color"], "material color", maximum=64))
                command = {"kind": "configure_independent_material" if independent else "configure_material_station",
                           "parameters": parameters}
            else:
                parameters["action"] = choice(action, {"load", "unload"})
                command = {"kind": "independent_material" if independent else "material_station", "parameters": parameters}
        else:
            raise AgentError(INVALID_RESULT, "unsupported device control")
        self._lan_call(work, "http.lan_control", "/control", mutation=True, command=command)
        return self._acknowledge()

    def _adjustment(self, detail, selected, value):
        parameters = {
            "z_axis_compensation_mm": detail.get("z_axis_compensation_mm"),
            "speed_percent": detail.get("print_speed_percent"),
            "cooling_fan_percent": None if detail.get("cooling_fan") is None else detail["cooling_fan"] * 100,
            "cooling_left_fan_percent": None if detail.get("cooling_left_fan") is None else detail["cooling_left_fan"] * 100,
            "chamber_fan_percent": None if detail.get("chamber_fan") is None else detail["chamber_fan"] * 100,
        }
        choice(selected, parameters)
        if any(item is None for item in parameters.values()):
            raise AgentError(NOT_AVAILABLE, "all adjustment values must be reported to preserve other settings")
        if self._pending_adjustment is not None:
            previous, target = self._pending_adjustment
            if previous != selected and abs(parameters[previous] - target) > 1e-6:
                raise AgentError(NOT_AVAILABLE, "previous adjustment has not been observed")
        if selected == "z_axis_compensation_mm":
            value = finite_number(value, "Z compensation", -2, 2)
        else:
            value = integer(value, "percentage", 0, 300 if selected == "speed_percent" else 100)
        parameters[selected] = value
        self._pending_adjustment = (selected, value)
        return {"kind": "adjust_print", "parameters": parameters}

    def _public_cloud(self):
        if self._cloud is None:
            return {"authenticated": False}
        return {"authenticated": True,
                "expires_in_seconds": max(0, int(self._cloud["expires_at"] - time.monotonic()))}

    def _logout(self):
        self._events.close()
        self._fleet.forget()
        if self._cloud is not None:
            for native in set(self._cloud["clients"].values()):
                self._close_context(native)
        self._cloud = None
        self._cloud_devices = {}
        self._cloud_files = {}
        self._videos = {}

    def _cloud_session(self):
        if self._cloud is None:
            raise AgentError(NOT_AVAILABLE, "sign in first")
        return {"client_id": self._cloud["client_id"], "access_token": self._cloud["tokens"]["access_token"],
                "user_agent": self._cloud["user_agent"]}

    def _cloud_client(self, role):
        if self._cloud is None or role not in self._cloud["clients"]:
            raise AgentError(NOT_AVAILABLE, "this service origin is not configured")
        return self._cloud["clients"][role]

    def _cloud_request(self, work, build, arguments, decode, *, role="device", mutation=False):
        native = self._cloud_client(role)
        plan = native.call("codec.build_cloud_" + build + "_request", **arguments)
        response = self._run(work, native, "http.cloud_execute", {"request": plan},
                             plan["relative_path"], method=plan["method"].upper(), mutation=mutation)
        return native.call("codec.decode_cloud_" + decode, payload=response["body"])

    def _known_device(self, value):
        value = text(value, "device ID")
        if value not in self._cloud_devices:
            raise AgentError(NOT_AVAILABLE, "refresh the device page before selecting this device")
        return value

    def _execute_cloud(self, work):
        op, args = work.operation, work.arguments
        if op == "cloud.events.connect":
            return self._events.connect(work)
        if op == "cloud.events.poll":
            return self._events.poll(work)
        if op == "cloud.events.sync":
            return self._events.sync(work)
        if op == "cloud.events.request_status":
            return self._events.request_status(work)
        if op == "cloud.events.close":
            fields(args)
            self._events.close()
            return {"connected": False}
        if op == "cloud.fleet.start":
            return self._fleet.start(work)
        if op == "cloud.login":
            fields(args, ("auth_origin", "device_origin", "oauth_client_id", "client_id", "app_id",
                          "platform_id", "user_name", "password", "allow_plaintext"),
                   ("profile_origin", "binding_origin", "language"))
            settings = self._settings(boolean(args["allow_plaintext"], "plaintext option"))
            origins = {"auth": origin(args["auth_origin"]), "device": origin(args["device_origin"])}
            for field_name, role in (("profile_origin", "profile"), ("binding_origin", "binding")):
                if args.get(field_name):
                    origins[role] = origin(args[field_name])
            request = {"oauth_client_id": text(args["oauth_client_id"], "OAuth client ID"),
                       "user_name": text(args["user_name"], "user name"),
                       "password": text(args["password"], "password"),
                       "language": text(args.get("language", "en"), "language", maximum=32),
                       "user_agent": "flashforge-orca/0.1.0"}
            client_id = text(args["client_id"], "device client ID")
            app_id = integer(args["app_id"], "application selector", -2147483648, 2147483647)
            platform_id = integer(args["platform_id"], "platform selector", -2147483648, 2147483647)
            self._logout()
            clients = {}
            try:
                for role, url in origins.items():
                    clients[role] = self._open_context(url, settings)
                response = self._run(work, clients["auth"], "http.cloud_password_token",
                                     {"request": request}, "/oauth/token", mutation=True)
                outcome = response["outcome"]
                if outcome["outcome"] != "granted":
                    raise AgentError(NOT_AVAILABLE, "sign-in was rejected")
                self._cloud = {"clients": clients, "tokens": outcome["data"],
                               "expires_at": time.monotonic() + outcome["data"]["expires_in_seconds"],
                               "client_id": client_id, "oauth_client_id": request["oauth_client_id"],
                               "user_agent": request["user_agent"], "language": request["language"],
                               "app_id": app_id, "platform_id": platform_id, "settings": settings}
            except BaseException:
                for native in clients.values():
                    self._close_context(native)
                raise
            finally:
                request.pop("password", None)
            return self._public_cloud()
        if op == "cloud.logout":
            fields(args)
            self._logout()
            return {"authenticated": False, "remote_token_revocation_claimed": False}
        if op == "cloud.refresh":
            fields(args)
            self._events.close()
            native = self._cloud_client("auth")
            request = {"oauth_client_id": self._cloud["oauth_client_id"],
                       "refresh_token": self._cloud["tokens"]["refresh_token"],
                       "language": self._cloud["language"], "user_agent": self._cloud["user_agent"]}
            response = self._run(work, native, "http.cloud_refresh_token", {"request": request},
                                 "/oauth/token", mutation=True)
            outcome = response["outcome"]
            if outcome["outcome"] != "granted":
                self._logout()
                raise AgentError(NOT_AVAILABLE, "token refresh was rejected")
            self._cloud["tokens"] = outcome["data"]
            self._cloud["expires_at"] = time.monotonic() + outcome["data"]["expires_in_seconds"]
            return self._public_cloud()
        session = self._cloud_session()
        if op == "cloud.profile":
            fields(args)
            result = self._cloud_request(work, "creator_profile",
                                       {"access_token": session["access_token"], "user_agent": session["user_agent"]},
                                       "creator_profile_response", role="profile")
            result.pop("head_image_url", None)
            return result
        if op == "cloud.devices":
            fields(args, ("page",))
            page = integer(args["page"], "page", 1, 10000)
            result = self._cloud_request(work, "device_list", {"session": session, "query": {
                "current_page": page, "app_id": self._cloud["app_id"], "platform_id": self._cloud["platform_id"]}},
                "device_list_response")
            if len(result["devices"]) > 100 or len({item["device_id"] for item in result["devices"]}) != len(result["devices"]):
                raise AgentError(INVALID_RESULT, "device response exceeds its page size or is ambiguous")
            self._cloud_devices = {item["device_id"]: item for item in result["devices"]}
            self._cloud_files = {}
            self._events.close()
            self._videos = {}
            return {"page": page, "has_next": result["has_next"],
                    "devices": [{key: device[key] for key in ("device_id", "name", "model", "status", "location", "serial_number")}
                                for device in result["devices"]]}
        if op in {"cloud.detail", "cloud.files", "cloud.videos", "cloud.unbind"}:
            fields(args, ("device_id",))
            device = self._known_device(args["device_id"])
            if op == "cloud.detail":
                result = self._cloud_request(work, "device_product_detail", {"session": session, "device_id": device},
                                           "device_product_detail_response")
                result["telemetry"] = self._public_telemetry(result["telemetry"])
                reported = result["telemetry"].get("snapshot", {}).get("device_id")
                if reported is not None and reported != device:
                    raise AgentError(INVALID_RESULT, "selected cloud device identity changed")
                return result
            if op == "cloud.files":
                result = self._cloud_request(work, "device_gcode_list", {"session": session, "device_id": device},
                                             "gcode_list_response")
                if len(result) > MAX_FILES:
                    raise AgentError(INVALID_RESULT, "cloud file list exceeds its limit")
                files = {item["file"]["file_name"]: item["file"] for item in result}
                if len(files) != len(result):
                    raise AgentError(INVALID_RESULT, "cloud file names are ambiguous")
                self._cloud_files.pop(device, None)
                self._cloud_files[device] = files
                while len(self._cloud_files) > 8:
                    self._cloud_files.pop(next(iter(self._cloud_files)))
                return {"files": [item["file"] for item in result]}
            if op == "cloud.unbind":
                self._cloud_request(work, "unbind_device", {"session": session, "device_id": device},
                                    "service_acknowledgement", mutation=True)
                self._cloud_devices.pop(device, None)
                self._cloud_files.pop(device, None)
                self._events.close()
                self._videos = {}
                return self._acknowledge()
            result = self._cloud_request(work, "time_lapse_list", {
                "session": session, "device_id": device, "page_size": MAX_VIDEOS}, "time_lapse_list_response")
            if len(result) > MAX_VIDEOS or len({item["job_id"] for item in result}) != len(result):
                raise AgentError(INVALID_RESULT, "video list exceeds its limit or contains duplicate identities")
            self._videos = {item["job_id"]: item for item in result}
            return {"videos": [{key: item[key] for key in ("job_id", "file_name", "reported_resolution", "resolution")}
                               for item in result], "limit": MAX_VIDEOS}
        if op == "cloud.bind":
            fields(args, ("serial_number", "product_id", "name"))
            request = {"serial_number": text(args["serial_number"], "serial number"),
                       "product_id": integer(args["product_id"], "product ID", 0, 65535),
                       "name": text(args["name"], "device name")}
            return self._cloud_request(work, "bind_device", {"session": session, "request": request},
                                       "bind_device_response", role="binding", mutation=True)
        if op == "cloud.relationship":
            fields(args, ("email",))
            return self._cloud_request(work, "account_relationship", {"session": session, "email": text(args["email"], "email")},
                                       "account_relationship_response")
        if op in {"cloud.video_delete", "cloud.video_download"}:
            fields(args, ("job_id",) if op.endswith("delete") else ("job_id", "destination"))
            job_id = text(args["job_id"], "video ID")
            video = self._videos.get(job_id)
            if video is None:
                raise AgentError(NOT_AVAILABLE, "refresh and select an available video")
            if op.endswith("delete"):
                self._cloud_request(work, "time_lapse_delete", {"session": session, "job_ids": [job_id]},
                                    "service_acknowledgement", mutation=True)
                self._videos.pop(job_id, None)
                return self._acknowledge()
            return self._download_video(work, video, args["destination"])
        raise AgentError(INVALID_RESULT, "unsupported cloud operation")

    def _download_video(self, work, video, destination):
        path = Path(text(destination, "destination", maximum=4096))
        if not path.is_absolute():
            raise AgentError(INVALID_RESULT, "download destination must be absolute")
        reported = text(video["video_url"], "video URL", maximum=8192)
        parsed = urlsplit(reported)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username
                or parsed.password or parsed.fragment):
            raise AgentError(INVALID_RESULT, "unsupported video URL")
        base = endpoint(parsed.hostname, str(parsed.port or ""), parsed.scheme == "https")
        route = parsed.path or "/"
        if parsed.query:
            route += "?" + parsed.query
        # The download context has no bearer or account headers, even when the
        # authenticated service returns a separate signed object-storage URL.
        native = self._open_context(base, self._cloud["settings"])
        try:
            sys.audit("open", os.fspath(path), "w", os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            return self._run(work, native, "http.download_signed_file",
                             {"url": reported, "destination": str(path), "max_bytes": MAX_DOWNLOAD_BYTES},
                             route, method="GET")
        finally:
            self._close_context(native)
