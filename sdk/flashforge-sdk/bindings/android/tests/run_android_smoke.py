#!/usr/bin/env python3
"""Run real SDK JNI contracts in an already booted x86_64 Android emulator.

The harness uses DEX and ART's app_process64, not a desktop JVM or an installed
APK. It makes only loopback requests through one owned adb reverse mapping.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import queue
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bridge/tests"))
from native_loopback import LoopbackFixture, assert_network_records


ROOT = Path(__file__).resolve().parents[1]
JNI_ERRORS = ("JNI DETECTED ERROR", "JNI WARNING", "JNI ERROR", "WARNING in native method")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def checked(command, *, timeout=60):
    result = subprocess.run(command, text=True, encoding="utf-8", errors="replace",
                            capture_output=True, check=False, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"command failed ({result.returncode}): {shlex.join(map(str, command))}\n{result.stdout}\n{result.stderr}")
    return result.stdout.strip()


def android_x86_64_elf(path: Path) -> dict:
    with path.open("rb") as stream:
        header = stream.read(64)
    if len(header) != 64 or header[:7] != b"\x7fELF\x02\x01\x01":
        raise ValueError("Android runtime qualification requires a 64-bit little-endian ELF library")
    kind, machine = struct.unpack_from("<HH", header, 16)
    if kind != 3 or machine != 62:
        raise ValueError("Android runtime qualification requires an x86_64 ET_DYN library")
    return {"elf_class": 64, "endianness": "little", "machine": machine, "type": kind}


def assert_offline_records(records):
    if len(records) != 45:
        raise AssertionError(f"expected 45 offline response records, received {len(records)}")
    results = {item["label"]: item for item in records}
    if len(results) != len(records):
        raise AssertionError("offline response labels must be unique")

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
    info = response("default_info")["result"]
    assert info["network_enabled"] is True
    assert "http.lan_detail" in info["operations"]


def latest_sdk_file(root: Path, pattern: str) -> Path:
    candidates = list(root.glob(pattern))
    if not candidates:
        raise ValueError(f"required Android SDK tool is missing: {pattern}")

    def version_key(path):
        return tuple(int(part) for part in path.parent.name.replace("android-", "").split(".") if part.isdigit())

    return max(candidates, key=version_key).resolve()


def build_dex(args, temporary: Path) -> tuple[Path, dict]:
    if not args.javac:
        raise ValueError("javac is required; a JRE alone cannot build the Android harness")
    sdk_root = args.sdk_root.resolve(strict=True)
    android_jar = args.android_jar.resolve(strict=True) if args.android_jar else latest_sdk_file(sdk_root, "platforms/android-*/android.jar")
    d8 = args.d8 or str(latest_sdk_file(sdk_root, "build-tools/*/d8"))
    sources = [ROOT / "src/main/java/io/github/mh0pe/flashforge/FlashforgeSdk.java",
               *[ROOT / "tests/io/github/mh0pe/flashforge" / (name + ".java")
                 for name in ("NativeSmoke", "NativeNetworkSmoke", "AndroidRuntimeSmoke")]]
    classes = temporary / "classes"
    classes.mkdir()
    checked([args.javac, "--release", "8", "-encoding", "UTF-8", "-d", str(classes), *map(str, sources)])
    class_jar = temporary / "classes.jar"
    with zipfile.ZipFile(class_jar, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(classes.rglob("*.class")):
            archive.write(path, path.relative_to(classes).as_posix())
    dex = temporary / "flashforge-smoke.jar"
    checked([d8, "--release", "--min-api", "26", "--lib", str(android_jar),
             "--output", str(dex), str(class_jar)], timeout=120)
    with zipfile.ZipFile(dex) as archive:
        if "classes.dex" not in archive.namelist():
            raise ValueError("D8 did not produce the expected DEX entrypoint")
    return dex, {"javac": checked([args.javac, "-version"]), "d8": checked([d8, "--version"]),
                 "android_jar": str(android_jar), "android_jar_sha256": sha256(android_jar),
                 "minimum_api": 26, "dex_sha256": sha256(dex),
                 "sources": {str(path.relative_to(ROOT)): sha256(path) for path in sources}}


def art_process(adb, remote_dir, mode, output_prefix: Path, *, fixture=None, base_url=None):
    arguments = [mode] + ([base_url] if base_url is not None else [])
    remote = ["env", "CLASSPATH=" + remote_dir + "/flashforge-smoke.jar",
              "LD_LIBRARY_PATH=" + remote_dir, "app_process64", "-Xms16m", "-Xmx128m", "-Xcheck:jni",
              "-Djava.library.path=" + remote_dir, "/system/bin",
              "--nice-name=" + Path(remote_dir).name, "io.github.mh0pe.flashforge.AndroidRuntimeSmoke", *arguments]
    process = subprocess.Popen([*adb, "shell", "-T", shlex.join(remote)], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, encoding="utf-8", errors="strict")
    output = queue.Queue()
    logs = {"stdout": [], "stderr": []}

    def reader(stream, kind):
        try:
            for line in stream:
                output.put((kind, line))
        except Exception as error:
            output.put(("reader_error", f"{kind}: {error}"))
        finally:
            output.put((kind, None))

    readers = [threading.Thread(target=reader, args=(process.stdout, "stdout"), daemon=True),
               threading.Thread(target=reader, args=(process.stderr, "stderr"), daemon=True)]
    for thread in readers:
        thread.start()
    records = []
    runtime = None
    done = set()
    deadline = time.monotonic() + 70
    try:
        while len(done) < 2:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Android runtime harness exceeded its deadline")
            try:
                kind, line = output.get(timeout=min(remaining, 15))
            except queue.Empty as error:
                raise TimeoutError("Android runtime emitted no output within 15 seconds") from error
            if kind == "reader_error":
                raise RuntimeError(line)
            if line is None:
                done.add(kind)
                continue
            logs[kind].append(line)
            if kind == "stderr":
                continue
            item = json.loads(line)
            if item.get("label") == "android_runtime":
                if runtime is not None or item.get("sdk_int", 0) < 26 or "x86_64" not in item.get("abis", "").split(","):
                    raise AssertionError("Android runtime identity is missing, duplicated or incompatible")
                if "dalvik" not in item.get("vm_name", "").lower():
                    raise AssertionError("the harness did not execute inside Android ART")
                runtime = item
            elif item.get("label") == "waiting_slow":
                if fixture is None or not fixture.slow_started.wait(5):
                    raise AssertionError("native HTTP request did not reach the loopback fixture before cancellation")
                process.stdin.write("cancel\n")
                process.stdin.flush()
            else:
                records.append(item)
        returncode = process.wait(timeout=5)
        if returncode != 0:
            raise AssertionError(f"Android runtime exited with {returncode}: {''.join(logs['stderr'])}")
        if runtime is None:
            raise AssertionError("Android runtime identity was not emitted")
        logcat = checked([*adb, "shell", "-T", "logcat -d -v threadtime --pid=" + str(int(runtime["pid"]))])
        output_prefix.with_name(output_prefix.name + ".logcat.txt").write_text(logcat + "\n", encoding="utf-8")
        diagnostics = "".join(logs["stderr"] + logs["stdout"]) + logcat
        if any(marker in diagnostics for marker in JNI_ERRORS):
            raise AssertionError("Android CheckJNI reported an error or native-method warning")
        return records, runtime
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()
        for thread in readers:
            thread.join(timeout=5)
        for kind in logs:
            output_prefix.with_name(output_prefix.name + "." + kind + ".txt").write_text("".join(logs[kind]), encoding="utf-8")


def run(args) -> int:
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    receipt = {"schema_version": 1, "suite": "android_art_jni_offline_and_loopback",
               "status": "failed", "started_at_utc": datetime.now(timezone.utc).isoformat(),
               "commit": os.environ.get("GITHUB_SHA"), "actual_android_runtime": False,
               "apk_installed": False, "physical_printer": False, "vendor_backend": False}
    adb = [args.adb] + (["-s", args.serial] if args.serial else [])
    remote_dir = "/data/local/tmp/flashforge-sdk-smoke-" + uuid.uuid4().hex
    remote_created = False
    reverse_port = None
    code = 1
    try:
        if sys.flags.optimize:
            raise ValueError("run this assertion-based qualification without Python -O")
        library = args.library.resolve(strict=True)
        receipt["library"] = {"path": str(library), "sha256": sha256(library), **android_x86_64_elf(library)}
        if checked([*adb, "get-state"]) != "device":
            raise ValueError("a booted emulator is required")
        if checked([*adb, "shell", "-T", "getprop ro.kernel.qemu"]) != "1":
            raise ValueError("qualification is restricted to an emulator, not a physical Android device")
        api = int(checked([*adb, "shell", "-T", "getprop ro.build.version.sdk"]))
        abis = checked([*adb, "shell", "-T", "getprop ro.product.cpu.abilist"])
        if api < 26 or "x86_64" not in abis.split(","):
            raise ValueError("the emulator must support x86_64 and Android API 26 or newer")
        receipt["emulator"] = {"serial": checked([*adb, "get-serialno"]), "api": api, "abis": abis,
                               "build_fingerprint": checked([*adb, "shell", "-T", "getprop ro.build.fingerprint"])}
        with tempfile.TemporaryDirectory(prefix="flashforge-android-art-") as temporary:
            dex, toolchain = build_dex(args, Path(temporary))
            receipt["harness"] = toolchain
            retained_dex = output.with_name(output.stem + "-harness.jar")
            shutil.copyfile(dex, retained_dex)
            receipt["harness"]["retained_dex"] = str(retained_dex)
            checked([*adb, "shell", "-T", shlex.join(["mkdir", remote_dir])])
            remote_created = True
            checked([*adb, "push", str(dex), remote_dir + "/flashforge-smoke.jar"])
            checked([*adb, "push", str(library), remote_dir + "/libflashforge_sdk_jni.so"])
            checked([*adb, "shell", "-T", shlex.join(["chmod", "0444", remote_dir + "/flashforge-smoke.jar"])])
            offline, offline_runtime = art_process(adb, remote_dir, "offline", output.with_name(output.stem + "-offline"))
            assert_offline_records(offline)
            receipt["offline"] = {"response_records": len(offline), "parallel_requests": 32, "runtime": offline_runtime}
            with LoopbackFixture() as fixture:
                allocated = checked([*adb, "reverse", "--no-rebind", "tcp:0", "tcp:" + str(fixture.server.server_port)])
                if not allocated.isdigit() or not 1 <= int(allocated) <= 65535:
                    raise ValueError("adb did not report the allocated reverse port")
                reverse_port = int(allocated)
                network, network_runtime = art_process(adb, remote_dir, "network", output.with_name(output.stem + "-network"),
                                                       fixture=fixture, base_url="http://127.0.0.1:" + allocated)
                if len(network) != 16 or len({item["label"] for item in network}) != 16:
                    raise AssertionError("expected exactly 16 unique native network response records")
                assert_network_records(network, fixture)
                receipt["network"] = {"response_records": len(network), "loopback_http_requests": 4,
                                      "concurrent_cancellation": True, "closed": True, "runtime": network_runtime}
            receipt.update(status="passed", actual_android_runtime=True, check_jni=True)
            code = 0
    except Exception as error:
        receipt["error"] = f"{type(error).__name__}: {error}"
        print(receipt["error"], file=sys.stderr)
    finally:
        cleanup_errors = []
        if reverse_port is not None:
            try:
                checked([*adb, "reverse", "--remove", "tcp:" + str(reverse_port)])
            except Exception as error:
                cleanup_errors.append(str(error))
        if remote_created:
            try:
                # The generated path is unique and owned only by this invocation.
                checked([*adb, "shell", "-T", shlex.join(["rm", "-rf", remote_dir])])
            except Exception as error:
                cleanup_errors.append(str(error))
        if cleanup_errors:
            receipt.update(status="failed", cleanup_errors=cleanup_errors)
            code = 1
        receipt["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt))
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--sdk-root", type=Path, default=Path(os.environ.get("ANDROID_SDK_ROOT", os.environ.get("ANDROID_HOME", "/missing-android-sdk"))))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--adb", default=shutil.which("adb") or "adb")
    parser.add_argument("--serial", default=os.environ.get("ANDROID_SERIAL"))
    parser.add_argument("--javac", default=shutil.which("javac"))
    parser.add_argument("--d8")
    parser.add_argument("--android-jar", type=Path)
    raise SystemExit(run(parser.parse_args()))
