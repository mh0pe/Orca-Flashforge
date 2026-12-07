#!/usr/bin/env python3
"""Reconstructed original-core runner. A new build/run is required after recovery."""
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
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FROZEN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
TARGETS = ["AppConfig.cpp", "Config.cpp", "Format/bbs_3mf.cpp", "GCode.cpp", "GCode/GCodeProcessor.cpp",
           "GCode/PressureEqualizer.cpp", "Model.cpp", "PlaceholderParser.cpp", "PresetBundle.cpp",
           "PrintBase.cpp", "PrintObject.cpp", "utils.cpp", "MeshBoolean.cpp"]
HEADERS = ["AppConfig.hpp", "Config.hpp", "GCode.hpp", "GCode/GCodeProcessor.hpp",
           "PlaceholderParser.hpp", "PresetBundle.hpp", "Print.hpp", "PrintBase.hpp", "libslic3r.h", "MeshBoolean.hpp"]
EXECUTION_PROFILE = {"ndebug": True, "orca_check_gcode_placeholders": 0,
                     "tbb_max_allowed_parallelism": 1, "tbb_task_arena_max_concurrency": 1}


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def write(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def validate_release_configuration(flags: dict, generated_header: Path) -> dict:
    """Admit the recorded release ABI without adding or changing compiler flags."""
    options = [*flags["CXX_DEFINES"], *flags["CXX_INCLUDES"], *flags["CXX_FLAGS"]]
    require("-DNDEBUG" in options and not any(option.startswith(("-UNDEBUG", "-DNDEBUG=")) for option in options),
            "Core retry requires the recorded -DNDEBUG release configuration")
    require(not any(option.startswith(("-DORCA_CHECK_GCODE_PLACEHOLDERS", "-UORCA_CHECK_GCODE_PLACEHOLDERS"))
                    for option in options), "Do not override the generated placeholder macro or its ABI")
    definitions = re.findall(r"^\s*#\s*define\s+ORCA_CHECK_GCODE_PLACEHOLDERS\s+([^\r\n]+)",
                             generated_header.read_text(), re.MULTILINE)
    require(definitions == ["0"], "Generated core placeholder macro is not the admitted release value zero")
    return {"ndebug": True, "orca_check_gcode_placeholders": 0}


def valid_case_profile(report: dict) -> bool:
    # Both snapshots are observed inside task_arena::execute, before any case
    # setup and after its body; declaring a requested arena size is insufficient.
    return all(isinstance(observed, dict) and set(observed) == set(EXECUTION_PROFILE)
               and observed.get("ndebug") is True
               and type(observed.get("orca_check_gcode_placeholders")) is int
               and observed["orca_check_gcode_placeholders"] == 0
               and type(observed.get("tbb_max_allowed_parallelism")) is int
               and observed["tbb_max_allowed_parallelism"] == 1
               and type(observed.get("tbb_task_arena_max_concurrency")) is int
               and observed["tbb_task_arena_max_concurrency"] == 1
               for observed in (report.get("execution_profile_before"), report.get("execution_profile")))


def validate_raw_counts(path: Path) -> dict:
    """Reject invalid original GCC counters without rewriting their raw bytes."""
    with gzip.open(path, "rt") as stream:
        data = json.load(stream)
    require(isinstance(data.get("gcc_version"), str) and bool(data["gcc_version"])
            and isinstance(data.get("format_version"), str) and bool(data["format_version"])
            and isinstance(data.get("files"), list) and bool(data["files"]),
            "Raw GCC report lacks its compiler/schema identities or file records")
    counts = {"line_records": 0, "branch_records": 0, "function_records": 0}
    for source in data["files"]:
        for line in source["lines"]:
            require(type(line["count"]) is int and line["count"] >= 0,
                    "Invalid raw GCC line count in " + str(path))
            counts["line_records"] += 1
            for branch in line.get("branches", []):
                require(type(branch["count"]) is int and branch["count"] >= 0,
                        "Invalid raw GCC branch count in " + str(path))
                counts["branch_records"] += 1
        for function in source.get("functions", []):
            require(type(function["execution_count"]) is int and function["execution_count"] >= 0,
                    "Invalid raw GCC function count in " + str(path))
            counts["function_records"] += 1
    return {"path": str(path), "sha256": digest(path), **counts}


def retain_artifact_hashes(build: Path, result: dict) -> None:
    """Preserve available evidence even when a case or coverage collector fails."""
    artifacts = [path for path in (build / "selected-profiles").rglob("*")
                 if path.is_file() and path.suffix in (".gcno", ".gcda")]
    raw = sorted((build / "raw-gcov").rglob("*.gcov.json.gz"))
    artifacts += raw
    artifacts += [path for path in (build / "data").rglob("*") if path.is_file()]
    artifacts += [build / name for name in ("core_tests", "fixture-source.cpp", "runner-source.py",
                                          "generated-libslic3r-version.h", "coverage.json")
                  if (build / name).is_file()]
    result["raw_coverage_artifacts_sha256"] = {str(path.relative_to(build)): digest(path) for path in raw}
    result["artifact_sha256"] = {str(path.relative_to(build)): digest(path) for path in sorted(set(artifacts))}


def collect_coverage(build: Path, profiles: list, gcov: str, run_step, result: dict, target_filter: str) -> None:
    audit = {"status": "running", "profiles_requested": len(profiles), "files": [], "errors": []}
    result["raw_coverage_validation"] = audit
    try:
        # Export every original GCC JSON first. A gcovr failure must not hide it.
        for index, profile in enumerate(profiles):
            raw_directory = build / "raw-gcov" / f"tu-{index:03d}"
            raw_directory.mkdir(parents=True)
            try:
                command = [*shlex.split(gcov), "--branch-probabilities", "--branch-counts", "--json-format", profile["notes"]]
                require(run_step(f"raw-gcov-{index:03d}", command, working_directory=raw_directory).returncode == 0,
                        "Raw compiler coverage export failed")
                paths = sorted(raw_directory.glob("*.gcov.json.gz"))
                require(bool(paths), "Gcov did not produce a raw JSON artifact")
                for path in paths:
                    audit["files"].append(validate_raw_counts(path))
            except (OSError, EOFError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
                audit["errors"].append({"profile": index, "error": str(error)})
        audit["status"] = "passed" if not audit["errors"] else "failed"
        result["coverage_collection"] = {"status": "not_run_invalid_raw" if audit["errors"] else "running"}
        require(not audit["errors"], "Raw GCC coverage validation failed; original counters are retained without credit")
        coverage = build / "coverage.json"
        command = [sys.executable, "-m", "gcovr", "--root", str(ROOT), "--filter", target_filter,
                   "--gcov-executable", gcov, "--json-pretty", "--json", str(coverage), str(build / "selected-profiles")]
        completed = None
        try:
            completed = run_step("coverage", command)
            require(completed.returncode == 0, "Coverage collection failed; original GCC JSON is retained without credit")
            result["coverage_report"] = str(coverage)
            result["coverage_sha256"] = digest(coverage)
            result["coverage_collection"] = {"status": "passed", "exit_code": completed.returncode}
        except (OSError, EOFError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            result["coverage_collection"] = {"status": "failed", "error": str(error),
                                             "exit_code": completed.returncode if completed else None}
            raise
    finally:
        retain_artifact_hashes(build, result)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core-build-dir", type=Path, default=ROOT / "build/full-coverage")
    parser.add_argument("--deps-prefix", type=Path, required=True)
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/core-coverage")
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--cxx", help="Compiler/link driver matching the original archive ABI")
    parser.add_argument("--coverage", choices=["gcov"])
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    if os.name == "posix":
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if args.case and len(args.case) != len(set(args.case)):
        parser.error("A case may be selected only once")
    full, deps, build = args.core_build_dir.resolve(), args.deps_prefix.resolve(), args.build_dir.resolve()
    require(not build.exists() or not any(build.iterdir()), "Use a fresh empty build directory")
    build.mkdir(parents=True, exist_ok=True)
    fixture_digest = digest(HERE / "test_core.cpp")
    shutil.copy2(HERE / "test_core.cpp", build / "fixture-source.cpp")
    shutil.copy2(Path(__file__), build / "runner-source.py")
    baseline_file = HERE.parent / "baseline.json"
    baseline = json.loads(baseline_file.read_text()) if baseline_file.exists() else {"fork_commit": FROZEN}
    require(baseline["fork_commit"] == FROZEN, "This recovered suite is pinned to the frozen original fork")
    subprocess.run(["git", "diff", "--exit-code", FROZEN, "--", "src"], cwd=ROOT, check=True)
    require(not subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT).strip(),
            "Untracked production sources invalidate the baseline")
    runtime_resources = []
    for path in ["resources/info/nozzle_info.json", "resources/info/filament_info.json"]:
        payload = subprocess.check_output(["git", "show", FROZEN + ":" + path], cwd=ROOT)
        target = build / "runtime-resources" / path.removeprefix("resources/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        runtime_resources.append({"source_path": path, "source_commit": FROZEN,
                                  "runtime_path": str(target), "sha256": digest(target)})
    records = [(path, json.loads(path.read_text())) for path in full.glob("probe-link-*.json")]
    successful = [(path, record) for path, record in records if record.get("status") == "passed" and record.get("exit_code") == 0 and record.get("headless_link_support")]
    require(bool(successful), "Build and validate the original full-core archive and headless support first")
    link_record_path, link_record = max(successful, key=lambda row: row[1].get("finished_at_epoch_ns", row[0].stat().st_mtime_ns))
    require(link_record["source_commit"] == FROZEN and not link_record["production_source_modified"],
            "Full-core build record does not bind the frozen source")
    env = dict(os.environ)
    env["CPATH"] = str(deps / "usr/include/x86_64-linux-gnu")
    env["LD_LIBRARY_PATH"] = ":".join([str(deps / "usr/lib/x86_64-linux-gnu"), str(deps / "usr/lib"), str(full / "src/clipper2")])
    env["GCOV_PREFIX"] = str(build / "profiles")
    env["GCOV_PREFIX_STRIP"] = "0"
    env["FLASHFORGE_CORE_RESOURCE_DIR"] = str(build / "runtime-resources")
    result = {"schema_version": 1, "source_commit": FROZEN, "status": "running", "platform": sys.platform,
              "core_dumps_disabled": os.name == "posix",
              "checkout_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "production_source_modified": False, "source_implementations_replaced": False,
              "scope": ["src/libslic3r/" + target for target in TARGETS],
              "environment": {key: env[key] for key in ["CPATH", "LD_LIBRARY_PATH", "GCOV_PREFIX", "GCOV_PREFIX_STRIP", "FLASHFORGE_CORE_RESOURCE_DIR"]},
              "runtime_resources": runtime_resources,
              "execution_profile_required": dict(EXECUTION_PROFILE),
              "execution_profile_scope": "Actual TBB global max_allowed_parallelism=1 and task-arena max_concurrency=1 observed before case setup and after its complete body; only this recorded release scheduling configuration is exercised",
              "full_link_record": str(link_record_path), "full_link_record_sha256": digest(link_record_path),
              "private_access": "-fno-access-control applies only to the fixture; original production archive and class tokens are unchanged",
              "dependency_scope": link_record.get("dependency_scope", "Actual dependencies in the recorded full-core probe; no pinned-version or other-platform equivalence claimed"),
              "steps": [], "cases": [], "whole_custom_scope_coverage_claimed": False}

    def run_step(name: str, command: list[str], timeout: int = 600, working_directory: Path = ROOT) -> subprocess.CompletedProcess:
        log = build / (name + ".log")
        started = time.monotonic()
        with log.open("w") as stream:
            stream.write(shlex.join(command) + "\n")
            stream.flush()
            completed = subprocess.run(command, cwd=working_directory, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
        result["steps"].append({"name": name, "command": command, "exit_code": completed.returncode,
                                "working_directory": str(working_directory),
                                "seconds": round(time.monotonic() - started, 3), "log": str(log), "log_sha256": digest(log)})
        write(build / "RESULT.json", result)
        return completed

    try:
        library = full / "src/libslic3r/liblibslic3r.a"
        result["core_archive"] = {"path": str(library), "sha256": digest(library)}
        with library.open("rb") as stream:
            thin = stream.read(8) == b"!<thin>\n"
        if thin:
            compaction = full / "archive-manifest.json"
            if not compaction.exists():
                compaction = full / "archive-compaction.json"
            evidence = json.loads(compaction.read_text())
            require(evidence["thin_archive_sha256"] == result["core_archive"]["sha256"], "Thin archive changed")
            for member in evidence["members"]:
                require(digest(ROOT / member["object"]) == member["sha256"], "Archived object changed: " + member["object"])
            result["core_archive"]["all_original_members_verified"] = evidence["member_count"]
            result["core_archive"]["compaction_evidence_sha256"] = digest(compaction)
        flags_path = full / "src/libslic3r/CMakeFiles/libslic3r.dir/flags.make"
        flags = {}
        for line in flags_path.read_text().splitlines():
            if line.startswith(("CXX_DEFINES =", "CXX_INCLUDES =", "CXX_FLAGS =")):
                key, value = line.split(" = ", 1)
                flags[key] = shlex.split(value)
        result["compile_flags_sha256"] = digest(flags_path)
        generated_header = full / "src/libslic3r/libslic3r_version.h"
        result["archive_configuration"] = validate_release_configuration(flags, generated_header)
        header_snapshot = build / "generated-libslic3r-version.h"
        shutil.copy2(generated_header, header_snapshot)
        result["generated_header"] = {"path": str(header_snapshot), "sha256": digest(header_snapshot),
                                      "original_path": str(generated_header)}
        obj = build / "test_core.o"
        compiler = args.cxx or link_record["command"][0]
        command = [compiler, *flags["CXX_DEFINES"], *flags["CXX_INCLUDES"], *flags["CXX_FLAGS"],
                   "-fno-access-control", "-c", str(HERE / "test_core.cpp"), "-o", str(obj)]
        require(run_step("compile", command).returncode == 0, "Fixture compilation failed")
        old_cwd = Path(link_record["working_directory"])
        command, skip = [], False
        for arg in link_record["command"]:
            if skip:
                skip = False
                continue
            if arg == "-o":
                skip = True
                continue
            if arg.startswith(("-Wl,--dependency-file=", "CMakeFiles/libslic3r_tests.dir/")):
                continue
            if arg.endswith((".a", ".so", ".o")) or ".so." in arg:
                if not Path(arg).is_absolute():
                    arg = str((old_cwd / arg).resolve())
            command.append(arg)
        command[0] = compiler
        command[1:1] = [str(obj)]
        binary = build / "core_tests"
        command += ["-o", str(binary)]
        require(run_step("link", command).returncode == 0, "Core fixture link failed")
        result["binary"] = str(binary)
        result["binary_sha256"] = digest(binary)
        discovery = subprocess.run([str(binary), "--list"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
        require(discovery.returncode == 0, "Case discovery failed: " + discovery.stderr)
        reports = [json.loads(line) for line in discovery.stdout.splitlines() if line.startswith('{"registered_cases":')]
        require(len(reports) == 1, "Discovery must produce exactly one registration record")
        registered = reports[0]["registered_cases"]
        require(registered and len(set(registered)) == len(registered), "Empty or duplicate registered cases")
        selected = args.case or registered
        require(set(selected).issubset(registered), "Unknown test case")
        result["registered_cases"] = registered
        for index, name in enumerate(selected):
            step = f"case-{index:03d}-{name}"
            completed = run_step(step, [str(binary), "--case", name, str(build / "data")], timeout=90)
            reports = []
            for line in (build / (step + ".log")).read_text(errors="replace").splitlines():
                if line.startswith("{"):
                    try:
                        value = json.loads(line)
                        if value.get("case") == name:
                            reports.append(value)
                    except json.JSONDecodeError:
                        pass
            profile_valid = len(reports) == 1 and valid_case_profile(reports[0])
            valid = profile_valid and reports[0].get("status") == "passed" and reports[0].get("assertions", 0) > 0
            result["cases"].append({"name": name, "exit_code": completed.returncode,
                                    "status": "passed" if completed.returncode == 0 and valid else "failed",
                                    "execution_profile_validated": profile_valid,
                                    "report": reports[0] if len(reports) == 1 else None})
            write(build / "RESULT.json", result)
            print(name, result["cases"][-1]["status"], flush=True)
        result["assertions"] = sum(case["report"]["assertions"] for case in result["cases"] if case["report"])
        result["all_registered_cases_passed"] = set(selected) == set(registered) and len(selected) == len(registered) and all(case["status"] == "passed" for case in result["cases"])
        selected_notes = [full / ("src/libslic3r/CMakeFiles/libslic3r_cgal.dir" if target == "MeshBoolean.cpp"
                                 else "src/libslic3r/CMakeFiles/libslic3r.dir") / (target + ".gcno") for target in TARGETS]
        selected_notes.append(obj.with_suffix(".gcno"))
        profiles = []
        for note in selected_notes:
            require(note.exists(), "Missing original compiler notes: " + str(note))
            data = build / "profiles" / str(note.with_suffix(".gcda")).lstrip("/")
            target = build / "selected-profiles" / str(note).lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            os.link(note, target)
            if data.exists():
                os.link(data, target.with_suffix(".gcda"))
            profiles.append({"original_notes": str(note), "notes": str(target), "notes_sha256": digest(note),
                             "data": str(data) if data.exists() else None, "data_sha256": digest(data) if data.exists() else None,
                             "counter_file_emitted": data.exists()})
        result["profiles"] = profiles
        result["source_sha256"] = {path: digest(ROOT / path) for path in
                                   result["scope"] + ["src/libslic3r/" + header for header in HEADERS]}
        require(digest(HERE / "test_core.cpp") == fixture_digest, "Fixture changed during run")
        result["fixture_source_sha256"] = fixture_digest
        result["runner_sha256"] = digest(build / "runner-source.py")
        result["fixture_files_sha256"] = {"tests/flashforge/core/test_core.cpp": fixture_digest,
                                           "tests/flashforge/core/run.py": result["runner_sha256"]}
        if args.collect or args.coverage == "gcov":
            target_filter = re.escape(str(ROOT / "src/libslic3r")) + "/(?:" + "|".join(re.escape(path) for path in TARGETS + HEADERS) + ")$"
            collect_coverage(build, profiles, args.gcov, run_step, result, target_filter)
        subprocess.run(["git", "diff", "--exit-code", FROZEN, "--", "src"], cwd=ROOT, check=True)
        result["status"] = "passed" if result["all_registered_cases_passed"] else "failed"
    except (OSError, EOFError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        result["status"] = "failed"
        result["error"] = str(error)
    retain_artifact_hashes(build, result)
    write(build / "RESULT.json", result)
    print(json.dumps({key: result[key] for key in ["status", "all_registered_cases_passed", "error"] if key in result}, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
