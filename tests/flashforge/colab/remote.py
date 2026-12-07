#!/usr/bin/env python3
"""Build the unchanged fork and run coverage on a Colab CPU runtime.

Executed through the connected Colab app or official CLI. This is a foreground worker;
only the test overlay and explicitly listed inherited test repairs may enter the checkout.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
import urllib.request
import zipfile

FROZEN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
CONTENT_BASE = "70931e5321fa66966a5bfb251efca0e82307d427"
TURBO_COMMIT = "cf2b536909b0c2ef1ee006dcea66e55e3e287d3a"
TURBO_SHA256 = "09448f8b0733a90c5ce59971af2e44bff93d9854787af948b21705ed101dd9a5"
CGAL_SHA256 = "d7605e0a5a5ca17da7547592f6f6e4a59430a0bc861948974254d0de43eab4c0"
LEAN_SHA256 = "7289597a44543246c9227b8cae501767e095ce17f6d448b95fc4a8dc97268f6d"
ISOLATED_COMPONENTS = ("device_data", "login_controls", "toggle_controls", "button_controls", "choice_controls", "progress_controls", "ffutils", "scroll_controls", "ffutils_alloc", "static_box", "device_filter")
COMPONENT_PACKAGES = {
    "device_data": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                    "libboost-thread-dev", "libboost-chrono-dev", "libwxgtk3.2-dev"],
    "login_controls": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                       "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "xvfb", "xauth"],
    "toggle_controls": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                        "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "xvfb", "xauth"],
    "button_controls": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                        "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "libcairo2-dev", "xvfb", "xauth"],
    "scroll_controls": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                        "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "libcairo2-dev",
                        "xvfb", "xauth", "fonts-dejavu-core"],
    "choice_controls": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                        "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "xvfb", "xauth"],
    "progress_controls": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                        "libboost-dev", "libwxgtk3.2-dev", "libeigen3-dev", "xvfb", "xauth"],
    "ffutils": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                "libwxgtk3.2-dev", "libgtk-3-dev", "libcurl4-openssl-dev", "libssl-dev",
                "libboost-all-dev", "libeigen3-dev", "libtbb-dev", "libcereal-dev",
                "xvfb", "xauth", "fonts-dejavu-core"],
    "ffutils_alloc": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                      "libwxgtk3.2-dev", "libgtk-3-dev", "libcurl4-openssl-dev", "libssl-dev",
                      "libboost-all-dev", "libeigen3-dev", "libtbb-dev", "libcereal-dev",
                      "xvfb", "xauth", "fonts-dejavu-core"],
    "static_box": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv", "python3",
                   "libwxgtk3.2-dev", "libgtk-3-dev", "libcairo2-dev", "libboost-dev",
                   "libboost-log-dev", "libboost-thread-dev", "libeigen3-dev", "libtbb-dev",
                   "libcereal-dev", "libssl-dev", "xvfb", "xauth"],
    "device_filter": ["build-essential", "git", "pkg-config", "ca-certificates", "python3-venv",
                      "libwxgtk3.2-dev", "libgtk-3-dev", "libcairo2-dev",
                      "libcurl4-openssl-dev", "libssl-dev", "libboost-all-dev",
                      "libeigen3-dev", "libtbb-dev", "libcereal-dev",
                      "xvfb", "xauth", "fonts-dejavu-core"],
}
LEGACY_REPAIRS = {"tests/libslic3r/" + name for name in
                  ["test_indexed_triangle_set.cpp", "test_png_io.cpp", "test_voronoi.cpp"]}
OBJ_REPAIRS = LEGACY_REPAIRS | {"tests/test_utils.hpp"}
REPAIRS = OBJ_REPAIRS | {"tests/libslic3r/test_clipper_utils.cpp", "tests/libslic3r/test_marchingsquares.cpp"}
PACKAGES = ["build-essential", "git", "pkg-config", "ca-certificates", "zstd", "unzip", "python3-venv",
            "libboost-all-dev", "libeigen3-dev", "libcereal-dev", "libtbb-dev",
            "libnlopt-dev", "libnlopt-cxx-dev", "libopenvdb-dev", "libcurl4-openssl-dev",
            "libssl-dev", "libzstd-dev", "libbz2-dev", "libgmp-dev", "libmpfr-dev",
            "libexpat1-dev", "libpng-dev", "libjpeg-dev", "libglew-dev", "libglfw3-dev",
            "libnoise-dev", "libdbus-1-dev", "libopencv-dev", "libocct-foundation-dev",
            "libocct-modeling-data-dev", "libocct-modeling-algorithms-dev",
            "libocct-data-exchange-dev", "libocct-ocaf-dev", "libocct-visualization-dev", "xvfb", "xauth"]


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, value):
    temporary = path.with_suffix(".tmp.json")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def require(value, message):
    if not value:
        raise RuntimeError(message)


def strict_json(payload):
    def unique(items):
        result = {}
        for key, value in items:
            require(key not in result, "Duplicate JSON key: " + key)
            result[key] = value
        return result
    return json.loads(payload, object_pairs_hook=unique)


def canonical_member(name):
    require(isinstance(name, str) and bool(name), "Empty archive path")
    path = PurePosixPath(name)
    require(bool(path.parts) and not path.is_absolute() and ".." not in path.parts and "\\" not in name and
            path.as_posix() == name and not any(ord(char) < 32 for char in name), "Unsafe archive path: " + name)
    return path


def regular_member(info):
    require(not info.is_dir() and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG),
            "Non-regular archive member: " + info.filename)


def validate_archive(archive, manifest_name, *, retain_payloads=False):
    regular_member(archive.getinfo(manifest_name))
    manifest = strict_json(archive.read(manifest_name))
    require(isinstance(manifest, dict) and type(manifest.get("schema_version")) is int and
            manifest["schema_version"] == 1 and manifest.get("fork_commit") == FROZEN, "Wrong manifest baseline or schema")
    records = manifest.get("files")
    require(isinstance(records, dict) and bool(records), "Manifest has no file inventory")
    require(manifest_name not in records, "Manifest cannot list itself as a hashed payload")
    expected = set(records) | {manifest_name}
    require(len(archive.namelist()) == len(expected) and set(archive.namelist()) == expected, "Duplicate, missing or undeclared ZIP member")
    for name in expected:
        require(not any(parent.as_posix() in expected for parent in canonical_member(name).parents
                        if parent.as_posix() != "."), "Archive file conflicts with a directory: " + name)
    payloads = {}
    for name, record in records.items():
        canonical_member(name)
        info = archive.getinfo(name)
        regular_member(info)
        require(isinstance(record, dict) and set(record) == {"bytes", "sha256"} and
                type(record["bytes"]) is int and record["bytes"] >= 0 and
                isinstance(record["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", record["sha256"]),
                "Invalid artifact descriptor: " + name)
        require(info.file_size == record["bytes"], "Archive size differs: " + name)
        value = hashlib.sha256()
        size = 0
        chunks = []
        with archive.open(info) as stream:
            while chunk := stream.read(1024 * 1024):
                value.update(chunk)
                size += len(chunk)
                if retain_payloads:
                    chunks.append(chunk)
        require(size == record["bytes"] and value.hexdigest() == record["sha256"], "Archive bytes changed: " + name)
        if retain_payloads:
            payloads[name] = b"".join(chunks)
    return manifest, payloads


def validate_overlay(archive):
    manifest, payloads = validate_archive(archive, "BUNDLE_MANIFEST.json", retain_payloads=True)
    require(manifest.get("production_changes") == [] and
            manifest.get("fork_url") == "https://github.com/FlashForge/Orca-Flashforge.git", "Unexpected overlay contract")
    if manifest.get("overlay_type") == "tests_only_with_three_inherited_test_repairs":
        repairs = LEGACY_REPAIRS
    else:
        require(manifest.get("overlay_type") == "tests_only_with_declared_inherited_test_repairs" and
                manifest.get("inherited_test_repairs") in (sorted(OBJ_REPAIRS), sorted(REPAIRS)), "Unexpected overlay repair contract")
        repairs = set(manifest["inherited_test_repairs"])
    for name in payloads:
        require(name.startswith("tests/flashforge/") or name in repairs, "Non-test overlay path: " + name)
    return manifest, payloads


def unpack_overlay(bundle, repository):
    repository = repository.resolve()
    with zipfile.ZipFile(bundle) as archive:
        manifest, payloads = validate_overlay(archive)
        # Validate every byte and destination before writing any overlay file.
        for name in payloads:
            target = repository
            parts = PurePosixPath(name).parts
            for index, part in enumerate(parts):
                target = target / part
                require(not target.is_symlink(), "Overlay destination traverses a symlink: " + name)
                if target.exists():
                    require(target.is_dir() if index < len(parts) - 1 else target.is_file(), "Wrong destination type: " + name)
            require(target.resolve().is_relative_to(repository), "Overlay destination escapes repository")
        for name, payload in payloads.items():
            target = repository / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
        return manifest


def validate_link_inputs(build):
    """An archive alone is insufficient after a failed inherited-test compile."""
    cwd = build / "tests/libslic3r"
    link = cwd / "CMakeFiles/libslic3r_tests.dir/link.txt"
    require(link.is_file(), "Original inherited-test link command is missing")
    command = shlex.split(link.read_text())
    require(not any(arg.startswith("@") for arg in command), "Inspect unsupported link response file before repair")
    inputs = [(cwd / arg).resolve() for arg in command if not arg.startswith("-") and arg.endswith((".o", ".a"))]
    require(any(path.suffix == ".o" for path in inputs), "Original inherited-test link has no object inputs")
    missing = [str(path) for path in inputs if not path.is_file() or path.stat().st_size == 0]
    require(not missing, "Compilation is incomplete; link repair cannot replace missing objects: " + ", ".join(missing))
    return {"link_command": str(link), "link_command_sha256": digest(link),
            "object_inputs": sum(path.suffix == ".o" for path in inputs), "archive_inputs": sum(path.suffix == ".a" for path in inputs)}


def terminate_owned_group(process):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass
        if sig == signal.SIGTERM:
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
    return process.wait()


def versioned_venv_dependency(dependencies):
    """Select the one versioned interpreter dependency of python3-venv."""
    require(isinstance(dependencies, str) and dependencies.strip(), "python3-venv has no dependency output")
    dependency = re.compile(r"([a-z0-9][a-z0-9+.-]*)(?::[a-z0-9][a-z0-9-]*)?"
                            r"(?:\s+\((?:<<|<=|=|>=|>>)\s+[0-9A-Za-z.+:~\-]+\))?")
    matches = []
    for item in re.split(r"[,|]", dependencies.strip()):
        parsed = dependency.fullmatch(item.strip())
        require(parsed is not None, "Malformed python3-venv dependency: " + repr(item))
        version = re.fullmatch(r"python3\.([1-9][0-9]?)-venv", parsed[1])
        if version:
            matches.append((parsed[1], int(version[1])))
    require(len(matches) == 1, "Expected exactly one versioned python3.X-venv dependency")
    package, minor = matches[0]
    require(minor >= 11, "The distro venv interpreter must support Python 3.11 or newer")
    return package, minor


def resolve_venv_interpreter(log_path, env, *, bin_dir=Path("/usr/bin")):
    """Probe the package-owned interpreter without changing Colab's default."""
    audit = {"status": "running", "selection": "installed python3-venv dependency", "commands": []}

    def inspect(command):
        record = {"command": list(map(str, command)), "exit_code": None, "timeout_seconds": 30}
        audit["commands"].append(record)
        try:
            result = subprocess.run(record["command"], env=env, capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired as error:
            record["timed_out"] = True
            for name, value in [("stdout", error.stdout), ("stderr", error.stderr)]:
                record[name] = value.decode(errors="replace") if isinstance(value, bytes) else value
            raise
        record.update(exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr)
        require(result.returncode == 0, "Venv interpreter inspection failed: " + " ".join(record["command"]) +
                "\n" + result.stdout + result.stderr)
        return result.stdout

    try:
        dependencies = inspect(["dpkg-query", "-W", "-f=${Depends}", "python3-venv"])
        package, minor = versioned_venv_dependency(dependencies)
        require(bin_dir.is_absolute(), "The distro interpreter directory must be absolute")
        executable = bin_dir / ("python3." + str(minor))
        require(executable.is_file() and os.access(executable, os.X_OK), "Distro venv interpreter is not executable: " + str(executable))
        binary_sha256 = digest(executable)
        audit.update(package=package, executable=str(executable), resolved_executable=str(executable.resolve()),
                     executable_sha256=binary_sha256)
        probe = ("import ensurepip,json,sys; print(json.dumps({'executable':sys.executable,"
                 "'version':sys.version,'version_info':list(sys.version_info[:3]),"
                 "'implementation':sys.implementation.name,'ensurepip_file':ensurepip.__file__,"
                 "'ensurepip_version':ensurepip.version()}))")
        identity = strict_json(inspect([executable, "-I", "-c", probe]))
        audit["identity"] = identity
        require(isinstance(identity, dict) and identity.get("implementation") == "cpython" and
                isinstance(identity.get("version_info"), list) and len(identity["version_info"]) == 3 and
                all(type(value) is int for value in identity["version_info"]) and
                identity["version_info"][:2] == [3, minor], "Distro interpreter version differs from its package dependency")
        require(isinstance(identity.get("executable"), str) and
                Path(identity["executable"]).resolve() == executable.resolve(), "Distro interpreter reported another executable")
        require(isinstance(identity.get("ensurepip_file"), str) and Path(identity["ensurepip_file"]).is_file() and
                isinstance(identity.get("ensurepip_version"), str) and bool(identity["ensurepip_version"]),
                "The selected distro interpreter has no usable ensurepip")
        require(digest(executable) == binary_sha256, "Distro interpreter changed during inspection")
        audit["ensurepip_sha256"] = digest(identity["ensurepip_file"])
        audit["status"] = "passed"
        return executable, audit
    except Exception as error:
        audit.update(status="failed", error=type(error).__name__ + ": " + str(error))
        raise
    finally:
        write(log_path, audit)


def execute_step(state, work, name, command, *, cwd, env, accepted=(0,), timeout=21600):
    state["phase"] = name
    write(work / "job.json", state)
    print("PHASE " + name, flush=True)
    log = work / "logs" / (name + ".log")
    started = time.monotonic()
    record = {"name": name, "command": list(map(str, command)), "exit_code": None, "log": str(log)}
    with log.open("w") as stream:
        stream.write(json.dumps(record["command"]) + "\n"); stream.flush()
        try:
            process = subprocess.Popen(record["command"], cwd=cwd, env=env, stdout=stream,
                                       stderr=subprocess.STDOUT, start_new_session=True)
            try:
                record["exit_code"] = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                record["timed_out"] = True
                record["exit_code"] = terminate_owned_group(process)
                stream.write(f"\nTIMEOUT after {timeout} seconds; terminated owned process group\n")
            except BaseException as error:
                record["interrupted"] = type(error).__name__ + ": " + str(error)
                record["exit_code"] = terminate_owned_group(process)
                stream.write("\nInterrupted owned process group: " + record["interrupted"] + "\n")
        except OSError as error:
            record["error"] = type(error).__name__ + ": " + str(error)
            stream.write(record["error"] + "\n")
    record.update(log_sha256=digest(log), seconds=round(time.monotonic() - started, 3))
    state["steps"].append(record)
    write(work / "job.json", state)
    require(not record.get("timed_out") and not record.get("interrupted") and record["exit_code"] in accepted,
            name + " failed with exit " + str(record["exit_code"]) + ": " + str(log))
    return record["exit_code"]


def retain_worker_inputs(work, bundle, state):
    """Retain the executed worker and validated upload, without connection state."""
    for name, original, expected in (
        ("remote-bootstrap.py", Path(__file__), state["runner_sha256"]),
        ("input-bundle.zip", bundle, state["bundle_sha256"]),
    ):
        require(original.is_file() and not original.is_symlink(), "Worker input must be a regular file")
        destination = work / "logs" / name
        with original.open("rb") as source, destination.open("xb") as target:
            shutil.copyfileobj(source, target)
        require(digest(destination) == expected, "Retained worker input digest differs: " + name)
        state.setdefault("retained_inputs", {})[name] = {
            "path": str(destination), "sha256": expected, "bytes": destination.stat().st_size}
    write(work / "job.json", state)


def retain_incomplete_component_artifacts(work, repository, component, state):
    """Bind every regular build artifact when a runner died before its report.

    This is an uncredited failure inventory. It is confined to one component's
    fresh build directory and never enumerates runtime homes or credentials.
    """
    require(component in ISOLATED_COMPONENTS, "Unsupported isolated component")
    work, repository = work.resolve(), repository.absolute()
    require(repository == work / "Orca-Flashforge", "Unexpected component repository root")
    build = repository / "build" / ("colab-" + component)
    for directory in (repository, repository / "build", build):
        require(not directory.is_symlink(), "Incomplete artifact directory cannot be a symlink")
    if not build.exists():
        require(state["status"] != "passed", "Passed component has no build directory")
        return
    require(build.is_dir(), "Incomplete artifact root is not a directory")
    report = build / "results.json"
    require(not report.is_symlink(), "Component report cannot be a symlink")
    if report.is_file():
        return
    require(not report.exists(), "Component report is not a regular file")
    destination = build / "incomplete-artifacts.json"
    require(not destination.exists(), "Incomplete artifact inventory already exists")
    identities = {}
    for path in sorted(build.rglob("*")):
        require(not path.is_symlink(), "Incomplete build contains a symlink: " + str(path))
        if path.is_dir():
            continue
        require(stat.S_ISREG(path.stat().st_mode), "Incomplete build contains a non-regular artifact")
        require(path.resolve().is_relative_to(build), "Incomplete artifact escapes its component build")
        identities[str(path)] = digest(path)
    inventory = {"schema_version": 1, "status": "incomplete_runner_report_absent",
                 "component": component, "fork_commit": FROZEN, "build_root": str(build),
                 "coverage_credit": False, "whole_custom_scope_coverage_claimed": False,
                 "artifact_sha256": identities}
    with destination.open("x") as stream:
        stream.write(json.dumps(inventory, indent=2) + "\n")
    state["status"] = "failed"
    state["incomplete_component_artifacts"] = {"path": str(destination), "sha256": digest(destination),
                                               "files": len(identities), "coverage_credit": False}


def export_evidence(work, repository, state):
    """Export report-bound files of any extension, with explicit missing/retired limits."""
    work, repository = work.resolve(), repository.resolve()
    paths = {p for p in (work / "logs").rglob("*") if p.is_file()}
    paths.update(p for p in [work / "job.json", work / "overlay-manifest.json", work / "environment.json",
                            work / "cgal/installed-headers.json"] if p.is_file())
    errors, external, retired = [], [], []
    bindings = {}
    reports = []
    if repository.exists():
        paths.update(p for p in (repository / "tests/flashforge").rglob("*") if p.is_file()
                     and not {".lake", "__pycache__"}.intersection(p.parts))
        for path in (repository / "build").rglob("*"):
            if not path.is_file() or {".lake", "__pycache__", "turbo-cas"}.intersection(path.parts):
                continue
            if (path.suffix in {".json", ".log", ".stdout", ".stderr", ".gcno", ".gcda", ".lean", ".patch",
                                ".cpp", ".hpp", ".c", ".h", ".py", ".toml", ".txt", ".make", ".o", ".a"}
                    or path.name.endswith(".gcov.json.gz") or path.name in {"core_tests", ".coverage", "lean-toolchain"}):
                paths.add(path)
            if path.suffix == ".json":
                reports.append(path)

    def add_binding(report, filename, expected, role):
        if not isinstance(filename, str) or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise RuntimeError("Malformed artifact binding in " + str(report) + ": " + role)
        path = Path(filename)
        if not path.is_absolute():
            canonical_member(filename)
            anchor = repository if path.parts[0] in {"src", "tests", "build", "scripts", "tools", "cmake", "localization"} else report.parent
            path = anchor / path
        descriptor = {"report": report.relative_to(work).as_posix(), "role": role,
                      "path": str(path), "sha256": expected}
        try:
            require(path.is_file(), "Missing bound artifact: " + str(path))
            require(digest(path) == expected, "Changed bound artifact: " + str(path))
            if path.resolve().is_relative_to(work):
                name = path.relative_to(work).as_posix()
                require(name not in bindings or bindings[name] == expected, "Conflicting artifact hashes: " + name)
                bindings[name] = expected
                paths.add(path)
            else:
                descriptor["included"] = False
                descriptor["reason"] = "Dependency outside this job's work directory; hash checked locally"
                external.append(descriptor)
        except (OSError, RuntimeError) as error:
            errors.append({**descriptor, "error": str(error)})

    def add_environment_reference(report, record, location):
        descriptor = {"report": report.relative_to(work).as_posix(), "record": location,
                      "classification": "reference_only_environment_dependency"}
        try:
            require(isinstance(record, dict) and set(record) ==
                    {"path", "sha256", "bytes", "role", "artifact_retained", "coverage_credit"},
                    "Malformed external environment dependency")
            descriptor.update(record)
            require(record["artifact_retained"] is False and record["coverage_credit"] is False,
                    "External environment dependencies cannot claim retained artifacts or coverage")
            require(isinstance(record["role"], str) and record["role"] in
                    {"cxx_driver", "gcov_reader", "compiler_backend", "static_coverage_runtime",
                     "third_party_compile_dependency", "loaded_shared_library", "display_server",
                     "display_launcher", "display_auth_tool", "cairo_dependency_configuration"},
                    "Unsupported external environment role")
            require(type(record["bytes"]) is int and record["bytes"] >= 0 and
                    isinstance(record["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", record["sha256"]),
                    "Invalid external environment size or digest")
            require(isinstance(record["path"], str), "External environment path is missing")
            path = Path(record["path"])
            require(path.is_absolute() and path.is_file(), "External environment dependency is not an existing absolute file")
            require(not path.resolve().is_relative_to(work.resolve()),
                    "Job artifacts cannot be reclassified as external environment dependencies")
            require(path.stat().st_size == record["bytes"], "External environment dependency size changed")
            require(digest(path) == record["sha256"], "External environment dependency bytes changed")
            external.append({**descriptor, "included": False, "verified_on_runtime": True,
                             "reason": "Installed environment identity only; bytes are not retained in this export"})
        except (OSError, RuntimeError) as error:
            errors.append({**descriptor, "error": str(error)})

    def visit(report, record, location=""):
        if isinstance(record, list):
            for index, value in enumerate(record):
                visit(report, value, location + "/" + str(index))
        elif isinstance(record, dict):
            if record.get("binary_retired_after_evidence") is True:
                retired.append({"report": report.relative_to(work).as_posix(), "record": location,
                                "sha256": record.get("binary_sha256"), "reason": "Runner deliberately retired negative-control binary"})
            for key, value in record.items():
                if key == "external_environment_dependencies":
                    require(isinstance(value, list), "External environment dependencies must be a list")
                    for index, entry in enumerate(value):
                        add_environment_reference(report, entry, location + "/" + key + "/" + str(index))
                    continue
                if key in {"artifact_sha256", "raw_artifacts", "raw_coverage_artifacts_sha256", "source_sha256",
                           "fixture_files_sha256", "proof_source_sha256", "test_sha256",
                           "original_dependencies_sha256"} and isinstance(value, dict):
                    for filename, expected in value.items():
                        add_binding(report, filename, expected, location + "/" + key)
                elif key == "sha256":
                    filename = next((record.get(label) for label in ("path", "object", "runtime_path", "actual")
                                     if record.get(label) is not None), None)
                    if isinstance(filename, str):
                        add_binding(report, filename, value, location + "/" + key)
                    elif isinstance(filename, list) and isinstance(value, list):
                        require(len(filename) == len(value), "Artifact path/hash length differs")
                        for name, expected in zip(filename, value):
                            add_binding(report, name, expected, location + "/" + key)
                elif key.endswith("_sha256") and isinstance(value, str):
                    filename = record.get(key[:-7])
                    if key == "runner_sha256":
                        filename = record.get("runner_snapshot", filename)
                    if isinstance(filename, str):
                        add_binding(report, filename, value, location + "/" + key)
                visit(report, value, location + "/" + key)

    if "retained_inputs" in state:
        try:
            visit(work / "job.json", {"retained_inputs": state["retained_inputs"]})
        except (ValueError, KeyError, RuntimeError, OSError) as error:
            errors.append({"report": "job.json", "error": str(error)})
    for report in sorted(reports):
        try:
            visit(report, strict_json(report.read_bytes()))
        except (ValueError, KeyError, RuntimeError, OSError) as error:
            errors.append({"report": report.relative_to(work).as_posix(), "error": str(error)})
    if errors:
        state["status"] = "failed"
        state["export_integrity_errors"] = errors
    write(work / "job.json", state)
    paths.add(work / "job.json")
    output = work / "coverage-evidence.zip"
    inventory = {"schema_version": 1, "source_root": str(repository), "work_root": str(work),
                 "fork_commit": FROZEN, "bundle_sha256": state.get("bundle_sha256"),
                 "remote_job_status": state["status"], "report_artifact_bindings": bindings,
                 "integrity_errors": errors, "external_dependencies": external, "retired_artifacts": retired,
                 "whole_custom_scope_coverage_claimed": False, "files": {}}
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as archive:
        for path in sorted(paths):
            require(path.resolve().is_relative_to(work), "Export path escapes job: " + str(path))
            name = path.relative_to(work).as_posix()
            canonical_member(name)
            value, size = hashlib.sha256(), 0
            with path.open("rb") as source, archive.open(name, "w", force_zip64=True) as target:
                while chunk := source.read(1024 * 1024):
                    value.update(chunk)
                    size += len(chunk)
                    target.write(chunk)
            inventory["files"][name] = {"bytes": size, "sha256": value.hexdigest()}
            require(name not in bindings or bindings[name] == value.hexdigest(), "Artifact changed during export: " + name)
        archive.writestr("EVIDENCE_MANIFEST.json", json.dumps(inventory, indent=2) + "\n")
    return {"path": str(output), "bytes": output.stat().st_size, "sha256": digest(output),
            "files": len(inventory["files"])}


def run_isolated_component(name, repository, python, step):
    """Execute a named complete native suite without entering the core pipeline."""
    require(name in ISOLATED_COMPONENTS, "Unsupported isolated component")
    cxx, gcov = shutil.which("g++"), shutil.which("gcov")
    require(cxx and gcov, "GCC and gcov are required")
    command = [python, repository / "tests/flashforge" / name / "run.py",
               "--build-dir", repository / "build" / ("colab-" + name),
               "--cxx", cxx, "--gcov", gcov]
    if name in ("ffutils", "ffutils_alloc", "static_box", "device_filter"):
        command += ["--job-work-root", repository.parent]
    if name in ("login_controls", "toggle_controls", "button_controls", "choice_controls", "progress_controls", "ffutils", "scroll_controls", "static_box", "device_filter"):
        display_tools = {tool: shutil.which(tool) for tool in ("xvfb-run", "Xvfb", "xauth")}
        require(all(display_tools.values()), "xvfb-run, Xvfb and xauth are required for the GUI component")
        command = [display_tools["xvfb-run"], "-a",
                   "--server-args=-screen 0 1280x1024x24 -nolisten tcp", *command]
    step("compiler-identity", [cxx, "--version"])
    step("gcov-identity", [gcov, "--version"])
    step("dependency-versions", ["dpkg-query", "-W", "-f=${Package}\\t${Version}\\n"])
    step("component-" + name, command, cwd=repository)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--bundle-sha256", required=True)
    parser.add_argument("--work", type=Path, default=Path("/content/orca-flashforge-coverage"))
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--turbo-binary", type=Path)
    parser.add_argument("--components", action="store_true", help="Also rerun the smaller component suites")
    parser.add_argument("--component-only", choices=ISOLATED_COMPONENTS,
                        help="Run one native component instead of the full core pipeline")
    args = parser.parse_args()
    require(not args.component_only or not (args.components or args.turbo_binary),
            "Isolated component execution cannot also request the core component/formal pipeline")
    work = args.work.resolve()
    require(not work.exists() or not any(work.iterdir()), "Use a fresh remote work directory")
    work.mkdir(parents=True, exist_ok=True)
    logs = work / "logs"
    logs.mkdir()
    repository = work / "Orca-Flashforge"
    state = {"schema_version": 1, "status": "running", "phase": "initialization", "pid": os.getpid(),
             "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
             "fork_commit": FROZEN, "source_root": str(repository), "work_root": str(work), "bundle_sha256": args.bundle_sha256,
             "runner_sha256": digest(__file__), "steps": [], "whole_custom_scope_coverage_claimed": False,
             "eligible_for_rebase": False, "formal_requested": args.turbo_binary is not None,
             "execution_profile": "component_only" if args.component_only else "full_core",
             "component_only": args.component_only}
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", MPLBACKEND="Agg", CMAKE_BUILD_PARALLEL_LEVEL=str(args.jobs))
    def interrupted(signum, frame):
        raise RuntimeError("Bootstrap interrupted by signal " + str(signum))
    signal.signal(signal.SIGTERM, interrupted)

    def step(name, command, *, cwd=work, accepted=(0,), timeout=21600):
        return execute_step(state, work, name, command, cwd=cwd, env=env, accepted=accepted, timeout=timeout)

    def download(url, destination, expected):
        with urllib.request.urlopen(url, timeout=120) as source, destination.open("wb") as target:
            shutil.copyfileobj(source, target)
        require(digest(destination) == expected, "Downloaded dependency digest differs: " + destination.name)

    try:
        require(sys.version_info >= (3, 11), "Python 3.11 or newer is required")
        require(platform.system() == "Linux" and platform.machine() == "x86_64", "This job targets Linux x86_64")
        require(args.jobs > 0 and args.jobs <= 4, "Use one to four compiler jobs")
        require(digest(args.bundle) == args.bundle_sha256, "Upload bundle digest differs")
        with zipfile.ZipFile(args.bundle) as archive:
            validate_overlay(archive)
        retain_worker_inputs(work, args.bundle, state)
        environment = {"platform": platform.platform(), "python": sys.version, "cpu_count": os.cpu_count(),
                       "libc": platform.libc_ver(),
                       "os_release": Path("/etc/os-release").read_text(),
                       "meminfo": Path("/proc/meminfo").read_text(),
                       "disk": dict(zip(["total", "used", "free"], shutil.disk_usage(work)))}
        write(work / "environment.json", environment)
        if args.turbo_binary:
            require(digest(args.turbo_binary) == TURBO_SHA256, "Uploaded TurboLean does not match the tested executable")
            args.turbo_binary.chmod(0o700)
            # The uploaded build needs its real dynamic loader. Retain incompatible GLIBC errors.
            step("turbo-version", [args.turbo_binary, "--version"], timeout=30)
        required_gib = 4 if args.component_only else 12
        require(environment["disk"]["free"] >= required_gib * 1024**3,
                "At least " + str(required_gib) + " GiB free disk is required for this native build")
        sudo = [] if os.geteuid() == 0 else ["sudo", "-n"]
        step("apt-update", [*sudo, "apt-get", "update"], timeout=900)
        packages = COMPONENT_PACKAGES[args.component_only] if args.component_only else PACKAGES
        step("apt-dependencies", [*sudo, "apt-get", "install", "-y", "--no-install-recommends", *packages], timeout=1800)
        if args.components:
            wx_package = next((name for name in ["libwxgtk3.2-dev", "libwxgtk3.0-gtk3-dev"]
                               if "Candidate: (none)" not in subprocess.check_output(["apt-cache", "policy", name], text=True)
                               and "Candidate:" in subprocess.check_output(["apt-cache", "policy", name], text=True)), None)
            require(wx_package is not None, "No actual wxWidgets development package is available")
            step("apt-wx", [*sudo, "apt-get", "install", "-y", "--no-install-recommends", wx_package], timeout=900)
        state["phase"] = "venv-interpreter-selection"
        write(work / "job.json", state)
        print("PHASE venv-interpreter-selection", flush=True)
        venv_python, venv_identity = resolve_venv_interpreter(logs / "venv-interpreter-selection.json", env)
        environment["venv_interpreter"] = venv_identity
        write(work / "environment.json", environment)
        step("venv", [venv_python, "-m", "venv", work / "python"])
        python = work / "python/bin/python"
        cmake = work / "python/bin/cmake"
        step("python-tools", [python, "-m", "pip", "install", "--disable-pip-version-check",
                              "cmake==3.31.10", "gcovr==8.9", "coverage==7.6.1", "openpyxl==3.1.5",
                              "polib==1.2.0", "et-xmlfile==2.0.0"], timeout=900)
        step("git-init", ["git", "init", repository])
        step("git-origin", ["git", "remote", "add", "origin", "https://github.com/FlashForge/Orca-Flashforge.git"], cwd=repository)
        step("git-sparse-init", ["git", "sparse-checkout", "init", "--cone"], cwd=repository)
        step("git-sparse-paths", ["git", "sparse-checkout", "set", "src", "tests", "cmake", "deps", "scripts", "tools",
                                  "doc", ".github", "Orca-FlashForge_doc", "localization/tools"], cwd=repository)
        step("git-fetch-frozen", ["git", "fetch", "--filter=blob:none", "--depth=1", "origin", FROZEN], cwd=repository, timeout=1800)
        step("git-checkout-frozen", ["git", "checkout", "--detach", FROZEN], cwd=repository, timeout=1800)
        require(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repository, text=True).strip() == FROZEN, "Wrong checkout")
        manifest = unpack_overlay(args.bundle, repository)
        write(work / "overlay-manifest.json", manifest)
        step("production-guard", ["git", "diff", "--exit-code", FROZEN, "--", "src", "cmake", "CMakeLists.txt", "version.inc"], cwd=repository)
        if args.component_only:
            run_isolated_component(args.component_only, repository, python, step)
        else:
            cgal_zip = work / "cgal-v5.4.zip"
            download("https://github.com/CGAL/cgal/archive/refs/tags/v5.4.zip", cgal_zip, CGAL_SHA256)
            with zipfile.ZipFile(cgal_zip) as archive:
                archive.extractall(work / "cgal")
            cgal = work / "cgal/cgal-5.4"
            require((cgal / "CGALConfig.cmake").is_file(), "CGAL package was not extracted")
            cgal_zip.unlink()
            step("cgal-original-headers", [*sudo, python, repository / "tests/flashforge/full-build/install_cgal_headers.py",
                                           "--cgal-source", cgal, "--deps-prefix", "/",
                                           "--manifest", work / "cgal/installed-headers.json"], cwd=repository)
            cxx = shutil.which("g++")
            cc = shutil.which("gcc")
            gcov = shutil.which("gcov")
            require(cxx and cc and gcov, "GCC and gcov are required")
            step("compiler-identity", [cxx, "--version"])
            step("gcov-identity", [gcov, "--version"])
            step("dependency-versions", ["dpkg-query", "-W", "-f=${Package}\t${Version}\n"])
            full = repository / "build/colab-full-core"
            probe = repository / "tests/flashforge/full-build/probe.py"
            common = ["--build-dir", full, "--deps-prefix", "/", "--cmake", cmake, "--cxx", cxx, "--cc", cc]
            step("core-configure", [python, probe, "configure", *common, "--cgal-dir", cgal, "--gcc-low-memory"], cwd=repository)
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
    except Exception as error:
        state["status"] = "failed"
        state["error"] = type(error).__name__ + ": " + str(error)
        print(state["error"], file=sys.stderr, flush=True)
    finally:
        state["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        if args.component_only:
            try:
                retain_incomplete_component_artifacts(work, repository, args.component_only, state)
            except Exception as error:
                state["incomplete_artifact_inventory_error"] = type(error).__name__ + ": " + str(error)
                state["status"] = "failed"
        write(work / "job.json", state)
        try:
            state["evidence"] = export_evidence(work, repository, state)
        except Exception as error:
            state["export_error"] = type(error).__name__ + ": " + str(error)
            state["status"] = "failed"
        write(work / "job.json", state)
        print(json.dumps(state, indent=2), flush=True)
    return 0 if state["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
