#!/usr/bin/env python3
"""Bind the review APK, packaged extension and actual build/test evidence."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main(args):
    receipt = {"schema_version": 1, "status": "failed", "commit": args.commit,
               "generated_at_utc": datetime.now(timezone.utc).isoformat(),
               "application_runtime_executed": False, "physical_printer_tested": False,
               "openscad_bundled": False, "build_result": args.build_result,
               "unit_tests_result": args.unit_tests_result, "files": {}}
    try:
        preparation = json.loads(args.preparation.read_text())
        native = json.loads(args.native_receipt.read_text())
        receipt.update(preparation=preparation, native_extension=native)
        if preparation["status"] != "passed" or native["status"] != "passed":
            raise ValueError("source preparation or native extension build did not pass")
        if args.build_result != "success" or args.unit_tests_result != "success":
            raise ValueError("application build or JVM unit tests did not pass")
        apks = sorted(args.apk_directory.glob("*.apk"))
        if len(apks) != 1:
            raise ValueError("expected exactly one review APK")
        apk = apks[0]
        with zipfile.ZipFile(apk) as archive:
            names = set(archive.namelist())
            required = {"lib/arm64-v8a/liborca_jni.so", "lib/arm64-v8a/libpython3.12.so",
                        "assets/extensions/manifest.json"}
            if not required <= names:
                raise ValueError("review APK lacks the native host, Python runtime or extension manifest")
            manifest = json.loads(archive.read("assets/extensions/manifest.json"))
            name = manifest["filename"]
            if Path(name).name != name or not name.endswith("-android_29_arm64_v8a.whl"):
                raise ValueError("packaged extension filename does not match the Android ABI")
            wheel = archive.read("assets/extensions/" + name)
            if len(wheel) != manifest["bytes"] or hashlib.sha256(wheel).hexdigest() != manifest["sha256"]:
                raise ValueError("packaged extension does not match its manifest")
            expected = native["files"].get(name)
            if expected is None or expected["sha256"] != manifest["sha256"]:
                raise ValueError("APK extension differs from the recorded native build")
            receipt["packaged_extension"] = manifest
        reports = sorted(args.test_reports.rglob("TEST-*.xml"))
        if not reports:
            raise ValueError("no JVM unit test results were produced")
        totals = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
        for report in reports:
            root = ET.parse(report).getroot()
            suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
            for suite in suites:
                for key in totals:
                    totals[key] += int(suite.attrib.get(key, "0"))
            receipt["files"][str(report)] = {"sha256": sha(report), "bytes": report.stat().st_size}
        receipt["jvm_tests"] = totals
        if not totals["tests"] or totals["failures"] or totals["errors"]:
            raise ValueError("JVM unit tests contain failures or no executed cases")
        receipt["files"][apk.name] = {"sha256": sha(apk), "bytes": apk.stat().st_size}
        receipt["status"] = "passed"
        return 0
    except Exception as error:
        receipt["error"] = f"{type(error).__name__}: {error}"
        return 1
    finally:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preparation", type=Path, required=True)
    parser.add_argument("--native-receipt", type=Path, required=True)
    parser.add_argument("--apk-directory", type=Path, required=True)
    parser.add_argument("--test-reports", type=Path, required=True)
    parser.add_argument("--build-result", required=True)
    parser.add_argument("--unit-tests-result", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(main(parser.parse_args()))
