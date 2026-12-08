#!/usr/bin/env python3
"""Build and run the actual repaired FFTextCtrl against the host's native wx port."""
import argparse
import gzip
import hashlib
import json
import platform
from pathlib import Path
import re
import shutil
import subprocess
import sys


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
    sources = [
        root / "src/slic3r/GUI/FlashForge/FFTextCtrl.cpp",
        root / "src/slic3r/GUI/FlashForge/FFTextCtrl.hpp",
        source_dir / "CMakeLists.txt", source_dir / "test_fftextctrl.cpp",
        source_dir / "run_native.py", Path(__file__).resolve(),
    ]
    identities = {str(path.relative_to(root)): digest(path) for path in sources}
    result = {
        "schema_version": 1,
        "scope": "repaired FFTextCtrl production source with actual native wx widgets",
        "historical_original_source_coverage_credit": False,
        "platform": platform.platform(),
        "sources_sha256": identities,
        "commands": [],
    }

    def run(name, argv, cwd=build):
        process = subprocess.run(argv, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (build / (name + ".log")).write_text(process.stdout)
        result["commands"].append({"name": name, "argv": argv, "exit_code": process.returncode})
        print(f"{name}: exit={process.returncode}", flush=True)
        return process

    try:
        configured = run("configure", ["cmake", "-S", str(source_dir), "-B", str(build),
            "-DCMAKE_BUILD_TYPE=Debug", *args.cmake_arg])
        if configured.returncode:
            result["status"] = "configure_failed"
            return configured.returncode
        compiled = run("build", ["cmake", "--build", str(build), "--config", "Debug", "--parallel", "2"])
        if compiled.returncode:
            result["status"] = "build_failed"
            return compiled.returncode
        binaries = list(build.glob("**/fftextctrl_regression")) + list(build.glob("**/fftextctrl_regression.exe"))
        if not binaries:
            raise RuntimeError("built native binary is missing")
        result["binary"] = {"path": str(binaries[0]), "sha256": digest(binaries[0])}
        if sys.platform.startswith("linux"):
            run("loaded_dependencies", ["ldd", str(binaries[0])])
        tested = run("ctest", ["ctest", "--test-dir", str(build), "-C", "Debug", "--output-on-failure"])
        native_log = (build / "Testing/Temporary/LastTest.log").read_text()
        (build / "native.log").write_text(native_log)
        completion = re.search(r"COMPLETE cases=(\d+) assertions=(\d+)", native_log)
        environment = re.search(r"ENV (.*)", native_log)
        result["native_environment"] = environment.group(1) if environment else None
        if completion:
            result["completed_cases"], result["assertions"] = map(int, completion.groups())
        result["status"] = "passed" if tested.returncode == 0 and completion else "native_failed"
        if shutil.which("gcov"):
            for gcno in build.glob("**/FFTextCtrl.cpp.gcno"):
                run("gcov", ["gcov", "-j", "-b", "-c", str(gcno)])
            for compressed in build.glob("*.gcov.json.gz"):
                data = json.loads(gzip.decompress(compressed.read_bytes()))
                for entry in data["files"]:
                    if entry["file"].endswith("/FFTextCtrl.cpp"):
                        lines = entry["lines"]
                        branches = [branch for line in lines for branch in line.get("branches", [])]
                        result["repaired_source_coverage"] = {
                            "source_sha256": identities["src/slic3r/GUI/FlashForge/FFTextCtrl.cpp"],
                            "emitted_lines": len(lines),
                            "covered_lines": sum(line["count"] > 0 for line in lines),
                            "raw_branch_outcomes": len(branches),
                            "covered_raw_branch_outcomes": sum(branch["count"] > 0 for branch in branches),
                            "emitted_functions": len(entry["functions"]),
                            "executed_functions": sum(fn["execution_count"] > 0 for fn in entry["functions"]),
                        }
        return tested.returncode if tested.returncode else (0 if completion else 1)
    finally:
        result["sources_unchanged"] = identities == {str(path.relative_to(root)): digest(path) for path in sources}
        (build / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    sys.exit(main())
