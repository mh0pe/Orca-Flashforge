#!/usr/bin/env python3
"""Resume the saved original core on a fresh, separately owned Colab runtime.

The original absolute build paths preserve thin-archive and gcov identities.
Only missing inherited-test objects are compiled. No runtime is allocated,
authenticated, selected or stopped here. The caller uses the official Colab CLI.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import platform
import posixpath
import re
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

FROZEN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
WORK = Path("/content/orca-coverage-0119b11a507b4650a06d84f0e5f947ca")
CACHE_SHA256 = "01b07790ab284c0f6497a3c1bf250985fc5a1c51c8f2c33c7c78b67d3d766751"
CACHE_BYTES = 413365950
CACHE_LIBRARY_ID = "libfile_fde3_f-5a5e61698cb88191a7125ec50db1b15e_c44702440d7481919f3597ef8fe106b6"
BUNDLE_SHA256 = "d13142308dd57ccbdde19ab1401d12bc0db235425348c5668755012a23612363"
BOOTSTRAP_SHA256 = "634f49b78fbe21bc709580202882ace56317a77335425a21e7f84e4aab3f61cb"
BOOTSTRAP_MEMBER = "history/core-before-resume-001/frozen-bootstrap.py"
FULL_PREFIX = "Orca-Flashforge/build/colab-full-core/"
REPAIRS = (
    ("tests/test_utils.hpp", "cc3586661c340038dad1904095b33f70a54b1f646c750983136929ed560ab549",
     "4e8323bc7355dce85e1e79d12b9b809d3dd29cadef45678480f5f43f79df026d", (
         (b"    Slic3r::load_obj(fpath.c_str(), &mesh);",
          b"    Slic3r::ObjInfo obj_info;\n    std::string message;\n    Slic3r::load_obj(fpath.c_str(), &mesh, obj_info, message);", 1),)),
    ("tests/libslic3r/test_clipper_utils.cpp", "3cbc757007365afef049dda3ddd84857bdbe506728e965c487300f71c6fe22ed",
     "a97aa7bd0af17deaaaf23e4336ff2569aa7a4a9f56e325f984512520e2b8b4ab", (
         (b"Slic3r::intersection_pl({ polyline }, { square, hole_in_square });",
          b"Slic3r::intersection_pl({ polyline }, Polygons{ square, hole_in_square });", 1),
         (b"Slic3r::intersection_pl(subject, { clip });", b"Slic3r::intersection_pl(subject, Polygons{ clip });", 2))),
    ("tests/libslic3r/test_marchingsquares.cpp", "f0ce0bcbfc459efdeb76c5412e31408e65c704ce07f59e8c3df209dda5028681",
     "92ab966e084c12f65e72515a91b792bf8f9d74d0b18f5f2fda9664c7c3b6c5bf", (
         (b"sla::RasterBase::PixelDim", b"sla::PixelDim", 5),
         (b"sla::RasterBase::Resolution", b"sla::Resolution", 2))),
)
ABI_PACKAGES = (
    "gcc-13", "g++-13", "cpp-13", "libgcc-13-dev", "libstdc++-13-dev", "libstdc++6", "libgcc-s1",
    "libc6", "libc6-dev", "binutils", "libboost1.83-dev", "libeigen3-dev", "libcereal-dev",
    "libtbb-dev", "libopenvdb-dev", "libnlopt-dev", "libnlopt-cxx-dev", "libopencv-dev",
    "libocct-foundation-dev", "libocct-modeling-data-dev", "libocct-modeling-algorithms-dev",
    "libocct-data-exchange-dev", "libocct-ocaf-dev", "libocct-visualization-dev",
    "libgmp-dev", "libmpfr-dev", "libssl-dev", "libpng-dev", "libjpeg-dev", "libnoise-dev",
    "libboost-all-dev", "libcurl4-openssl-dev", "libzstd-dev", "libbz2-dev", "libexpat1-dev",
    "libglew-dev", "libglfw3-dev", "libdbus-1-dev",
)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def regular(path):
    require(path.is_file() and not path.is_symlink(), "Expected a regular input: " + str(path))


def canonical_destination(root, relative):
    require(isinstance(relative, str) and bool(relative) and "\\" not in relative and
            not any(ord(char) < 32 for char in relative), "Invalid restored path")
    path = PurePosixPath(relative)
    require(bool(path.parts) and not path.is_absolute() and path.as_posix() == relative and ".." not in path.parts,
            "Unsafe restored path: " + relative)
    destination = root
    for part in path.parts:
        destination /= part
        require(not destination.is_symlink(), "Restoration traverses a symlink: " + relative)
    require(destination.resolve().is_relative_to(root.resolve()), "Restored path escapes its root")
    return destination


def thin_members(source):
    stream = io.BytesIO(source) if isinstance(source, bytes) else source
    require(stream.read(8) == b"!<thin>\n", "Expected an original GNU thin archive")
    strings, members = None, []
    while True:
        header = stream.read(60)
        if not header:
            break
        require(len(header) == 60 and header[-2:] == b"`\n", "Truncated thin-archive header")
        field, size = header[:16].decode("ascii").strip(), int(header[48:58])
        require(size >= 0, "Negative thin-archive member size")
        if field in ("/", "//", "/SYM64/"):
            if field == "//":
                require(strings is None, "Duplicate thin-archive string table")
                strings = stream.read(size)
                require(len(strings) == size, "Truncated thin-archive string table")
            else:
                # Symbol tables are not needed to resolve external members. Do
                # not allocate or copy the original 93 MB table during recovery.
                remaining = size
                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    require(bool(chunk), "Truncated thin-archive symbol table")
                    remaining -= len(chunk)
            if size % 2:
                require(stream.read(1) == b"\n", "Invalid thin-archive alignment padding")
            continue
        match = re.fullmatch(r"/(\d+)(?:\s*/?)?", field)
        require(match is not None and strings is not None, "Unsupported thin-archive member: " + field)
        offset = int(match[1])
        end = strings.find(b"/\n", offset)
        require(0 <= offset < end, "Invalid thin-archive name reference")
        name = strings[offset:end].decode("utf-8")
        require(name and name not in {record[0] for record in members}, "Duplicate thin-archive member")
        members.append((name, size))
    require(bool(members), "Empty thin archive")
    return members


def generated_commands(records, source_root):
    by_object = {}
    for record in records:
        arguments = record.get("arguments") or shlex.split(record["command"])
        require(arguments.count("-o") == 1 and arguments.count("-c") == 1, "Ambiguous generated compiler invocation")
        output = posixpath.normpath(posixpath.join(record["directory"], arguments[arguments.index("-o") + 1]))
        source = arguments[arguments.index("-c") + 1]
        require(record["file"] == source and source.startswith(source_root + "/"), "Generated source identity differs")
        require(output.startswith(source_root + "/build/colab-full-core/") and output not in by_object,
                "Generated object identity is duplicate or outside the original build")
        require(arguments[0] in ("/usr/bin/g++", "/usr/bin/gcc", "/usr/bin/cc", "/usr/bin/c++"),
                "Unexpected generated compiler")
        by_object[output] = {"record": record, "arguments": arguments}
    return by_object


def cache_plan(archive, manifest, bootstrap):
    files = manifest["files"]
    work, source = str(WORK), str(WORK / "Orca-Flashforge")
    require(manifest["work_root"] == work and manifest["source_root"] == source and
            manifest["remote_job_status"] == "failed" and manifest["integrity_errors"] == [],
            "Unexpected original cache roots or outcome")
    require(len(files) == 863 and len(manifest["report_artifact_bindings"]) == 207, "Original cache census differs")
    for name, expected in manifest["report_artifact_bindings"].items():
        relative = name.removeprefix(work + "/")
        require(relative in files and files[relative]["sha256"] == expected, "Original report binding is unresolved")
    commands = generated_commands(bootstrap.strict_json(archive.read(FULL_PREFIX + "compile_commands.json")), source)
    objects, archives = {}, []
    for name in sorted(path for path in files if path.endswith(".a")):
        with archive.open(name) as stream:
            members = thin_members(stream)
        for member, size in members:
            absolute = posixpath.normpath(posixpath.join(posixpath.dirname(work + "/" + name), member))
            relative = absolute.removeprefix(work + "/")
            note = str(PurePosixPath(relative).with_suffix(".gcno"))
            require(relative in files and files[relative]["bytes"] == size and note in files and absolute in commands,
                    "Thin archive member has incomplete object, note or command identity: " + relative)
            require(commands[absolute]["record"]["file"].startswith(source + "/src/"), "Cached archive includes a non-production source")
            with archive.open(relative) as stream:
                header = stream.read(64)
            require(header[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", header, 18)[0] == 62,
                    "Cached object is not x86_64 ELF")
            with archive.open(note) as stream:
                header = stream.read(8)
            require(header == b"oncg*33B", "Cached object requires the original GCC 13.3 gcov format")
            objects[absolute] = {"object": relative, "notes": note, "source": commands[absolute]["record"]["file"]}
        archives.append({"name": name, "count": len(members)})
    require(len(archives) == 12 and len(objects) == 229, "Original thin-archive closure differs")
    require(next(row["count"] for row in archives if row["name"].endswith("/liblibslic3r.a")) == 191 and
            next(row["count"] for row in archives if row["name"].endswith("/liblibslic3r_cgal.a")) == 5,
            "Original core or CGAL object census differs")
    link = shlex.split(archive.read(FULL_PREFIX + "tests/libslic3r/CMakeFiles/libslic3r_tests.dir/link.txt").decode())
    require(not any(value.startswith("@") for value in link), "Unsupported inherited link response file")
    inherited = []
    for value in link:
        if not value.endswith(".o"):
            continue
        absolute = posixpath.normpath(posixpath.join(source + "/build/colab-full-core/tests/libslic3r", value))
        relative = absolute.removeprefix(work + "/")
        require(absolute in commands, "Missing original inherited compile command")
        require(commands[absolute]["record"]["file"].startswith(source + "/tests/"), "Unexpected inherited source")
        if relative in files:
            note = str(PurePosixPath(relative).with_suffix(".gcno"))
            require(note in files, "Retained inherited object has no original coverage notes")
            with archive.open(relative) as stream:
                header = stream.read(64)
            require(header[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", header, 18)[0] == 62,
                    "Retained inherited object is not x86_64 ELF")
            with archive.open(note) as stream:
                require(stream.read(8) == b"oncg*33B", "Retained inherited notes require GCC 13.3")
        inherited.append({"absolute": absolute, "relative": relative, "retained": relative in files,
                          **commands[absolute]})
    require(len(inherited) == 22 and sum(row["retained"] for row in inherited) == 4, "Inherited object census differs")
    cache = dict(line.split("=", 1) for line in archive.read(FULL_PREFIX + "CMakeCache.txt").decode().splitlines()
                 if line and not line.startswith(("#", "//")) and "=" in line)
    crypto = cache.get("OPENSSL_CRYPTO_LIBRARY:FILEPATH")
    require(isinstance(crypto, str) and crypto.startswith("/usr/") and crypto.endswith(".so"),
            "Missing original headless-support OpenSSL identity")
    libraries = sorted({value for value in link if value.startswith("/usr/") and
                        (value.endswith(".so") or ".so." in value)} | {crypto})
    require(len(libraries) == 58, "Original system-library path census differs")
    return {"files": files, "objects": objects, "archives": archives, "inherited": inherited,
            "link": link, "commands": commands, "external_library_paths": libraries}


def recorded_package_versions(payload):
    lines = payload.decode().splitlines()
    records = {}
    for line in lines:
        if "\t" not in line:
            continue
        package, version = line.split("\t", 1)
        require(package not in records and package and version, "Invalid package-version census")
        records[package] = version
    require(len(records) == 1373, "Original package-version census differs")
    return records


def prepare_repairs(repository):
    prepared = []
    for relative, before_hash, after_hash, replacements in REPAIRS:
        path = canonical_destination(repository, relative)
        regular(path)
        before = path.read_bytes()
        require(hashlib.sha256(before).hexdigest() == before_hash and before ==
                subprocess.check_output(["git", "show", FROZEN + ":" + relative], cwd=repository),
                "Unexpected inherited test before repair: " + relative)
        after = before
        for old, new, count in replacements:
            require(after.count(old) == count, "Ambiguous inherited repair: " + relative)
            after = after.replace(old, new)
        require(hashlib.sha256(after).hexdigest() == after_hash, "Unexpected inherited repair output: " + relative)
        prepared.append((path, relative, before, after, before_hash, after_hash))
    return prepared


def current_packages():
    payload = subprocess.check_output(["dpkg-query", "-W", "-f=${Package}\t${Version}\n"], text=True)
    return dict(line.split("\t", 1) for line in payload.splitlines())


def validate_package_identities(expected, actual, required):
    for package in sorted(set(required)):
        require(package in expected and actual.get(package) == expected[package],
                "Cache ABI package differs: " + package + "; expected " + str(expected.get(package)) +
                ", found " + str(actual.get(package)))
    return {package: actual[package] for package in sorted(set(required))}


def package_owner(path):
    output = subprocess.check_output(["dpkg-query", "-S", str(path.resolve())], text=True)
    owners = {line.split(": ", 1)[0].split(":", 1)[0] for line in output.splitlines() if ": " in line}
    require(len(owners) == 1, "Ambiguous package identity for " + str(path))
    return owners.pop()


def validate_cgal_headers(expected, actual):
    def identities(manifest):
        result = dict(manifest)
        result["headers"] = {name: {key: value for key, value in row.items() if key != "installation"}
                             for name, row in manifest["headers"].items()}
        return result
    require(expected["header_count"] == len(expected["headers"]) == 3424 and
            expected["header_bytes"] == 37614966, "Original CGAL header census differs")
    require(identities(expected) == identities(actual), "Reconstructed CGAL header identities differ")
    allowed = {"hardlink", "copy", "copy-cross-filesystem", "existing-identical"}
    require(all(row.get("installation") in allowed for row in actual["headers"].values()),
            "Unknown CGAL header installation mode")
    return {"header_count": 3424, "header_bytes": 37614966, "all_original_header_identities_match": True,
            "installation_modes": sorted({row["installation"] for row in actual["headers"].values()})}


def environment_admission(expected, plan):
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "Cached objects require Linux x86_64")
    os_release = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
    require(os_release.get("ID", "").strip('"') == "ubuntu" and os_release.get("VERSION_ID", "").strip('"') == "24.04",
            "Cache reconstruction requires Ubuntu 24.04")
    require(platform.libc_ver() == ("glibc", "2.39"), "Cache reconstruction requires glibc 2.39")
    tools, required = [], set(ABI_PACKAGES)
    for path, role in [(Path("/usr/bin/g++"), "cxx_driver"), (Path("/usr/bin/gcc"), "c_driver"),
                       (Path("/usr/bin/gcov"), "gcov_reader")]:
        regular(path.resolve())
        version = subprocess.check_output([path, "--version"], text=True).splitlines()[0]
        require("13.3.0" in version and "13.3.0-6ubuntu2~24.04.1" in version, "Cache compiler/gcov identity differs")
        owner = package_owner(path)
        required.add(owner)
        tools.append({"path": str(path.resolve()), "sha256": digest(path), "bytes": path.stat().st_size,
                      "package": owner,
                      "role": role, "version": version, "artifact_retained": False, "coverage_credit": False})
    for filename in ("ar", "ld", "as"):
        path = Path("/usr/bin") / filename
        regular(path.resolve())
        owner = package_owner(path)
        required.add(owner)
        tools.append({"path": str(path.resolve()), "sha256": digest(path), "bytes": path.stat().st_size,
                      "package": owner, "role": filename, "artifact_retained": False, "coverage_credit": False})
    actual = current_packages()
    libraries = []
    library_paths = set(plan["external_library_paths"])
    for name in ("libstdc++.so", "libgcc_s.so", "libgcov.a"):
        value = subprocess.check_output(["/usr/bin/g++", "-print-file-name=" + name], text=True).strip()
        require(Path(value).is_absolute(), "Unresolved compiler runtime library: " + name)
        library_paths.add(value)
    for value in sorted(library_paths):
        path = Path(value)
        require(path.is_file(), "Missing original ABI library: " + value)
        owner = package_owner(path)
        required.add(owner)
        libraries.append({"path": str(path.resolve()), "sha256": digest(path), "bytes": path.stat().st_size,
                          "role": "linker_input", "package": owner,
                          "artifact_retained": False, "coverage_credit": False})
    package_identity = validate_package_identities(expected, actual, required)
    return {"status": "passed_reconstructed_abi_admission", "platform": platform.platform(),
            "libc": list(platform.libc_ver()), "packages": package_identity, "compiler_tools": tools,
            "linked_libraries": libraries, "original_SDK_byte_equality_established": False,
            "scope": "Original versions and explicit ABI paths match; original SDK payloads and binary hashes were not retained",
            "native_execution_credit": False}


def validate_cached_sources(repository, plan, overlay_manifest):
    values = {}
    for record in plan["objects"].values():
        relative = record["source"].removeprefix(str(repository) + "/")
        path = canonical_destination(repository, relative)
        payload = subprocess.check_output(["git", "show", FROZEN + ":" + relative], cwd=repository)
        require(path.read_bytes() == payload, "Cached compilation source differs from frozen Git: " + relative)
        values[relative] = hashlib.sha256(payload).hexdigest()
    require(len(values) == len(plan["objects"]), "Cached source census is not unique")
    repaired = {relative: after_hash for relative, _, after_hash, _ in REPAIRS}
    for record in plan["inherited"]:
        relative = record["record"]["file"].removeprefix(str(repository) + "/")
        path = canonical_destination(repository, relative)
        original = subprocess.check_output(["git", "show", FROZEN + ":" + relative], cwd=repository)
        expected = hashlib.sha256(original).hexdigest()
        if not record["retained"]:
            expected = repaired.get(relative, overlay_manifest["files"].get(relative, {}).get("sha256", expected))
        require(digest(path) == expected, "Inherited source differs from its frozen or approved repaired identity: " + relative)
        values[relative] = expected
    require(len(values) == 251, "Static and inherited compilation source census differs")
    return values


def restore_build(archive, repository, plan):
    full = repository / "build/colab-full-core"
    require(not full.exists(), "Do not overwrite an existing core build")
    selected = {name: identity for name, identity in plan["files"].items() if name.startswith(FULL_PREFIX)}
    destinations = [(name, canonical_destination(repository, name.removeprefix("Orca-Flashforge/"))) for name in selected]
    for name, path in destinations:
        require(not path.exists(), "Cached restoration would overwrite " + name)
    for name, path in destinations:
        path.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(name) as source, path.open("xb") as target:
            shutil.copyfileobj(source, target)
        require(digest(path) == selected[name]["sha256"], "Restored cache member changed: " + name)
    return {str(path.relative_to(repository)): selected[name]["sha256"] for name, path in destinations}


def replay_missing(plan, step, repository, audit_path, bootstrap):
    outcomes = []
    audit = {"status": "running", "replayed_original_commands": outcomes, "native_execution_credit": False}
    bootstrap.write(audit_path, audit)
    try:
        for index, row in enumerate(plan["inherited"]):
            path = Path(row["absolute"])
            if row["retained"]:
                require(path.is_file() and digest(path) == plan["files"][row["relative"]]["sha256"],
                        "Retained inherited object changed")
                continue
            require(not path.exists(), "Missing-object replay would overwrite an object")
            path.parent.mkdir(parents=True, exist_ok=True)
            outcome = {"source": row["record"]["file"], "command": row["arguments"], "exit_code": None,
                       "object": str(path), "object_sha256": None}
            outcomes.append(outcome)
            bootstrap.write(audit_path, audit)
            code = step("compile-inherited-" + str(index).zfill(3), row["arguments"],
                        cwd=Path(row["record"]["directory"]), accepted=(0, 1, 2))
            outcome.update(exit_code=code, object_sha256=digest(path) if path.is_file() else None)
            bootstrap.write(audit_path, audit)
        require(len(outcomes) == 18, "Wrong missing-object replay census")
        complete = bootstrap.validate_link_inputs(repository / "build/colab-full-core")
        require(all(record["exit_code"] == 0 for record in outcomes), "An inherited source did not compile successfully")
        audit.update(status="passed_compilation_only", inherited_link_inputs=complete)
        bootstrap.write(audit_path, audit)
        return complete
    except BaseException as error:
        audit.update(status="failed_compilation", error=type(error).__name__ + ": " + str(error))
        bootstrap.write(audit_path, audit)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--turbo-binary", type=Path, required=True)
    parser.add_argument("--runtime-session", required=True)
    parser.add_argument("--runtime-backend", required=True)
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--components", action="store_true")
    args = parser.parse_args()
    require(args.work == WORK and args.work.resolve() == WORK, "Preserve the original absolute core paths")
    require(re.fullmatch(r"orca-coverage-[0-9a-f]{32}", args.runtime_session) is not None, "Invalid declared runtime session")
    require(args.runtime_session != WORK.name, "Declare the replacement runtime separately from the cached path identity")
    require(re.fullmatch(r"[A-Za-z0-9._-]{1,200}", args.runtime_backend) is not None, "Invalid declared runtime backend")
    require(args.jobs == 1, "The exact missing-object replay uses one compiler job")
    for name in ("cache", "bundle", "turbo_binary"):
        path = getattr(args, name)
        regular(path)
        require(not path.resolve().is_relative_to(WORK), "Keep upload inputs outside the restored work tree")
        setattr(args, name, path.resolve())
    require(args.cache.stat().st_size == CACHE_BYTES and digest(args.cache) == CACHE_SHA256, "Original cache archive changed")
    require(digest(args.bundle) == BUNDLE_SHA256, "Use the exact original core test overlay")
    require(not WORK.exists() or not any(WORK.iterdir()), "Use a fresh runtime; preserve any existing work tree")
    with zipfile.ZipFile(args.cache) as archive, tempfile.TemporaryDirectory(prefix="orca-core-bootstrap-") as temporary:
        payload = archive.read(BOOTSTRAP_MEMBER)
        require(hashlib.sha256(payload).hexdigest() == BOOTSTRAP_SHA256, "Original bootstrap changed")
        module_path = Path(temporary) / "frozen_bootstrap.py"
        module_path.write_bytes(payload)
        spec = importlib.util.spec_from_file_location("frozen_core_recovery_bootstrap", module_path)
        bootstrap = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bootstrap)
        manifest, _ = bootstrap.validate_archive(archive, "EVIDENCE_MANIFEST.json")
        plan = cache_plan(archive, manifest, bootstrap)
        packages = recorded_package_versions(archive.read("logs/dependency-versions.log"))
        with zipfile.ZipFile(args.bundle) as overlay:
            overlay_manifest, _ = bootstrap.validate_overlay(overlay)
        require(digest(args.turbo_binary) == bootstrap.TURBO_SHA256, "TurboLean identity changed")
        return execute_recovery(args, bootstrap, archive, manifest, plan, packages, overlay_manifest, payload)


def execute_recovery(args, bootstrap, archive, manifest, plan, packages, overlay_manifest, bootstrap_source):
    work = WORK
    repository = work / "Orca-Flashforge"
    work.mkdir(parents=True, exist_ok=True)
    logs = work / "logs"
    logs.mkdir()
    (logs / "frozen-bootstrap.py").write_bytes(bootstrap_source)
    shutil.copy2(Path(__file__), logs / "recovery-runner.py")
    (logs / "original-cache-manifest.json").write_bytes(archive.read("EVIDENCE_MANIFEST.json"))
    state = {"schema_version": 1, "status": "running", "phase": "cache-recovery-initialization", "pid": os.getpid(),
             "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "fork_commit": FROZEN,
             "work_root": str(work), "source_root": str(repository), "bundle_sha256": BUNDLE_SHA256,
             "runner_sha256": digest(__file__), "steps": [], "formal_requested": True,
             "declared_runtime_session": args.runtime_session,
             "declared_runtime_backend": args.runtime_backend,
             "runtime_hostname": platform.node(),
             "runtime_boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
             "runtime_session_identity_source": "Supplied by the separate official CLI launcher; not inferred from restored directory name",
             "cache_original_session": WORK.name, "whole_custom_scope_coverage_claimed": False, "eligible_for_rebase": False,
             "cache_input": {"uploaded_archive_path": str(args.cache), "sha256": CACHE_SHA256, "bytes": CACHE_BYTES,
                             "library_file_id": CACHE_LIBRARY_ID, "library_version": 0,
                             "retained_in_this_export": False, "payloads_verified": 863, "report_bindings_verified": 207,
                             "thin_archives_verified": 12, "static_objects_verified": 229, "native_execution_credit": False}}
    bootstrap.write(work / "job.json", state)
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", MPLBACKEND="Agg", CMAKE_BUILD_PARALLEL_LEVEL=str(args.jobs))
    for key in ("GCOV_PREFIX", "GCOV_PREFIX_STRIP", "GCOV_ERROR_FILE", "GCOV_EXIT_AT_ERROR", "CPLUS_INCLUDE_PATH", "C_INCLUDE_PATH", "CPATH",
                "OBJC_INCLUDE_PATH", "GCC_EXEC_PREFIX", "COMPILER_PATH"):
        env.pop(key, None)
    env["PATH"] = "/usr/bin:/bin:" + env.get("PATH", "")
    def interrupted(signum, frame):
        raise RuntimeError("Core recovery interrupted by signal " + str(signum))
    signal.signal(signal.SIGTERM, interrupted)
    def step(name, command, *, cwd=work, accepted=(0,), timeout=21600):
        name = "recover-001-" + name
        require(not (logs / (name + ".log")).exists(), "Do not overwrite a recorded recovery step")
        return bootstrap.execute_step(state, work, name, command, cwd=cwd, env=env, accepted=accepted, timeout=timeout)
    def download(url, destination, expected):
        require(not destination.exists(), "Do not overwrite a downloaded input")
        with urllib.request.urlopen(url, timeout=120) as source, destination.open("xb") as target:
            shutil.copyfileobj(source, target)
        require(digest(destination) == expected, "Downloaded input digest differs: " + destination.name)
    try:
        require(not env.get("LD_PRELOAD") and not env.get("LD_AUDIT"), "Unexpected preloaded or audited runtime libraries")
        require(sys.version_info >= (3, 11), "Python 3.11 or newer is required")
        require(platform.system() == "Linux" and platform.machine() == "x86_64", "Cached objects target Linux x86_64")
        require(shutil.disk_usage(work).free >= 12 * 1024**3, "At least 12 GiB free disk is required")
        args.turbo_binary.chmod(0o700)
        step("turbo-version", [args.turbo_binary, "--version"], timeout=30)
        sudo = [] if os.geteuid() == 0 else ["sudo", "-n"]
        step("apt-update", [*sudo, "apt-get", "update"], timeout=900)
        install_packages = sorted(set(bootstrap.PACKAGES) | set(ABI_PACKAGES))
        require(all(name in packages for name in install_packages), "A reconstruction package is absent from the saved census")
        step("apt-dependencies", [*sudo, "apt-get", "install", "-y", "--no-install-recommends",
                                   *[name + "=" + packages[name] for name in install_packages]], timeout=1800)
        if args.components:
            step("apt-wx", [*sudo, "apt-get", "install", "-y", "--no-install-recommends",
                             "libwxgtk3.2-dev=" + packages["libwxgtk3.2-dev"]], timeout=900)
        python_system, identity = bootstrap.resolve_venv_interpreter(logs / "venv-interpreter-selection.json", env)
        step("venv", [python_system, "-m", "venv", work / "python"])
        python, cmake = work / "python/bin/python", work / "python/bin/cmake"
        step("python-tools", [python, "-m", "pip", "install", "--disable-pip-version-check", "cmake==3.31.10", "gcovr==8.9",
                              "coverage==7.6.1", "openpyxl==3.1.5", "polib==1.2.0", "et-xmlfile==2.0.0"], timeout=900)
        step("git-init", ["git", "init", repository])
        step("git-origin", ["git", "remote", "add", "origin", "https://github.com/FlashForge/Orca-Flashforge.git"], cwd=repository)
        step("git-sparse-init", ["git", "sparse-checkout", "init", "--cone"], cwd=repository)
        step("git-sparse-paths", ["git", "sparse-checkout", "set", "src", "tests", "cmake", "deps", "scripts", "tools",
                                  "doc", ".github", "Orca-FlashForge_doc", "localization/tools"], cwd=repository)
        step("git-fetch-frozen", ["git", "fetch", "--filter=blob:none", "--depth=1", "origin", FROZEN], cwd=repository, timeout=1800)
        step("git-checkout-frozen", ["git", "checkout", "--detach", FROZEN], cwd=repository, timeout=1800)
        require(subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repository, text=True).strip() == FROZEN, "Wrong source revision")
        bootstrap.unpack_overlay(args.bundle, repository)
        bootstrap.write(work / "overlay-manifest.json", overlay_manifest)
        prepared = prepare_repairs(repository)
        audit = repository / "build/cache-recovery-001"
        audit.mkdir(parents=True)
        repaired = []
        for path, relative, before, after, before_hash, after_hash in prepared:
            (audit / (path.name + ".before")).write_bytes(before)
            (audit / (path.name + ".after")).write_bytes(after)
            path.write_bytes(after)
            repaired.append({"path": relative, "before_sha256": before_hash, "sha256": after_hash})
        bootstrap.write(audit / "repairs.json", {"status": "test_repairs_applied", "repairs": repaired,
                                                 "artifact_sha256": {str(path.relative_to(audit)): digest(path)
                                                                     for path in audit.iterdir() if path.is_file()},
                                                 "native_execution_credit": False})
        step("production-guard", ["git", "diff", "--exit-code", FROZEN, "--", "src", "cmake", "CMakeLists.txt", "version.inc"], cwd=repository)
        require(not subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=repository).strip(),
                "Untracked production sources invalidate cached reuse")
        source_hashes = validate_cached_sources(repository, plan, overlay_manifest)
        cgal_zip = work / "cgal-v5.4.zip"
        download("https://github.com/CGAL/cgal/archive/refs/tags/v5.4.zip", cgal_zip, bootstrap.CGAL_SHA256)
        with zipfile.ZipFile(cgal_zip) as cgal_archive:
            cgal_archive.extractall(work / "cgal")
        cgal = work / "cgal/cgal-5.4"
        require((cgal / "CGALConfig.cmake").is_file(), "CGAL package was not extracted")
        step("cgal-original-headers", [*sudo, python, repository / "tests/flashforge/full-build/install_cgal_headers.py",
                                       "--cgal-source", cgal, "--deps-prefix", "/", "--manifest", work / "cgal/installed-headers.json"], cwd=repository)
        old_headers = bootstrap.strict_json(archive.read("cgal/installed-headers.json"))
        new_headers = bootstrap.strict_json((work / "cgal/installed-headers.json").read_bytes())
        header_admission = validate_cgal_headers(old_headers, new_headers)
        cgal_zip.unlink()
        admission = environment_admission(packages, plan)
        admission["venv_interpreter"] = identity
        admission["cgal_headers"] = header_admission
        bootstrap.write(work / "environment.json", admission)
        bootstrap.write(audit / "environment-admission.json", admission)
        restored = restore_build(archive, repository, plan)
        bootstrap.write(audit / "cache-admission.json", {"status": "passed_cache_admission", "source_commit": FROZEN,
                                                         "artifact_sha256": restored, "source_sha256": source_hashes,
                                                         "static_archive_source_count": 229,
                                                         "retained_inherited_source_count": 4,
                                                         "missing_inherited_source_count": 18,
                                                         "whole_custom_scope_coverage_claimed": False,
                                                         "original_CMake_graph_restored": False,
                                                         "reuse_method": "Original object and note bytes retained; replay only missing inherited compile commands"})
        env.update(CPATH="/usr/include/x86_64-linux-gnu", LIBRARY_PATH="/usr/lib/x86_64-linux-gnu:/usr/lib",
                   LD_LIBRARY_PATH="/usr/lib/x86_64-linux-gnu:/usr/lib:" + str(repository / "build/colab-full-core/src/clipper2"),
                   PKG_CONFIG_SYSROOT_DIR="/", PKG_CONFIG_LIBDIR="/usr/lib/x86_64-linux-gnu/pkgconfig:/usr/lib/pkgconfig:/usr/share/pkgconfig",
                   GCOV_PREFIX=str(repository / "build/colab-full-core/inherited-uncredited-profiles"), GCOV_PREFIX_STRIP="0")
        state["inherited_link_inputs"] = replay_missing(plan, step, repository, audit / "inherited-compilation.json", bootstrap)
        bootstrap.write(work / "job.json", state)
        run_remaining(args, work, repository, state, env, bootstrap, step, download, python, cmake)
        for relative, expected in restored.items():
            require(digest(repository / relative) == expected, "An admitted cached build artifact changed: " + relative)
        state["cached_build_artifacts_unchanged"] = True
    except BaseException as error:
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


def run_remaining(args, work, repository, state, env, bootstrap, step, download, python, cmake):
    # Final 14 statements are copied from the hash-pinned original bootstrap.
    FROZEN, CONTENT_BASE = bootstrap.FROZEN, bootstrap.CONTENT_BASE
    TURBO_COMMIT, LEAN_SHA256, TURBO_SHA256 = bootstrap.TURBO_COMMIT, bootstrap.LEAN_SHA256, bootstrap.TURBO_SHA256
    require, write, validate_link_inputs = bootstrap.require, bootstrap.write, bootstrap.validate_link_inputs
    cxx, cc, gcov = "/usr/bin/g++", "/usr/bin/gcc", "/usr/bin/gcov"
    full = repository / "build/colab-full-core"
    probe = repository / "tests/flashforge/full-build/probe.py"
    common = ["--build-dir", full, "--deps-prefix", "/", "--cmake", cmake, "--cxx", cxx, "--cc", cc]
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


if __name__ == "__main__":
    raise SystemExit(main())
