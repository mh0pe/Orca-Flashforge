"""Stable Orca printer-agent implementation backed exclusively by the Rust SDK."""

from dataclasses import dataclass, field
import copy
import json
from pathlib import Path
import queue
import threading
import time
from urllib.parse import urlsplit

import orca

from .config import DEFAULT_CONFIG, Settings, endpoint, finite_number, text
from .constants import (
    AGENT_ID, VERSION, AgentError, SUCCESS, INVALID_HANDLE, CONNECT_FAILED,
    DISCONNECT_FAILED, SEND_FAILED, CANCELLED, INVALID_RESULT, NOT_SUPPORTED,
    NOT_AVAILABLE, CREATE, UPLOAD, SENDING, FINISHED, ERROR, CONNECTED,
    CONNECTION_FAILED, CONNECTION_LOST, error_status,
)
from .files import prepared_gcode, upload_name
from .mapping import camera_mode, control_request, discovery_message, print_options, telemetry_message, temperature_command
from .native import NativeContext


CALLBACKS = (
    "server", "ssdp", "printer_connected", "subscribe_failure", "message",
    "user_message", "local_connect", "local_message", "queue",
)
PRINT_FIELDS = (
    "dev_id", "filename", "dst_file", "plate_index", "project_name", "task_name",
    "dev_ip", "username", "password", "use_ssl_for_ftp", "task_bed_leveling",
    "task_flow_cali", "task_vibration_cali", "task_layer_inspect",
    "task_record_timelapse", "task_use_ams", "extra_options", "auto_offset_cali",
    "task_ext_change_assist", "try_emmc_print",
)


@dataclass(eq=False)
class Work:
    generation: int
    native: NativeContext
    stop: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None
    done: threading.Event = field(default_factory=threading.Event)
    commands: queue.Queue = field(default_factory=lambda: queue.Queue(maxsize=64))
    dev_id: str = ""
    serial_number: str = ""
    check_code: str = field(default="", repr=False)
    base_url: str = ""
    ca_pem: str = field(default="", repr=False)
    close_failed: bool = False
    pending_temperature: tuple | None = None

    def pairing(self):
        return {"serial_number": self.serial_number, "check_code": self.check_code}


class FlashforgeAgent(orca.printer_agent.PrinterAgentBase):
    def __init__(self, *, client_factory=None):
        super().__init__()
        self._lock = threading.RLock()
        self._lifecycle_lock = threading.RLock()
        self._callbacks = {key: (0, None) for key in CALLBACKS}
        self._generation = 0
        self._discovery_generation = 0
        self._works = set()
        self._connection = None
        self._discovery = None
        self._telemetry = {}
        self._selected = ""
        self._unloaded = False
        self._client_factory = client_factory
        self._last_error = None
        self._last_job = None
        self._known_devices = {}

    def get_name(self):
        return "Flashforge"

    def get_agent_info(self):
        return orca.printer_agent.AgentInfo(
            AGENT_ID, "Flashforge", VERSION,
            "Flashforge LAN discovery, telemetry, controls and G-code jobs through the Rust SDK",
        )

    def get_default_config(self):
        return copy.deepcopy(DEFAULT_CONFIG)

    def _settings(self):
        return Settings.parse(self.get_config())

    def on_load(self):
        self._settings()
        if self._client_factory is None:
            import flashforge_sdk_native
            if flashforge_sdk_native.API_VERSION != 1:
                raise RuntimeError("Flashforge native SDK API version 1 is required")

    def _record_error(self, error, fallback=SEND_FAILED):
        code = error_status(error, fallback)
        with self._lock:
            # Keep credentials, raw transport errors and arbitrary server text
            # out of host logs and diagnostics.
            self._last_error = {"code": code, "message": str(error) if isinstance(error, AgentError) else type(error).__name__}
        return code

    def diagnostics(self):
        with self._lock:
            return copy.deepcopy({"generation": self._generation, "selected_machine": self._selected,
                                  "telemetry": self._telemetry, "last_error": self._last_error,
                                  "last_job": self._last_job, "workers": len(self._works)})

    def _callback(self, key, function):
        if function is not None and not callable(function):
            return INVALID_RESULT
        with self._lock:
            revision, _ = self._callbacks[key]
            self._callbacks[key] = (revision + 1, function)
        return SUCCESS

    def _emit(self, key, generation, *arguments, discovery_generation=None):
        with self._lock:
            revision, callback = self._callbacks[key]
            _, main_queue = self._callbacks["queue"]
            if callback is None or generation != self._generation or self._unloaded:
                return

        def deliver():
            with self._lock:
                if (self._unloaded or self._generation != generation
                        or self._callbacks[key] != (revision, callback)
                        or (discovery_generation is not None and discovery_generation != self._discovery_generation)):
                    return
            try:
                callback(*arguments)
            except Exception as error:
                self._record_error(error)

        # The host's discovery wrapper already queues to the UI and checks its
        # own session generation. Other callbacks need the supplied queue here.
        if key == "ssdp":
            deliver()
        elif main_queue is not None:
            main_queue(deliver)
        # Without a main-thread scheduler an asynchronous host callback is not
        # delivered on an arbitrary worker. Required callback setters still work.

    def _new_native(self):
        return NativeContext(self._client_factory)

    def _register(self, work):
        with self._lock:
            if self._unloaded or work.generation != self._generation:
                work.native.close()
                raise AgentError(CANCELLED, "agent session was replaced")
            if len(self._works) >= 8:
                work.native.close()
                raise AgentError(NOT_AVAILABLE, "agent worker limit reached")
            self._works.add(work)

    def _finish(self, work):
        try:
            work.native.close()
        except Exception as error:
            work.close_failed = True
            self._record_error(error, DISCONNECT_FAILED)
        finally:
            work.done.set()
            with self._lock:
                self._works.discard(work)

    def _start(self, work, function, name):
        self._register(work)

        def run():
            try:
                function()
            except Exception as error:
                self._record_error(error)
            finally:
                self._finish(work)

        work.thread = threading.Thread(target=run, name=name, daemon=False)
        try:
            work.thread.start()
        except BaseException:
            self._finish(work)
            raise

    def _connection_data(self, params, settings):
        dev_id = text(params.dev_id, "dev_id")
        configured = settings.device(dev_id) or {}
        host = params.host or configured.get("host", "")
        port = params.port or str(configured.get("port", ""))
        use_ssl = configured.get("use_ssl", bool(params.use_ssl))
        base_url = endpoint(host, port, use_ssl)
        settings.permit_endpoint(base_url)
        check_code = text(params.password, "pairing code")
        ca_pem = ""
        if params.ca_file:
            path = Path(params.ca_file)
            if path.stat().st_size > 1024 * 1024:
                raise AgentError(INVALID_RESULT, "custom CA file is too large")
            ca_pem = path.read_text(encoding="utf-8")
        return dev_id, base_url, check_code, ca_pem

    def connect_printer(self, params):
        try:
            settings = self._settings()
            dev_id, base_url, check_code, ca_pem = self._connection_data(params, settings)
            with self._lifecycle_lock:
                if self.disconnect_printer() != SUCCESS:
                    return DISCONNECT_FAILED
                native = self._new_native()
                try:
                    native.open_http(base_url, settings, ca_pem)
                except BaseException:
                    native.close()
                    raise
                with self._lock:
                    work = Work(self._generation, native, dev_id=dev_id, serial_number=dev_id,
                                check_code=check_code, base_url=base_url, ca_pem=ca_pem)
                    self._connection = work
                    self._telemetry = {}
                    self._selected = dev_id
                self._start(work, lambda: self._poll(work, settings), "flashforge-printer")
            # This means connection work was admitted. CONNECTED is emitted only
            # after the first correctly decoded detail response.
            return SUCCESS
        except Exception as error:
            return self._record_error(error, CONNECT_FAILED)

    def _poll(self, work, settings):
        online = False
        next_poll = 0.0
        while not work.stop.is_set():
            now = time.monotonic()
            if now >= next_poll:
                try:
                    telemetry = work.native.run("http.lan_detail", work.pairing(), route="/detail")
                    reported_id = telemetry.get("snapshot", {}).get("device_id")
                    if reported_id is not None and reported_id != work.serial_number:
                        raise AgentError(INVALID_RESULT, "device identity does not match the selected serial number")
                    with self._lock:
                        if work.generation != self._generation or work.stop.is_set():
                            return
                        self._telemetry = telemetry
                    if not online:
                        online = True
                        self._emit("local_connect", work.generation, CONNECTED, work.dev_id, "")
                        self._emit("printer_connected", work.generation, work.dev_id)
                    self._emit("local_message", work.generation, work.dev_id,
                               json.dumps(telemetry_message(telemetry), ensure_ascii=False, allow_nan=False))
                except Exception as error:
                    if work.stop.is_set():
                        return
                    status = CONNECTION_LOST if online else CONNECTION_FAILED
                    online = False
                    self._record_error(error, CONNECT_FAILED)
                    self._emit("local_connect", work.generation, status, work.dev_id, "Flashforge detail request failed")
                    self._emit("local_message", work.generation, work.dev_id,
                               '{"event":{"event":"client.disconnected"}}')
                next_poll = time.monotonic() + settings["poll_interval_seconds"]
            try:
                kind, command = work.commands.get(timeout=min(0.1, max(0, next_poll - time.monotonic())))
            except queue.Empty:
                continue
            try:
                if work.stop.is_set():
                    return
                if kind == "refresh":
                    next_poll = 0.0
                elif kind == "version":
                    with self._lock:
                        version = self._telemetry.get("snapshot", {}).get("firmware_version")
                    if version is not None:
                        self._emit("local_message", work.generation, work.dev_id,
                                   json.dumps({"info": {"command": "get_version", "module": [{"name": "ota", "sw_ver": version}]}}))
                elif kind == "current_job":
                    work.native.run("http.lan_current_job_control", dict(work.pairing(), **command), route="/control")
                    next_poll = 0.0
                elif kind == "temperature":
                    # Queue heater intent, not a whole payload built from an
                    # old snapshot. Each dispatch needs fresh reported targets.
                    telemetry = work.native.run("http.lan_detail", work.pairing(), route="/detail")
                    heater, value = command["heater"], command["value"]
                    if work.pending_temperature is not None:
                        pending_heater, pending_value = work.pending_temperature
                        source = {"platform": "bed_target_temperature", "right_nozzle": "right_target_temperature"}[pending_heater]
                        observed = telemetry.get("snapshot", {}).get(source)
                        if pending_heater != heater and observed != pending_value:
                            raise AgentError(NOT_AVAILABLE, "previous heater change has not been observed; other targets cannot yet be preserved")
                    payload = temperature_command(telemetry, heater, value)
                    # A response can be lost after the printer accepted this
                    # target. Preserve intent before sending until readback
                    # confirms it; a later command must not undo it silently.
                    work.pending_temperature = (heater, payload["parameters"][heater])
                    work.native.run("http.lan_control", dict(work.pairing(), command=payload), route="/control")
                    next_poll = 0.0
                else:
                    work.native.run("http.lan_control", dict(work.pairing(), command=command), route="/control")
                    next_poll = 0.0
            except Exception as error:
                if not work.stop.is_set():
                    code = self._record_error(error)
                    self._emit("server", work.generation, "", code)
            finally:
                work.commands.task_done()

    def disconnect_printer(self):
        with self._lifecycle_lock:
            try:
                timeout = self._settings()["shutdown_timeout_seconds"]
            except Exception:
                timeout = 2.0
            with self._lock:
                self._generation += 1
                self._discovery_generation += 1
                works = tuple(self._works)
                self._connection = None
                self._discovery = None
                self._telemetry = {}
            for work in works:
                work.stop.set()
                try:
                    # Close admission before joining. Cancelling the current
                    # token alone would leave a race for the next poll/command.
                    work.native.close()
                except Exception as error:
                    work.close_failed = True
                    self._record_error(error, DISCONNECT_FAILED)
            deadline = time.monotonic() + timeout
            failed = False
            for work in works:
                # Synchronous print methods are tracked by done, even though
                # their caller's C++ job thread is not owned by this adapter.
                if work.thread is threading.current_thread():
                    failed = True
                    continue
                if not work.done.wait(max(0, deadline - time.monotonic())):
                    failed = True
                failed = failed or work.close_failed
                if work.thread is not None and work.done.is_set():
                    work.thread.join(max(0, deadline - time.monotonic()))
                    failed = failed or work.thread.is_alive()
            if failed:
                return self._record_error(AgentError(DISCONNECT_FAILED, "workers are still stopping; shutdown is not complete"))
            return SUCCESS

    def on_unload(self):
        with self._lock:
            self._unloaded = True
        result = self.disconnect_printer()
        for key in CALLBACKS:
            self._callback(key, None)
        if result != SUCCESS:
            raise RuntimeError("Flashforge workers did not finish before the shutdown deadline")

    def on_cancelled(self):
        return self.disconnect_printer()

    def get_user_selected_machine(self):
        with self._lock:
            return self._selected

    def set_user_selected_machine(self, dev_id):
        try:
            text(dev_id, "dev_id", empty=True)
            with self._lock:
                self._selected = dev_id
            return SUCCESS
        except Exception as error:
            return self._record_error(error)

    def start_discovery(self, start, sending):
        try:
            settings = self._settings()
            with self._lifecycle_lock:
                with self._lock:
                    previous = self._discovery
                    self._discovery = None
                    self._discovery_generation += 1
                    discovery_generation = self._discovery_generation
                    generation = self._generation
                if previous is not None:
                    previous.stop.set()
                    previous.native.close()
                    if not previous.done.wait(settings["shutdown_timeout_seconds"]):
                        return False
                if not start:
                    return True
                for device in settings["devices"]:
                    url = endpoint(device["host"], str(device.get("port", "")), device.get("use_ssl", False))
                    payload = {"dev_id": device["serial_number"], "dev_name": device.get("name", device["serial_number"]),
                               "dev_ip": urlsplit(url).netloc, "dev_type": device.get("model", ""),
                               "dev_signal": "", "connect_type": "lan", "bind_state": "free"}
                    self._emit("ssdp", generation, json.dumps(payload), discovery_generation=discovery_generation)
                config = settings["discovery"]
                if config is None or not sending:
                    return bool(settings["devices"]) or not sending
                work = Work(generation, self._new_native())
                with self._lock:
                    self._discovery = work

                def discover():
                    report = work.native.discover(config)
                    for device in report["devices"]:
                        if work.stop.is_set():
                            return
                        try:
                            payload = discovery_message(device, settings.device(device["serial_number"]))
                        except AgentError:
                            continue
                        with self._lock:
                            if not work.stop.is_set() and discovery_generation == self._discovery_generation:
                                self._known_devices[payload["dev_id"]] = payload
                        self._emit("ssdp", generation, json.dumps(payload), discovery_generation=discovery_generation)

                self._start(work, discover, "flashforge-discovery")
                return True
        except Exception as error:
            self._record_error(error)
            return False

    def _enqueue(self, dev_id, kind, command=None):
        with self._lock:
            work = self._connection
            if self._unloaded or work is None or work.dev_id != dev_id or work.stop.is_set() or work.done.is_set():
                return INVALID_HANDLE
            try:
                work.commands.put_nowait((kind, command))
                return SUCCESS
            except queue.Full:
                return NOT_AVAILABLE

    def send_message_to_printer(self, dev_id, json_str, qos, flag):
        try:
            if len(json_str.encode("utf-8")) > 1024 * 1024:
                return INVALID_RESULT
            with self._lock:
                telemetry = copy.deepcopy(self._telemetry)
            kind, command = control_request(json_str, telemetry)
            return self._enqueue(dev_id, kind, command)
        except Exception as error:
            return self._record_error(error)

    def send_message(self, dev_id, json_str, qos, flag):
        return NOT_SUPPORTED

    def _control(self, dev_id, command, lan_mode=True):
        if not lan_mode:
            return NOT_SUPPORTED
        return self._enqueue(dev_id, "control", command)

    def command_go_home(self, dev_id, is_printing, supports_mqtt_homing, sequence_id, lan_mode):
        if is_printing:
            return NOT_AVAILABLE
        return self._control(dev_id, {"kind": "home"}, lan_mode)

    def command_axis_control(self, dev_id, axis, unit, input_val, speed, is_core_xy, supports_mqtt_axis_control, sequence_id, lan_mode):
        try:
            if axis.lower() not in {"x", "y", "z"}:
                return NOT_SUPPORTED
            unit = finite_number(unit, "axis unit", 0, 1000)
            delta = finite_number(input_val, "axis displacement", -1000, 1000) * unit
            finite_number(delta, "axis displacement in millimeters", -1000, 1000)
            if not is_core_xy and axis.lower() in {"y", "z"}:
                delta = -delta
            with self._lock:
                telemetry = copy.deepcopy(self._telemetry)
            if telemetry.get("capabilities", {}).get("move_control") != 1:
                return NOT_AVAILABLE
            if telemetry.get("snapshot", {}).get("status") != "ready":
                return NOT_AVAILABLE
            return self._control(dev_id, {"kind": "move", "parameters": {"axis": axis.lower(), "delta_mm": delta}}, lan_mode)
        except Exception as error:
            return self._record_error(error)

    def command_set_bed(self, dev_id, temp, supports_mqtt_bed_ctrl, sequence_id, lan_mode):
        return self._temperature(dev_id, "platform", temp, lan_mode)

    def command_set_nozzle(self, dev_id, temp, sequence_id, lan_mode):
        return self._temperature(dev_id, "right_nozzle", temp, lan_mode)

    def _temperature(self, dev_id, heater, temp, lan_mode):
        try:
            if not lan_mode:
                return NOT_SUPPORTED
            with self._lock:
                telemetry = copy.deepcopy(self._telemetry)
            temperature_command(telemetry, heater, temp)
            return self._enqueue(dev_id, "temperature", {"heater": heater, "value": temp})
        except Exception as error:
            return self._record_error(error)

    def get_filament_sync_mode(self):
        return orca.printer_agent.FilamentSyncMode.None_

    def fetch_filament_info(self, dev_id, sync_mode):
        return False

    def get_camera_stream_mode(self):
        with self._lock:
            mode, _ = camera_mode(self._telemetry)
        return getattr(orca.printer_agent.CameraStreamMode, mode)

    def get_camera_url(self):
        with self._lock:
            _, url = camera_mode(self._telemetry)
        return url

    def check_cert(self):
        # SDK TLS verifies system roots and the optional explicitly supplied CA.
        # No vendor certificate installation is necessary for this adapter.
        return SUCCESS

    def _job_context(self, params, settings):
        with self._lock:
            generation = self._generation
            connection = self._connection
        dev_id = text(params.get("dev_id"), "dev_id")
        configured = settings.device(dev_id) or {}
        if connection is not None and connection.dev_id == dev_id and not connection.stop.is_set():
            base_url, check_code, ca_pem = connection.base_url, connection.check_code, connection.ca_pem
        else:
            base_url = endpoint(params.get("dev_ip") or configured.get("host", ""), str(configured.get("port", "")),
                                configured.get("use_ssl", bool(params.get("use_ssl_for_ftp", False))))
            check_code = text(params.get("password"), "pairing code")
            ca_pem = ""
        native = self._new_native()
        try:
            native.open_http(base_url, settings, ca_pem)
            work = Work(generation, native, dev_id=dev_id, serial_number=dev_id, check_code=check_code, base_url=base_url)
            self._register(work)
            return work
        except BaseException:
            native.close()
            raise

    def _print(self, params_object, update_fn, cancel_fn, *, upload, start):
        work = None
        phase = "preparing"
        try:
            params = {key: getattr(params_object, key, None) for key in PRINT_FIELDS}
            settings = self._settings()
            options, tool_count, mappings = print_options(params, settings)
            work = self._job_context(params, settings)

            def cancelled():
                return work.stop.is_set() or bool(cancel_fn and cancel_fn())

            def update(stage, percent, message):
                if update_fn:
                    update_fn(stage, percent, message)

            update(CREATE, 0, "Preparing Flashforge G-code")
            if cancelled():
                raise AgentError(CANCELLED, "print request cancelled before transfer")
            if upload:
                filename = upload_name(params.get("project_name") or params.get("task_name") or params.get("filename") or "print")
                storage = orca.host.plugin.storage()
                with prepared_gcode(params, storage, settings["max_upload_bytes"], cancelled) as path:
                    phase = "uploading"
                    update(UPLOAD, 0, "Uploading G-code")
                    request = {"path": str(path), "file_name": filename, "options": options,
                               "gcode_tool_count": tool_count, "material_mappings": mappings}
                    work.native.run("http.lan_upload_gcode", dict(work.pairing(), upload=request), route="/uploadGcode",
                                    read_path=path, cancelled=cancelled, progress=lambda percent: update(UPLOAD, percent, "Uploading G-code"))
                phase = "uploaded"
                update(UPLOAD, 100, "Upload acknowledged")
            else:
                filename = text(params.get("dst_file") or "", "remote G-code filename")
                if "/" in filename or "\\" in filename:
                    raise AgentError(INVALID_RESULT, "remote filename must not contain a path")
            if cancelled():
                raise AgentError(CANCELLED, "print request cancelled after transfer; uploaded file may remain")
            if start:
                phase = "start_requested"
                update(SENDING, 0, "Requesting print")
                job = dict(options)
                job.pop("print_now")
                job.update(file_name=filename, gcode_tool_count=tool_count, material_mappings=mappings)
                work.native.run("http.lan_print_gcode", dict(work.pairing(), job=job), route="/printGcode", cancelled=cancelled)
                phase = "start_acknowledged"
            with self._lock:
                self._last_job = {"device_id": work.dev_id, "file_name": filename, "phase": phase,
                                  "execution_observed": False, "remote_outcome": "acknowledged"}
            # Stable host interprets the final string as a UI countdown, not a
            # print status. The SDK acknowledgement is not execution evidence.
            update(FINISHED, 100, "0")
            return SUCCESS
        except Exception as error:
            code = self._record_error(error)
            with self._lock:
                self._last_job = {"phase": phase, "execution_observed": False,
                                  "remote_outcome": "unknown" if phase in {"uploading", "start_requested"} else "not_started",
                                  "error_code": code}
            if update_fn:
                try:
                    update_fn(ERROR, code, "Flashforge request failed; inspect the printer before retrying")
                except Exception:
                    pass
            return code
        finally:
            if work is not None:
                self._finish(work)

    def start_send_gcode_to_sdcard(self, params, update_fn, cancel_fn, wait_fn):
        # Stable PrintJob.cpp and SendJob.cpp first call this method with the
        # bundled check_access_code.txt and project_name=verify_job. It is an
        # access probe, not the user's G-code and not a request to print.
        if (getattr(params, "project_name", "") == "verify_job"
                and Path(getattr(params, "filename", "")).name == "check_access_code.txt"
                and not getattr(params, "dst_file", "")):
            return self._verify_access(params, cancel_fn)
        return self._print(params, update_fn, cancel_fn, upload=True, start=False)

    def _verify_access(self, params_object, cancel_fn):
        work = None
        try:
            fields = ("dev_id", "dev_ip", "password", "use_ssl_for_ftp")
            params = {key: getattr(params_object, key, None) for key in fields}
            work = self._job_context(params, self._settings())
            telemetry = work.native.run("http.lan_detail", work.pairing(), route="/detail",
                                        cancelled=lambda: work.stop.is_set() or bool(cancel_fn and cancel_fn()))
            reported_id = telemetry.get("snapshot", {}).get("device_id")
            if reported_id is not None and reported_id != work.serial_number:
                raise AgentError(INVALID_RESULT, "device identity does not match the selected serial number")
            return SUCCESS
        except Exception as error:
            return self._record_error(error, CONNECT_FAILED)
        finally:
            if work is not None:
                self._finish(work)

    def start_local_print(self, params, update_fn, cancel_fn):
        return self._print(params, update_fn, cancel_fn, upload=True, start=True)

    def start_sdcard_print(self, params, update_fn, cancel_fn):
        return self._print(params, update_fn, cancel_fn, upload=False, start=True)

    # These are real stable trampoline operations, deliberately refused rather
    # than inheriting Bambu G-code or reporting success without the side effect.
    def start_print(self, params, update_fn, cancel_fn, wait_fn):
        return NOT_SUPPORTED

    def start_local_print_with_record(self, params, update_fn, cancel_fn, wait_fn):
        return NOT_SUPPORTED

    def bind_detect(self, dev_ip, sec_link, detect):
        # This describes a host-configured or explicitly discovered LAN device.
        # It does not perform vendor account binding or claim authentication.
        try:
            settings = self._settings()
            target = urlsplit(endpoint(dev_ip))
            with self._lock:
                candidates = copy.deepcopy(list(self._known_devices.values()))
            for item in settings["devices"]:
                address = endpoint(item["host"], str(item.get("port", "")), item.get("use_ssl", False))
                candidates.append({"dev_id": item["serial_number"], "dev_name": item.get("name", item["serial_number"]),
                                   "dev_ip": urlsplit(address).netloc, "dev_type": item.get("model", ""),
                                   "bind_state": "free"})
            for candidate in candidates:
                address = urlsplit(endpoint(candidate["dev_ip"]))
                if (address.hostname, address.port) != (target.hostname, target.port):
                    continue
                detect.dev_id = candidate["dev_id"]
                detect.dev_name = candidate["dev_name"]
                detect.model_id = candidate["dev_type"]
                detect.version = ""
                detect.bind_state = candidate["bind_state"]
                detect.connect_type = "lan"
                detect.command = ""
                detect.result_msg = ""
                return SUCCESS
            return NOT_AVAILABLE
        except Exception as error:
            return self._record_error(error)

    def ping_bind(self, ping_code):
        return NOT_SUPPORTED

    def bind(self, dev_ip, dev_id, dev_model, sec_link, timezone, improved, update_fn):
        return NOT_SUPPORTED

    def unbind(self, dev_id):
        return NOT_SUPPORTED

    def request_bind_ticket(self):
        return NOT_SUPPORTED, ""

    def install_device_cert(self, dev_id, lan_only):
        # The C++ contract is void, so failure must be visible to the trampoline.
        raise RuntimeError("vendor certificate installation is unsupported")

    def get_hms_snapshot(self, dev_id, file_name, callback):
        return NOT_SUPPORTED

    def command_ams_refresh_rfid(self, dev_id, ams_id, slot_id, sequence_id, lan_mode):
        return NOT_SUPPORTED

    def command_ams_calibrate(self, dev_id, ams_id, sequence_id, lan_mode):
        return NOT_SUPPORTED

    def command_ams_select_tray(self, dev_id, tray_id, sequence_id, lan_mode):
        return NOT_SUPPORTED

    def command_start_camera(self, dev_id):
        return NOT_SUPPORTED

    def command_xyz_abs(self, dev_id, sequence_id, lan_mode):
        return NOT_SUPPORTED

    def command_auto_leveling(self, dev_id, sequence_id, lan_mode):
        return NOT_SUPPORTED

    def set_server_callback(self, fn):
        return self._callback("server", fn)

    def set_on_ssdp_msg_fn(self, fn):
        return self._callback("ssdp", fn)

    def set_on_printer_connected_fn(self, fn):
        return self._callback("printer_connected", fn)

    def set_on_subscribe_failure_fn(self, fn):
        return self._callback("subscribe_failure", fn)

    def set_on_message_fn(self, fn):
        return self._callback("message", fn)

    def set_on_user_message_fn(self, fn):
        return self._callback("user_message", fn)

    def set_on_local_connect_fn(self, fn):
        return self._callback("local_connect", fn)

    def set_on_local_message_fn(self, fn):
        return self._callback("local_message", fn)

    def set_queue_on_main_fn(self, fn):
        return self._callback("queue", fn)
