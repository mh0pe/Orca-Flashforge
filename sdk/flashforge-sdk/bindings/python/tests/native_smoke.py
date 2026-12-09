"""Exercise the compiled native extension, not a Python substitute.

python native_smoke.py --module /absolute/path/libflashforge_sdk_native.so
python native_smoke.py --expect-network  # after installing a default-feature wheel
"""
import argparse
import concurrent.futures
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

parser = argparse.ArgumentParser()
parser.add_argument("--module", type=Path)
parser.add_argument("--expect-network", action="store_true")
args, unittest_args = parser.parse_known_args()
if args.module:
    spec = importlib.util.spec_from_file_location("flashforge_sdk_native", args.module)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load native module")
    sdk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sdk)
else:
    sdk = importlib.import_module("flashforge_sdk_native")


def request(client, operation, arguments=None):
    return json.loads(client.dispatch(json.dumps({
        "api_version": 1, "request_id": "native-smoke", "operation": operation,
        "args": {} if arguments is None else arguments,
    })))


class NativeSmoke(unittest.TestCase):
    def setUp(self):
        self.client = sdk.Client(offline=True)

    def tearDown(self):
        self.client.close()

    def start_job(self, job_id="job"):
        self.assertEqual(request(self.client, "session.start")["result"]["generation"], 1)
        self.assertTrue(request(self.client, "session.connected", {"generation": 1})["ok"])
        self.assertTrue(request(self.client, "job.create", {"generation": 1, "job_id": job_id})["ok"])

    def test_native_module_and_version(self):
        self.assertEqual(sdk.API_VERSION, 1)
        backend = sdk
        if not str(backend.__file__).endswith((".so", ".pyd", ".dll", ".dylib")):
            backend = importlib.import_module("flashforge_sdk_native.flashforge_sdk_native")
        self.assertTrue(str(backend.__file__).endswith((".so", ".pyd", ".dll", ".dylib")))
        self.assertIs(sdk.Client, backend.Client)
        info = request(self.client, "sdk.info")
        self.assertEqual(info["api_version"], 1)
        self.assertEqual(info["request_id"], "native-smoke")
        self.assertIn("codec.decode_device_detail", info["result"]["operations"])
        self.assertFalse(info["result"]["network_enabled"])

    def test_actual_codec_and_unicode(self):
        decoded = request(self.client, "codec.decode_device_detail", {
            "dialect": "lan_http", "payload": {"printProgress": 0.25, "printDuration": 0},
        })["result"]
        self.assertEqual(decoded["print_progress"], 0.25)
        self.assertEqual(decoded["print_duration"], 0)
        self.assertIsNone(decoded["reported_cumulative_print_seconds"])
        encoded = request(self.client, "codec.encode_cloud_local_file_job", {
            "device_id": "厂牌/💡", "file_name": "部件💡.gcode", "gcode_tool_count": 0,
        })["result"]
        self.assertEqual(encoded["deviceID"], "厂牌/💡")
        self.assertEqual(encoded["fileName"], "部件💡.gcode")
        self.assertFalse(encoded["printNow"])

    def test_transfer_completion_is_not_printing(self):
        self.start_job()
        result = request(self.client, "job.apply", {
            "generation": 1, "job_id": "job", "observation": {
                "kind": "transfer_completed", "data": {"transferred_bytes": 8},
            },
        })["result"]
        self.assertTrue(result["snapshot"]["transfer_completed"])
        self.assertEqual(result["snapshot"]["execution"], "unknown")
        self.assertEqual(result["remote_outcome"], "unknown")

    def test_cancellation_retains_unknown_remote_outcome(self):
        self.start_job()
        result = request(self.client, "job.apply", {
            "generation": 1, "job_id": "job", "observation": {"kind": "local_cancellation_confirmed"},
        })["result"]
        self.assertEqual(result["cancellation_outcome"], "local_stopped_remote_unknown")

    def test_clients_have_independent_state(self):
        request(self.client, "session.start")
        with sdk.Client(offline=True) as other:
            self.assertEqual(request(other, "session.state")["result"]["phase"], "closed")
            self.assertEqual(request(other, "session.start")["result"]["generation"], 1)
        self.assertTrue(other.closed)

    def test_concurrent_native_calls(self):
        request(self.client, "session.start")
        request(self.client, "session.connected", {"generation": 1})
        def create(index):
            return request(self.client, "job.create", {"generation": 1, "job_id": "parallel-" + str(index)})
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            outputs = list(pool.map(create, range(32)))
        self.assertTrue(all(output["ok"] for output in outputs))
        self.assertEqual({output["result"]["snapshot"]["job_id"] for output in outputs},
                         {"parallel-" + str(index) for index in range(32)})

    def test_invalid_requests_do_not_cross_native_boundary_as_panics(self):
        for text, code in [
            ("not JSON", "invalid_request"),
            ('{"api_version":2,"operation":"sdk.info","args":{}}', "unsupported_api_version"),
            ("x" * (2 * 1024 * 1024 + 1), "request_too_large"),
        ]:
            self.assertEqual(json.loads(self.client.dispatch(text))["error"]["code"], code)
        invalid = request(self.client, "session.connected", {"generation": 0})
        self.assertEqual(invalid["error"]["code"], "invalid_arguments")

    def test_close_is_idempotent(self):
        self.client.close()
        self.client.close()
        self.assertTrue(self.client.closed)
        self.assertEqual(request(self.client, "sdk.info")["error"]["code"], "client_closed")

    def test_default_backend_capabilities(self):
        with sdk.Client() as native:
            info = request(native, "sdk.info")["result"]
            if args.expect_network:
                self.assertTrue(info["network_enabled"])
                self.assertTrue(any(op.startswith("http.") for op in info["operations"]))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *unittest_args], verbosity=2)
