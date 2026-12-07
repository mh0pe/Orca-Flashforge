#!/usr/bin/env python3
"""Compile and characterize the complete unchanged DeviceData.cpp and original header."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from support import ROOT, HERE, SOURCE, PIN, TARGETS, configuration, digest, helpers

VARIANTS = [
    ("printing_prepare_omitted", ' || status.compare("PREPARE") == 0', '',
     'DeviceObject::is_in_printing_status(status)'),
    ("offline_preserves_active_state", "    if (!on_off)\n        m_active_state = NotActive;", "    if (!on_off)\n        (void)m_active_state;",
     '!obj.is_online() && obj.get_active_state() == NotActive'),
    ("offline_cloud_hides_local", "tmpIt->second->device_type() == DT_BOTH && !tmpIt->second->is_online()", "tmpIt->second->device_type() == DT_BOTH && false",
     'mine(opr).at("both") == local && opr.get_selected_machine() == cloud'),
    ("lan_ready_changes_recorded_mode", "            mode.id   = connectId;\n            mode.mode = COM_CONNECT_WAN;", "            mode.id   = connectId;\n            mode.mode = COM_CONNECT_LAN;",
     'opr.find_dev_from_id(mode,203) == "new-lan" && mode.mode == COM_CONNECT_WAN'),
    ("bound_cloud_scan_is_included", "        if (elem.connectMode == 1 && elem.bindStatus == 1) {", "        if (elem.connectMode == 1 && elem.bindStatus == 0) {",
     'list.size() == 3 && list.count("a") && list.count("b") && list.count("c") && !list.count("hidden")'),
    ("offline_wan_overrides_lan_notification", "        if (!local_flag || !wan_offline) {", "        if (!local_flag || wan_offline) {",
     'notices.list[0].connection == connection'),
]


def artifacts(build):
    return {str(path.relative_to(build)): digest(path) for path in sorted(build.rglob("*"))
            if path.is_file() and path.name != "results.json"}


def external_identity(path, role):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size, "role": role,
            "artifact_retained": False, "coverage_credit": False}


def runtime_identity(binary, env, build):
    output = helpers.execute(["ldd", str(binary)], build / "runtime-libraries.log", env=env)
    if "not found" in output:
        raise RuntimeError("Unresolved runtime library")
    files = set()
    for line in output.splitlines():
        match = re.search(r"(?:=>\s+)?(/[^\s]+)\s+\(0x", line)
        if match:
            path = Path(match.group(1)).resolve()
            files.add(path)
    if not files:
        raise RuntimeError("Missing loaded runtime identity")
    return [external_identity(path, "loaded_shared_library") for path in sorted(files)]


def mutation_controls(build, cxx, flags, libraries, support, env):
    original = TARGETS[0].read_text()
    base = build / "mutants/base"
    base.mkdir(parents=True, exist_ok=True)
    fixture = base / "test_device_data.o"
    helpers.execute([cxx, *flags, "-c", str(HERE / "test_device_data.cpp"), "-o", str(fixture)], base / "compile.log", env=env)
    results = []
    for name, before, after, expected_assertion in VARIANTS:
        if original.count(before) != 1:
            raise RuntimeError("Nonunique mutation anchor: " + name)
        folder = build / "mutants" / name
        folder.mkdir(parents=True, exist_ok=True)
        changed = folder / "DeviceData.cpp"
        changed.write_text(original.replace(before, after, 1))
        obj = folder / "DeviceData.o"
        binary = folder / "test_device_data"
        helpers.execute([cxx, *flags, "-c", str(changed), "-o", str(obj)], folder / "compile.log", env=env)
        helpers.execute([cxx, *flags, str(obj), str(fixture), *map(str, support), *libraries, "-o", str(binary)], folder / "link.log", env=env)
        output = helpers.execute([str(binary)], folder / "run.log", env=env, timeout=40, expected_code=1)
        failures = [line for line in output.splitlines() if line.startswith("FAIL device_data:")]
        if len(failures) != 1 or not re.fullmatch(r"FAIL device_data: \d+: " + re.escape(expected_assertion), failures[0]):
            raise RuntimeError("Mutation did not fail its intended semantic assertion: " + name)
        if "failed with error" in output or "assert" in output.lower().replace("assertions", ""):
            raise RuntimeError("Framework diagnostic in mutant: " + name)
        results.append({"name": name, "status": "rejected_by_assertion", "reason": failures[0], "expected_assertion": expected_assertion, "instrumented": False,
                        "source_sha256": digest(changed), "binary_sha256": digest(binary), "run_log_sha256": digest(folder / "run.log")})
    if list((build / "mutants").rglob("*.gcda")) or list((build / "mutants").rglob("*.gcno")):
        raise RuntimeError("Mutation profiles would contaminate the positive run")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix", type=Path)
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/device-data-characterization")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--skip-mutations", action="store_true", help="Development only; report is marked incomplete")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=True)
    prefix = args.deps_prefix.resolve() if args.deps_prefix else None
    result = {"schema_version": 2, "suite": "device_data", "status": "failed", "source_commit": PIN,
        "platform": sys.platform, "coverage_mode": "gcov", "complete_application_instrumentation": False,
        "complete_source_inventory": False, "eligible_for_rebase": False, "source_exclusions": [], "branch_exclusions": [],
        "scope_notes": [
            "The complete original DeviceData.cpp is compiled unchanged and without dead-section removal; DeviceData.hpp and MultiComMgr.hpp are original.",
            "Real wx event binding, pending-event dispatch, Clone methods and sink lifetime handling execute locally.",
            "Only three GUI include paths are overlaid. Configuration, dialog/MainFrame, log sink and manager network calls are explicit uninstrumented boundary adapters.",
            "Original MultiComEvent.cpp, WaitEvent.cpp, ComThreadPool.cpp and FlashNetworkIntfc.cpp are uninstrumented linked support. No network object is initialized and no runtime network call occurs.",
            "The assertion translation unit is also instrumented to record executed original inline header methods. Only exact original target paths receive coverage credit.",
            "Counter files and all raw GCC branches, including exception branches, are retained without exclusions.",
            "Private state is not exposed or fabricated. Null-map paths and guarded ownership branches remain unexecuted obligations.",
            "reset_update_time executes the real clock but has no public timestamp observer; this suite does not assert its stored value.",
            "Separate uninstrumented whole-source mutation controls must fail semantic assertions and leave original profiles byte-identical."],
        "external_environment_dependencies": [],
        "environment_reconstruction": {
            "hermetic": False, "complete_sdk_preserved": False,
            "limits": [
                "Compiler binaries, compiler backend, static coverage runtime, loaded shared libraries and exposed third-party header dependencies are recorded as external environment identities, not retained artifact payloads.",
                "The complete operating system and SDK, including system headers omitted by -MMD, are not snapshotted. Reproduction requires compatible dependencies and must verify new execution evidence.",
                "All original target/dependency sources, fixture sources, executed binaries, object files, notes/counters and raw GCC reports remain retained and hash-bound artifacts."]},
        "source_findings": [
            "An unsolicited successful LAN connection inserts COM_CONNECT_WAN into its LAN connection mapping. A pre-existing selection entry instead remains COM_CONNECT_LAN because emplace does not replace it.",
            "DeviceListUpdateEvent and LocalDeviceNameChangeEvent Clone methods discard wx base metadata, including EventObject.",
            "An empty access-code input becomes a one-space cached sentinel without replacing a persisted code; scan selection considers that sentinel nonempty.",
            "get_selected_machine prefers a WAN object even when offline; get_my_machine_list prefers the local object for an offline DT_BOTH WAN object.",
            "set_selected_machine returns true for missing devices and failed addLanDev calls; supplied scan data is processed even when getLanDevList returns an error."],
        "mutation_checks_skipped": args.skip_mutations}
    try:
        if sys.platform != "linux":
            raise RuntimeError("This characterization profile supports Linux only")
        subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
        if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT):
            raise RuntimeError("Untracked production source prevents a frozen-source claim")
        result["production_source_modified"] = False
        result["checkout_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        result["source_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in TARGETS}
        for path in TARGETS:
            original = subprocess.check_output(["git", "show", PIN + ":" + str(path.relative_to(ROOT))], cwd=ROOT)
            if original != path.read_bytes():
                raise RuntimeError("Original source identity mismatch: " + str(path))
        inventory_path = HERE / "source-obligations.json"
        inventory = json.loads(inventory_path.read_text())
        if inventory["source_commit"] != PIN or {item["path"] for item in inventory["files"]} != set(result["source_sha256"]):
            raise RuntimeError("Source inventory scope mismatch")
        for item in inventory["files"]:
            if not item["parse_valid"] or item["source_sha256"] != digest(ROOT / item["path"]):
                raise RuntimeError("Source inventory hash or parsing mismatch")
        result["source_obligations"] = {"path": str(inventory_path), "sha256": digest(inventory_path)}
        fixture_files = [path for path in HERE.rglob("*") if path.is_file() and path.suffix in (".cpp", ".hpp", ".py", ".md")]
        fixture_files += [inventory_path, HERE.parent / "commands/build_support.py", HERE.parent / "multicom/run.py"]
        result["test_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in sorted(fixture_files)}
        flags, libraries, env = configuration(prefix)
        # Earlier unrestricted GCC collection was killed by this host during a
        # mutation compile. These GCC GC parameters reduce peak compiler memory;
        # they do not change preprocessing, target semantics or coverage flags.
        memory_flags = ["--param=ggc-min-expand=10", "--param=ggc-min-heapsize=16384"]
        flags += memory_flags
        result["compiler_memory_parameters"] = memory_flags
        env["GCOV_ERROR_FILE"] = str(build / "gcov-runtime-errors.log")
        env["GCOV_EXIT_AT_ERROR"] = "1"
        result["compiler"] = subprocess.check_output([args.cxx, "--version"], text=True).splitlines()[0]
        result["gcov_version"] = subprocess.check_output([args.gcov, "--version"], text=True).splitlines()[0]
        cxx_path, gcov_path = Path(shutil.which(args.cxx)).resolve(), Path(shutil.which(args.gcov)).resolve()
        cc1 = Path(subprocess.check_output([args.cxx, "-print-prog-name=cc1plus"], text=True).strip()).resolve()
        libgcov = Path(subprocess.check_output([args.cxx, "-print-file-name=libgcov.a"], text=True).strip()).resolve()
        result["external_environment_dependencies"] += [external_identity(path, role) for path, role in (
            (cxx_path, "cxx_driver"), (gcov_path, "gcov_reader"), (cc1, "compiler_backend"), (libgcov, "static_coverage_runtime"))]
        for pattern in ("*.gcno", "*.gcda", "*.gcov.json.gz", "gcov-runtime-errors.log"):
            for path in build.glob(pattern):
                path.unlink()
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        sources = [(TARGETS[0], True), (HERE / "test_device_data.cpp", True), (HERE / "collaborators.cpp", False),
                   *[(SOURCE / name, False) for name in ("MultiComEvent.cpp", "WaitEvent.cpp", "ComThreadPool.cpp", "FlashNetworkIntfc.cpp")]]
        objects = []
        result["compilation_units"] = []
        for source, measured in sources:
            obj = build / (source.stem + ".o")
            command = [args.cxx, *flags, *(instrument if measured else []), "-MMD", "-MF", str(obj.with_suffix(".d")),
                       "-c", str(source), "-o", str(obj)]
            helpers.execute(command, build / ("build-" + source.stem + ".log"), env=env)
            objects.append(obj)
            result["compilation_units"].append({"source": str(source), "instrumented": measured, "command": command})
        dependencies, external_dependencies = set(), set()
        for depfile in build.glob("*.d"):
            for token in shlex.split(depfile.read_text().replace("\\\n", " ").partition(":")[2]):
                path = Path(token).resolve()
                if path.is_relative_to(ROOT / "src"):
                    dependencies.add(path)
                elif not path.is_relative_to(HERE):
                    external_dependencies.add(path)
        if not set(TARGETS + [SOURCE / "MultiComMgr.hpp"]).issubset(dependencies):
            raise RuntimeError("Original target/header compilation dependencies are missing")
        result["original_dependencies_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in sorted(dependencies)}
        result["external_environment_dependencies"] += [external_identity(path, "third_party_compile_dependency")
                                                         for path in sorted(external_dependencies)]
        for path in sorted(dependencies):
            destination = build / "source" / path.relative_to(ROOT)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
        for path in fixture_files:
            destination = build / "fixture" / path.relative_to(ROOT)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
        binary = build / "test_device_data"
        command = [args.cxx, *flags, *instrument, *map(str, objects), *libraries, "-o", str(binary)]
        result["link_command"] = command
        helpers.execute(command, build / "link.log", env=env)
        result["external_environment_dependencies"] += runtime_identity(binary, env, build)
        output = helpers.execute([str(binary)], build / "run.log", env=env, timeout=40)
        if "failed with error" in output or "assert" in output.lower().replace("assertions", ""):
            raise RuntimeError("Framework assertion or lifecycle diagnostic in original run")
        match = re.search(r"PASS device_data cases=(\d+) assertions=(\d+)", output)
        if not match:
            raise RuntimeError("Missing complete behavior test result")
        result["cases_passed"], result["assertions_passed"] = map(int, match.groups())
        result["binary"] = str(binary)
        result["binary_sha256"] = digest(binary)
        if (build / "gcov-runtime-errors.log").exists() and (build / "gcov-runtime-errors.log").stat().st_size:
            raise RuntimeError("GCC profiling reported runtime errors")
        for (source, measured), obj in zip(sources, objects):
            if measured:
                helpers.execute([args.gcov, "--json-format", "--branch-probabilities", "--branch-counts", str(obj)],
                                build / (source.stem + ".gcov.log"), env=env, cwd=build)
        result["coverage"] = helpers.coverage(build, TARGETS, inventory)
        profiles = {path.name: digest(path) for pattern in ("*.gcno", "*.gcda", "*.gcov.json.gz") for path in sorted(build.glob(pattern))}
        result["raw_coverage_artifacts_sha256"] = profiles
        result["mutation_controls"] = [] if args.skip_mutations else mutation_controls(build, args.cxx, flags, libraries, objects[2:], env)
        for name, expected in profiles.items():
            if digest(build / name) != expected:
                raise RuntimeError("Mutation run changed positive profiles: " + name)
        for relative, expected in {**result["original_dependencies_sha256"], **result["test_sha256"]}.items():
            if digest(ROOT / relative) != expected:
                raise RuntimeError("A bound source or fixture changed during execution: " + relative)
        result["status"] = "passed"
        result["verification_complete"] = not args.skip_mutations
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as error:
        result["error"] = str(error)
    result["artifact_sha256"] = artifacts(build)
    (build / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    printable = {key: result.get(key) for key in ("suite", "status", "cases_passed", "assertions_passed", "verification_complete", "error")}
    printable["coverage"] = {path: {key: value for key, value in data.items() if key not in
        ("function_records", "uncovered_branch_records", "body_observations")} for path, data in result.get("coverage", {}).items()}
    print(json.dumps(printable, indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
