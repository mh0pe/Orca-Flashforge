#!/usr/bin/env python3
"""Future native execution of complete original device-filter, FFUtils and native popup context."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import resource
import shlex
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True
from support import ROOT, HERE, PIN, SOURCE, UNITS, TARGETS, HEADER_SHA256, digest, load_helpers, collect_coverage
from controls import CASES, ASSERTIONS_BY_CASE, CAPTURES_BY_CASE, PROFILE, PROFILE_LINE, VARIANTS, mutated_source


def check_output(output, expected_cases, control=None):
    if re.search(r"WX_ASSERT:|HARNESS_ERROR device_filter:|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL|Segmentation fault|core dumped|AddressSanitizer|UndefinedBehaviorSanitizer|runtime error:|INTERRUPTED", output):
        raise RuntimeError("Framework or harness failure cannot count as a semantic result")
    if [line for line in output.splitlines() if line.startswith("PROFILE ")] != [PROFILE_LINE]:
        raise RuntimeError("Wrong or missing execution profile")
    if output.count("NATIVE_ADMISSION mapped_items=2 unit_scale=1 pointer_outside=1\n") != 1:
        raise RuntimeError("The genuine native-window admission differs")
    if [line[5:] for line in output.splitlines() if line.startswith("CASE ")] != expected_cases:
        raise RuntimeError("Native case order or prefix differs")
    observed = re.findall(r"^CASE_ASSERTIONS ([A-Za-z0-9_]+) ([1-9][0-9]*)$", output, re.M)
    expected = list(zip(expected_cases, map(str, ASSERTIONS_BY_CASE[:len(expected_cases)])))
    if observed != expected or len([line for line in output.splitlines() if line.startswith("CASE_ASSERTIONS ")]) != len(observed):
        raise RuntimeError("Native per-case assertion census differs")
    font_rows = re.findall(r"^NATIVE_FONT glyph=([1-9][0-9]*) dots=([1-9][0-9]*) budget=([1-9][0-9]*) retained=([1-9][0-9]*) elided_width=([1-9][0-9]*) short_width=([1-9][0-9]*)$", output, re.M)
    required_font_rows = int(len(expected_cases) >= 2)
    if len(font_rows) != required_font_rows or len([line for line in output.splitlines() if line.startswith("NATIVE_FONT ")]) != len(font_rows):
        raise RuntimeError("The actual native font metric record differs")
    captures = re.findall(r"^CAPTURE serial=([1-9][0-9]*) role=([a-z_]+) width=([1-9][0-9]*) height=([1-9][0-9]*) paints_before=([0-9]+) paints_after=([1-9][0-9]*)$", output, re.M)
    expected_capture_count = control["expected_capture_count"] if control else sum(CAPTURES_BY_CASE)
    if (len(captures) != expected_capture_count or [int(row[0]) for row in captures] != list(range(1, len(captures) + 1))
            or any(int(row[5]) <= int(row[4]) for row in captures)
            or len([line for line in output.splitlines() if line.startswith("CAPTURE ")]) != len(captures)):
        raise RuntimeError("Captures lack their exact census and fresh native paints")
    start = 0
    for index, name in enumerate(expected_cases):
        end = output.index("CASE " + name + "\n", start)
        if len(re.findall(r"^CAPTURE ", output[start:end], re.M)) != CAPTURES_BY_CASE[index]:
            raise RuntimeError("The actual per-case capture census differs")
        start = end + len("CASE " + name + "\n")
    if control:
        failures = [line for line in output.splitlines() if line.startswith("FAIL ")]
        if len(failures) != 1 or not re.fullmatch(r"FAIL device_filter: [1-9][0-9]*: " + re.escape(control["expected_assertion"]), failures[0]):
            raise RuntimeError("Control did not fail at its exact designated assertion")
        if any(line.startswith("PASS ") for line in output.splitlines()): raise RuntimeError("Rejected control contains a pass")
        return failures[0]
    expected_pass = f"PASS device_filter cases={len(CASES)} assertions={sum(ASSERTIONS_BY_CASE)}"
    if [line for line in output.splitlines() if line.startswith("PASS ")] != [expected_pass] or "FAIL device_filter:" in output:
        raise RuntimeError("The original selected profile did not complete")
    if output.count("LIFECYCLE popup_expired=1 rows_expired=2 items_expired=2 host_expired=1 frame_expired=1\n") != 1:
        raise RuntimeError("Native cleanup/restoration observation is incomplete")
    if output.count("NATIVE_DISMISS outside_click=1 hidden=1 layout_items=0 retained_children=2\n") != 1:
        raise RuntimeError("Native transient dismissal was not observed")
    from observations import parse_observations
    parse_observations(output)
    return captures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--job-work-root", type=Path, required=True)
    parser.add_argument("--cxx", default="g++")
    parser.add_argument("--gcov", default="gcov")
    args = parser.parse_args()
    work, build = args.job_work_root.resolve(), args.build_dir.resolve()
    if not ROOT.is_relative_to(work) or not build.is_relative_to(work) or build.exists():
        raise RuntimeError("The checkout and a fresh absent output must be inside the declared job work root")
    build.mkdir(parents=True)
    result = {"schema_version": 2, "suite": "device_filter", "status": "failed", "source_commit": PIN, "platform": sys.platform,
        "coverage_mode": "gcov", "coverage_credit": False, "eligible_for_rebase": False,
        "verification_complete": False, "selected_profile_complete": False, "full_source_state_coverage_complete": False,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "execution_profile": PROFILE,
        "planned_scenario_names": CASES, "planned_assertions_by_case": ASSERTIONS_BY_CASE,
        "planned_capture_count": sum(CAPTURES_BY_CASE), "planned_control_names": [item["name"] for item in VARIANTS],
        "mutation_controls": [], "mutation_checks_skipped": False, "commands": [],
        "external_environment_dependencies": [], "retained_job_dependencies": [], "configuration_tools": [], "linker_inputs": [],
        "job_work_root": str(work), "source_identity_errors": [],
        "required_platforms_missing": ["windows", "macos"],
        "limitations": [
            "This selected Linux wxGTK3.2.4 profile does not grant whole-source or aggregate coverage credit.",
            "All complete original DeviceFilterPopup.cpp, FFUtils.cpp and PopupWindow.cpp TUs are compiled with the real original PCH and generated header. Function/data section GC selects linkable public paths, and every nonemitted body remains an explicit unknown obligation.",
            "DeviceFilterPopup.cpp/.hpp and FFUtils.cpp/.hpp are scoped sources. PopupWindow.cpp/.hpp are genuine unchanged context and add no custom-file credit. FFUtils overlap is reconciled only by the later raw aggregate.",
            "Public setters and genuine queued event delivery exercise finite state transitions. No private paint handler is called; item captures follow actual native paints and Cairo surface invalidation.",
            "The custom event Clone preserves payload fields and intentionally reconstructs its wx base. Fresh real wx base defaults are admitted separately. Borrowed sender pointers stay alive until queued delivery completes.",
            "The original elision double-ellipsis boundary is compared with a closed-form oracle using measured, admitted native mono-font prefix metrics.",
            "Real transient outside-click dismissal is distinct from direct Dismiss. Popup focus arguments position the native popup but are not forwarded by production code.",
            "Icon/type items, macOS dispatch, Windows double buffering, the unbound Linux popup paint handler, invalid parents/rows, physical item capture paths and all exceptional/null/allocation paths remain unforced and unexcluded.",
            "All 99 explicit bodies in the six original files remain inventoried, including all 35 FFUtils bodies. No empty denominator, missing emission or unused platform body is reported as covered.",
            "Native font, GTK theme, compositor and OS bytes are not a preserved hermetic SDK. The historical patched wx dependency is not asserted equivalent to this stock wxGTK profile.",
            "The separate Lean/TurboLean plan has no formal credit until real tool execution and exact native-observation comparison. It is not universal C++ refinement.",
        ]}
    inputs = json.loads((HERE / "inputs.json").read_text())
    helper_name = "tests/flashforge/ffutils/support.py"
    helpers = load_helpers(inputs["test_sha256"][helper_name])
    frozen = dict(inputs["source_sha256"], **inputs["test_sha256"])
    frozen[str((HERE / "inputs.json").relative_to(ROOT))] = digest(HERE / "inputs.json")
    dependencies, profiles, positive_artifacts = {}, {}, {}
    env = os.environ.copy()
    for name in list(env):
        if name.startswith(("GCOV_", "LLVM_PROFILE_")) or name in {"CPATH", "CPLUS_INCLUDE_PATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_PRELOAD"}:
            env.pop(name)
    env.update(LC_ALL="C.UTF-8", GDK_BACKEND="x11", GDK_SCALE="1", GDK_DPI_SCALE="1")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    result["process_profile"] = {"locale": "C.UTF-8", "gdk_backend": "x11", "gdk_scale": "1", "gdk_dpi_scale": "1",
        "core_dump_bytes_limit": 0, "display_authentication_cookies_recorded": False}

    def command(argv, log, *, cwd=ROOT, timeout=900, expected=0, child_env=None):
        receipt, output = helpers.execute(argv, log, env=child_env or env, cwd=cwd, timeout=timeout)
        result["commands"].append(receipt)
        if receipt["timed_out"] or receipt["interrupted"] or receipt["returncode"] != expected:
            raise RuntimeError("Native command did not produce its exact expected exit; complete log retained: " + str(log))
        return output

    def identity(path, role=None):
        path = Path(path).resolve()
        if not path.is_file(): raise RuntimeError("Missing genuine input: " + str(path))
        record = {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size,
            "artifact_retained": path.is_relative_to(work), "coverage_credit": False}
        if role: record["role"] = role
        previous = dependencies.get(str(path))
        if previous is not None and previous != record["sha256"]:
            raise RuntimeError("A previously admitted genuine input changed: " + str(path))
        dependencies[str(path)] = record["sha256"]
        return record

    def dependency(path, role):
        record = identity(path, role)
        result["retained_job_dependencies" if record["artifact_retained"] else "external_environment_dependencies"].append(record)

    def tool(name):
        path = shutil.which(name)
        if not path: raise RuntimeError("Missing genuine tool: " + name)
        return Path(path).resolve()

    def compiler_paths(depfile):
        paths = {Path(token).resolve() for token in shlex.split(depfile.read_text().replace("\\\n", " ").partition(":")[2])}
        if not paths or not all(path.is_file() for path in paths): raise RuntimeError("Actual compiler dependency file is incomplete")
        return paths

    def link(objects, binary, flags, libraries):
        argv = [cxx, *flags, *objects, "-Wl,--trace", "-Wl,--gc-sections", *libraries, "-o", binary]
        output = command(argv, binary.parent / "link.log")
        paths, diagnostics = helpers.linker_trace_paths(output, argv)
        for path in paths:
            if not path.is_file(): raise RuntimeError("A genuine traced linker input is missing")
            if not path.resolve().is_relative_to(build): result["linker_inputs"].append(identity(path))
        return {"command": list(map(str, argv)), "actual_trace_paths": list(map(str, paths)), "diagnostic_lines": diagnostics}

    def execute_fixture(binary, folder, expected, control=None):
        screenshots = folder / "screenshots"
        if screenshots.exists(): raise RuntimeError("A fresh screenshot directory is required")
        child_env = dict(env, BUTTON_CAPTURE_DIR=str(screenshots))
        if control is None:
            child_env.update(GCOV_ERROR_FILE=str(folder / "gcov-runtime-errors.log"), GCOV_EXIT_AT_ERROR="1")
        execution_input = {"command": [str(binary)], "selected_environment": {name: child_env[name] for name in
            ("BUTTON_CAPTURE_DIR", "LC_ALL", "GDK_BACKEND", "GDK_SCALE", "GDK_DPI_SCALE")},
            "profile": PROFILE, "instrumented": control is None, "coverage_credit": False}
        helpers.write_json(folder / "execution-input.json", execution_input)
        output = command([binary], folder / "run.log", timeout=90, expected=expected, child_env=child_env)
        checked = check_output(output, CASES if control is None else CASES[:control["completed_cases"]], control)
        pngs = sorted(screenshots.glob("*.png")) if screenshots.exists() else []
        expected_pngs = control["expected_capture_count"] if control else sum(CAPTURES_BY_CASE)
        if len(pngs) != expected_pngs: raise RuntimeError("Retained PNG census differs")
        for index, path in enumerate(pngs, 1):
            if path.name != f"{index:03d}-window-3401.png" or path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
                raise RuntimeError("Retained screenshot is not its declared native PNG")
        return output, checked, pngs

    try:
        if sys.platform != "linux" or not os.environ.get("DISPLAY"):
            raise RuntimeError("A genuine parent-owned Linux Xvfb display is required")
        if inputs["source_commit"] != PIN or inputs["suite"] != "device_filter": raise RuntimeError("Wrong frozen input manifest")
        helpers.assert_bindings(ROOT, frozen, "Frozen input")
        subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
        if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT):
            raise RuntimeError("Untracked production source prevents source admission")
        result["production_source_modified"] = False
        result["checkout_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        result["source_sha256"], result["test_sha256"] = inputs["source_sha256"], {name: value for name, value in frozen.items() if name.startswith("tests/")}
        for name in result["test_sha256"]:
            destination = build / "fixture" / name; destination.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT / name, destination)
        inventory_path = HERE / "source-obligations.json"
        inventory = json.loads(inventory_path.read_text())
        if inventory["generator_sha256"] != digest(HERE / "inventory.py") or inventory["source_commit"] != PIN:
            raise RuntimeError("Source inventory identity differs")
        if {item["path"]: item["source_sha256"] for item in inventory["files"]} != {str(path.relative_to(ROOT)): digest(path) for path in TARGETS}:
            raise RuntimeError("Source inventory omits or changes an original target")
        result["source_obligations"] = {"path": str(inventory_path), "sha256": digest(inventory_path)}
        selected = ROOT / "tests/flashforge/ffutils/inputs/libslic3r_version.h"
        if digest(selected) != HEADER_SHA256: raise RuntimeError("Genuine generated version header differs")
        generated = build / "generated-input/libslic3r/libslic3r_version.h"
        generated.parent.mkdir(parents=True); shutil.copyfile(selected, generated)
        for route in ("libslic3r_version.h", "../libslic3r/libslic3r_version.h"):
            if (generated.parent / route).resolve() != generated: raise RuntimeError("Original generated-header route differs")
        result["generated_build_input"] = {"selected_input": identity(selected), "compiled_input": identity(generated),
            "provenance": identity(ROOT / "tests/flashforge/ffutils/inputs/generated-header-origin.json"), "new_header_generation": False}
        cxx, gcov = tool(args.cxx), tool(args.gcov)
        for path, role in ((cxx,"cxx_driver"),(gcov,"gcov_reader"),(tool("Xvfb"),"display_server"),
                           (tool("xvfb-run"),"display_launcher"),(tool("xauth"),"display_auth_tool")):
            dependency(path, role)
        for name in ("wx-config", "pkg-config"): result["configuration_tools"].append(identity(tool(name)))
        command([cxx, "--version"], build / "compiler-version.log")
        command([gcov, "--version"], build / "gcov-version.log")
        for flag, role, label in (("-print-prog-name=cc1plus","compiler_backend","compiler-backend"),
                                 ("-print-file-name=libgcov.a","static_coverage_runtime","coverage-runtime")):
            text = command([cxx, flag], build / (label + ".log")); dependency(text.splitlines()[1].strip(), role)
        config = {}
        for name, argv in (("wx-cxxflags", ["wx-config", "--cxxflags"]), ("wx-libs", ["wx-config", "--libs", "base,core"]),
            ("wx-version", ["wx-config", "--version"]), ("gtk-cflags", ["pkg-config", "--cflags", "gtk+-3.0"]),
            ("cairo-cflags", ["pkg-config", "--cflags", "cairo"]), ("cairo-libs", ["pkg-config", "--libs", "cairo"]),
            ("cairo-version", ["pkg-config", "--modversion", "cairo"]),
            ("curl-cflags", ["pkg-config", "--cflags", "libcurl"]), ("curl-libs", ["pkg-config", "--libs", "libcurl"])):
            output = command(argv, build / (name + ".log")); config[name] = "\n".join(output.splitlines()[1:]).strip()
        if config["wx-version"] != "3.2.4": raise RuntimeError("The actual wx configuration differs from the selected profile")
        includes = [ROOT / "src", ROOT / "src/slic3r", ROOT / "src/slic3r/Utils", ROOT / "src/libslic3r", SOURCE,
            ROOT / "src/libigl", ROOT / "src/libnest2d/include", ROOT / "src/miniz", ROOT / "src/glu-libtess/include",
            ROOT / "src/clipper2/Clipper2Lib/include", generated.parent, *[source.parent for source in UNITS]]
        flags = ["-std=c++17", "-O0", "-g0", "-pthread", "-DNDEBUG", "-DwxUSE_UNICODE", "-D_UNICODE", "-DUNICODE",
            "-DWXINTL_NO_GETTEXT_MACRO", "-DSLIC3R_CURRENTLY_COMPILING_GUI_MODULE", "-DBOOST_LOG_DYN_LINK", "-DUSE_TBB", "-DTBB_USE_CAPTURED_EXCEPTION=0",
            "-ffunction-sections", "-fdata-sections", "--param=ggc-min-expand=10", "--param=ggc-min-heapsize=16384", "-I/usr/include/eigen3",
            *["-I" + str(path) for path in includes], *shlex.split(config["wx-cxxflags"]), *shlex.split(config["gtk-cflags"]),
            *shlex.split(config["cairo-cflags"]), *shlex.split(config["curl-cflags"]), "-include", str(ROOT / "src/slic3r/pchheader.hpp")]
        libraries = [*shlex.split(config["wx-libs"]), *shlex.split(config["cairo-libs"]), *shlex.split(config["curl-libs"]), "-lboost_log", "-lboost_thread", "-ltbb"]
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        result["compile_flags"], result["link_libraries"], result["dependency_configuration"] = flags, libraries, config
        result["linker_section_garbage_collection"] = True
        sources = [*UNITS, HERE / "test_device_filter.cpp"]
        result["compilation_units"] = []; objects = []; compiler_inputs = set()
        for source in sources:
            obj = build / (source.stem + ".o")
            argv = [cxx, *flags, *instrument, "-MD", "-MF", obj.with_suffix(".d"), "-c", source, "-o", obj]
            command(argv, build / (source.stem + ".compile.log")); objects.append(obj)
            compiler_inputs.update(compiler_paths(obj.with_suffix(".d")))
            result["compilation_units"].append({"source": str(source), "source_sha256": digest(source), "object": str(obj),
                "object_sha256": digest(obj), "instrumented": True, "command": list(map(str, argv))})
        required = set(TARGETS) | {ROOT / "src/slic3r/pchheader.hpp", generated}
        if not required.issubset(compiler_inputs): raise RuntimeError("Actual compiler inputs omit targets, PCH or genuine generated header")
        result["original_dependencies_sha256"] = {}
        for path in sorted(compiler_inputs):
            if path.is_relative_to(ROOT / "src"):
                name = str(path.relative_to(ROOT)); value = digest(path)
                if subprocess.check_output(["git", "show", PIN + ":" + name], cwd=ROOT) != path.read_bytes(): raise RuntimeError("Non-original compiler input: " + name)
                frozen[name] = value; result["original_dependencies_sha256"][name] = value
                destination = build / "source" / name; destination.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(path, destination)
            elif not path.is_relative_to(HERE): dependency(path, "third_party_compile_dependency")
        binary = build / "test_device_filter"
        result["link"] = link(objects, binary, [*flags, *instrument], libraries)
        result["binary"], result["binary_sha256"] = str(binary), digest(binary)
        output = command(["ldd", binary], build / "runtime-libraries.log")
        if "not found" in output: raise RuntimeError("Missing genuine loaded library")
        loaded = {Path(item) for item in re.findall(r"(?:=>\s+)?(/[^\s]+)\s+\(0x", output)}
        if not loaded: raise RuntimeError("No loaded library identities")
        for path in sorted(loaded): dependency(path, "loaded_shared_library")
        _, captures, pngs = execute_fixture(binary, build, 0)
        result["cases_passed"], result["assertions_passed"], result["observed_assertions_by_case"] = len(CASES), sum(ASSERTIONS_BY_CASE), ASSERTIONS_BY_CASE
        result["positive_capture_observations"] = captures
        from observations import parse_observations
        observations = parse_observations((build / "run.log").read_text())
        helpers.write_json(build / "native-observations.json", observations)
        result["native_observations"] = {"path": str(build / "native-observations.json"),
            "sha256": digest(build / "native-observations.json"), "records": len(observations["rows"]),
            "scope": "finite public transitions, actual native colors and measured layout", "formal_verification_complete": False}
        if (build / "gcov-runtime-errors.log").exists() and (build / "gcov-runtime-errors.log").stat().st_size:
            raise RuntimeError("GCC profiling reported a native error")
        for source, obj in zip(sources, objects):
            if not obj.with_suffix(".gcno").is_file() or not obj.with_suffix(".gcda").is_file():
                raise RuntimeError("An instrumented unit lacks actual notes/data")
            command([gcov,"--json-format","--branch-probabilities","--branch-counts",obj], build / (source.stem + ".gcov.log"), cwd=build)
        profiles = helpers.profile_bindings(build)
        result["raw_coverage_artifacts_sha256"] = profiles
        if len(list(build.glob("*.gcov.json.gz"))) != len(sources): raise RuntimeError("Raw positive GCC report census differs")
        result["raw_counter_validation"] = helpers.validate_raw(build)
        result["coverage"] = collect_coverage(build, inventory)
        positive_artifacts = {str(path.relative_to(build)): digest(path) for path in sorted(build.rglob("*")) if path.is_file()}
        result["protected_positive_artifacts_sha256"] = positive_artifacts
        base = build / "mutants/base"; base.mkdir(parents=True)
        base_objects = {}
        for source in sources:
            obj = base / (source.stem + ".o")
            command([cxx,*flags,"-MD","-MF",obj.with_suffix(".d"),"-c",source,"-o",obj], base / (source.stem + ".compile.log"))
            if not compiler_paths(obj.with_suffix(".d")).issubset(compiler_inputs): raise RuntimeError("Uninstrumented base compiler dependencies drifted")
            base_objects[source.name] = obj
        for control in VARIANTS:
            folder = build / "mutants" / control["name"]; folder.mkdir()
            original = next(source for source in UNITS if source.name == control["unit"])
            changed = folder / control["unit"]; changed.write_text(mutated_source(original.read_text(), control))
            obj = changed.with_suffix(".o")
            command([cxx,*flags,"-MD","-MF",obj.with_suffix(".d"),"-c",changed,"-o",obj], folder / "compile.log")
            if not (compiler_paths(obj.with_suffix(".d")) - {changed}).issubset(compiler_inputs):
                raise RuntimeError("Control introduced an unbound compiler dependency")
            binary = folder / "test_device_filter"
            control_objects = [obj if source.name == control["unit"] else base_objects[source.name] for source in sources]
            linkage = link(control_objects, binary, flags, libraries)
            _, reason, pngs = execute_fixture(binary, folder, 1, control)
            if any(folder.rglob("*.gcno")) or any(folder.rglob("*.gcda")): raise RuntimeError("A semantic control unexpectedly produced native coverage")
            result["mutation_controls"].append({**control, "status": "rejected_by_exact_assertion", "exit_code": 1,
                "completed_cases_before_rejection": control["completed_cases"],
                "execution_profile": PROFILE, "source": str(changed), "source_sha256": digest(changed), "original_source_sha256": digest(original),
                "binary": str(binary), "binary_sha256": digest(binary), "run_log": str(folder / "run.log"), "run_log_sha256": digest(folder / "run.log"),
                "reason": reason, "link": linkage, "screenshots": {path.name: digest(path) for path in pngs}})
        result["mutants_rejected"] = len(result["mutation_controls"])
        result["status"], result["verification_complete"], result["selected_profile_complete"] = "passed", True, True
    except BaseException as error:
        result["error"], result["error_type"] = str(error), type(error).__name__
    finally:
        for root, bindings, label in ((ROOT,frozen,"original/fixture"),(Path("/"),dependencies,"compiler/link/runtime input"),
            (build,profiles,"positive profile"),(build,positive_artifacts,"positive artifact")):
            for name, expected in bindings.items():
                path = root / name
                try:
                    if digest(path) != expected: result["source_identity_errors"].append(label + " changed: " + name)
                except (OSError, ValueError) as error: result["source_identity_errors"].append(label + " unavailable: " + name + ": " + str(error))
        if result["source_identity_errors"]:
            result["status"], result["verification_complete"], result["selected_profile_complete"] = "failed", False, False
        result["artifact_sha256"] = {str(path.relative_to(build)): digest(path) for path in sorted(build.rglob("*")) if path.is_file() and path.name != "results.json"}
        helpers.write_json(build / "results.json", result)
    print(json.dumps({name: result.get(name) for name in ("suite","status","cases_passed","assertions_passed","mutants_rejected","verification_complete","selected_profile_complete","coverage_credit","error")}, indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
