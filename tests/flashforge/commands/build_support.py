"""Shared original-source component runner, reconstructed after host reset.

Only fresh build/run results are evidence. Missing independent source inventory
is reported explicitly and never inferred from emitted compiler records.
"""
from __future__ import annotations
import argparse
from collections import Counter
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "src/slic3r/GUI/FlashForge"
COMMANDS = Path(__file__).resolve().parent
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
spec = importlib.util.spec_from_file_location("shared_multicom", COMMANDS.parent / "multicom/run.py")
shared = importlib.util.module_from_spec(spec); spec.loader.exec_module(shared)
digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()

def execute(command, log, *, env, cwd=ROOT, **kwargs):
    return shared.execute(command, log, env=env, cwd=cwd, **kwargs)

def coverage(build, targets, inventory):
    result = {}
    for target in targets:
        lines, functions, records = {}, {}, []
        for report in sorted(build.glob("*.gcov.json.gz")):
            with gzip.open(report, "rt") as stream: data = json.load(stream)
            for file in data["files"]:
                if Path(file["file"]).resolve() != target: continue
                records.extend(file["lines"])
                for line in file["lines"]:
                    n = line["line_number"]; lines[n] = lines.get(n, 0) + line["count"]
                for item in file["functions"]:
                    key = (item["name"], item["start_line"], item["start_column"], item["end_line"], item["end_column"])
                    if key in functions: functions[key]["execution_count"] += item["execution_count"]
                    else: functions[key] = dict(item)
        if not lines: raise RuntimeError(f"No exact original coverage record for {target}")
        branches = [branch for line in records for branch in line.get("branches", [])]
        rel = str(target.relative_to(ROOT)); obligations = []
        if inventory:
            obligations = next(file["obligations"] for file in inventory["files"] if file["path"] == rel)
        observations = []
        for item in obligations:
            extent = item["definition_extent"]
            start = (extent["start"]["line"], extent["start"]["column"])
            end = (extent["end"]["line"], extent["end"]["column"])
            candidates = [fn for fn in functions.values() if start <= (fn["start_line"], fn["start_column"]) <=
                          (fn["end_line"], fn["end_column"]) <= end]
            executed = [fn for fn in candidates if fn["execution_count"] > 0]
            exact = [fn for fn in executed if fn["name"] == item["mangled_name"]]
            status = "executed_exact_symbol" if exact else "executed_source_span_candidate" if executed else \
                     "emitted_without_execution" if candidates else "no_emitted_function_candidate"
            observations.append({"name": item["name"], "status": status, "definition_extent": extent,
                                 "candidates": candidates})
        result[rel] = {
            "physical_lines": len(lines), "covered_physical_lines": sum(n > 0 for n in lines.values()),
            "uncovered_physical_lines": [n for n, count in sorted(lines.items()) if not count],
            "raw_branches": len(branches), "covered_raw_branches": sum(b["count"] > 0 for b in branches),
            "uncovered_throw_branches": sum(b["count"] == 0 and b.get("throw", False) for b in branches),
            "uncovered_branch_records": [dict(b, line=line["line_number"], function=line.get("function_name"))
                                         for line in records for b in line.get("branches", []) if not b["count"]],
            "emitted_functions": len(functions), "executed_functions": sum(f["execution_count"] > 0 for f in functions.values()),
            "function_records": list(functions.values()), "branch_exclusions": [],
            "source_inventory_available": inventory is not None,
            "explicit_body_count": len(observations) if inventory else None,
            "body_observation_counts": dict(Counter(item["status"] for item in observations)),
            "body_observations": observations,
        }
    return result

def run_profile(name, here, sources, targets, variants=(), notes=(), extra_flags=(), extra_libs=()):
    parser = argparse.ArgumentParser()
    parser.add_argument("--deps-prefix", type=Path)
    parser.add_argument("--build-dir", type=Path, default=ROOT / f"build/flashforge-{name}")
    parser.add_argument("--coverage", choices=("gcov", "llvm", "none"), default="gcov")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--skip-mutations", action="store_true")
    args = parser.parse_args(); build = args.build_dir.resolve(); build.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy(); prefix = args.deps_prefix.resolve() if args.deps_prefix else None
    result = {"schema_version": 2, "status": "failed", "suite": name, "source_commit": PIN,
              "platform": sys.platform, "coverage_mode": args.coverage, "reconstructed_after_host_reset": True,
              "complete_application_instrumentation": False, "eligible_for_rebase": False,
              "scope_notes": list(notes), "source_exclusions": [], "branch_exclusions": []}
    try:
        if sys.platform != "linux": raise RuntimeError("This component profile supports Linux only")
        if subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT).returncode:
            raise RuntimeError("Production source differs from frozen baseline")
        result["production_source_modified"] = False
        result["checkout_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        result["compiler"] = subprocess.check_output([args.cxx, "--version"], text=True).splitlines()[0]
        shared.initialization(build)
        for pattern in ("*.gcda", "*.gcno", "*.gcov.json.gz", "*.profraw"):
            for path in build.glob(pattern): path.unlink()
        includes, libs = shared.wx_flags(prefix)
        flags = ["-std=c++17", "-O0", "-g0", "-pthread", f"-I{here}", f"-I{COMMANDS}", f"-I{SOURCE}",
                 f"-I{ROOT / 'src'}", f"-I{build}", *includes, "-include", "wx/string.h"]
        if prefix:
            library = prefix / "usr/lib/x86_64-linux-gnu"
            flags.append(f"-I{prefix / 'usr/include'}"); libs += [f"-L{library}", f"-Wl,-rpath,{library}"]
            env["LD_LIBRARY_PATH"] = str(library) + os.pathsep + env.get("LD_LIBRARY_PATH", "")
        flags += list(extra_flags)
        libs += ["-lboost_thread", "-lboost_chrono", *extra_libs]
        instrument = {"gcov": ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"],
                      "llvm": ["-fprofile-instr-generate", "-fcoverage-mapping"], "none": []}[args.coverage]
        inventory = None; inventory_path = here / "source-obligations.json"
        if inventory_path.exists():
            inventory = json.loads(inventory_path.read_text())
            if inventory["source_commit"] != PIN: raise RuntimeError("Source inventory commit mismatch")
            if {file["path"] for file in inventory["files"]} != {str(path.relative_to(ROOT)) for path in targets}:
                raise RuntimeError("Source inventory target mismatch")
            for file in inventory["files"]:
                if not file["parse_valid"] or digest(ROOT / file["path"]) != file["source_sha256"]:
                    raise RuntimeError("Source inventory hash/parse mismatch")
            result["source_obligations"] = {"path": str(inventory_path), "sha256": digest(inventory_path)}
        else:
            result["source_inventory_missing"] = True
        result["production_files_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in sorted(SOURCE.glob("*")) if path.is_file()}
        fixture_files = set(path for path, _ in sources if path.parent != SOURCE)
        fixture_files.update(here.glob("*.py")); fixture_files.update(here.glob("*.hpp"))
        fixture_files.update(COMMANDS.glob("*.py")); fixture_files.add(COMMANDS / "fixture.hpp")
        fixture_files.add(COMMANDS / "allocation_fault.hpp")
        fixture_files.add(COMMANDS.parent / "multicom/run.py")
        result["fixture_files_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in sorted(fixture_files)}
        objects = []; result["compilation_units"] = []
        for source, measured in sources:
            obj = build / (source.stem + ".o")
            command = [args.cxx, *flags, *(instrument if measured else []), "-c", str(source), "-o", str(obj)]
            execute(command, build / f"build-{source.stem}.log", env=env)
            objects.append(obj); result["compilation_units"].append({"source": str(source), "instrumented": measured, "command": command})
        binary = build / ("test_" + name)
        execute([args.cxx, *flags, *instrument, *map(str, objects), *libs, "-o", str(binary)], build / "link.log", env=env)
        env["LLVM_PROFILE_FILE"] = str(build / (name + "-%p.profraw"))
        output = execute([str(binary)], build / "run.log", env=env, timeout=150)
        match = re.search(r"PASS " + re.escape(name) + r" cases=(\d+) assertions=(\d+)", output)
        if not match: raise RuntimeError("Missing complete test result")
        result["cases_passed"], result["assertions_passed"] = map(int, match.groups())
        result["binary"] = str(binary); result["binary_sha256"] = digest(binary)
        if args.coverage == "gcov":
            for (source, measured), obj in zip(sources, objects):
                if measured:
                    execute([args.gcov, "--json-format", "--branch-probabilities", "--branch-counts", str(obj)],
                            build / (source.stem + ".gcov.log"), env=env, cwd=build)
            result["coverage"] = coverage(build, targets, inventory)
            result["raw_coverage_artifacts_sha256"] = {path.name: digest(path) for pattern in
                ("*.gcno", "*.gcda", "*.gcov.json.gz") for path in sorted(build.glob(pattern))}
        result["mutation_checks_skipped"] = args.skip_mutations; result["mutations"] = []
        if not args.skip_mutations:
            base_objects = None
            for variant in variants:
                label, filename, before, after = variant
                original = (SOURCE / filename).read_text()
                if original.count(before) != 1: raise RuntimeError(f"Nonunique mutation anchor: {label}")
                directory = build / "mutants" / label; directory.mkdir(parents=True, exist_ok=True)
                mutated_objects = []
                if filename.endswith((".hpp", ".h")):
                    copied = directory / "FlashForge"; shutil.copytree(SOURCE, copied, dirs_exist_ok=True)
                    (copied / filename).write_text(original.replace(before, after))
                    mutant_flags = [f"-I{copied}" if flag == f"-I{SOURCE}" else flag for flag in flags]
                    for source, _ in sources:
                        actual = copied / source.name if source.parent == SOURCE else source
                        obj = directory / (source.stem + ".o")
                        execute([args.cxx, *mutant_flags, "-c", str(actual), "-o", str(obj)], directory / f"build-{source.stem}.log", env=env)
                        mutated_objects.append(obj)
                else:
                    if base_objects is None:
                        base = build / "mutants/base"; base.mkdir(parents=True, exist_ok=True); base_objects = []
                        for (source, measured), obj in zip(sources, objects):
                            if source.name == filename: continue
                            if measured:
                                obj = base / (source.stem + ".o")
                                execute([args.cxx, *flags, "-c", str(source), "-o", str(obj)], base / f"build-{source.stem}.log", env=env)
                            base_objects.append(obj)
                    changed = directory / filename; changed.write_text(original.replace(before, after))
                    obj = directory / (changed.stem + ".o")
                    execute([args.cxx, *flags, "-c", str(changed), "-o", str(obj)], directory / "build.log", env=env)
                    mutated_objects = [obj, *base_objects]
                mutated_binary = directory / ("test_" + name)
                execute([args.cxx, *flags, *map(str, mutated_objects), *libs, "-o", str(mutated_binary)], directory / "link.log", env=env)
                output = execute([str(mutated_binary)], directory / "run.log", env=env, timeout=150, expected_code=1)
                rejection = [line for line in output.splitlines() if line.startswith("FAIL " + name + ":")]
                if len(rejection) != 1: raise RuntimeError("Mutation did not fail a semantic assertion")
                result["mutations"].append({"name": label, "status": "rejected", "reason": rejection[0], "instrumented": False,
                                            "run_log": str(directory / "run.log"), "binary_sha256": digest(mutated_binary)})
        result["status"] = "passed"
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        result["error"] = str(error); print(str(error), file=sys.stderr)
    (build / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    brief = {key: result.get(key) for key in ("suite", "status", "cases_passed", "assertions_passed", "error")}
    if "coverage" in result: brief["coverage"] = {p: {k:v for k,v in d.items() if k not in
        {"function_records", "uncovered_branch_records", "body_observations"}} for p,d in result["coverage"].items()}
    print(json.dumps(brief, indent=2)); return int(result["status"] != "passed")
