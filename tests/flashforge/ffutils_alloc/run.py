#!/usr/bin/env python3
"""Prepare real allocation-failure evidence from the complete unchanged FFUtils TU.

Fresh-process libcurl callbacks and exact controls are required. No wx initializer
or replacement target is used. All 35 original body obligations remain visible.
"""
from __future__ import annotations
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import shlex
import subprocess
import sys
sys.dont_write_bytecode = True

from controls import CASES, ASSERTIONS_PER_CASE, VARIANTS, mutated_source
from inventory import build_inventory, TARGET_HASHES
from trace import validate_file as validate_allocation_trace
from support import (ROOT, HERE, PIN, SOURCE, HEADER, TARGETS, PROFILE_SUFFIXES,
                     digest, write_json, execute, require_command, configuration,
                     original_dependencies, profile_bindings, assert_bindings,
                     validate_raw, collect_coverage, check_framework_output, completed_cases, linker_trace_paths)

GENERATED_HEADER_SHA256 = "45bcb9fba6aa95bc764bddea6738ba05cd5823b11e8f88401a15b7b88baa276b"
ARTIFACT_ENVIRONMENT_VARIABLE = "FFUTILS_ALLOC_ARTIFACT_DIR"


def prepare_native_invocation(binary, folder, env):
    """Bind one fresh per-binary transcript directory without adding argv tokens."""
    folder, binary = Path(folder).resolve(), Path(binary).resolve()
    if binary != folder / "test_ffutils_alloc" or not binary.is_file():
        raise RuntimeError("Native input directory does not belong to the exact binary")
    transcripts = folder / "allocation-transcripts"
    if transcripts.exists() or transcripts.is_symlink():
        raise RuntimeError("Native transcript directory must be new")
    transcripts.mkdir()
    if transcripts.resolve() != transcripts or any(transcripts.iterdir()):
        raise RuntimeError("Native transcript directory is not canonical and empty")
    child_env = dict(env)
    child_env[ARTIFACT_ENVIRONMENT_VARIABLE] = str(transcripts)
    record = {"schema_version": 1, "suite": "ffutils_alloc", "binary": str(binary), "binary_sha256": digest(binary),
              "argv": [str(binary)], "environment": {ARTIFACT_ENVIRONMENT_VARIABLE: str(transcripts)},
              "transcript_directory": str(transcripts), "relative_to_binary_directory": "allocation-transcripts",
              "input_directory_verified_new_empty_and_canonical": True, "coverage_credit": False}
    path = folder / "execution-input.json"
    write_json(path, record)
    return child_env, {"path": str(path), "sha256": digest(path),
                       "environment_variable": ARTIFACT_ENVIRONMENT_VARIABLE, "transcript_directory": str(transcripts)}


def require_generated_include_routes(path):
    """Both original include spellings must resolve to the exact retained header."""
    path = Path(path).resolve()
    routes = []
    for spelling in ("libslic3r_version.h", "../libslic3r/libslic3r_version.h"):
        candidate = path.parent / spelling
        if not candidate.is_file() or candidate.resolve() != path or digest(candidate) != GENERATED_HEADER_SHA256:
            raise RuntimeError("Original generated-header include spelling does not resolve: " + spelling)
        routes.append({"include_spelling": spelling, "path": str(path), "sha256": GENERATED_HEADER_SHA256})
    return routes


def external_identity(path, role):
    path = Path(path).resolve()
    if not path.is_file(): raise RuntimeError("Missing genuine dependency: " + str(path))
    return {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size, "role": role,
            "artifact_retained": False, "coverage_credit": False}


def tool_path(command):
    path = shutil.which(command)
    if not path: raise RuntimeError("Missing required tool: " + command)
    return Path(path).resolve()


def bound_identity(path, work):
    """Use the exporter's existing ordinary path/hash binding for a real input."""
    path = Path(path).resolve()
    if not path.is_file(): raise RuntimeError("Missing genuine bound input: " + str(path))
    retained = path.is_relative_to(work)
    return {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size,
            "artifact_retained": retained, "coverage_credit": False,
            "identity_scope": "retained_job_artifact" if retained else "reference_only_external_input"}


def record_dependency(result, path, role, work):
    """An installed dependency and an in-WORK artifact have different evidence roles."""
    path = Path(path).resolve()
    if path.is_relative_to(work):
        record = dict(bound_identity(path, work), role=role)
        result["retained_job_dependencies"].append(record)
    else:
        record = external_identity(path, role)
        result["external_environment_dependencies"].append(record)
    return record


def runtime_libraries(binary, env, build):
    output = require_command(["ldd", binary], build / "runtime-libraries.log", env=env)
    if "not found" in output: raise RuntimeError("Missing runtime shared library")
    paths = set()
    for line in output.splitlines():
        match = re.search(r"(?:=>\s+)?(/[^\s]+)\s+\(0x", line)
        if match: paths.add(Path(match.group(1)).resolve())
    if not paths: raise RuntimeError("No actual shared-library identities")
    return sorted(paths)


def validate_positive(output, receipt):
    if receipt["timed_out"] or receipt.get("interrupted") or receipt["returncode"] != 0:
        raise RuntimeError("Positive native execution failed; raw evidence remains uncredited")
    check_framework_output(output)
    if completed_cases(output) != CASES: raise RuntimeError("Missing or reordered native FFUtils cases")
    passes = re.findall(r"^PASS ffutils_alloc cases=([1-9][0-9]*) assertions=([1-9][0-9]*)$", output, re.M)
    if len(passes) != 1 or int(passes[0][0]) != len(CASES) or "FAIL ffutils_alloc:" in output:
        raise RuntimeError("Incomplete native FFUtils result")
    if int(passes[0][1]) != sum(ASSERTIONS_PER_CASE):
        raise RuntimeError("Native assertion total differs from the independently tallied fixture census")
    validate_assertion_census(output, len(CASES))
    if output.count("NATIVE_ENV curl=8.5.0 version_num=525568 wx_sdk=wxGTK wx_initialization=none allocator=curl_global_init_mem\n") != 1:
        raise RuntimeError("Missing actual admitted libcurl allocation profile")
    return tuple(map(int, passes[0]))


def validate_assertion_census(output, completed):
    rows = re.findall(r"^CASE_ASSERTIONS (\S+) count=([1-9][0-9]*) total=([1-9][0-9]*)$", output, re.M)
    expected, total = [], 0
    for name, count in zip(CASES[:completed], ASSERTIONS_PER_CASE[:completed]):
        total += count
        expected.append((name, str(count), str(total)))
    if rows != expected: raise RuntimeError("Missing or changed per-case native assertion census")


def validate_mutation(output, receipt, variant):
    if receipt["timed_out"] or receipt.get("interrupted") or receipt["returncode"] != 1:
        raise RuntimeError("Control did not exit at an ordinary semantic assertion: " + variant["name"])
    check_framework_output(output)
    failures = [line for line in output.splitlines() if line.startswith("FAIL ffutils_alloc:")]
    if len(failures) != 1 or not re.fullmatch(r"FAIL ffutils_alloc: [1-9][0-9]*: " + re.escape(variant["expected_assertion"]), failures[0]):
        raise RuntimeError("Control did not fail its exact assertion: " + variant["name"])
    if "PASS ffutils_alloc" in output or completed_cases(output) != CASES[:variant["completed_cases"]]:
        raise RuntimeError("Control failed outside its specified case: " + variant["name"])
    validate_assertion_census(output, variant["completed_cases"])
    return failures[0]


def validate_trace(folder, variant=None):
    folder = Path(folder)
    path = folder / "allocation-transcripts/allocation-trace.json"
    completed = variant["completed_cases"] if variant else len(CASES)
    validation = validate_allocation_trace(path, completed_cases=completed, variant=variant)
    data = json.loads(path.read_text())
    expected_assertions = sum(ASSERTIONS_PER_CASE[:completed]) + (1 if variant else 0)
    if data["assertions"] != expected_assertions:
        raise RuntimeError("Allocator trace assertion count differs from the exact fixture census")
    if variant:
        if not re.fullmatch(r"[1-9][0-9]*: " + re.escape(variant["expected_assertion"]), data["error"]):
            raise RuntimeError("Allocator trace does not retain the exact semantic failure")
    else:
        if data["error"]:
            raise RuntimeError("Successful allocation trace records an error")
        request = folder / "allocation-transcripts/http-request.bin"
        response = folder / "allocation-transcripts/http-response.bin"
        if not request.is_file() or not 1 <= request.stat().st_size <= 16384:
            raise RuntimeError("Missing or excessive actual loopback request")
        body = request.read_bytes()
        if not body.startswith(b"GET /allocation-probe HTTP/1.1\r\n") or not body.endswith(b"\r\n\r\n"):
            raise RuntimeError("Actual request did not use the admitted loopback route")
        hosts = re.findall(rb"^Host: (127\.0\.0\.1:[1-9][0-9]{0,4})\r$", body, re.M)
        if len(hosts) != 1 or int(hosts[0].split(b":")[1]) > 65535:
            raise RuntimeError("Actual request host is not one numeric IPv4 loopback endpoint")
        expected = (b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nX-Alloc-Probe: restored\r\n"
                    b"Connection: close\r\n\r\n")
        if not response.is_file() or response.read_bytes() != expected:
            raise RuntimeError("Actual retained restoration response changed")
    return dict(validation, trace={"path": str(path), "sha256": digest(path)})


def require_guard_lines(build):
    """Observed original return counters distinguish the two URL null paths."""
    counts = {479: 0, 485: 0, 520: 0}
    observations, function_counts = [], {475: 0, 491: 0}
    for path in sorted(Path(build).glob("*.gcov.json.gz")):
        with gzip.open(path, "rt") as stream:
            data = json.load(stream)
        for file in data["files"]:
            if Path(file["file"]).resolve() != SOURCE:
                continue
            for record in file["lines"]:
                line = record["line_number"]
                if line in counts:
                    counts[line] += record["count"]
                    observations.append({"raw_report": path.name, "line": line, "count": record["count"]})
            for record in file["functions"]:
                if record["start_line"] in function_counts:
                    function_counts[record["start_line"]] += record["execution_count"]
    if counts != {479: 1, 485: 1, 520: 1} or function_counts != {475: 4, 491: 2}:
        raise RuntimeError("Raw original guard/function counters do not match the three selected failures and restorations")
    return {"status": "passed", "return_line_counts": counts, "function_start_counts": function_counts,
            "raw_observations": observations, "coverage_credit": False}


def dependencies(path):
    data = Path(path).read_text().replace("\\\n", " ")
    if ":" not in data:
        raise RuntimeError("Compiler dependency output has no target")
    values = {Path(token).resolve() for token in shlex.split(data.partition(":")[2])}
    if not values or any(not value.is_file() for value in values):
        raise RuntimeError("Missing actual compiler input")
    return values


def require_control_dependencies(depfile, positive_depfile, replacement=None):
    actual, expected = dependencies(depfile), dependencies(positive_depfile)
    if replacement:
        if replacement.resolve() not in actual or SOURCE in actual:
            raise RuntimeError("Control did not compile its complete selected source copy")
        actual.remove(replacement.resolve()); actual.add(SOURCE)
    if actual != expected:
        raise RuntimeError("Control compiler dependency closure differs from the positive build")
    return {"path": str(depfile), "sha256": digest(depfile), "matched_positive_unit": str(positive_depfile),
            "matched_positive_unit_sha256": digest(positive_depfile), "actual_dependency_files": len(actual)}


def mutations(build, cxx, flags, libraries, env, source_bindings, positive_bindings, dependency_bindings):
    base = build / "mutants/base"
    base.mkdir(parents=True)
    fixture = base / "test_ffutils_alloc.o"
    require_command([cxx, *flags, "-MD", "-MF", fixture.with_suffix(".d"), "-c", HERE / "test_ffutils_alloc.cpp", "-o", fixture], base / "fixture.compile.log", env=env)
    fixture_dependencies = require_control_dependencies(fixture.with_suffix(".d"), build / "test_ffutils_alloc.d")
    original = SOURCE.read_bytes().decode("utf-8")
    records = []
    for variant in VARIANTS:
        assert_bindings(ROOT, source_bindings, "Frozen source/fixture before control")
        assert_bindings(build, positive_bindings, "Positive artifact before control")
        assert_bindings(Path("/"), dependency_bindings, "Genuine dependencies before control")
        folder = build / "mutants" / variant["name"]
        folder.mkdir()
        changed = folder / "FFUtils.cpp"
        changed.write_bytes(mutated_source(original, variant).encode("utf-8"))
        obj, binary = folder / "FFUtils.o", folder / "test_ffutils_alloc"
        # Quoted FFUtils.hpp in this whole-source variant resolves to the exact
        # original GUI include directory, never a fabricated header overlay.
        mutant_flags = [*flags, f"-I{SOURCE.parent}"]
        require_command([cxx, *mutant_flags, "-MD", "-MF", obj.with_suffix(".d"), "-c", changed, "-o", obj], folder / "compile.log", env=env)
        source_dependencies = require_control_dependencies(obj.with_suffix(".d"), build / "FFUtils.d", changed)
        link = [cxx, *mutant_flags, obj, fixture, "-Wl,--gc-sections", "-Wl,--trace", *libraries, "-o", binary]
        link_output = require_command(link, folder / "link.log", env=env)
        paths, diagnostics = linker_trace_paths(link_output, link)
        linker_inputs = {}
        for path in paths:
            path = path.resolve()
            if path not in {obj, fixture}:
                if str(path) not in dependency_bindings or digest(path) != dependency_bindings[str(path)]:
                    raise RuntimeError("Control linked an input outside the retained positive dependency closure")
                linker_inputs[str(path)] = digest(path)
        native_env, execution_input = prepare_native_invocation(binary, folder, env)
        receipt, output = execute([binary], folder / "run.log", env=native_env, timeout=90)
        reason = validate_mutation(output, receipt, variant)
        allocation = validate_trace(folder, variant=variant)
        assert_bindings(ROOT, source_bindings, "Frozen source/fixture after control")
        assert_bindings(build, positive_bindings, "Positive artifact after control")
        assert_bindings(Path("/"), dependency_bindings, "Genuine dependencies after control")
        records.append({"name": variant["name"], "classification": variant["classification"],
                        "status": "rejected_by_exact_assertion", "expected_assertion": variant["expected_assertion"],
                        "completed_cases_before_rejection": variant["completed_cases"], "reason": reason,
                        "instrumented": False, "source": str(changed), "source_sha256": digest(changed),
                        "binary": str(binary), "binary_sha256": digest(binary),
                        "run_log": str(folder / "run.log"), "run_log_sha256": digest(folder / "run.log"),
                        "execution_input": execution_input, "allocation_trace_validation": allocation,
                        "compile_dependency_equivalence": [fixture_dependencies, source_dependencies],
                        "linker_inputs_sha256": linker_inputs, "link_diagnostics_retained": diagnostics,
                        "original_source_bindings_unchanged_before_and_after": True,
                        "positive_profile_and_binary_bindings_unchanged_before_and_after": True,
                        "edit": {key: variant[key] for key in ("before", "after")}})
    if any(path.is_file() and path.name.endswith(PROFILE_SUFFIXES) for path in (build / "mutants").rglob("*")):
        raise RuntimeError("Uninstrumented controls unexpectedly emitted profiles")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix", type=Path)
    parser.add_argument("--generated-header", type=Path, default=HERE / "inputs/libslic3r_version.h",
                        help="Exact retained genuine CMake header, or an explicitly supplied copy with identical pinned bytes")
    parser.add_argument("--generated-header-sha256", default=GENERATED_HEADER_SHA256)
    parser.add_argument("--job-work-root", type=Path, default=ROOT.parent,
                        help="Owned export WORK boundary; repository and fresh build must be inside it")
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/ffutils_alloc-characterization")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--skip-mutations", action="store_true", help="Diagnostic only; verification_complete and coverage_credit stay false")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    work = args.job_work_root.resolve()
    if not ROOT.is_relative_to(work) or not build.is_relative_to(work):
        raise RuntimeError("Repository and evidence build must be inside the declared owned WORK")
    if build.exists() and any(build.iterdir()): raise RuntimeError("Refusing to overwrite an existing evidence directory")
    build.mkdir(parents=True, exist_ok=True)
    result = {
        "schema_version": 2, "runner_revision": 1, "suite": "ffutils_alloc", "status": "failed", "source_commit": PIN,
        "platform": sys.platform, "coverage_mode": "gcov", "coverage_credit": False,
        "eligible_for_rebase": False, "verification_complete": False,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "mutation_checks_skipped": args.skip_mutations,
        "lane": "original_FFUtils_linux_curl_allocation_failure_supplement_with_section_gc",
        "whole_component_coverage_complete": False, "external_environment_dependencies": [],
        "retained_job_dependencies": [], "configuration_tools": [], "linker_inputs": [], "job_work_root": str(work),
        "scope_notes": [
            "The entire unchanged FFUtils.cpp, original application PCH and headers compile with genuine wxGTK/libcurl; no production body or curl API is replaced.",
            "The fresh process calls curl_global_init_mem first, with five valid nonthrowing C-allocation callbacks protected by one atomic lock; it never initializes wx.",
            "Actual disarmed handle/decode/cleanup traces admit the exact subsequent selected failure sequence. An unexpected profile or callback event is an admission failure, not a target assertion or control kill.",
            "Three cases each pair one intended allocation failure with a disarmed successful restoration; they are three cases, not six.",
            "Only the three original null-return guards and their normal decode/loopback-HTTP routes are selected. Existing FFUtils cases and captured inputs stay unchanged.",
            "All 35 lexical body obligations, GUI_App/getPid/WebView routes, platform conditions, other allocator failures and absent emission remain explicit and unmeasured by this supplement.",
            "Real HTTP binds only numeric IPv4 loopback; failed handle allocation must make no connection, and the restored request/response bytes are retained.",
            "Three uninstrumented whole-source controls change only the exact fallback return. Complete selected controls and before/after source, dependency and positive-profile guards are mandatory.",
            "Raw GCC JSON is retained before validation. Negative/noninteger counters, empty emission, incomplete traces, skipped controls and crashes receive no acceptance.",
        ],
        "environment_reconstruction": {"hermetic": False, "complete_sdk_preserved": False,
            "limits": ["The exact generated build header is retained; all actual -MD compile dependencies, link traces and loaded libraries are hashed.",
                       "Installed SDK/compiler/library identities remain external references unless they are owned job inputs. The OS/runtime is not snapshotted.",
                       "Raw source-span candidates are observations, not body-equivalence proofs. Whole-component and application completeness stay false."]},
    }
    source_bindings, dependency_bindings, positive_bindings = {}, {}, {}
    env = None
    try:
        if sys.platform != "linux":
            raise RuntimeError("This lane requires Linux with the reviewed genuine libcurl profile")
        subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
        if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT):
            raise RuntimeError("Untracked production source prevents the frozen-source claim")
        assert_bindings(ROOT, TARGET_HASHES, "Pinned FFUtils")
        result["production_source_modified"] = False
        result["checkout_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        result["source_sha256"] = dict(TARGET_HASHES)
        generated = args.generated_header.resolve()
        if generated.name != "libslic3r_version.h" or args.generated_header_sha256 != GENERATED_HEADER_SHA256:
            raise RuntimeError("Only the exact retained genuine generated-header identity is admitted")
        if digest(generated) != args.generated_header_sha256: raise RuntimeError("Generated build header identity mismatch")
        bundled = HERE / "inputs/libslic3r_version.h"
        origin_path = HERE / "inputs/generated-header-origin.json"
        origin = json.loads(origin_path.read_text())
        if digest(bundled) != GENERATED_HEADER_SHA256 or origin["source_commit"] != PIN or origin["retained_header"] != {
                "path": "tests/flashforge/ffutils/inputs/libslic3r_version.h", "sha256": GENERATED_HEADER_SHA256, "bytes": 595}:
            raise RuntimeError("Retained generated input or its source provenance changed")
        retained_generated = build / "generated-input/libslic3r" / generated.name
        retained_generated.parent.mkdir(parents=True); shutil.copyfile(generated, retained_generated)
        result["generated_build_input"] = {
            "selected_input": bound_identity(generated, work), "compiled_input": bound_identity(retained_generated, work),
            "provenance": {"path": str(origin_path), "sha256": digest(origin_path)},
            "compiled_from_retained_copy": True, "new_header_generation": False,
            "original_include_routes": require_generated_include_routes(retained_generated)}
        dependency_bindings[str(generated)] = digest(generated)
        dependency_bindings[str(retained_generated)] = digest(retained_generated)
        inventory_path = HERE / "source-obligations.json"
        inventory = json.loads(inventory_path.read_text())
        if inventory != build_inventory(): raise RuntimeError("Serialized lexical inventory differs from pinned source/generator")
        result["source_obligations"] = {"path": str(inventory_path), "sha256": digest(inventory_path)}
        result["platform_obligations"] = inventory["platform_obligations"]
        result["unresolved_behavior_obligations"] = inventory["unresolved_behavior_obligations"]
        fixture_files = sorted(path for path in HERE.rglob("*") if path.is_file() and path.suffix in {".cpp", ".hpp", ".h", ".py", ".json", ".md"}
                               and "__pycache__" not in path.relative_to(HERE).parts)
        result["test_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in fixture_files}
        source_bindings.update(result["test_sha256"]); source_bindings.update(TARGET_HASHES)
        for path in fixture_files:
            destination = build / "fixture" / path.relative_to(ROOT)
            destination.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(path, destination)
        flags, libraries, env = configuration(args.deps_prefix.resolve() if args.deps_prefix else None, retained_generated)
        env["GCOV_ERROR_FILE"] = str(build / "gcov-runtime-errors.log")
        env["GCOV_EXIT_AT_ERROR"] = "1"
        result["compiler"] = subprocess.check_output([args.cxx, "--version"], text=True).splitlines()[0]
        result["gcov_version"] = subprocess.check_output([args.gcov, "--version"], text=True).splitlines()[0]
        result["pkg_config_libcurl_version"] = subprocess.check_output(["pkg-config", "--modversion", "libcurl"], env=env, text=True).strip()
        if result["pkg_config_libcurl_version"] != "8.5.0":
            raise RuntimeError("This allocation supplement requires the reviewed genuine libcurl 8.5.0 profile")
        result["configuration_tools"].append(bound_identity(tool_path("pkg-config"), work))
        tools = [(args.cxx, "cxx_driver"), (args.gcov, "gcov_reader"), ("pkg-config", "third_party_compile_dependency")]
        if not args.deps_prefix:
            tools.append(("wx-config", "third_party_compile_dependency"))
        for command, role in tools:
            record_dependency(result, tool_path(command), role, work)
        for option, role in (("-print-prog-name=cc1plus", "compiler_backend"), ("-print-file-name=libgcov.a", "static_coverage_runtime")):
            path = subprocess.check_output([args.cxx, option], text=True).strip()
            record_dependency(result, path, role, work)
        result["display_configuration"] = {"wx_initialization": "none", "display_required": False, "genuine_wxGTK_sdk": True}
        result["network_configuration"] = {"allowed_fixture_bind_address": "127.0.0.1", "external_endpoints": [],
                                             "inherited_proxy_variables_removed": True, "real_libcurl": True}
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        units = [SOURCE, HERE / "test_ffutils_alloc.cpp"]
        objects = []
        result["compilation_units"] = []
        for source in units:
            obj = build / (source.stem + ".o")
            command = [args.cxx, *flags, *instrument, "-MD", "-MF", str(obj.with_suffix(".d")), "-c", str(source), "-o", str(obj)]
            require_command(command, build / (source.stem + ".compile.log"), env=env)
            objects.append(obj)
            result["compilation_units"].append({"source": str(source), "instrumented": True, "command": command})
        original, external = original_dependencies(build)
        if retained_generated not in external:
            raise RuntimeError("Compiler did not use the explicitly pinned genuine generated header")
        result["original_dependencies_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in original}
        source_bindings.update(result["original_dependencies_sha256"])
        for path in original:
            destination = build / "source" / path.relative_to(ROOT)
            destination.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(path, destination)
        for path in external: record_dependency(result, path, "third_party_compile_dependency", work)
        for group in ("external_environment_dependencies", "retained_job_dependencies", "configuration_tools"):
            for record in result[group]: dependency_bindings[record["path"]] = record["sha256"]
        binary = build / "test_ffutils_alloc"
        link = [args.cxx, *flags, *instrument, *map(str, objects), "-Wl,--gc-sections", "-Wl,--print-gc-sections", "-Wl,--trace", *libraries, "-o", str(binary)]
        result["link_command"] = link
        link_output = require_command(link, build / "link.log", env=env)
        link_paths, link_diagnostics = linker_trace_paths(link_output, link)
        result["link_trace_classification"] = {
            "command_header_verified": True, "input_path_lines": len(link_paths),
            "diagnostic_lines": len(link_diagnostics),
            "complete_log": {"path": str(build / "link.log"), "sha256": digest(build / "link.log")},
            "all_diagnostics_retained_in_complete_log": True}
        for path in link_paths:
            if not path.is_file():
                raise RuntimeError("Link trace names a missing or non-file input: " + str(path))
            if not path.resolve().is_relative_to(build):
                record = bound_identity(path, work)
                result["linker_inputs"].append(record); dependency_bindings[record["path"]] = record["sha256"]
        for path in runtime_libraries(binary, env, build): record_dependency(result, path, "loaded_shared_library", work)
        for group in ("external_environment_dependencies", "retained_job_dependencies"):
            for record in result[group]: dependency_bindings[record["path"]] = record["sha256"]
        result["binary"], result["binary_sha256"] = str(binary), digest(binary)
        native_env, execution_input = prepare_native_invocation(binary, build, env)
        result["execution_input"] = execution_input
        run_receipt, output = execute([binary], build / "run.log", env=native_env, timeout=90)
        result["positive_execution"] = run_receipt
        # Always attempt raw extraction before judging test success. A failed
        # native assertion never turns its partial counters into accepted credit.
        extraction_errors = []
        for source, obj in zip(units, objects):
            try:
                require_command([args.gcov, "--json-format", "--branch-probabilities", "--branch-counts", obj],
                                build / (source.stem + ".gcov.log"), env=env, cwd=build)
            except (OSError, RuntimeError, subprocess.SubprocessError) as error: extraction_errors.append(str(error))
        result["raw_coverage_artifacts_sha256"] = profile_bindings(build)
        result["raw_extraction_errors"] = extraction_errors
        result["raw_counter_validation"] = validate_raw(build)
        if extraction_errors: raise RuntimeError("Incomplete GCC raw extraction; existing bytes retained uncredited")
        result["coverage"] = collect_coverage(build, inventory)
        if result["coverage"]["src/slic3r/GUI/FFUtils.cpp"]["covered_physical_lines"] <= 0:
            raise RuntimeError("The directly executed original FFUtils TU has no positive source records")
        if (build / "gcov-runtime-errors.log").exists() and (build / "gcov-runtime-errors.log").stat().st_size:
            raise RuntimeError("GCC profile runtime reported errors")
        result["cases_passed"], result["assertions_passed"] = validate_positive(output, run_receipt)
        result["case_ids"] = list(CASES)
        result["allocation_trace_validation"] = validate_trace(build)
        result["guard_line_observations"] = require_guard_lines(build)
        positive_bindings = dict(result["raw_coverage_artifacts_sha256"])
        positive_bindings.update({path.name: digest(path) for path in [binary, *objects]})
        positive_bindings.update({str(path.relative_to(build)): digest(path) for path in sorted((build / "allocation-transcripts").rglob("*")) if path.is_file()})
        for name in ("run.log", "execution-input.json", "raw-counter-validation.json"):
            positive_bindings[name] = digest(build / name)
        result["protected_positive_artifacts_sha256"] = positive_bindings
        result["mutation_controls"] = [] if args.skip_mutations else mutations(build, args.cxx, flags, libraries, env, source_bindings, positive_bindings, dependency_bindings)
        if profile_bindings(build) != result["raw_coverage_artifacts_sha256"]:
            raise RuntimeError("Original profile inventory changed during controls")
        result["status"] = "passed"
        result["verification_complete"] = not args.skip_mutations
        # Independent acceptance/integration is a separate step. A successful
        # runner cannot claim the unlinked methods or any missing backend.
        result["coverage_credit"] = False
        result["native_lane_execution_verified"] = not args.skip_mutations
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyError, TypeError, ValueError, EOFError) as error:
        result["error"] = str(error)
    finally:
        guard_errors = []
        for label, root, bindings in (("source/fixture", ROOT, source_bindings), ("positive artifact", build, positive_bindings),
                                      ("genuine observed dependency", Path("/"), dependency_bindings)):
            try: assert_bindings(root, bindings, label)
            except (OSError, RuntimeError) as error: guard_errors.append(str(error))
        try:
            subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
            if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT):
                raise RuntimeError("Untracked production source appeared during the lane")
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            guard_errors.append("Final frozen production guard: " + str(error))
        if guard_errors:
            result["status"] = "failed"; result["verification_complete"] = False
            result["native_lane_execution_verified"] = False; result["coverage_credit"] = False
            result["final_guard_errors"] = guard_errors
        result["final_binding_guards"] = {"status": "failed" if guard_errors else "passed",
                                           "source_fixture_files": len(source_bindings), "observed_dependency_files": len(dependency_bindings),
                                           "positive_artifacts": len(positive_bindings)}
        result["artifact_sha256"] = {str(path.relative_to(build)): digest(path) for path in sorted(build.rglob("*"))
                                     if path.is_file() and path.name != "results.json"}
        write_json(build / "results.json", result)
    print(json.dumps({key: result.get(key) for key in ("suite", "lane", "status", "cases_passed", "assertions_passed",
                                                       "verification_complete", "coverage_credit", "whole_component_coverage_complete", "error", "final_guard_errors")}, indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
