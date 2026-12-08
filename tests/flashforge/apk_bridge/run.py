#!/usr/bin/env python3
"""Run public OBJ regression contracts; keep historical and repaired profiles apart."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "src/slic3r/GUI/ConvertModel"
BASELINE = "c45cc8216c184574c36873314ae7caea67c7a1ad"
UNITS = [SOURCE / "CMLoadObj.cpp", SOURCE / "CMSaveObj.cpp",
         ROOT / "src/libslic3r/Format/objparser.cpp", ROOT / "src/libslic3r/LocalesUtils.cpp"]
GROUPS = {"bounds": "OBJ out-of-range vertex accepted",
          "relative-uv": "OBJ relative UV addresses different texels",
          "material-colors": "distinct colors collapsed to duplicate material names"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", required=True, type=Path)
    parser.add_argument("--compiler", default="g++")
    parser.add_argument("--baseline-ref", default=BASELINE)
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(("GCOV_", "LLVM_PROFILE_")) or key in {
            "CPATH", "CPLUS_INCLUDE_PATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_PRELOAD"}:
            env.pop(key)
    env.update(LC_ALL="C.UTF-8", ASAN_OPTIONS="detect_leaks=1:halt_on_error=1", UBSAN_OPTIONS="halt_on_error=1")
    result = {"schema_version": 1, "suite": "apk_bridge_obj_contracts", "status": "failed",
              "source_scope": "four complete public-source translation units with three behavior repairs",
              "baseline_ref": args.baseline_ref, "source_sha256": {}, "commands": [],
              "cases": 0, "assertions": 0, "regression_controls": [],
              "original_apk_executed": False, "original_native_baseline_coverage_credit": False,
              "eligible_for_rebase": False, "sanitizers": args.sanitize,
              "limits": ["No APK, extracted private code, networking service, or printer is used.",
                         "These are repaired-source regressions, not additions to the unchanged-source historical aggregate.",
                         "Linux native wx file/image APIs and the original OBJ/MTL parsers execute; no GUI interaction is claimed.",
                         "Unentered methods, exception paths, other files and native Windows/macOS remain uncovered."]}

    def run(argv, directory, name, expected=0):
        argv = list(map(str, argv))
        proc = subprocess.run(argv, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180)
        path = directory / (name + ".log")
        path.write_text(shlex.join(argv) + "\n" + proc.stdout)
        result["commands"].append({"argv": argv, "cwd": str(directory), "returncode": proc.returncode,
                                   "log": str(path.relative_to(build)), "log_sha256": sha(path)})
        if proc.returncode != expected:
            raise RuntimeError(f"{name} returned {proc.returncode}, wanted {expected}; see {path}: {proc.stdout[-2000:]}")
        return proc.stdout

    try:
        cxx = shutil.which(args.compiler)
        if not cxx: raise RuntimeError("C++ compiler missing")
        result["compiler"] = run([cxx, "--version"], build, "compiler-version").splitlines()[0]
        result["compiler_sha256"] = sha(cxx)
        result["wx_version"] = run(["wx-config", "--version"], build, "wx-version").strip()
        wxflags = shlex.split(run(["wx-config", "--cxxflags"], build, "wx-cxxflags"))
        wxlibs = shlex.split(run(["wx-config", "--libs", "base,core"], build, "wx-libs"))
        flags = ["-std=c++17", "-O0", "-g1", "-D_GLIBCXX_ASSERTIONS", "-DBOOST_LOG_DYN_LINK",
                 "-include", "memory", "-include", "cassert", "-include", "cmath", "-include", "iomanip",
                 "-I" + str(SOURCE), "-I" + str(ROOT / "src"), "-I" + str(ROOT / "src/fast_float"), *wxflags]
        libs = [*wxlibs, "-lboost_log", "-lboost_log_setup", "-lboost_filesystem", "-lboost_thread",
                "-lboost_chrono", "-lboost_atomic", "-pthread"]
        sanitizer = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer"] if args.sanitize else []
        fixture = HERE / "test_obj_contracts.cpp"
        result["test_sha256"] = {str(path.relative_to(ROOT)): sha(path) for path in [fixture, Path(__file__)]}
        result["source_sha256"] = {str(path.relative_to(ROOT)): sha(path) for path in UNITS}
        positive = build / "positive"; positive.mkdir()
        objects = []
        for source in UNITS:
            obj = positive / (source.stem + ".o")
            run([cxx, *flags, *sanitizer, "--coverage", "-fprofile-abs-path", "-MD", "-MF", obj.with_suffix(".d"),
                 "-c", source, "-o", obj], positive, source.stem + "-compile")
            objects.append(obj)
        fixture_obj = positive / "fixture.o"
        run([cxx, *flags, *sanitizer, "-c", fixture, "-o", fixture_obj], positive, "fixture-compile")
        binary = positive / "obj-contracts"
        run([cxx, *sanitizer, "--coverage", *objects, fixture_obj, *libs, "-o", binary], positive, "link")
        result["binary_sha256"] = sha(binary)
        for group in GROUPS:
            output = run([binary, group, positive / (group + "-inputs")], positive, group)
            match = re.search(r"^PASS obj-contracts group=" + re.escape(group) + r" cases=(\d+) assertions=(\d+)$", output, re.M)
            if not match: raise RuntimeError("Missing positive fixture census: " + group)
            result["cases"] += int(match[1]); result["assertions"] += int(match[2])
        result["coverage"] = {}
        for obj in objects:
            run(["gcov", "--json-format", "--branch-counts", "--branch-probabilities", obj], positive, obj.stem + "-gcov")
            raw = json.loads(gzip.decompress((positive / (obj.stem + ".gcov.json.gz")).read_bytes()))
            for entry in raw["files"]:
                name = Path(entry["file"]).resolve()
                if name not in UNITS: continue
                lines = entry["lines"]
                branches = [branch for line in lines for branch in line.get("branches", [])]
                funcs = entry.get("functions", [])
                result["coverage"][str(name.relative_to(ROOT))] = {
                    "lines": len(lines), "covered_lines": sum(line["count"] > 0 for line in lines),
                    "branches": len(branches), "covered_branches": sum(branch["count"] > 0 for branch in branches),
                    "functions": len(funcs), "covered_functions": sum(f["execution_count"] > 0 for f in funcs)}
        counters = {p.name: sha(p) for p in positive.glob("*.gcda")}
        # Recompile complete original units; no repairs or control executions affect positive counters.
        historical = build / "historical-controls"; historical.mkdir()
        historical_objects = []
        for source in UNITS:
            original = subprocess.check_output(["git", "show", args.baseline_ref + ":" + str(source.relative_to(ROOT))], cwd=ROOT)
            snapshot = historical / source.name; snapshot.write_bytes(original)
            obj = historical / (source.stem + ".o")
            run([cxx, *flags, "-I" + str(source.parent), "-c", snapshot, "-o", obj], historical, source.stem + "-compile")
            historical_objects.append(obj)
        historical_fixture = historical / "fixture.o"
        run([cxx, *flags, "-c", fixture, "-o", historical_fixture], historical, "fixture-compile")
        historical_binary = historical / "obj-contracts"
        run([cxx, *historical_objects, historical_fixture, *libs, "-o", historical_binary], historical, "link")
        for group, failure in GROUPS.items():
            output = run([historical_binary, group, historical / (group + "-inputs")], historical, group, expected=1)
            errors = [line for line in output.splitlines() if line.startswith("FAIL obj-contracts:")]
            if errors != ["FAIL obj-contracts: " + failure]: raise RuntimeError("Historical regression failed at wrong assertion: " + group)
            result["regression_controls"].append({"group": group, "expected_failure": failure, "rejected": True})
        if counters != {p.name: sha(p) for p in positive.glob("*.gcda")}:
            raise RuntimeError("Historical controls contaminated repaired-source profiles")
        result["positive_profile_sha256"] = counters
        result["source_unchanged_during_run"] = all(sha(ROOT / path) == digest for path, digest in result["source_sha256"].items())
        if not result["source_unchanged_during_run"]: raise RuntimeError("Source changed during execution")
        result["status"] = "passed"
    finally:
        (build / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ["status", "cases", "assertions", "regression_controls", "coverage", "sanitizers"]}, indent=2))


if __name__ == "__main__":
    main()
