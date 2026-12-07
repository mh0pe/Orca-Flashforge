#!/usr/bin/env python3
"""Future native execution of complete original StaticBox and real state dependencies."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import resource
import shlex
import shutil
import struct
import subprocess
import sys
import zlib
sys.dont_write_bytecode = True
from support import ROOT, HERE, PIN, SOURCE, UNITS, TARGETS, HEADER_SHA256, digest, load_helpers, collect_coverage
from controls import CASES, ASSERTIONS_BY_CASE, CAPTURES_BY_CASE, REFERENCES_BY_CASE, REFERENCE_SPECS, REFERENCE_BACKGROUND, ADMISSION_CHECKPOINTS, PROFILE, PROFILE_LINE, VARIANTS, mutated_source


def reference_observations(output, control=None):
    count = control["expected_reference_count"] if control else sum(REFERENCES_BY_CASE)
    rows = [line for line in output.splitlines() if line.startswith("REFERENCE ")]
    expected, observations = [], []
    rgb = lambda values: ",".join(map(str, values))
    for serial, spec in enumerate(REFERENCE_SPECS[:count], 1):
        width, height = spec["size"]
        line = (f"REFERENCE serial={serial} width={width} height={height} scale=1 depth=24 pen_width=1 pen_cap=round "
                f"start={rgb(spec['start'])} stop={rgb(spec['stop'])} background={rgb(REFERENCE_BACKGROUND)}")
        expected.append(line)
        captures = [item for item in output.splitlines() if re.fullmatch(
            rf"CAPTURE serial=[1-9][0-9]* role={spec['capture_role']} width={width} height={height} paints_before=[0-9]+ paints_after=[1-9][0-9]*", item)]
        if len(captures) != 1 or line not in rows or output.index(captures[0]) >= output.index(line):
            raise RuntimeError("Gradient reference is not paired with its preceding native target capture")
        observations.append({"serial": serial, **spec, "background": REFERENCE_BACKGROUND,
                             "content_scale": 1, "bitmap_depth": 24, "pen_width": 1, "pen_cap": "round"})
    if rows != expected:
        raise RuntimeError("Gradient reference profile, order or exact census differs")
    return observations


def reference_artifacts(folder, output, control=None):
    observations = reference_observations(output, control)
    directory = Path(folder) / "references"
    expected_names = [f"{row['serial']:03d}-gradient.png" for row in observations]
    if not directory.is_dir() or directory.is_symlink() or sorted(path.name for path in directory.iterdir()) != expected_names:
        raise RuntimeError("Gradient reference artifact directory or census differs")
    artifacts = []
    for observation, name in zip(observations, expected_names):
        path = directory / name
        if not path.is_file() or path.is_symlink() or not 45 <= path.stat().st_size <= 65536:
            raise RuntimeError("Gradient reference is not a bounded retained PNG")
        data = path.read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n": raise RuntimeError("Gradient reference PNG signature differs")
        offset, kinds, compressed = 8, [], bytearray()
        while offset < len(data):
            if offset + 12 > len(data): raise RuntimeError("Truncated gradient reference PNG chunk")
            length, kind = struct.unpack_from(">I4s", data, offset)
            end = offset + 12 + length
            if end > len(data): raise RuntimeError("Truncated gradient reference PNG payload")
            payload = data[offset + 8:offset + 8 + length]
            if zlib.crc32(kind + payload) & 0xffffffff != struct.unpack_from(">I", data, end - 4)[0]:
                raise RuntimeError("Gradient reference PNG checksum differs")
            kinds.append(kind)
            if kind == b"IHDR":
                expected = struct.pack(">IIBBBBB", *observation["size"], 8, 2, 0, 0, 0)
                if payload != expected or len(kinds) != 1: raise RuntimeError("Gradient reference RGB extent or format differs")
            elif kind == b"IDAT": compressed.extend(payload)
            elif kind == b"IEND":
                if payload or end != len(data): raise RuntimeError("Gradient reference PNG has trailing data")
            elif not kind[0] & 32: raise RuntimeError("Unsupported gradient reference PNG critical chunk")
            offset = end
        if not kinds or kinds[0] != b"IHDR" or kinds[-1] != b"IEND" or b"IDAT" not in kinds:
            raise RuntimeError("Gradient reference PNG is incomplete")
        width, height = observation["size"]
        expected_bytes = height * (1 + 3 * width)
        decoder = zlib.decompressobj()
        pixels = decoder.decompress(compressed, expected_bytes + 1)
        if (len(pixels) != expected_bytes or not decoder.eof or decoder.unconsumed_tail or decoder.unused_data
                or any(pixels[row * (1 + 3 * width)] > 4 for row in range(height))):
            raise RuntimeError("Gradient reference RGB pixel stream is incomplete or malformed")
        artifacts.append({"path": str(path), "sha256": digest(path), "bytes": len(data),
                          "observation": observation, "native_png_readback_required": True,
                          "all_target_RGB_pixels_compared_in_native_assertion": True, "coverage_credit": False})
    return artifacts


def check_output(output, expected_cases, control=None):
    if re.search(r"WX_ASSERT:|HARNESS_ERROR static_box:|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL|Segmentation fault|core dumped|AddressSanitizer|UndefinedBehaviorSanitizer|runtime error:|INTERRUPTED", output):
        raise RuntimeError("Framework or harness failure cannot count as a semantic result")
    if [line for line in output.splitlines() if line.startswith("PROFILE ")] != [PROFILE_LINE]:
        raise RuntimeError("Wrong or missing execution profile")
    admissions = [line for line in output.splitlines() if line.startswith("ASSERTION_ADMITTED")]
    pattern = re.compile(r"ASSERTION_ADMITTED checkpoint=([a-z_]+) wx_debug_level=([1-9][0-9]*) handler_exact=1")
    matches = [pattern.fullmatch(line) for line in admissions]
    if (len(admissions) != len(ADMISSION_CHECKPOINTS) or not all(matches)
            or [match.group(1) for match in matches] != ADMISSION_CHECKPOINTS
            or len({match.group(2) for match in matches}) != 1):
        raise RuntimeError("Actual constructor assertion admission differs")
    ordered = [admissions[0], PROFILE_LINE, *admissions[1:]]
    positions = [output.find(line + "\n") for line in ordered]
    if any(value < 0 for value in positions) or positions != sorted(positions):
        raise RuntimeError("Constructor assertion admission order differs")
    geometry = "NATIVE_GEOMETRY width=96 height=64 content_scale=1 original_window_handle=1"
    if output.count(geometry + "\n") != 1 or output.index(geometry) <= positions[-1]:
        raise RuntimeError("The actual native child/scale admission differs")
    if [line[5:] for line in output.splitlines() if line.startswith("CASE ")] != expected_cases:
        raise RuntimeError("Native case order or prefix differs")
    observed = re.findall(r"^CASE_ASSERTIONS ([A-Za-z0-9_]+) ([1-9][0-9]*)$", output, re.M)
    expected = list(zip(expected_cases, map(str, ASSERTIONS_BY_CASE[:len(expected_cases)])))
    if observed != expected: raise RuntimeError("Native per-case assertion census differs")
    captures = re.findall(r"^CAPTURE serial=([1-9][0-9]*) role=([a-z_]+) width=([1-9][0-9]*) height=([1-9][0-9]*) paints_before=([0-9]+) paints_after=([1-9][0-9]*)$", output, re.M)
    expected_capture_count = control["expected_capture_count"] if control else sum(CAPTURES_BY_CASE)
    if (len(captures) != expected_capture_count or [int(row[0]) for row in captures] != list(range(1, len(captures) + 1))
            or any(int(row[5]) <= int(row[4]) for row in captures)
            or len([line for line in output.splitlines() if line.startswith("CAPTURE ")]) != len(captures)):
        raise RuntimeError("Captures lack their exact census and fresh native paints")
    reference_observations(output, control)
    start = 0
    for index, name in enumerate(expected_cases):
        end = output.index("CASE " + name + "\n", start)
        if len(re.findall(r"^CAPTURE ", output[start:end], re.M)) != CAPTURES_BY_CASE[index]:
            raise RuntimeError("The actual per-case capture census differs")
        if len(re.findall(r"^REFERENCE ", output[start:end], re.M)) != REFERENCES_BY_CASE[index]:
            raise RuntimeError("The actual per-case gradient reference census differs")
        start = end + len("CASE " + name + "\n")
    if control:
        failures = [line for line in output.splitlines() if line.startswith("FAIL static_box:")]
        if len(failures) != 1 or not re.fullmatch(r"FAIL static_box: [1-9][0-9]*: " + re.escape(control["expected_assertion"]), failures[0]):
            raise RuntimeError("Control did not fail at its exact designated assertion")
        if "PASS static_box" in output: raise RuntimeError("Rejected control contains a pass")
        return failures[0]
    expected_pass = f"PASS static_box cases={len(CASES)} assertions={sum(ASSERTIONS_BY_CASE)}"
    if [line for line in output.splitlines() if line.startswith("PASS ")] != [expected_pass] or "FAIL static_box:" in output:
        raise RuntimeError("The original selected profile did not complete")
    if output.count("LIFECYCLE target_expired=1 second_target_expired=1 host_expired=1 frame_expired=1 light_mode_restored=1\n") != 1:
        raise RuntimeError("Native cleanup/restoration observation is incomplete")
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
    result = {"schema_version": 2, "suite": "static_box", "status": "failed", "source_commit": PIN, "platform": sys.platform,
        "coverage_mode": "gcov", "coverage_credit": False, "eligible_for_rebase": False,
        "verification_complete": False, "selected_profile_complete": False, "full_source_state_coverage_complete": False,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "execution_profile": PROFILE,
        "planned_scenario_names": CASES, "planned_assertions_by_case": ASSERTIONS_BY_CASE,
        "planned_capture_count": sum(CAPTURES_BY_CASE), "planned_control_names": [item["name"] for item in VARIANTS],
        "planned_reference_raster_count": sum(REFERENCES_BY_CASE), "gradient_reference_specs": REFERENCE_SPECS,
        "mutation_controls": [], "mutation_checks_skipped": False, "commands": [],
        "external_environment_dependencies": [], "retained_job_dependencies": [], "configuration_tools": [], "linker_inputs": [],
        "job_work_root": str(work), "source_identity_errors": [],
        "required_platforms_missing": ["windows", "macos"],
        "limitations": [
            "This is a selected Linux wxGTK3.2.4 profile; coverage_credit remains false because the runner does not grant aggregate/full-source credit.",
            "All three complete original translation units and six original source/header inventories remain retained. No source section is extracted or replaced, and linker section garbage collection is not enabled.",
            "StaticBox.cpp is the custom-scope candidate. StateHandler/StateColor are unchanged upstream dependencies, whose measured records supply no extra custom-file credit.",
            "Every positive screenshot follows an actual original native paint and Cairo screen-cache invalidation. Flat/gradient images compare all RGB pixels exactly; rounded/bordered geometry checks declared exact points and image differences, not an unspecified complete raster oracle.",
            "Gradient arithmetic uses the independent closed form; genuine unit-scale 24-bit wxMemoryDC lines supply the expected SDK endpoint raster. Every reference is retained, read back natively and compared against all target RGB pixels, including x=0 and 1x1.",
            "Constructed mouse/focus/custom-enable events reach genuine bound production handlers; physical input-device operation is not claimed.",
            "Plain StaticBox Enable does not emit EVT_ENABLE_CHANGED. Its cached color is characterized before and after an explicit notification rather than corrected.",
            "Windows render/erase code including custom line156, the unbound erase handler, non-unit content scale, invalid dimensions, failed Create and allocation errors remain explicit unexecuted obligations.",
            "All source bodies and generated obligations survive absence from emitted GCC records. No negative counters, throw branches or zero denominators are repaired or excluded.",
            "Original and uninstrumented controls run in separate fresh artifact directories. Controls may not alter positive profile bytes.",
            "External compiler/SDK/library/font/theme/OS identities are not a preserved hermetic SDK. The repository's historical patched wx dependency is not asserted identical to stock wxGTK3.2.4.",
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
        argv = [cxx, *flags, *objects, "-Wl,--trace", *libraries, "-o", binary]
        output = command(argv, binary.parent / "link.log")
        paths, diagnostics = helpers.linker_trace_paths(output, argv)
        for path in paths:
            if not path.is_file(): raise RuntimeError("A genuine traced linker input is missing")
            if not path.resolve().is_relative_to(build): result["linker_inputs"].append(identity(path))
        return {"command": list(map(str, argv)), "actual_trace_paths": list(map(str, paths)), "diagnostic_lines": diagnostics}

    def execute_fixture(binary, folder, expected, control=None):
        screenshots = folder / "screenshots"
        if screenshots.exists(): raise RuntimeError("A fresh screenshot directory is required")
        references = folder / "references"
        if references.exists(): raise RuntimeError("A fresh gradient reference directory is required")
        references.mkdir()
        child_env = dict(env, BUTTON_CAPTURE_DIR=str(screenshots), STATIC_BOX_REFERENCE_DIR=str(references))
        if control is None:
            child_env.update(GCOV_ERROR_FILE=str(folder / "gcov-runtime-errors.log"), GCOV_EXIT_AT_ERROR="1")
        execution_input = {"command": [str(binary)], "selected_environment": {name: child_env[name] for name in
            ("BUTTON_CAPTURE_DIR", "STATIC_BOX_REFERENCE_DIR", "LC_ALL", "GDK_BACKEND", "GDK_SCALE", "GDK_DPI_SCALE")},
            "profile": PROFILE, "instrumented": control is None, "coverage_credit": False}
        helpers.write_json(folder / "execution-input.json", execution_input)
        output = command([binary], folder / "run.log", timeout=90, expected=expected, child_env=child_env)
        checked = check_output(output, CASES if control is None else CASES[:control["completed_cases"]], control)
        pngs = sorted(screenshots.glob("*.png")) if screenshots.exists() else []
        expected_pngs = control["expected_capture_count"] if control else sum(CAPTURES_BY_CASE)
        if len(pngs) != expected_pngs: raise RuntimeError("Retained PNG census differs")
        for index, path in enumerate(pngs, 1):
            if not path.name.startswith(f"{index:03d}-window-3301.") or path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
                raise RuntimeError("Retained screenshot is not its declared native PNG")
        return output, checked, pngs, reference_artifacts(folder, output, control)

    try:
        if sys.platform != "linux" or not os.environ.get("DISPLAY"):
            raise RuntimeError("A genuine parent-owned Linux Xvfb display is required")
        if inputs["source_commit"] != PIN or inputs["suite"] != "static_box": raise RuntimeError("Wrong frozen input manifest")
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
            ("cairo-version", ["pkg-config", "--modversion", "cairo"])):
            output = command(argv, build / (name + ".log")); config[name] = "\n".join(output.splitlines()[1:]).strip()
        if config["wx-version"] != "3.2.4": raise RuntimeError("The actual wx configuration differs from the selected profile")
        includes = [ROOT / "src", ROOT / "src/slic3r", ROOT / "src/slic3r/Utils", ROOT / "src/libslic3r", SOURCE,
            ROOT / "src/libigl", ROOT / "src/libnest2d/include", ROOT / "src/miniz", ROOT / "src/glu-libtess/include",
            ROOT / "src/clipper2/Clipper2Lib/include", generated.parent]
        flags = ["-std=c++17", "-O0", "-g0", "-pthread", "-DNDEBUG", "-DwxUSE_UNICODE", "-D_UNICODE", "-DUNICODE",
            "-DWXINTL_NO_GETTEXT_MACRO", "-DSLIC3R_CURRENTLY_COMPILING_GUI_MODULE", "-DBOOST_LOG_DYN_LINK", "-DUSE_TBB", "-DTBB_USE_CAPTURED_EXCEPTION=0",
            "--param=ggc-min-expand=10", "--param=ggc-min-heapsize=16384", "-I/usr/include/eigen3",
            *["-I" + str(path) for path in includes], *shlex.split(config["wx-cxxflags"]), *shlex.split(config["gtk-cflags"]),
            *shlex.split(config["cairo-cflags"]), "-include", str(ROOT / "src/slic3r/pchheader.hpp")]
        libraries = [*shlex.split(config["wx-libs"]), *shlex.split(config["cairo-libs"]), "-lboost_log", "-lboost_thread", "-ltbb"]
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        result["compile_flags"], result["link_libraries"], result["dependency_configuration"] = flags, libraries, config
        result["linker_section_garbage_collection"] = False
        sources = [*UNITS, HERE / "test_static_box.cpp"]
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
        binary = build / "test_static_box"
        result["link"] = link(objects, binary, [*flags, *instrument], libraries)
        result["binary"], result["binary_sha256"] = str(binary), digest(binary)
        output = command(["ldd", binary], build / "runtime-libraries.log")
        if "not found" in output: raise RuntimeError("Missing genuine loaded library")
        loaded = {Path(item) for item in re.findall(r"(?:=>\s+)?(/[^\s]+)\s+\(0x", output)}
        if not loaded: raise RuntimeError("No loaded library identities")
        for path in sorted(loaded): dependency(path, "loaded_shared_library")
        _, captures, pngs, references = execute_fixture(binary, build, 0)
        result["cases_passed"], result["assertions_passed"], result["observed_assertions_by_case"] = len(CASES), sum(ASSERTIONS_BY_CASE), ASSERTIONS_BY_CASE
        result["positive_capture_observations"] = captures
        result["positive_reference_artifacts"] = references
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
            original = SOURCE / control["unit"]
            changed = folder / control["unit"]; changed.write_text(mutated_source(original.read_text(), control))
            obj = changed.with_suffix(".o")
            command([cxx,*flags,"-MD","-MF",obj.with_suffix(".d"),"-c",changed,"-o",obj], folder / "compile.log")
            if not (compiler_paths(obj.with_suffix(".d")) - {changed}).issubset(compiler_inputs):
                raise RuntimeError("Control introduced an unbound compiler dependency")
            binary = folder / "test_static_box"
            control_objects = [obj if source.name == control["unit"] else base_objects[source.name] for source in sources]
            linkage = link(control_objects, binary, flags, libraries)
            _, reason, pngs, references = execute_fixture(binary, folder, 1, control)
            if any(folder.rglob("*.gcno")) or any(folder.rglob("*.gcda")): raise RuntimeError("A semantic control unexpectedly produced native coverage")
            result["mutation_controls"].append({**control, "status": "rejected_by_exact_assertion", "exit_code": 1,
                "completed_cases_before_rejection": control["completed_cases"],
                "execution_profile": PROFILE, "source": str(changed), "source_sha256": digest(changed), "original_source_sha256": digest(original),
                "binary": str(binary), "binary_sha256": digest(binary), "run_log": str(folder / "run.log"), "run_log_sha256": digest(folder / "run.log"),
                "reason": reason, "link": linkage, "screenshots": {path.name: digest(path) for path in pngs},
                "reference_artifacts": references})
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
