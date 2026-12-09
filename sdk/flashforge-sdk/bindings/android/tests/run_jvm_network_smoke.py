"""Exercise actual JNI HTTP I/O and concurrent cancellation against a loopback fixture."""
import argparse
import hashlib
import json
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bridge/tests"))
from native_loopback import LoopbackFixture, assert_network_records

parser = argparse.ArgumentParser()
parser.add_argument("--library", required=True, type=Path)
parser.add_argument("--javac", default=shutil.which("javac"))
parser.add_argument("--java", default=shutil.which("java"))
args = parser.parse_args()
if not args.javac or not args.java:
    parser.error("javac and java are required")
root = Path(__file__).resolve().parents[1]
library = args.library.resolve(strict=True)
sources = [root / "src/main/java/io/github/mh0pe/flashforge/FlashforgeSdk.java",
           root / "tests/io/github/mh0pe/flashforge/NativeNetworkSmoke.java"]
with tempfile.TemporaryDirectory(prefix="flashforge-jni-network-") as tmp, LoopbackFixture() as fixture:
    subprocess.run([args.javac, "--release", "8", "-encoding", "UTF-8", "-d", tmp, *map(str, sources)], check=True)
    process = subprocess.Popen([args.java, "-Xms16m", "-Xmx128m", "-Xcheck:jni", "--enable-native-access=ALL-UNNAMED",
                                "-Djava.library.path=" + str(library.parent), "-cp", tmp,
                                "io.github.mh0pe.flashforge.NativeNetworkSmoke", fixture.base_url],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, encoding="utf-8")
    output = queue.Queue()
    def read_output():
        for line in process.stdout:
            output.put(line)
        output.put(None)
    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    records = []
    try:
        while True:
            line = output.get(timeout=15)
            if line is None:
                break
            item = json.loads(line)
            if item["label"] == "waiting_slow":
                assert fixture.slow_started.wait(5), "native request did not reach the fixture"
                process.stdin.write("cancel\n")
                process.stdin.flush()
            else:
                records.append(item)
        returncode = process.wait(timeout=5)
        stderr = process.stderr.read()
        if returncode:
            raise AssertionError("JVM native test failed: " + stderr)
        assert "WARNING in native method" not in stderr, stderr
        assert_network_records(records, fixture)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        process.stdin.close()
        process.stdout.close()
        process.stderr.close()
        reader.join(timeout=5)
print(json.dumps({"status": "passed", "backend": "jni-native", "response_records": len(records),
                  "loopback_http_requests": 4, "concurrent_cancellation": True, "jni_checks": True,
                  "library": str(library), "sha256": hashlib.sha256(library.read_bytes()).hexdigest()}))
