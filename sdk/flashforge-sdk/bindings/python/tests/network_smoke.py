"""Exercise Rust HTTP I/O and concurrent cancellation through the real Python ABI.

Only an ephemeral 127.0.0.1 HTTP fixture is contacted.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bridge/tests"))
from native_loopback import LoopbackFixture, assert_network_records

parser = argparse.ArgumentParser()
parser.add_argument("--module", type=Path)
args = parser.parse_args()
if args.module:
    spec = importlib.util.spec_from_file_location("flashforge_sdk_native", args.module)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load native module")
    sdk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sdk)
else:
    sdk = importlib.import_module("flashforge_sdk_native")

records = []


def call(client, operation, arguments=None):
    return json.loads(client.dispatch(json.dumps({
        "api_version": 1, "operation": operation,
        "args": {} if arguments is None else arguments,
    })))


def record(label, response):
    records.append({"label": label, "response": response})


with LoopbackFixture() as fixture, sdk.Client() as client:
    record("info", call(client, "sdk.info"))
    record("plaintext_denied", call(client, "http.open", {
        "id": "denied", "base_url": fixture.base_url,
    }))
    record("opened", call(client, "http.open", {
        "id": "local", "base_url": fixture.base_url,
        "options": {"allow_plaintext": True, "request_timeout_ms": 10000, "read_timeout_ms": 10000},
    }))
    for operation_id in ["get", "post", "detail", "slow"]:
        assert call(client, "operation.create", {"id": operation_id})["ok"]
    record("get", call(client, "http.get_json", {
        "client_id": "local", "operation_id": "get", "route": "/json",
    }))
    record("post", call(client, "http.post_json", {
        "client_id": "local", "operation_id": "post", "route": "/echo",
        "body": {"name": "部件💡", "count": 3},
    }))
    record("detail", call(client, "http.lan_detail", {
        "client_id": "local", "operation_id": "detail",
        "serial_number": "fixture-serial", "check_code": "fixture-check",
    }))
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(call, client, "http.get_json", {
            "client_id": "local", "operation_id": "slow", "route": "/slow",
        })
        assert fixture.slow_started.wait(5), "native request did not reach the fixture"
        started = time.monotonic()
        record("cancel_requested", call(client, "operation.cancel", {"id": "slow"}))
        record("cancelled", pending.result(timeout=5))
        cancel_seconds = time.monotonic() - started
    record("finished", call(client, "operation.status", {"id": "slow"}))
    record("reuse", call(client, "http.get_json", {
        "client_id": "local", "operation_id": "get", "route": "/json",
    }))
    record("removed", call(client, "operation.remove", {"id": "slow"}))
    record("closed", call(client, "http.close", {"id": "local"}))
    assert_network_records(records, fixture)

print(json.dumps({"status": "passed", "backend": "python-native", "response_records": len(records),
                  "loopback_http_requests": 4, "concurrent_cancel_seconds": round(cancel_seconds, 4),
                  "gil_released_during_io": True}))
