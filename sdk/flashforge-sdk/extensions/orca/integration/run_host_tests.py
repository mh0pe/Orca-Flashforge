#!/usr/bin/env python3
"""Qualify a platform wheel in the real, rebuilt Orca host and upstream suite.

This runner deliberately has no mock-host fallback. The opt-in C++ fixture must
be present in CTest discovery and must pass in a freshly written JUnit report.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.parser import Parser
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile


HOST_TEST = "Flashforge wheel loads through the actual Orca printer-agent host"
UPSTREAM_COMMIT = "40c05129f566f3aef354ef4f9a6b3761fc678365"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def compatible_platform(tag: str) -> bool:
    machine = platform.machine().lower()
    machine = {"amd64": "x86_64", "aarch64": "arm64"}.get(machine, machine)
    for part in tag.split("."):
        if sys.platform == "win32":
            expected = {"x86_64": "win_amd64", "arm64": "win_arm64", "x86": "win32"}.get(machine)
            if part == expected:
                return True
        elif sys.platform == "darwin":
            if part.startswith("macosx_") and (part.endswith("_" + machine) or part.endswith("_universal2")):
                return True
        elif sys.platform.startswith("linux"):
            architecture = "aarch64" if machine == "arm64" else machine
            if part.startswith(("manylinux", "musllinux", "linux_")) and part.endswith("_" + architecture):
                return True
    return False


def select_wheel(directory: Path) -> tuple[Path, dict]:
    if not directory.is_dir():
        raise ValueError(f"wheel artifact directory is missing: {directory}")
    candidates = []
    for path in directory.rglob("flashforge_orca-*.whl"):
        match = re.fullmatch(r"flashforge_orca-[^-]+-cp312-abi3-(.+)\.whl", path.name)
        if match and compatible_platform(match.group(1)):
            candidates.append(path.resolve())
    if len(candidates) != 1:
        raise ValueError(f"expected exactly one compatible cp312-abi3 Flashforge platform wheel; found {len(candidates)}")
    wheel = candidates[0]
    with zipfile.ZipFile(wheel) as archive:
        metadata_names = [name for name in archive.namelist()
                          if re.fullmatch(r"flashforge_orca-[^/]+\.dist-info/METADATA", name)]
        if len(metadata_names) != 1:
            raise ValueError("platform wheel has no unique Flashforge distribution metadata")
        metadata = Parser().parsestr(archive.read(metadata_names[0]).decode("utf-8"))
        if metadata.get("Import-Name") != "flashforge_orca" or metadata.get_all("Requires-Dist"):
            raise ValueError("host wheel must have the explicit Flashforge entrypoint and no registry dependencies")
        if not any(name.startswith("flashforge_sdk_native/") and name.endswith((".so", ".pyd"))
                   for name in archive.namelist()):
            raise ValueError("platform wheel does not contain the native SDK extension")
        build_name = metadata_names[0].rsplit("/", 1)[0] + "/flashforge-build.json"
        build = json.loads(archive.read(build_name))
    return wheel, build


def parse_junit(path: Path) -> dict:
    root = ET.parse(path).getroot()
    cases = list(root.iter("testcase"))
    matches = [case for case in cases if case.get("name") == HOST_TEST]
    if len(matches) != 1:
        raise ValueError(f"JUnit must contain exactly one real Flashforge host test; found {len(matches)}")
    case = matches[0]
    if case.get("status", "run").lower() not in {"run", "passed"}:
        raise ValueError(f"Flashforge host test did not run: {case.get('status')}")
    if any(case.find(tag) is not None for tag in ("failure", "error", "skipped", "disabled")):
        raise ValueError("Flashforge host test failed or was skipped")
    return {
        "test_name": HOST_TEST,
        "passed": True,
        "time_seconds": case.get("time"),
        "suite_test_cases": len(cases),
        "suite_failures": sum(case.find("failure") is not None for case in cases),
        "suite_errors": sum(case.find("error") is not None for case in cases),
        "suite_skipped": sum(case.find("skipped") is not None for case in cases),
    }


def repository_root(explicit: Path | None) -> Path:
    candidates = [explicit] if explicit is not None else [Path.cwd(), *Path(__file__).resolve().parents]
    for candidate in candidates:
        if candidate is not None and (candidate / "scripts/run_unit_tests.sh").is_file():
            return candidate.resolve()
    raise ValueError("cannot find upstream scripts/run_unit_tests.sh; supply --repository")


def git_head(repository: Path) -> str | None:
    result = subprocess.run(["git", "-C", str(repository), "rev-parse", "HEAD"],
                            text=True, capture_output=True, check=False, timeout=30)
    return result.stdout.strip() if result.returncode == 0 else None


def file_stamp(path: Path):
    if not path.exists():
        return None
    stat = path.stat()
    return (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size)


def run(args) -> int:
    receipt = {
        "schema_version": 1,
        "suite": "actual_orca_embedded_host_and_upstream_release_tests",
        "status": "failed",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "upstream_commit": UPSTREAM_COMMIT,
        "ci_commit": os.environ.get("GITHUB_SHA"),
        "platform": platform.platform(),
        "python_version": sys.version,
        "actual_orca_loader": False,
        "physical_printer": False,
        "vendor_backend": False,
    }
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    exit_code = 1
    try:
        repository = repository_root(args.repository)
        test_dir = args.test_dir.resolve()
        if not test_dir.is_dir():
            raise ValueError(f"built test directory is missing: {test_dir}")
        receipt.update(repository=str(repository), commit=git_head(repository), test_directory=str(test_dir))
        wheel, build = select_wheel(args.wheels.resolve())
        receipt["wheel"] = {"path": str(wheel), "sha256": sha256(wheel), "build": build}
        environment = os.environ.copy()
        environment["FLASHFORGE_ORCA_WHEEL"] = str(wheel)
        listing = subprocess.run([args.ctest, "--test-dir", str(test_dir), "--show-only=json-v1", "-C", "Release"],
                                 env=environment, text=True, encoding="utf-8", errors="replace",
                                 capture_output=True, check=False, timeout=120)
        listing_path = output.with_name(output.stem + "-ctest-discovery.json")
        listing_path.write_text(listing.stdout, encoding="utf-8")
        receipt["ctest_discovery"] = {"exit_code": listing.returncode, "path": str(listing_path)}
        if listing.returncode != 0:
            raise RuntimeError(f"CTest discovery failed: {listing.stderr[-4000:]}")
        tests = json.loads(listing.stdout).get("tests", [])
        matches = [test for test in tests if test.get("name") == HOST_TEST]
        if len(matches) != 1:
            raise ValueError(f"CTest must discover exactly one real Flashforge host fixture; found {len(matches)}")
        test = matches[0]
        properties = {item["name"]: item.get("value") for item in test.get("properties", [])}
        if properties.get("DISABLED") or {"NotWorking", "RequiresApp"}.intersection(properties.get("LABELS", [])):
            raise ValueError("actual host fixture is disabled or excluded by the upstream suite")
        receipt["ctest_discovery"]["host_test"] = test
        command = test.get("command", [])
        if command and Path(command[0]).is_file():
            receipt["host_test_executable"] = {"path": command[0], "sha256": sha256(Path(command[0]))}
        junit = repository / "ctest_results.xml"
        previous = file_stamp(junit)
        script = repository / "scripts/run_unit_tests.sh"
        receipt["suite_script_sha256"] = sha256(script)
        # The upstream script prepares its own embedded Python, runs the entire
        # allowed suite and writes this fixed root-level JUnit path.
        completed = subprocess.run([args.bash, script.as_posix(), test_dir.as_posix(), "Release"],
                                   cwd=repository, env=environment, check=False)
        receipt["suite_exit_code"] = completed.returncode
        if not junit.is_file() or file_stamp(junit) == previous:
            raise ValueError("upstream suite did not produce a fresh JUnit report")
        retained_junit = output.with_name(output.stem + "-junit.xml")
        shutil.copyfile(junit, retained_junit)
        receipt["junit"] = {"path": str(retained_junit), "sha256": sha256(retained_junit)}
        receipt["host_result"] = parse_junit(retained_junit)
        receipt["actual_orca_loader"] = True
        if completed.returncode != 0:
            raise RuntimeError(f"upstream Release suite returned {completed.returncode}")
        if receipt["host_result"]["suite_failures"] or receipt["host_result"]["suite_errors"]:
            raise RuntimeError("JUnit contains failures despite a zero suite exit status")
        receipt["status"] = "passed"
        exit_code = 0
    except Exception as error:
        receipt["error"] = f"{type(error).__name__}: {error}"
        print(receipt["error"], file=sys.stderr)
    finally:
        receipt["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt))
    return exit_code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-dir", type=Path, required=True)
    parser.add_argument("--wheels", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repository", type=Path)
    parser.add_argument("--ctest", default="ctest")
    parser.add_argument("--bash", default="bash")
    raise SystemExit(run(parser.parse_args()))
