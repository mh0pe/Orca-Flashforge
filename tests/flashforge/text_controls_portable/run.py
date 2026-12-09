#!/usr/bin/env python3
"""Build, execute and measure the production FFTextCtrl on the host's native port."""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import subprocess
import sys

from coverage_tools import collect


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build-dir", required=True, type=Path)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--cmake-arg", action="append", default=[])
    args = parser.parse_args()
    root = args.repo_root.resolve()
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=False)
    source_dir = root / "tests/flashforge/text_controls_portable"
    production = root / "src/slic3r/GUI/FlashForge/FFTextCtrl.cpp"
    sources = [
        production, root / "src/slic3r/GUI/FlashForge/FFTextCtrl.hpp",
        source_dir / "CMakeLists.txt", source_dir / "test_fftextctrl.cpp",
        source_dir / "assertions_enabled.cmake",
        source_dir / "capture_cocoa.hpp", source_dir / "capture_cocoa.mm",
        source_dir / "run_native.py", source_dir / "coverage_tools.py",
        source_dir / "test_coverage_tools.py", Path(__file__).resolve(),
    ]
    identities = {path.relative_to(root).as_posix(): digest(path) for path in sources}
    result = {
        "schema_version": 2,
        "scope": "repaired FFTextCtrl production source with actual native wx widgets",
        "historical_original_source_coverage_credit": False,
        "platform": platform.platform(),
        "sources_sha256": identities,
        "commands": [],
    }

    def run(name, argv, cwd=build, env=None, stdout_path=None):
        options = dict(cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace")
        if stdout_path is None:
            process = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **options)
            (build / (name + ".log")).write_text(process.stdout, encoding="utf-8")
        else:
            # Coverage exports must contain only the tool's JSON stdout.
            # Warnings and errors are retained separately, never mixed into it.
            with stdout_path.open("w", encoding="utf-8") as output:
                process = subprocess.run(argv, stdout=output, stderr=subprocess.PIPE, **options)
            (build / (name + ".stderr.log")).write_text(process.stderr, encoding="utf-8")
        result["commands"].append({"name": name, "argv": argv, "exit_code": process.returncode})
        print(f"{name}: exit={process.returncode}", flush=True)
        return process

    def execute():
        configured = run("configure", ["cmake", "-S", str(source_dir), "-B", str(build),
            "-DCMAKE_BUILD_TYPE=Debug", *args.cmake_arg])
        if configured.returncode:
            result["status"] = "configure_failed"
            return configured.returncode
        toolchain = json.loads((build / "coverage-toolchain.json").read_text(encoding="utf-8"))
        result["coverage_toolchain"] = toolchain
        compiled = run("build", ["cmake", "--build", str(build), "--config", "Debug", "--parallel", "2"])
        if compiled.returncode:
            result["status"] = "build_failed"
            return compiled.returncode
        binaries = list(build.glob("**/fftextctrl_regression")) + list(build.glob("**/fftextctrl_regression.exe"))
        binaries = [path for path in binaries if path.is_file()]
        if len(binaries) != 1:
            raise RuntimeError(f"Expected one built native binary, found {len(binaries)}")
        binary = binaries[0]
        result["binary"] = {"path": str(binary), "sha256": digest(binary)}
        if sys.platform.startswith("linux"):
            run("loaded_dependencies", ["ldd", str(binary)])
        environment = dict(os.environ)
        if toolchain["backend"] == "llvm-source-coverage":
            (build / "coverage").mkdir()
            profile = (build / "coverage/fftextctrl-%p-%m.profraw").as_posix()
            environment["LLVM_PROFILE_FILE"] = profile
            result["llvm_profile_file"] = profile
        tested = run("ctest", ["ctest", "--test-dir", str(build), "-C", "Debug", "--output-on-failure"], env=environment)
        native_log = (build / "Testing/Temporary/LastTest.log").read_text(encoding="utf-8", errors="replace")
        (build / "native.log").write_text(native_log, encoding="utf-8")
        completion = re.search(r"COMPLETE cases=(\d+) assertions=(\d+)", native_log)
        native_environment = re.search(r"ENV (.*)", native_log)
        result["native_environment"] = native_environment.group(1) if native_environment else None
        if completion:
            result["completed_cases"], result["assertions"] = map(int, completion.groups())
        native_passed = tested.returncode == 0 and completion is not None
        result["native_status"] = "passed" if native_passed else "failed"
        coverage, summary = collect(build, binary, production,
            identities[production.relative_to(root).as_posix()], toolchain, run)
        coverage["execution_scope"] = "complete_fixture" if native_passed else "partial_or_failed_fixture"
        result["coverage_collection"] = coverage
        if summary is not None:
            result["repaired_source_coverage"] = summary
        if not native_passed:
            result["status"] = "native_failed"
            return tested.returncode or 1
        if coverage["status"] != "collected":
            result["status"] = "coverage_failed"
            return 1
        result["status"] = "passed"
        return 0

    exit_code = 1
    try:
        exit_code = execute()
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        result.update(status="runner_failed", error=str(error))
    finally:
        after = {path.relative_to(root).as_posix(): digest(path) if path.is_file() else None for path in sources}
        result["sources_unchanged"] = identities == after
        if not result["sources_unchanged"]:
            result["status"] = "source_integrity_failed"
            exit_code = 1
        (build / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2), flush=True)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
