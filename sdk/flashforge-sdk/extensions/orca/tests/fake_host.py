"""Unit-test contract double only. This does not exercise Orca's embedded loader."""

from dataclasses import dataclass
import copy
import json
import sys
import threading
import time
import types


HOST = types.ModuleType("orca")
HOST.capabilities = []
HOST.permissions = []
HOST.storage = ""


class Base:
    def __init__(self):
        self.config = "{}"

    def get_config(self):
        return self.config


class PagesBase(Base):
    def __init__(self):
        super().__init__()
        self.posted_messages = []

    def post_message(self, value):
        self.posted_messages.append(copy.deepcopy(value))


@dataclass
class AgentInfo:
    id: str
    name: str
    version: str
    description: str


HOST.base = type("Package", (), {})
HOST.plugin = lambda value: value
HOST.register_capability = HOST.capabilities.append
HOST.request_permissions = lambda **kwargs: HOST.permissions.append(kwargs)
HOST.printer_agent = types.SimpleNamespace(
    PrinterAgentBase=Base, AgentInfo=AgentInfo,
    CameraStreamMode=types.SimpleNamespace(None_="none", HTTP="http", HTTPS="https", RTSP="rtsp"),
    FilamentSyncMode=types.SimpleNamespace(None_="none", Pull="pull", Subscription="subscription"),
)
HOST.pages = types.SimpleNamespace(PagesPluginCapabilityBase=PagesBase)
HOST.slicing = types.SimpleNamespace(SlicingPipelineCapabilityBase=Base,
                                    Step=types.SimpleNamespace(psGCodePostProcess="post_process"))
HOST.PluginResult = types.SimpleNamespace(RecoverableError="recoverable_error")
HOST.ExecutionResult = types.SimpleNamespace(
    success=lambda message, data="": types.SimpleNamespace(status="success", message=message, data=data),
    skipped=lambda message: types.SimpleNamespace(status="skipped", message=message),
    failure=lambda status, message: types.SimpleNamespace(status=status, message=message),
)
HOST.host = types.SimpleNamespace(plugin=types.SimpleNamespace(storage=lambda: HOST.storage))


def install():
    sys.modules["orca"] = HOST


TELEMETRY = {
    "snapshot": {"status": "ready", "firmware_version": "fixture-1", "print_progress": 0.125,
                 "estimated_time": 61, "print_duration": 7200, "right_temperature": 201.5,
                 "right_target_temperature": 205, "left_target_temperature": 0,
                 "bed_target_temperature": 60, "chamber_target_temperature": 0,
                 "bed_temperature": 59.5, "remaining_disk_space": 1},
    "nozzles": {"declared_count": 1, "target_temperatures": [205]},
    "capabilities": {"move_control": 1},
}


class NativeOwner:
    def __init__(self):
        self.clients = []
        self.calls = []
        self.telemetry = copy.deepcopy(TELEMETRY)
        self.block_upload = threading.Event()
        self.release_upload = threading.Event()
        self.upload_started = threading.Event()
        self.start_error = False
        self.apply_temperature = True
        self.temperature_error = False
        self.discovery_devices = []
        self.lock = threading.Lock()

    def factory(self):
        client = FakeNative(self)
        self.clients.append(client)
        return client

    def operations(self):
        with self.lock:
            return [operation for operation, _ in self.calls]


class FakeNative:
    def __init__(self, owner):
        self.owner = owner
        self.closed = False
        self.tokens = {}
        self.lock = threading.Lock()

    def dispatch(self, raw):
        request = json.loads(raw)
        operation, args = request["operation"], request["args"]
        with self.owner.lock:
            self.owner.calls.append((operation, copy.deepcopy(args)))
        try:
            result = self._handle(operation, args)
            response = {"api_version": 1, "ok": True, "result": result}
        except NativeFailure as error:
            response = {"api_version": 1, "ok": False, "error": {"code": str(error), "message": "synthetic error"}}
        return json.dumps(response)

    def _handle(self, operation, args):
        if self.closed:
            raise NativeFailure("client_closed")
        if operation == "sdk.info":
            return {"api_version": 1, "network_enabled": True}
        if operation == "operation.create":
            self.tokens[args["id"]] = threading.Event()
            return {"id": args["id"]}
        if operation == "operation.cancel":
            self.tokens[args["id"]].set()
            return {"cancellation_requested": True}
        if operation == "operation.remove":
            self.tokens.pop(args["id"], None)
            return {"removed": True}
        if operation == "operation.status":
            return {"phase": "running", "transfer": {"processed_bytes": 3, "total_bytes": 10}}
        if operation == "http.open":
            return {"id": "lan"}
        if operation.startswith("http.lan_") or operation == "discovery.discover":
            cancellation = self.tokens[args["operation_id"]]
            if cancellation.is_set():
                raise NativeFailure("cancelled")
            if operation == "http.lan_detail":
                return copy.deepcopy(self.owner.telemetry)
            if operation == "http.lan_upload_gcode":
                self.owner.upload_started.set()
                if self.owner.block_upload.is_set():
                    while not self.owner.release_upload.wait(0.005):
                        if cancellation.is_set() or self.closed:
                            raise NativeFailure("cancelled")
            if operation == "http.lan_print_gcode" and self.owner.start_error:
                raise NativeFailure("http_error")
            if operation == "http.lan_control" and args["command"]["kind"] == "temperature" and self.owner.apply_temperature:
                targets = args["command"]["parameters"]
                self.owner.telemetry["snapshot"].update(right_target_temperature=targets["right_nozzle"],
                                                        bed_target_temperature=targets["platform"])
                self.owner.telemetry["nozzles"]["target_temperatures"] = targets["nozzles"]
            if operation == "http.lan_control" and args["command"]["kind"] == "temperature" and self.owner.temperature_error:
                raise NativeFailure("http_error")
            if operation == "discovery.discover":
                return {"devices": copy.deepcopy(self.owner.discovery_devices)}
            return {"status": 200, "body": {"code": 0}}
        raise AssertionError("unexpected fake operation " + operation)

    def close(self):
        self.closed = True
        for cancellation in tuple(self.tokens.values()):
            cancellation.set()


class NativeFailure(Exception):
    pass


def wait_until(predicate, timeout=3):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError("fixture condition did not become true")
        time.sleep(0.005)
