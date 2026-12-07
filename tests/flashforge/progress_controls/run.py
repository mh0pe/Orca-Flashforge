#!/usr/bin/env python3
"""Run the complete original progress-control translation units on real wx/GTK under a supplied Xvfb display."""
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
sys.dont_write_bytecode = True
from support import ROOT, HERE, SOURCE, PIN, UNITS, TARGETS, configuration, digest, helpers, collect_coverage

from controls import CASES, VARIANTS, PROFILES, select_controls, mutated_source


def external_identity(path, role):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size, "role": role,
            "artifact_retained": False, "coverage_credit": False}


def check_framework_output(output):
    if re.search(r"WX_ASSERT:|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL|failed with error|Segmentation fault|AddressSanitizer|UndefinedBehaviorSanitizer|runtime error:", output):
        raise RuntimeError("Native framework failure is not an accepted semantic test result")


def completed_cases(output):
    return [line[5:] for line in output.splitlines() if line.startswith("CASE ")]


def runtime_libraries(binary, env, build):
    output = helpers.execute(["ldd", str(binary)], build / "runtime-libraries.log", env=env)
    if "not found" in output:
        raise RuntimeError("Missing runtime shared library")
    files = set()
    for line in output.splitlines():
        match = re.search(r"(?:=>\s+)?(/[^\s]+)\s+\(0x", line)
        if match:
            files.add(Path(match.group(1)).resolve())
    if not files:
        raise RuntimeError("No runtime identity records")
    return [external_identity(path, "loaded_shared_library") for path in sorted(files)]


def mutations(build, cxx, flags, libraries, env, variants):
    base = build / "mutants/base"
    base.mkdir(parents=True)
    fixture = base / "test_progress_controls.o"
    helpers.execute([cxx, *flags, "-c", str(HERE / "test_progress_controls.cpp"), "-o", str(fixture)],
                    base / "fixture.compile.log", env=env)
    font = base / "font.o"
    helpers.execute([cxx, *flags, "-c", str(HERE / "font.cpp"), "-o", str(font)],
                    base / "font.compile.log", env=env)
    unchanged = {}
    for unit in UNITS:
        obj = base / (unit.stem + ".o")
        helpers.execute([cxx, *flags, "-c", str(unit), "-o", str(obj)],
                        base / (unit.stem + ".compile.log"), env=env)
        unchanged[unit.name] = obj
    records = []
    originals = {unit.name: unit.read_text() for unit in UNITS}
    for variant in variants:
        folder = build / "mutants" / variant["name"]
        folder.mkdir(parents=True)
        source = folder / variant["source"]
        source.write_text(mutated_source(originals[variant["source"]], variant))
        obj = folder / (source.stem + ".o")
        binary = folder / "test_progress_controls"
        helpers.execute([cxx, *flags, "-c", str(source), "-o", str(obj)], folder / "compile.log", env=env)
        objects = [obj if unit.name == variant["source"] else unchanged[unit.name] for unit in UNITS]
        helpers.execute([cxx, *flags, *map(str, objects), str(fixture), str(font), *libraries, "-o", str(binary)], folder / "link.log", env=env)
        mutation_env = dict(env, PROGRESS_CAPTURE_DIR=str(folder / "renders"))
        output = helpers.execute([str(binary)], folder / "run.log", env=mutation_env, timeout=50, expected_code=1)
        check_framework_output(output)
        failures = [line for line in output.splitlines() if line.startswith("FAIL progress_controls:")]
        if len(failures) != 1 or not re.fullmatch(r"FAIL progress_controls: [1-9][0-9]*: " + re.escape(variant["expected_assertion"]), failures[0]):
            raise RuntimeError("Mutation did not fail its specified assertion: " + variant["name"])
        if "PASS progress_controls" in output or completed_cases(output) != CASES[:variant["completed_cases"]]:
            raise RuntimeError("Mutation failed outside its intended scenario: " + variant["name"])
        records.append({"name": variant["name"], "classification": variant["classification"], "status": "rejected_by_exact_assertion",
                        "expected_assertion": variant["expected_assertion"], "completed_cases_before_rejection": variant["completed_cases"],
                        "reason": failures[0], "instrumented": False, "source": str(source), "source_sha256": digest(source),
                        "binary": str(binary), "binary_sha256": digest(binary), "run_log": str(folder / "run.log"),
                        "run_log_sha256": digest(folder / "run.log"),
                        "edit": {key: variant[key] for key in ("scope", "before", "after")}})
    forbidden = (".gcda", ".gcno", ".gcov.json.gz", ".profraw", ".profdata", ".coverage")
    if any(path.is_file() and path.name.endswith(forbidden) for path in (build / "mutants").rglob("*")):
        raise RuntimeError("Mutation profiles must not exist")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix", type=Path)
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/progress-controls-characterization")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--profile", choices=PROFILES, default="linux_gtk",
                        help="Default Linux GTK profile runs 12 cases and 30 controls; the pre-widget SetSize control stays explicitly UNEXECUTED. Full mode is unvalidated.")
    parser.add_argument("--skip-mutations", action="store_true", help="Development only; verification_complete remains false")
    args = parser.parse_args()
    selected_controls, pending_controls = select_controls(args.profile)
    build = args.build_dir.resolve()
    if build.exists() and any(build.iterdir()):
        raise RuntimeError("Build directory must be new or empty; refusing to overwrite evidence")
    build.mkdir(parents=True, exist_ok=True)
    result = {"schema_version": 2, "suite": "progress_controls", "status": "failed", "source_commit": PIN,
        "execution_profile": args.profile, "verification_scope": "selected_execution_profile_only", "full_fixture_complete": False,
        "positive_cases_expected": len(CASES), "original_control_definitions": len(VARIANTS),
        "selected_control_count": len(selected_controls), "pending_semantic_controls": pending_controls,
        "all_positive_cases_passed": False, "all_original_controls_executed": False,
        "platform": sys.platform, "coverage_mode": "gcov", "eligible_for_rebase": False,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "external_environment_dependencies": [],
        "mutation_checks_skipped": args.skip_mutations, "verification_complete": False,
        "scope_notes": [
            "The default Linux GTK profile retains all 12 positive cases and selects 30 of 31 original controls. The pre-widget SetSize control is explicitly UNEXECUTED and uncredited; no original source, body or raw branch denominator is removed.",
            "The full_unvalidated profile retains all 31 controls for future diagnosis, but the native precondition failure of the SetSize control is not an accepted semantic rejection.",
            "The complete original ProgressBar.cpp compiles at its unchanged original path with genuine original headers and real wxGTK; no include overlay or dead-section removal.",
            "The fixture observes public progress/range/disable/layout state, invokes original protected render(wxDC&) through normal derived access on genuine wxMemoryDC, and exercises the original native paint event and parent-owned lifetime.",
            "Only external Label::Head_12 static storage is supplied. It receives a valid native wxFont after application initialization. No Label method or font-selection behavior is replaced or credited.",
            "Memory-rendered PNGs and literal text reference rasters are retained. No X11 screen readback is used. Reference rasters establish the exact requested string, font, foreground and placement in the right gutter using genuine wxDC.",
            "All original source/profile edges remain included. Inactive Windows rendering and unsafe invalid-range/overflow inputs remain explicit unforced obligations.",
            "All exact control binaries are uninstrumented and must fail the specified assertion after the specified original scenario prefix."],
        "source_findings": [
            "wxWindowGTK::Create calls CreateBase before constructing m_widget. CreateBase invokes virtual SetMinSize(size), so the original final constructor radius is height/2.4; the earlier constructor height/2 assignment is overwritten. Actual post-construction state is logged before assertions.",
            "SetVerticalSpace accepts offsets strictly below half m_miniHeight, including bounded negative values; it adjusts radius and both vertical rendering margins.",
            "SetProgress clears custom disabled mode even when a negative input leaves the prior progress value unchanged. Values above max are capped lazily by doRender.",
            "Disable is a custom rendering mode and preserves the first disabled text until reenabled. It does not disable the native wxWindow.",
            "SetProgressForedColour sets background color and SetProgressBackgroundColour sets fill color in the original source.",
            "SetMinSize changes the stored m_miniHeight and native constraint without directly resizing. SetHeight changes native minimum height and current height while leaving m_miniHeight unchanged.",
            "Showing numbers reserves native width of 000% plus twenty pixels. Numeric and disabled text are placed ten pixels beyond the resulting bar, with distinct original fonts."],
        "environment_reconstruction": {"hermetic": False, "complete_sdk_preserved": False,
            "limits": ["Recorded compiler, coverage runtime, display tools and shared libraries remain external environment identities, not retained SDK payloads.",
                       "System headers omitted by -MMD, fonts, GTK theme and the complete operating system are not snapshotted. Reproduction needs compatible dependencies and a new verified run.",
                       "All target/dependency sources, fixture sources, executed binaries, objects, counters and raw compiler output remain mandatory retained artifacts."]}}
    try:
        if sys.platform != "linux" or not os.environ.get("DISPLAY"):
            raise RuntimeError("Run this Linux GUI profile inside the parent-owned real Xvfb display")
        subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
        if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT):
            raise RuntimeError("Untracked production source prevents a frozen-source claim")
        result["production_source_modified"] = False
        result["checkout_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        result["source_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in TARGETS}
        for path in TARGETS:
            if subprocess.check_output(["git", "show", PIN + ":" + str(path.relative_to(ROOT))], cwd=ROOT) != path.read_bytes():
                raise RuntimeError("Original target differs from the frozen commit: " + str(path))
        inventory_path = HERE / "source-obligations.json"
        inventory = json.loads(inventory_path.read_text())
        if inventory["source_commit"] != PIN or {item["path"] for item in inventory["files"]} != set(result["source_sha256"]):
            raise RuntimeError("Source inventory scope mismatch")
        if inventory["generator_sha256"] != digest(HERE / "inventory.py"):
            raise RuntimeError("Source inventory generator changed")
        syntax = inventory["fixture_syntax_preflight"]
        fixture_name = str((HERE / "test_progress_controls.cpp").relative_to(ROOT))
        if {item["path"] for item in syntax} != {fixture_name, str((HERE / "font.cpp").relative_to(ROOT))} or any(item["source_sha256"] != digest(ROOT / item["path"]) for item in syntax):
            raise RuntimeError("Fixture differs from the source-only syntax preflight")
        if any(item["status"] != "syntax_parsed_only" or item["native_execution"] is not False for item in syntax):
            raise RuntimeError("Fixture preflight has invalid evidence scope")
        for item in inventory["files"]:
            if not item["parse_valid"] or digest(ROOT / item["path"]) != item["source_sha256"]:
                raise RuntimeError("Original source inventory hash or parse mismatch")
        for name, expected in inventory["original_dependencies_sha256"].items():
            if digest(ROOT / name) != expected:
                raise RuntimeError("Original inventory dependency changed: " + name)
        result["source_obligations"] = {"path": str(inventory_path), "sha256": digest(inventory_path)}
        result["macro_generated_obligations"] = inventory["macro_generated_obligations"]
        result["inactive_platform_obligations"] = inventory["inactive_platform_obligations"]
        result["unforced_paths"] = inventory["unforced_paths"]
        result["unimplemented_declarations"] = inventory["unimplemented_declarations"]
        fixture_files = [path for path in HERE.rglob("*") if path.is_file() and path.suffix in (".cpp", ".hpp", ".py", ".md")]
        fixture_files += [inventory_path, HERE.parent / "commands/build_support.py", HERE.parent / "multicom/run.py"]
        result["test_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in sorted(fixture_files)}
        flags, libraries, env = configuration(args.deps_prefix.resolve() if args.deps_prefix else None)
        env["PROGRESS_CAPTURE_DIR"] = str(build / "renders")
        memory_flags = ["--param=ggc-min-expand=10", "--param=ggc-min-heapsize=16384"]
        flags += memory_flags
        result["compiler_memory_parameters"] = memory_flags
        env["GCOV_ERROR_FILE"] = str(build / "gcov-runtime-errors.log")
        env["GCOV_EXIT_AT_ERROR"] = "1"
        result["compiler"] = subprocess.check_output([args.cxx, "--version"], text=True).splitlines()[0]
        result["gcov_version"] = subprocess.check_output([args.gcov, "--version"], text=True).splitlines()[0]
        cxx, gcov = Path(shutil.which(args.cxx)).resolve(), Path(shutil.which(args.gcov)).resolve()
        backend = Path(subprocess.check_output([args.cxx, "-print-prog-name=cc1plus"], text=True).strip()).resolve()
        libgcov = Path(subprocess.check_output([args.cxx, "-print-file-name=libgcov.a"], text=True).strip()).resolve()
        result["external_environment_dependencies"] += [external_identity(path, role) for path, role in (
            (cxx,"cxx_driver"),(gcov,"gcov_reader"),(backend,"compiler_backend"),(libgcov,"static_coverage_runtime"))]
        for command, role in (("Xvfb","display_server"),("xvfb-run","display_launcher"),("xauth","display_auth_tool")):
            path = shutil.which(command)
            if not path:
                raise RuntimeError("Required real display tool is missing: " + command)
            result["external_environment_dependencies"].append(external_identity(path,role))
        result["display_configuration"] = {"backend": "x11", "gdk_scale": "1", "gdk_dpi_scale": "1", "locale": "C.UTF-8",
            "native_display_probe": "NATIVE_ENV line in retained run.log", "authentication_cookie_files_captured": False,
            "memory_render_artifacts": str(build / "renders"), "pixel_oracles": "real original wxMemoryDC renderer and literal native text reference rasters; no screen capture"}
        for pattern in ("*.gcno", "*.gcda", "*.gcov.json.gz", "gcov-runtime-errors.log"):
            for path in build.glob(pattern): path.unlink()
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        sources = [(path,True) for path in UNITS] + [(HERE / "test_progress_controls.cpp",True),(HERE / "font.cpp",False)]
        objects = []
        result["compilation_units"] = []
        for source, measured in sources:
            obj = build / (source.stem + ".o")
            command = [args.cxx,*flags,*(instrument if measured else []),"-MMD","-MF",str(obj.with_suffix(".d")),"-c",str(source),"-o",str(obj)]
            helpers.execute(command,build / (source.stem + ".compile.log"),env=env)
            objects.append(obj)
            result["compilation_units"].append({"source": str(source), "instrumented": measured, "command": command})
        original, external = set(), set()
        for depfile in build.glob("*.d"):
            for token in shlex.split(depfile.read_text().replace("\\\n"," ").partition(":")[2]):
                path = Path(token).resolve()
                if path.is_relative_to(ROOT / "src"): original.add(path)
                elif not path.is_relative_to(HERE): external.add(path)
        required = set(TARGETS)
        if not required.issubset(original):
            raise RuntimeError("Actual original GUI dependency headers are missing from compiler records")
        result["original_dependencies_sha256"] = {str(path.relative_to(ROOT)):digest(path) for path in sorted(original)}
        result["external_environment_dependencies"] += [external_identity(path,"third_party_compile_dependency") for path in sorted(external)]
        for path in sorted(original):
            destination = build / "source" / path.relative_to(ROOT)
            destination.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(path,destination)
        for path in fixture_files:
            destination = build / "fixture" / path.relative_to(ROOT)
            destination.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(path,destination)
        binary = build / "test_progress_controls"
        command = [args.cxx,*flags,*instrument,*map(str,objects),*libraries,"-o",str(binary)]
        result["link_command"] = command
        helpers.execute(command,build / "link.log",env=env)
        result["external_environment_dependencies"] += runtime_libraries(binary,env,build)
        output = helpers.execute([str(binary)],build / "run.log",env=env,timeout=55)
        check_framework_output(output)
        if completed_cases(output) != CASES:
            raise RuntimeError("Missing or reordered native GUI scenarios")
        passes = re.findall(r"^PASS progress_controls cases=([1-9][0-9]*) assertions=([1-9][0-9]*)$",output,re.MULTILINE)
        if len(passes) != 1 or int(passes[0][0]) != len(CASES) or "FAIL progress_controls:" in output:
            raise RuntimeError("Missing complete native GUI result")
        result["cases_passed"],result["assertions_passed"] = map(int,passes[0])
        result["all_positive_cases_passed"] = True
        result["binary"],result["binary_sha256"] = str(binary),digest(binary)
        if (build / "gcov-runtime-errors.log").exists() and (build / "gcov-runtime-errors.log").stat().st_size:
            raise RuntimeError("GCC profiling reported an error")
        for (source,measured),obj in zip(sources,objects):
            if measured:
                helpers.execute([args.gcov,"--json-format","--branch-probabilities","--branch-counts",str(obj)],
                                build / (source.stem + ".gcov.log"),env=env,cwd=build)
        result["coverage"] = collect_coverage(build,inventory)
        profiles = {path.name:digest(path) for pattern in ("*.gcno","*.gcda","*.gcov.json.gz") for path in sorted(build.glob(pattern))}
        result["raw_coverage_artifacts_sha256"] = profiles
        result["mutation_controls"] = [] if args.skip_mutations else mutations(build,args.cxx,flags,libraries,env,selected_controls)
        for name,expected in profiles.items():
            if digest(build / name) != expected: raise RuntimeError("A mutation changed original profiles: " + name)
        for name,expected in {**result["original_dependencies_sha256"],**result["test_sha256"]}.items():
            if digest(ROOT / name) != expected: raise RuntimeError("An original source or fixture changed during the run: " + name)
        result["status"] = "passed"
        result["verification_complete"] = not args.skip_mutations
        result["all_original_controls_executed"] = not args.skip_mutations and not pending_controls
        result["full_fixture_complete"] = result["all_positive_cases_passed"] and result["all_original_controls_executed"]
    except (OSError,RuntimeError,subprocess.SubprocessError,KeyError,TypeError,ValueError) as error:
        result["error"] = str(error)
    result["artifact_sha256"] = {str(path.relative_to(build)):digest(path) for path in sorted(build.rglob("*"))
                                 if path.is_file() and path.name != "results.json"}
    (build / "results.json").write_text(json.dumps(result,indent=2) + "\n")
    brief = {name:result.get(name) for name in ("suite","status","execution_profile","verification_scope","full_fixture_complete",
        "positive_cases_expected","original_control_definitions","selected_control_count","pending_semantic_controls",
        "cases_passed","assertions_passed","verification_complete","error")}
    brief["coverage"] = {path:{key:value for key,value in data.items() if key not in ("function_records","uncovered_branch_records","body_observations")}
                         for path,data in result.get("coverage",{}).items()}
    print(json.dumps(brief,indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
