"""Host-owned configuration. Pairing codes are supplied through connection params."""

from dataclasses import dataclass
import copy
import ipaddress
import json
import math
from urllib.parse import urlsplit

from .constants import AgentError, INVALID_RESULT, NOT_AVAILABLE


DEFAULT_CONFIG = {
    "schema_version": 1,
    "allow_plaintext": False,
    "poll_interval_seconds": 2.0,
    "request_timeout_ms": 10000,
    "shutdown_timeout_seconds": 2.0,
    "max_upload_bytes": 1024 * 1024 * 1024,
    "gcode_tool_count": None,
    "material_mappings": [],
    "devices": [],
    "saved_device_metadata": [],
    "discovery": None,
}


def finite_number(value, name, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AgentError(INVALID_RESULT, f"{name} must be a number")
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise AgentError(INVALID_RESULT, f"{name} is outside its permitted range")
    return value


def integer(value, name, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, int):
        raise AgentError(INVALID_RESULT, f"{name} must be an integer")
    return int(finite_number(value, name, minimum, maximum))


def text(value, name, *, empty=False, maximum=1024):
    if not isinstance(value, str) or (not empty and not value):
        raise AgentError(INVALID_RESULT, f"{name} must be a string")
    if len(value.encode("utf-8")) > maximum or any(ord(c) < 32 for c in value):
        raise AgentError(INVALID_RESULT, f"{name} contains invalid characters or is too long")
    return value


def endpoint(host: str, port: str = "", use_ssl: bool = False) -> str:
    """Accept a bare host with optional port, without credentials, paths or queries."""
    host = text(host, "host")
    if "://" in host or any(c in host for c in "/\\?#@"):
        raise AgentError(INVALID_RESULT, "host must be a bare address without a URL path")
    if isinstance(use_ssl, bool) is False:
        raise AgentError(INVALID_RESULT, "use_ssl must be a boolean")
    try:
        address = ipaddress.ip_address(host)
        authority = f"[{host}]" if address.version == 6 else host
    except ValueError:
        authority = host
    parsed = urlsplit("//" + authority)
    if not parsed.hostname or parsed.username or parsed.password:
        raise AgentError(INVALID_RESULT, "invalid printer host")
    embedded_port = parsed.port
    if port:
        port_number = integer(int(port), "port", 1, 65535)
        if embedded_port is not None and embedded_port != port_number:
            raise AgentError(INVALID_RESULT, "conflicting printer ports")
    else:
        port_number = embedded_port or (443 if use_ssl else 80)
    hostname = parsed.hostname
    if ":" in hostname:
        hostname = f"[{hostname}]"
    return f"{'https' if use_ssl else 'http'}://{hostname}:{port_number}"


@dataclass(frozen=True)
class Settings:
    values: dict

    @classmethod
    def parse(cls, serialized: str):
        values = json.loads(serialized)
        if not isinstance(values, dict) or set(values) - set(DEFAULT_CONFIG):
            raise AgentError(INVALID_RESULT, "invalid Flashforge configuration fields")
        result = copy.deepcopy(DEFAULT_CONFIG)
        result.update(values)
        if result["schema_version"] != 1 or isinstance(result["schema_version"], bool):
            raise AgentError(INVALID_RESULT, "unsupported configuration version")
        if not isinstance(result["allow_plaintext"], bool):
            raise AgentError(INVALID_RESULT, "allow_plaintext must be a boolean")
        finite_number(result["poll_interval_seconds"], "poll interval", 0.2, 60)
        finite_number(result["shutdown_timeout_seconds"], "shutdown timeout", 0.1, 2.5)
        integer(result["request_timeout_ms"], "request timeout", 100, 60000)
        integer(result["max_upload_bytes"], "upload limit", 1, 1024 * 1024 * 1024)
        if result["gcode_tool_count"] is not None:
            integer(result["gcode_tool_count"], "gcode_tool_count", 1, 16)
        if not isinstance(result["material_mappings"], list):
            raise AgentError(INVALID_RESULT, "material_mappings must be a list")
        devices = result["devices"]
        if not isinstance(devices, list) or len(devices) > 256:
            raise AgentError(INVALID_RESULT, "devices must be a bounded list")
        seen = set()
        for device in devices:
            if not isinstance(device, dict) or set(device) - {"serial_number", "host", "port", "name", "model", "use_ssl"}:
                raise AgentError(INVALID_RESULT, "invalid device configuration fields")
            serial = text(device.get("serial_number"), "serial_number")
            if serial in seen:
                raise AgentError(INVALID_RESULT, "duplicate device serial_number")
            seen.add(serial)
            endpoint(device.get("host"), str(device.get("port", "")), device.get("use_ssl", False))
            text(device.get("name", serial), "device name")
            text(device.get("model", ""), "model", empty=True)
        saved = result["saved_device_metadata"]
        if not isinstance(saved, list) or len(saved) > 256:
            raise AgentError(INVALID_RESULT, "saved device metadata must be a bounded list")
        seen = set()
        for device in saved:
            if not isinstance(device, dict) or set(device) != {"device_id", "name", "placement", "product_id"}:
                raise AgentError(INVALID_RESULT, "invalid saved device metadata fields")
            identity = text(device["device_id"], "saved device ID")
            if identity in seen:
                raise AgentError(INVALID_RESULT, "duplicate saved device identity")
            seen.add(identity)
            text(device["name"], "saved device name", empty=True)
            if device["placement"] is not None:
                text(device["placement"], "saved device placement", empty=True)
            if device["product_id"] is not None:
                integer(device["product_id"], "saved product ID", 0, 65535)
        discovery = result["discovery"]
        if discovery is not None:
            if not isinstance(discovery, dict):
                raise AgentError(INVALID_RESULT, "discovery must be an object or null")
            expected = {"bind_address", "targets", "probe_trailing_bytes", "timeout_ms", "max_devices", "max_datagrams"}
            if set(discovery) != expected:
                raise AgentError(INVALID_RESULT, "discovery must explicitly specify all bounds and probe bytes")
            socket_address(discovery["bind_address"], allow_zero=True)
            targets = discovery["targets"]
            if not isinstance(targets, list) or not 1 <= len(targets) <= 16:
                raise AgentError(INVALID_RESULT, "discovery requires one to sixteen explicit targets")
            for target in targets:
                socket_address(target)
            tail = discovery["probe_trailing_bytes"]
            if not isinstance(tail, list) or len(tail) != 2:
                raise AgentError(INVALID_RESULT, "discovery probe requires exactly two bytes")
            for byte in tail:
                integer(byte, "probe byte", 0, 255)
            integer(discovery["timeout_ms"], "discovery timeout", 1, 60000)
            integer(discovery["max_devices"], "discovery device limit", 1, 4096)
            integer(discovery["max_datagrams"], "discovery datagram limit", 1, 65536)
        return cls(result)

    def __getitem__(self, key):
        return self.values[key]

    def device(self, serial):
        return next((item for item in self.values["devices"] if item["serial_number"] == serial), None)

    def permit_endpoint(self, url):
        if url.startswith("http:") and not self.values["allow_plaintext"]:
            raise AgentError(NOT_AVAILABLE, "enable allow_plaintext explicitly for printers without TLS")


def socket_address(value, *, allow_zero=False):
    value = text(value, "discovery socket address")
    host, port = value.rsplit(":", 1)
    ipaddress.IPv4Address(host)
    number = integer(int(port), "discovery port", 0 if allow_zero else 1, 65535)
    return host, number
