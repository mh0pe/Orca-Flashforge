"""Explicit conversion to the stable host's inherited DeviceManager JSON.

Unmapped source fields remain under ``flashforge`` for inspection. Unknown or
absent values never become measured zeroes, ready states, or successful jobs.
"""

import copy
import json
import math
from urllib.parse import urlsplit

from .constants import AgentError, INVALID_RESULT, NOT_AVAILABLE, NOT_SUPPORTED
from .config import finite_number, integer, text


STATE_MAP = {
    "ready": "IDLE", "busy": "PREPARE", "calibrate_doing": "PREPARE",
    "error": "FAILED", "heating": "PREPARE", "printing": "RUNNING",
    "pausing": "RUNNING", "pause": "PAUSE", "canceling": "RUNNING",
    "cancel": "FAILED", "completed": "FINISH",
}


def telemetry_message(telemetry: dict) -> dict:
    snapshot = telemetry.get("snapshot", {})
    print_state = {"command": "push_status", "msg": 0, "support_mqtt_alive": True}
    status = snapshot.get("status")
    if status is not None:
        print_state["gcode_state"] = STATE_MAP.get(status, "UNKNOWN")
    for source, target in {
        "right_temperature": "nozzle_temper",
        "right_target_temperature": "nozzle_target_temper",
        "bed_temperature": "bed_temper",
        "bed_target_temperature": "bed_target_temper",
        "chamber_temperature": "chamber_temper",
    }.items():
        value = snapshot.get(source)
        if value is not None:
            print_state[target] = value
    progress = snapshot.get("print_progress")
    if progress is not None:
        print_state["mc_percent"] = int(math.floor(progress * 100 + 0.5))
    remaining_seconds = snapshot.get("estimated_time")
    if remaining_seconds is not None:
        # Retained Flashforge UI uses estimatedTime as remaining seconds.
        # Stable Orca parses this field as an integer number of minutes.
        print_state["mc_remaining_time"] = math.ceil(remaining_seconds / 60)
    # DeviceManager gates its send dialog on storage state. A reported capacity
    # is evidence of storage; absent capacity is deliberately not asserted.
    if snapshot.get("remaining_disk_space") is not None:
        print_state["sdcard"] = True
        print_state["support_send_to_sd"] = True
    return {"print": print_state, "flashforge": copy.deepcopy(telemetry)}


def discovery_message(device: dict, configured: dict | None = None) -> dict:
    configured = configured or {}
    mode = device.get("connection_mode")
    if mode != 0:
        raise AgentError(NOT_AVAILABLE, "only explicitly advertised LAN devices are exposed")
    binding = device.get("binding_status")
    if binding not in (0, 1):
        raise AgentError(NOT_AVAILABLE, "unknown device binding state")
    host = text(device.get("ip_address"), "device address")
    port = integer(device.get("port"), "device port", 1, 65535)
    return {
        "dev_name": text(device.get("name"), "device name"),
        "dev_id": text(device.get("serial_number"), "serial_number"),
        "dev_ip": f"{host}:{port}",
        # No product-id-to-model mapping has been established. A host-owned
        # configured model is used when present, otherwise the field is empty.
        "dev_type": configured.get("model", ""),
        "dev_signal": "", "connect_type": "lan",
        "bind_state": "free" if binding == 0 else "occupied",
        "flashforge": copy.deepcopy(device),
    }


def camera_mode(telemetry):
    url = telemetry.get("camera_stream_url")
    if not isinstance(url, str) or not url:
        return "None_", ""
    parsed = urlsplit(url)
    if not parsed.hostname or parsed.scheme not in {"http", "https", "rtsp"}:
        return "None_", ""
    return {"http": "HTTP", "https": "HTTPS", "rtsp": "RTSP"}[parsed.scheme], url


def temperature_command(telemetry, heater, value):
    value = finite_number(value, "temperature", 0, 500)
    if value != int(value):
        raise AgentError(INVALID_RESULT, "host heater targets must use whole degrees to match the scalar wire value")
    value = int(value)
    snapshot = telemetry.get("snapshot", {})
    keys = {
        "platform": "bed_target_temperature", "right_nozzle": "right_target_temperature",
        "left_nozzle": "left_target_temperature", "chamber": "chamber_target_temperature",
    }
    targets = {output: snapshot.get(source) for output, source in keys.items()}
    nozzles = telemetry.get("nozzles", {}).get("target_temperatures")
    count = telemetry.get("nozzles", {}).get("declared_count")
    if any(item is None for item in targets.values()) or nozzles is None or count is None or len(nozzles) != count:
        raise AgentError(NOT_AVAILABLE, "complete current heater targets are required to preserve other setpoints")
    if heater not in {"platform", "right_nozzle"}:
        raise AgentError(NOT_SUPPORTED, "this heater has no qualified host mapping")
    if heater == "right_nozzle" and count != 1:
        raise AgentError(NOT_AVAILABLE, "multi-nozzle index mapping needs a qualified model profile")
    targets[heater] = value
    targets["nozzles"] = [value] if heater == "right_nozzle" else list(nozzles)
    return {"kind": "temperature", "parameters": targets}


def control_request(message: str, telemetry: dict):
    root = json.loads(message)
    if not isinstance(root, dict):
        raise AgentError(INVALID_RESULT, "command envelope must be an object")
    if isinstance(root.get("pushing"), dict) and root["pushing"].get("command") == "pushall":
        return "refresh", None
    if isinstance(root.get("info"), dict) and root["info"].get("command") == "get_version":
        return "version", None
    command = root.get("print", {})
    if not isinstance(command, dict):
        raise AgentError(INVALID_RESULT, "print command must be an object")
    kind = command.get("command")
    if kind in {"pause", "resume", "stop"}:
        # The recovered LAN producer deliberately uses an empty job ID to mean
        # the current local job. This has a dedicated SDK operation, separate
        # from the connection command's required opaque JobId.
        return "current_job", {"action": {"pause": "pause", "resume": "continue", "stop": "cancel"}[kind]}
    if kind == "set_bed_temp":
        temperature_command(telemetry, "platform", command.get("temp"))
        return "temperature", {"heater": "platform", "value": command.get("temp")}
    if kind == "set_nozzle_temp":
        if command.get("extruder_index", 0) != 0:
            raise AgentError(NOT_SUPPORTED, "multi-nozzle index mapping is not qualified")
        temperature_command(telemetry, "right_nozzle", command.get("target_temp"))
        return "temperature", {"heater": "right_nozzle", "value": command.get("target_temp")}
    raise AgentError(NOT_SUPPORTED, "host command has no qualified Flashforge translation")


def print_options(params: dict, settings, *, print_now=False):
    if any(params.get(key) for key in ("task_vibration_cali", "auto_offset_cali", "task_ext_change_assist", "try_emmc_print")):
        raise AgentError(NOT_SUPPORTED, "requested vendor-specific print option is unsupported")
    extra = params.get("extra_options", "")
    document = json.loads(extra) if extra else {}
    if not isinstance(document, dict):
        raise AgentError(INVALID_RESULT, "extra_options must be a JSON object")
    selected = document.get("flashforge", {})
    if not isinstance(selected, dict) or set(selected) - {"gcode_tool_count", "material_mappings"}:
        raise AgentError(INVALID_RESULT, "invalid Flashforge print options")
    count = selected.get("gcode_tool_count", settings["gcode_tool_count"])
    if count is None:
        raise AgentError(NOT_AVAILABLE, "configure the G-code tool count explicitly before sending")
    count = integer(count, "gcode_tool_count", 1, 16)
    mappings = copy.deepcopy(selected.get("material_mappings", settings["material_mappings"]))
    if not isinstance(mappings, list) or len(mappings) > 256:
        raise AgentError(INVALID_RESULT, "material mappings must be a bounded list")
    expected = {"tool_id", "slot_id", "material_name", "tool_material_color", "slot_material_color"}
    for entry in mappings:
        if not isinstance(entry, dict) or set(entry) != expected:
            raise AgentError(INVALID_RESULT, "material mappings require explicit SDK fields")
        integer(entry["tool_id"], "tool_id", 0, count - 1)
        integer(entry["slot_id"], "slot_id", 0, 255)
        for key in expected - {"tool_id", "slot_id"}:
            text(entry[key], key, empty=True)
    use_station = bool(params.get("task_use_ams", False))
    if use_station and not mappings:
        raise AgentError(NOT_AVAILABLE, "material-station printing needs explicit Flashforge tool-to-slot mappings")
    options = {
        "print_now": print_now,
        "leveling_before_print": bool(params.get("task_bed_leveling", False)),
        "flow_calibration": bool(params.get("task_flow_cali", False)),
        "first_layer_inspection": bool(params.get("task_layer_inspect", False)),
        "time_lapse_video": bool(params.get("task_record_timelapse", False)),
        "use_material_station": use_station,
    }
    return options, count, mappings
