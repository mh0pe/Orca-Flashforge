#!/usr/bin/env python3
"""Build full GLB production units, measure repaired code and reject regressions."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = ROOT / "src/slic3r/GUI/ConvertModel"
BASE = "4b84d2ceaae6958d71c82ad85572c92e63fdf8d3"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--compiler", default="g++")
    parser.add_argument("--gcov", default="gcov")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=False)
    commands = []

    def run(command, log, expected=0, env=None):
        execution = subprocess.run(list(map(str, command)), cwd=build, env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
        Path(log).write_text(execution.stdout)
        commands.append({"command": list(map(str, command)), "returncode": execution.returncode,
                         "log": str(log), "log_sha256": sha(log)})
        if execution.returncode != expected:
            raise RuntimeError("Command failed; see " + str(log) + "\n" + execution.stdout[-2000:])
        return execution.stdout

    common = ["-std=c++17", "-O0", "-g1", "-fno-inline", "-fno-omit-frame-pointer",
              "-D_GLIBCXX_ASSERTIONS", "-fsanitize=undefined", "-fno-sanitize-recover=undefined",
              "-include", "cmath", "-include", "climits", "-include", "cfloat",
              "-include", "memory", "-include", "cassert", "-DBOOST_LOG_DYN_LINK",
              "-I" + str(SOURCE), "-I" + str(ROOT / "src"), "-I/usr/include/eigen3"]
    common += shlex.split(subprocess.check_output(["wx-config", "--cxxflags"], text=True))
    libs = shlex.split(subprocess.check_output(["wx-config", "--libs"], text=True))
    libs += ["-lboost_log", "-lboost_log_setup", "-lboost_filesystem", "-lboost_thread",
             "-lboost_chrono", "-lboost_atomic", "-pthread"]
    profiled = ["--coverage", "-fprofile-update=atomic"]
    sources = [SOURCE / "CMLoadGlb.cpp", SOURCE / "ConvertModelUtils.cpp", SOURCE / "tinygltf/tiny_gltf.cc"]
    source_files = sources + list(SOURCE.glob("*.hpp")) + list((SOURCE / "tinygltf").glob("*.h"))
    source_hashes = {str(p.relative_to(ROOT)): sha(p) for p in source_files}
    objects = []
    for source in sources:
        obj = build / (source.stem + ".o")
        flags = profiled if source.name != "tiny_gltf.cc" else []
        run([args.compiler, *common, *flags, "-c", source, "-o", obj], obj.with_suffix(".compile.log"))
        objects.append(obj)
    fixture = build / "test_glb_repairs.o"
    run([args.compiler, *common, "-fno-access-control", "-c", HERE / "test_glb_repairs.cpp", "-o", fixture],
        build / "fixture-compile.log")
    binary = build / "glb-repairs"
    run([args.compiler, "-fsanitize=undefined", "--coverage", *objects, fixture, *libs, "-o", binary], build / "link.log")
    output = run([binary, build / "fixtures"], build / "tests.log")
    match = re.search(r"PASS glb-repairs: (\d+) cases, (\d+) assertions", output)
    if not match:
        raise RuntimeError("Missing completed native suite summary")
    cases, assertions = map(int, match.groups())
    run([args.gcov, "--json-format", "--branch-counts", "--branch-probabilities", build / "CMLoadGlb.o"], build / "gcov.log")
    gcov_file = build / "CMLoadGlb.gcov.json.gz"
    measured = json.loads(gzip.decompress(gcov_file.read_bytes()))
    original_file = str(SOURCE / "CMLoadGlb.cpp")
    coverage_file = next(file for file in measured["files"] if file["file"] == original_file)
    function_coverage = []
    for function in coverage_file["functions"]:
        name = function.get("demangled_name", function["name"])
        if not any(part in name for part in ["getWrapType", "getTextureIndex", "addIndices"]):
            continue
        lines = [line for line in coverage_file["lines"] if line.get("function_name") == function["name"]]
        branches = [branch for line in lines for branch in line.get("branches", [])]
        function_coverage.append({"name": name, "execution_count": function["execution_count"],
                                  "lines_covered": sum(line["count"] > 0 for line in lines), "lines_total": len(lines),
                                  "branches_covered": sum(branch["count"] > 0 for branch in branches),
                                  "branches_total": len(branches),
                                  "missing_lines": [line["line_number"] for line in lines if line["count"] == 0]})
    profile_hashes = {p.name: sha(p) for p in build.glob("*.gcda")}
    original = subprocess.check_output(["git", "show", BASE + ":src/slic3r/GUI/ConvertModel/CMLoadGlb.cpp"], cwd=ROOT).decode()
    fixed = (SOURCE / "CMLoadGlb.cpp").read_text()
    start = "    } else if (mode == TINYGLTF_MODE_TRIANGLE_STRIP) {"
    end = "        info.cnt = cnt - 2;"
    old_start, new_start = original.index(start), fixed.index(start)
    old_strip = original[old_start:original.index(end, old_start)]
    fixed_strip = fixed[new_start:fixed.index(end, new_start)]
    mutations = [
        ("restore-original-sampler", original, "omitted sampler writes repeat to both axes"),
        ("restore-strip-omission", fixed.replace(fixed_strip, old_strip), "all strip triangles preserve winding and base offset"),
        ("wrong-clamp-mode", fixed.replace("dst = TEX_WRAP_CLAMP_TO_EDGE;", "dst = TEX_WRAP_REPEAT;"),
         "explicit sampler axes use requested modes"),
        ("accept-invalid-sampler", fixed.replace('<< "invalid glb sampler, " << samplerIdx;\n        return false;',
                                                '<< "invalid glb sampler, " << samplerIdx;\n        return true;'),
         "invalid sampler index rejected before indexing"),
        ("cache-image-without-sampler", fixed.replace("m_textrueIndexMap.emplace(textureIdx,", "m_textrueIndexMap.emplace(imageIdx,"),
         "shared image retains distinct sampler states"),
        ("retain-failed-node-stack", fixed.replace("    m_nodeParentSet.clear();\n", ""),
         "loader recovers from prior rejected graph"),
    ]
    controls = []
    for name, text, expected in mutations:
        if text == fixed:
            raise RuntimeError("Mutation made no source change: " + name)
        folder = build / "controls" / name
        folder.mkdir(parents=True)
        source = folder / "CMLoadGlb.cpp"
        source.write_text(text)
        obj = folder / "CMLoadGlb.o"
        run([args.compiler, *common, "-c", source, "-o", obj], folder / "compile.log")
        mutant = folder / "glb-repairs"
        run([args.compiler, "-fsanitize=undefined", "--coverage", obj, *objects[1:], fixture, *libs, "-o", mutant], folder / "link.log")
        env = dict(os.environ, GCOV_PREFIX=str(folder / "profiles"), GCOV_PREFIX_STRIP="0")
        failure = run([mutant, folder / "fixtures"], folder / "tests.log", expected=1, env=env)
        controls.append({"name": name, "expected_failure": expected,
                         "rejected": "FAIL glb-repairs: " + expected in failure,
                         "source_sha256": sha(source), "binary_sha256": sha(mutant),
                         "log_sha256": sha(folder / "tests.log")})
    if profile_hashes != {p.name: sha(p) for p in build.glob("*.gcda")}:
        raise RuntimeError("Negative controls changed positive profiles")
    if source_hashes != {str(p.relative_to(ROOT)): sha(p) for p in source_files}:
        raise RuntimeError("Execution changed production source")
    report = {
        "schema_version": 1, "status": "passed" if all(c["rejected"] for c in controls) else "failed",
        "source_kind": "repaired_production", "historical_base": BASE,
        "source_sha256": source_hashes,
        "fixture_sha256": {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), HERE / "test_glb_repairs.cpp"]},
        "compiler": subprocess.check_output([args.compiler, "--version"], text=True).splitlines()[0],
        "wx_version": subprocess.check_output(["wx-config", "--version"], text=True).strip(),
        "cases": cases, "assertions": assertions, "functions": function_coverage,
        "controls": controls, "binary_sha256": sha(binary), "commands": commands,
        "artifacts_sha256": {p.name: sha(p) for p in build.iterdir() if p.is_file()},
        "historical_coverage_credited": False, "whole_custom_source_coverage_complete": False,
        "eligible_for_rebase": False,
        "limits": [
            "CMLoadGlb and ConvertModelUtils are compiled as complete translation units, never extracted function substitutes.",
            "getWrapType/getTextureIndex and index-boundary fixtures use compiler-enabled private access only in the test translation unit.",
            "Public GLB input paths use real tinygltf serialization/parsing and complete production material construction.",
            "The standard-library assertion profile and undefined-behavior sanitizer are active; allocation-failure coverage is not claimed.",
            "These are fresh repaired-source measurements. No frozen-source coverage or repository rebase eligibility is credited.",
        ],
    }
    (build / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ["status", "cases", "assertions", "functions", "controls"]}, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
