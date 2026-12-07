#!/usr/bin/env python3
"""Reconstructed semantic mutation controls; requires a fresh positive run."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import time

ROOT = Path(__file__).resolve().parents[3]
MUTATIONS = [
    {"name": "binding_placement_guard_inverted", "source": "src/libslic3r/AppConfig.cpp",
     "before": "if (modifyPlacement) {", "after": "if (!modifyPlacement) {", "occurrences": 1,
     "cases": {"binding_add_and_update": "placement retained when update disabled"}},
    {"name": "linear_and_arc_flow_ratio_ignored", "source": "src/libslic3r/GCode/GCodeProcessor.cpp",
     "before": "m_mm3_per_mm = area_toolpath_cross_section * filament_flowratio;",
     "after": "m_mm3_per_mm = area_toolpath_cross_section;", "occurrences": 2,
     "cases": {"processor_linear_flow": "flow ratio scales linear/arc volume per distance",
               "processor_clockwise_flow": "flow ratio scales linear/arc volume per distance",
               "processor_counterclockwise_flow": "flow ratio scales linear/arc volume per distance"}}
]


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--positive-run", type=Path, required=True)
    parser.add_argument("--build-dir", type=Path, required=True)
    args = parser.parse_args()
    if os.name == "posix":
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    positive_dir = args.positive_run.resolve()
    positive_file = positive_dir / "RESULT.json"
    positive = json.loads(positive_file.read_text())
    require(positive["status"] == "passed" and positive["all_registered_cases_passed"], "Positive full suite must pass first")
    require(digest(positive_dir / "core_tests") == positive["binary_sha256"], "Positive executable identity changed")
    require(digest(ROOT / "tests/flashforge/core/test_core.cpp") == positive["fixture_source_sha256"], "Positive fixture source changed")
    subprocess.run(["git", "diff", "--exit-code", positive["source_commit"], "--", "src"], cwd=ROOT, check=True)
    build = args.build_dir.resolve()
    require(not build.exists() or not any(build.iterdir()), "Use a fresh empty control directory")
    build.mkdir(parents=True, exist_ok=True)
    result = {"schema_version": 1, "status": "running", "source_commit": positive["source_commit"],
              "positive_result": str(positive_file), "positive_result_sha256": digest(positive_file),
              "positive_binary_sha256": positive["binary_sha256"], "production_source_modified": False,
              "mutation_profiles_creditable": False, "mutations": []}

    def save() -> None:
        (build / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n")

    env = dict(os.environ)
    env.update(positive["environment"])
    env["GCOV_PREFIX"] = str(build / "uncredited-profiles")
    original_compile = next(step["command"] for step in positive["steps"] if step["name"] == "compile")
    original_link = next(step["command"] for step in positive["steps"] if step["name"] == "link")

    def run(record: dict, name: str, command: list[str], timeout: int = 600) -> int:
        log = build / record["name"] / (name + ".log")
        started = time.monotonic()
        with log.open("w") as stream:
            stream.write(shlex.join(command) + "\n")
            stream.flush()
            process = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
        record["steps"].append({"name": name, "command": command, "exit_code": process.returncode,
                                "seconds": round(time.monotonic() - started, 3), "log": str(log), "log_sha256": digest(log)})
        save()
        return process.returncode

    try:
        for mutation in MUTATIONS:
            directory = build / mutation["name"]
            directory.mkdir()
            source = ROOT / mutation["source"]
            text = source.read_text()
            require(digest(source) == positive["source_sha256"][mutation["source"]], "Original source changed")
            require(text.count(mutation["before"]) == mutation["occurrences"], "Mutation anchor count changed")
            changed = directory / source.name
            changed.write_text(text.replace(mutation["before"], mutation["after"]))
            obj = directory / (source.stem + ".o")
            binary = directory / "mutant_core_tests"
            record = {key: value for key, value in mutation.items() if key != "cases"}
            record.update({"original_source_sha256": digest(source), "mutant_source": str(changed),
                           "mutant_source_sha256": digest(changed), "steps": [], "cases": [], "status": "running"})
            result["mutations"].append(record)
            compile_command = list(original_compile)
            compile_command.remove("-fno-access-control")
            compile_command[compile_command.index("-c") + 1] = str(changed)
            compile_command[compile_command.index("-o") + 1] = str(obj)
            compile_command[1:1] = ["-I" + str(source.parent), "-I" + str(ROOT / "src/libslic3r")]
            require(run(record, "compile", compile_command) == 0, "Mutant compilation failed")
            record["mutant_object_sha256"] = digest(obj)
            link_command = list(original_link)
            link_command.insert(2, str(obj))
            link_command[link_command.index("-o") + 1] = str(binary)
            require(run(record, "link", link_command) == 0, "Mutant link failed")
            record["binary_sha256"] = digest(binary)
            record["binary_bytes"] = binary.stat().st_size
            for case, expected_error in mutation["cases"].items():
                code = run(record, case, [str(binary), "--case", case, str(directory / "data")], timeout=90)
                reports = []
                for line in (directory / (case + ".log")).read_text(errors="replace").splitlines():
                    if line.startswith("{"):
                        try:
                            report = json.loads(line)
                            if report.get("case") == case:
                                reports.append(report)
                        except json.JSONDecodeError:
                            pass
                detected = code == 1 and len(reports) == 1 and reports[0].get("status") == "failed" and expected_error in reports[0].get("error", "")
                record["cases"].append({"name": case, "expected_assertion": expected_error, "mutation_detected": detected,
                                        "report": reports[0] if len(reports) == 1 else None})
                require(detected, "Control did not fail at its expected semantic assertion: " + case)
            record["status"] = "detected"
            binary.unlink()
            record["binary_retired_after_evidence"] = True
            save()
            print(mutation["name"], "detected", flush=True)
        result["status"] = "passed"
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result["status"] = "failed"
        result["error"] = str(error)
    save()
    print(json.dumps({key: result[key] for key in ["status", "error"] if key in result}, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
