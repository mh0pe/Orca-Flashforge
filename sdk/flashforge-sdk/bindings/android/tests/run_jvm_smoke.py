"""Compile the Java wrapper and exercise the real JNI shared library on a JVM."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("--library", required=True, type=Path)
parser.add_argument("--javac", default=shutil.which("javac"))
parser.add_argument("--java", default=shutil.which("java"))
parser.add_argument("--expect-network", action="store_true")
args = parser.parse_args()
if not args.javac or not args.java:
    parser.error("javac and java are required")
root = Path(__file__).resolve().parents[1]
library = args.library.resolve(strict=True)
sources = [root / "src/main/java/io/github/mh0pe/flashforge/FlashforgeSdk.java",
           root / "tests/io/github/mh0pe/flashforge/NativeSmoke.java"]
with tempfile.TemporaryDirectory(prefix="flashforge-jni-smoke-") as tmp:
    subprocess.run([args.javac, "--release", "8", "-encoding", "UTF-8", "-d", tmp, *map(str, sources)], check=True)
    run = subprocess.run([args.java, "-Xms16m", "-Xmx128m", "-Xcheck:jni", "--enable-native-access=ALL-UNNAMED",
                          "-Djava.library.path=" + str(library.parent), "-cp", tmp,
                          "io.github.mh0pe.flashforge.NativeSmoke"], check=True, text=True,
                         encoding="utf-8", capture_output=True)
    if "WARNING in native method" in run.stderr or "WARNING in native method" in run.stdout:
        raise AssertionError("JVM JNI checking reported a native-method warning")
    records = [json.loads(line) for line in run.stdout.splitlines() if line.strip()]
    results = {item["label"]: item for item in records}
    def response(label):
        return results[label]["response"]
    assert response("info")["result"]["api_version"] == 1
    assert response("info")["result"]["network_enabled"] is False
    assert response("started")["result"]["generation"] == 1
    assert response("second_initial")["result"]["phase"] == "closed"
    assert response("connected")["result"]["phase"] == "active"
    assert response("created")["result"]["snapshot"]["job_id"] == "job"
    assert response("transferred")["result"]["snapshot"]["transfer_completed"] is True
    assert response("transferred")["result"]["snapshot"]["execution"] == "unknown"
    assert response("cancelled_local")["result"]["cancellation_outcome"] == "local_stopped_remote_unknown"
    assert response("codec")["result"]["print_progress"] == 0.25
    assert response("codec")["result"]["print_duration"] == 0
    assert response("codec")["result"]["reported_cumulative_print_seconds"] is None
    assert response("unicode")["result"]["deviceID"] == "厂牌/💡"
    assert response("unicode")["result"]["fileName"] == "部件💡.gcode"
    assert response("unicode")["result"]["printNow"] is False
    assert response("malformed")["error"]["code"] == "invalid_request"
    assert response("version")["error"]["code"] == "unsupported_api_version"
    for index in range(32):
        assert response("parallel_" + str(index))["result"]["snapshot"]["job_id"] == "parallel-" + str(index)
    assert results["closed"]["wrapper_rejected"] is True
    if args.expect_network:
        info = response("default_info")["result"]
        assert info["network_enabled"] is True
        assert any(op.startswith("http.") for op in info["operations"])
    print(json.dumps({"status": "passed", "response_records": len(records), "parallel_requests": 32,
                      "jni_checks": True, "network_expected": args.expect_network,
                      "library": str(library), "sha256": hashlib.sha256(library.read_bytes()).hexdigest()}))
