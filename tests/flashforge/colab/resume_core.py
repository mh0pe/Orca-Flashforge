#!/usr/bin/env python3
"""Continue the recorded core build after its inherited OBJ test API mismatch.

The completed failure, its full archive, and the exact test-only repair are
retained. The unchanged remainder of the frozen bootstrap runs in foreground.
This script does not allocate, authenticate, stop, or select a runtime.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import urllib.request

BOOTSTRAP_SHA256 = "634f49b78fbe21bc709580202882ace56317a77335425a21e7f84e4aab3f61cb"
FROZEN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
BEFORE_SHA256 = "cc3586661c340038dad1904095b33f70a54b1f646c750983136929ed560ab549"
AFTER_SHA256 = "4e8323bc7355dce85e1e79d12b9b809d3dd29cadef45678480f5f43f79df026d"
OLD = b"    Slic3r::load_obj(fpath.c_str(), &mesh);"
NEW = (b"    Slic3r::ObjInfo obj_info;\n    std::string message;\n"
       b"    Slic3r::load_obj(fpath.c_str(), &mesh, obj_info, message);")


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--original-bootstrap", type=Path, required=True)
    parser.add_argument("--previous-job-sha256", required=True)
    parser.add_argument("--previous-export-sha256", required=True)
    parser.add_argument("--previous-launch", type=Path, required=True)
    parser.add_argument("--previous-launch-sha256", required=True)
    parser.add_argument("--turbo-binary", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--components", action="store_true")
    args = parser.parse_args()
    work = args.work.resolve()
    repository = work / "Orca-Flashforge"
    require(1 <= args.jobs <= 4, "Use one to four compiler jobs")
    require(digest(args.original_bootstrap) == BOOTSTRAP_SHA256, "Original bootstrap changed")
    spec = importlib.util.spec_from_file_location("frozen_colab_bootstrap", args.original_bootstrap)
    bootstrap = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bootstrap)
    require(digest(args.turbo_binary) == bootstrap.TURBO_SHA256, "TurboLean identity changed")
    previous_job = work / "job.json"
    previous_archive = work / "coverage-evidence.zip"
    require(digest(previous_job) == args.previous_job_sha256, "Previous job changed")
    require(digest(previous_archive) == args.previous_export_sha256, "Previous export changed")
    require(digest(args.previous_launch) == args.previous_launch_sha256, "Previous launch changed")
    previous = bootstrap.strict_json(previous_job.read_bytes())
    launch = bootstrap.strict_json(args.previous_launch.read_bytes())
    require(launch.get("status") == "finished" and launch.get("exit_code") == 1 and
            launch.get("work") == str(work), "Prior foreground execution must be finished and failed")
    require(previous.get("status") == "failed" and previous.get("phase") == "core-build" and
            previous.get("fork_commit") == FROZEN and previous.get("work_root") == str(work) and
            previous.get("source_root") == str(repository), "Unexpected previous failure or source root")
    require(previous.get("evidence", {}).get("sha256") == args.previous_export_sha256 and
            not previous.get("export_error"), "Previous job lacks a complete recorded export")
    require(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repository, text=True).strip() == FROZEN,
            "Frozen source revision changed")
    subprocess.run(["git", "diff", "--exit-code", FROZEN, "--", "src", "cmake", "CMakeLists.txt", "version.inc"],
                   cwd=repository, check=True)
    require(not subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"],
                                        cwd=repository).strip(), "Untracked production files invalidate the baseline")
    source = repository / "tests/test_utils.hpp"
    before = source.read_bytes()
    require(hashlib.sha256(before).hexdigest() == BEFORE_SHA256 and before.count(OLD) == 1,
            "Inherited helper is not the expected original source")
    require(before == subprocess.check_output(["git", "show", FROZEN + ":tests/test_utils.hpp"], cwd=repository),
            "Inherited helper differs from frozen Git bytes")
    after = before.replace(OLD, NEW)
    require(hashlib.sha256(after).hexdigest() == AFTER_SHA256, "Unexpected repair bytes")
    attempt = repository / "build/colab-core-resume-001"
    require(not attempt.exists(), "This continuation was already attempted; preserve it and inspect first")
    history = work / "history/core-before-resume-001"
    require(not history.exists(), "Previous attempt snapshots already exist")
    attempt.mkdir()
    history.mkdir(parents=True)
    snapshots = {
        "previous-job.json": previous_job, "previous-launch.json": args.previous_launch,
        "frozen-bootstrap.py": args.original_bootstrap, "resume-source.py": Path(__file__),
    }
    for name, path in snapshots.items():
        shutil.copy2(path, history / name)
    (history / "test-utils-before.hpp").write_bytes(before)
    (history / "test-utils-after.hpp").write_bytes(after)
    retained_archive = history / "coverage-evidence.zip"
    require(not retained_archive.exists(), "Prior attempt archive already exists")
    previous_archive.rename(retained_archive)
    audit = {
        "schema_version": 1, "status": "repair_prepared", "source_commit": FROZEN,
        "production_source_modified": False, "test_only_repair": "tests/test_utils.hpp",
        "reason": "Provide the actual ObjInfo and message output arguments required by the frozen OBJ loader",
        "prior_status": "failed", "prior_native_execution_credit": False,
        "previous_export": {"path": str(retained_archive), "sha256": args.previous_export_sha256,
                            "bytes": retained_archive.stat().st_size},
        "artifact_sha256": {str(path): digest(path) for path in history.iterdir() if path.is_file()},
        "fixture_files_sha256": {"tests/test_utils.hpp": AFTER_SHA256},
        "old_utf8": OLD.decode(), "new_utf8": NEW.decode(),
        "whole_custom_scope_coverage_claimed": False,
    }
    source.write_bytes(after)
    bootstrap.write(attempt / "repair.json", audit)
    state = dict(previous)
    state["steps"] = []
    for key in ("error", "export_error", "export_integrity_errors", "evidence", "finished_utc",
                "original_cmake_build_exit_code"):
        state.pop(key, None)
    state.update(status="running", phase="core-resume-001", pid=os.getpid(),
                 resumed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                 continuation={"repair_record": str(attempt / "repair.json"),
                               "repair_record_sha256": digest(attempt / "repair.json"),
                               "runner": str(history / "resume-source.py"),
                               "runner_sha256": digest(history / "resume-source.py")})
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", MPLBACKEND="Agg", CMAKE_BUILD_PARALLEL_LEVEL=str(args.jobs))
    def interrupted(signum, frame):
        raise RuntimeError("Continuation interrupted by signal " + str(signum))
    signal.signal(signal.SIGTERM, interrupted)
    bootstrap.write(work / "job.json", state)
    try:
        run_remaining(args, work, repository, state, env, bootstrap)
    except Exception as error:
        state["status"] = "failed"
        state["error"] = type(error).__name__ + ": " + str(error)
        print(state["error"], file=sys.stderr, flush=True)
    finally:
        state["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        bootstrap.write(work / "job.json", state)
        try:
            state["evidence"] = bootstrap.export_evidence(work, repository, state)
        except Exception as error:
            state["export_error"] = type(error).__name__ + ": " + str(error)
            state["status"] = "failed"
        bootstrap.write(work / "job.json", state)
        print(json.dumps(state, indent=2), flush=True)
    return 0 if state["status"] == "passed" else 1


def run_remaining(args, work, repository, state, env, bootstrap):
    # This function's continuation body is copied from the hash-pinned original
    # bootstrap, beginning at core-build. An independent AST receipt binds it.
    FROZEN, CONTENT_BASE = bootstrap.FROZEN, bootstrap.CONTENT_BASE
    TURBO_COMMIT, LEAN_SHA256 = bootstrap.TURBO_COMMIT, bootstrap.LEAN_SHA256
    TURBO_SHA256 = bootstrap.TURBO_SHA256
    require, write, validate_link_inputs = bootstrap.require, bootstrap.write, bootstrap.validate_link_inputs
    python = work / "python/bin/python"
    cmake = work / "python/bin/cmake"
    cgal = work / "cgal/cgal-5.4"
    cxx, cc, gcov = shutil.which("g++"), shutil.which("gcc"), shutil.which("gcov")
    require(cxx and cc and gcov, "GCC and gcov are required")
    full = repository / "build/colab-full-core"
    probe = repository / "tests/flashforge/full-build/probe.py"
    common = ["--build-dir", full, "--deps-prefix", "/", "--cmake", cmake, "--cxx", cxx, "--cc", cc]
    def step(name, command, *, cwd=work, accepted=(0,), timeout=21600):
        return bootstrap.execute_step(state, work, "resume-001-" + name, command,
                                      cwd=cwd, env=env, accepted=accepted, timeout=timeout)
    def download(url, destination, expected):
        with urllib.request.urlopen(url, timeout=120) as source, destination.open("wb") as target:
            shutil.copyfileobj(source, target)
        require(digest(destination) == expected, "Downloaded dependency digest differs: " + destination.name)

    build_exit = step("core-build", [python, probe, "build", *common, "--jobs", str(args.jobs)], cwd=repository, accepted=(0, 1))
    state["original_cmake_build_exit_code"] = build_exit
    write(work / "job.json", state)
    # A missing split dependency at final link is repairable. Compilation failures are not.
    require((full / "src/libslic3r/liblibslic3r.a").is_file(), "Original core archive did not finish; preserve build failure")
    state["inherited_link_inputs"] = validate_link_inputs(full)
    write(work / "job.json", state)
    step("core-link-support", [python, probe, "build-link-support", *common], cwd=repository)
    link_exit = step("core-original-link", [python, probe, "link-original", *common, "--headless-support"], cwd=repository, accepted=(0, 1))
    if link_exit:
        failure = sorted(full.glob("probe-link-original-*.log"))[-1]
        step("core-real-module-link", [python, probe, "link-system-modules", *common,
                                       "--headless-support", "--failed-build-log", failure], cwd=repository)
    positive = repository / "build/colab-core"
    step("core-tests", [python, repository / "tests/flashforge/core/run.py", "--core-build-dir", full,
                        "--deps-prefix", "/", "--build-dir", positive, "--cxx", cxx, "--gcov", gcov,
                        "--coverage", "gcov", "--collect"], cwd=repository)
    step("core-negative-controls", [python, repository / "tests/flashforge/core/negative_controls.py",
                                    "--positive-run", positive, "--build-dir", repository / "build/colab-core-controls"], cwd=repository)
    step("core-pressure-control", [python, repository / "tests/flashforge/core/debug_pressure.py",
                                   "--positive-run", positive, "--build-dir", repository / "build/colab-core-pressure",
                                   "--gcov", gcov], cwd=repository)
    if args.turbo_binary:
        lean_archive = work / "lean-4.35.0-linux.tar.zst"
        download("https://github.com/leanprover/lean4/releases/download/v4.35.0/lean-4.35.0-linux.tar.zst", lean_archive, LEAN_SHA256)
        step("lean-unpack", ["tar", "--zstd", "-xf", lean_archive, "-C", work], timeout=600)
        lean_archive.unlink()
        elan_home = work / "elan"
        toolchain = elan_home / "toolchains/leanprover--lean4---v4.35.0"
        toolchain.parent.mkdir(parents=True)
        (work / "lean-4.35.0-linux").rename(toolchain)
        lean_bin = toolchain / "bin"
        env["ELAN_HOME"] = str(elan_home)
        env["PATH"] = str(lean_bin) + os.pathsep + env["PATH"]
        step("lean-version", [lean_bin / "lean", "--version"], timeout=30)
        turbo_source = work / "turbo-lean-source"
        step("turbo-source-init", ["git", "init", turbo_source])
        step("turbo-source-fetch", ["git", "fetch", "--depth=1", "https://github.com/Th0rgal/turbo-lean.git", TURBO_COMMIT], cwd=turbo_source)
        step("turbo-source-checkout", ["git", "checkout", "--detach", TURBO_COMMIT], cwd=turbo_source)
        step("core-contracts", [python, repository / "tests/flashforge/core/contracts/run.py", "--positive-run", positive,
                                "--build-dir", repository / "build/colab-core-contracts", "--turbo-lean", args.turbo_binary,
                                "--turbo-source", turbo_source], cwd=repository)
        if args.components:
            step("protocol-contracts", [python, repository / "tests/flashforge/protocol/run.py",
                                        "--build-dir", repository / "build/colab-protocol", "--turbo-lean", args.turbo_binary,
                                        "--turbo-source", turbo_source, "--expected-turbo-sha256", TURBO_SHA256], cwd=repository)
    if args.components:
        step("git-upstream-base", ["git", "fetch", "--filter=blob:none", "--depth=1",
                                   "https://github.com/SoftFever/OrcaSlicer.git", CONTENT_BASE], cwd=repository, timeout=1800)
        for name in ["commands", "connection", "wan_connection", "communication_helper", "token_manager",
                     "wan_workers", "download_tool", "network", "native", "multicom", "conversion", "nanosvg",
                     "localization", "translation_conversion"]:
            runner = repository / "tests/flashforge" / name / ("run_suite.py" if name == "multicom" else "run.py")
            command = [python, runner, "--build-dir", repository / "build" / ("colab-" + name)]
            if name == "conversion":
                command += ["--jobs", str(args.jobs)]
            step("component-" + name, command, cwd=repository)
        if args.turbo_binary:
            conversion = repository / "build/colab-conversion"
            step("texture-contracts", [python, repository / "tests/flashforge/conversion/formal.py",
                                       "--build-dir", repository / "build/colab-texture-contracts",
                                       "--native-report", conversion / "results.json",
                                       "--native-binary", conversion / "conversion-tests",
                                       "--turbo-lean", args.turbo_binary, "--turbo-source", turbo_source], cwd=repository)
    step("final-production-guard", ["git", "diff", "--exit-code", FROZEN, "--", "src", "cmake", "CMakeLists.txt", "version.inc"], cwd=repository)
    state["status"] = "passed"


if __name__ == '__main__':
    raise SystemExit(main())
