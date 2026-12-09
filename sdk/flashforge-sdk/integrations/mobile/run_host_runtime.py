#!/usr/bin/env python3
"""Exercise the actual arm64 mobile APK on an isolated API30 translation AVD.

This uses Android's documented ARM64 native bridge in an x86_64 Google APIs
Android11 image. It does not use physical hardware or a vendor backend.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

APP = "io.github.baianced.orcastudio_android.debug"
TEST_CLASS = "app.orcaandroid.LocalExtensionHostTest"
TEST_METHOD = "localWheelPermissionsTelemetryCancellationAndIndependentLeases"


def inspect_instrumentation(output, exit_code):
    """Require the selected real host case, rather than only a summary count."""
    completed = re.search(r"OK \((\d+) tests?\)", output)
    if (exit_code != 0 or not completed or int(completed.group(1)) != 1
            or "FAILURES!!!" in output or "INSTRUMENTATION_FAILED" in output
            or "INSTRUMENTATION_CODE: -1" not in output):
        raise ValueError("the actual mobile host fixture did not report one completed passing test")
    status = {}
    passed = []
    for line in output.splitlines():
        field = re.fullmatch(r"INSTRUMENTATION_STATUS: (class|test)=(.*)", line.strip())
        if field:
            status[field.group(1)] = field.group(2)
        code = re.fullmatch(r"INSTRUMENTATION_STATUS_CODE: (-?\d+)", line.strip())
        if code:
            if status.get("class") or status.get("test"):
                if status != {"class": TEST_CLASS, "test": TEST_METHOD}:
                    raise ValueError("an unexpected Android instrumentation method was executed")
                value = int(code.group(1))
                if value == 0:
                    passed.append(TEST_METHOD)
                elif value != 1:
                    raise ValueError("the selected Android host fixture was failed, skipped or ignored")
            status = {}
    if passed != [TEST_METHOD]:
        raise ValueError("the selected Android host method has no unique completed pass record")
    return {"class": TEST_CLASS, "method": TEST_METHOD, "status": "passed"}

def sha(path):
    value = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""): value.update(block)
    return value.hexdigest()

def main(args):
    args.output.parent.mkdir(parents=True, exist_ok=True)
    receipt = {"schema_version": 1, "status": "failed", "runtime": "Android11 ARM64 native-bridge translation",
               "physical_device_used": False, "physical_printer_tested": False,
               "fixture_class": TEST_CLASS, "fixture_method": TEST_METHOD,
               "started_at_utc": datetime.now(timezone.utc).isoformat()}
    installed = []
    adb = []
    def command(values, *, timeout=30, check=True):
        result = subprocess.run(list(map(str, values)), text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=timeout, check=False)
        if check and result.returncode:
            raise RuntimeError(f"command failed ({result.returncode}): {result.stdout[-4000:]}")
        return result
    try:
        sdk = args.sdk_root.resolve(strict=True)
        executable = sdk / "platform-tools/adb"
        devices = command([executable, "devices"]).stdout.splitlines()[1:]
        serials = [line.split()[0] for line in devices if len(line.split()) == 2 and line.split()[1] == "device"]
        serial = args.serial or (serials[0] if len(serials) == 1 else None)
        if not serial or serial not in serials or not serial.startswith("emulator-"):
            raise ValueError("select exactly one running emulator; physical or ambiguous devices are refused")
        adb = [str(executable), "-s", serial]
        keys = ["ro.kernel.qemu", "ro.build.version.sdk", "ro.product.cpu.abilist", "ro.dalvik.vm.native.bridge", "ro.build.fingerprint"]
        properties = {key: command([*adb, "shell", "getprop", key]).stdout.strip() for key in keys}
        receipt.update(serial=serial, properties=properties)
        abis = properties["ro.product.cpu.abilist"].split(",")
        if properties["ro.kernel.qemu"] != "1" or properties["ro.build.version.sdk"] != "30":
            raise ValueError("this qualification requires the isolated Android11/API30 emulator")
        if not {"x86_64", "arm64-v8a"} <= set(abis) or properties["ro.dalvik.vm.native.bridge"] in {"", "0", "false"}:
            raise ValueError("the emulator does not report Android's ARM64 translation support")
        tools = sorted((sdk / "build-tools").glob("*/aapt2"), key=lambda p: tuple(map(int, re.findall(r"\d+", p.parent.name))))
        if not tools: raise ValueError("Android aapt2 is required")
        for path, expected in [(args.apk, APP), (args.test_apk, APP + ".test")]:
            path = path.resolve(strict=True)
            metadata = command([tools[-1], "dump", "badging", path]).stdout
            package = re.search(r"^package: name='([^']+)'", metadata, re.MULTILINE)
            if not package or package.group(1) != expected:
                raise ValueError("APK package does not match the reviewed debug application")
            if command([*adb, "shell", "pm", "list", "packages", expected]).stdout.strip():
                raise ValueError("the review package is already present; use a fresh emulator")
            receipt.setdefault("apks", {})[expected] = {"filename": path.name, "sha256": sha(path), "bytes": path.stat().st_size}
            if expected == APP:
                with zipfile.ZipFile(path) as archive:
                    libs = [name for name in archive.namelist() if name.startswith("lib/") and name.endswith("/liborca_jni.so")]
                    if libs != ["lib/arm64-v8a/liborca_jni.so"]:
                        raise ValueError("this gate must execute the actual ARM64 mobile core")
        for path, package in [(args.apk, APP), (args.test_apk, APP + ".test")]:
            command([*adb, "install", "--abi", "arm64-v8a", path.resolve()], timeout=120)
            installed.append(package)
        component = APP + ".test/androidx.test.runner.AndroidJUnitRunner"
        inventory = command([*adb, "shell", "pm", "list", "instrumentation"]).stdout
        if f"instrumentation:{component} (target={APP})" not in inventory:
            raise ValueError("instrumentation target differs from the installed review application")
        result = command([*adb, "shell", "am", "instrument", "--abi", "arm64-v8a", "-w", "-r", "-e", "class", TEST_CLASS + "#" + TEST_METHOD, component],
                         timeout=240, check=False)
        log = args.output.with_suffix(".instrumentation.log")
        log.write_text(result.stdout, encoding="utf-8")
        receipt.update(instrumentation_exit_code=result.returncode, instrumentation_log_sha256=sha(log))
        receipt["fixture_result"] = inspect_instrumentation(result.stdout, result.returncode)
        receipt.update(status="passed", instrumentation_tests=1, actual_mobile_host_executed=True,
                       native_arm64_hardware=False, desktop_contract_mock=False)
    except Exception as error:
        receipt["error"] = f"{type(error).__name__}: {error}"
    finally:
        if adb:
            try:
                output = command([*adb, "logcat", "-d", "-v", "threadtime", "-t", "2000"], check=False).stdout
                path = args.output.with_suffix(".logcat.log"); path.write_text(output, encoding="utf-8")
                receipt["logcat_sha256"] = sha(path)
            except Exception as error: receipt["logcat_error"] = type(error).__name__
        cleanup = []
        for package in reversed(installed):
            try:
                result = command([*adb, "uninstall", package], check=False)
                if result.returncode or "Success" not in result.stdout: cleanup.append(package)
            except Exception: cleanup.append(package)
        if cleanup: receipt.update(status="failed", cleanup_failed=cleanup)
        receipt["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt))
    return 0 if receipt["status"] == "passed" else 1

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--test-apk", type=Path, required=True)
    parser.add_argument("--sdk-root", type=Path, default=Path(os.environ.get("ANDROID_HOME", os.environ.get("ANDROID_SDK_ROOT", ""))))
    parser.add_argument("--serial")
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(main(parser.parse_args()))
