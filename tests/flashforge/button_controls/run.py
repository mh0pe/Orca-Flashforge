#!/usr/bin/env python3
"""Run the complete original button-control TU on real wx/GTK under a supplied Xvfb display."""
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

from controls import CASES, VARIANTS, PROFILE_NAMES, profile_contract, mutated_source


def external_identity(path, role):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size, "role": role,
            "artifact_retained": False, "coverage_credit": False}


def check_framework_output(output):
    if re.search(r"WX_ASSERT:|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL|failed with error|Segmentation fault|AddressSanitizer|UndefinedBehaviorSanitizer|runtime error:", output):
        raise RuntimeError("Native framework failure is not an accepted semantic test result")


def completed_cases(output):
    return [line[5:] for line in output.splitlines() if line.startswith("CASE ")]


def check_profile_output(output, profile):
    selected = "true" if profile["name"] == "full" else "false"
    expected = (f"PROFILE button_controls selection={profile['name']} "
                f"selected_cases={len(profile['cases'])} full_fixture_selected={selected}")
    observed = [line for line in output.splitlines() if line.startswith("PROFILE button_controls ")]
    if observed != [expected]:
        raise RuntimeError("Native fixture did not declare the exact selected button profile")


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


def mutations(build, cxx, flags, libraries, env, profile):
    base = build / "mutants/base"
    base.mkdir(parents=True)
    fixture = base / "test_button_controls.o"
    helpers.execute([cxx, *flags, "-c", str(HERE / "test_button_controls.cpp"), "-o", str(fixture)],
                    base / "fixture.compile.log", env=env)
    icons = base / "icons.o"
    helpers.execute([cxx, *flags, "-c", str(HERE / "icons.cpp"), "-o", str(icons)],
                    base / "icons.compile.log", env=env)
    records = []
    original = (SOURCE / "FFButton.cpp").read_text()
    for variant in profile["variants"]:
        folder = build / "mutants" / variant["name"]
        folder.mkdir(parents=True)
        source = folder / variant["source"]
        source.write_text(mutated_source(original, variant))
        obj = folder / "FFButton.o"
        binary = folder / "test_button_controls"
        helpers.execute([cxx, *flags, "-c", str(source), "-o", str(obj)], folder / "compile.log", env=env)
        helpers.execute([cxx, *flags, str(obj), str(fixture), str(icons), *libraries, "-o", str(binary)], folder / "link.log", env=env)
        mutation_env = dict(env, BUTTON_CAPTURE_DIR=str(folder / "screenshots"))
        output = helpers.execute([str(binary)], folder / "run.log", env=mutation_env, timeout=50, expected_code=1)
        check_framework_output(output)
        check_profile_output(output, profile)
        failures = [line for line in output.splitlines() if line.startswith("FAIL button_controls:")]
        if len(failures) != 1 or not re.fullmatch(r"FAIL button_controls: [1-9][0-9]*: " + re.escape(variant["expected_assertion"]), failures[0]):
            raise RuntimeError("Mutation did not fail its specified assertion: " + variant["name"])
        if "PASS button_controls" in output or completed_cases(output) != profile["cases"][:variant["completed_cases"]]:
            raise RuntimeError("Mutation failed outside its intended scenario: " + variant["name"])
        records.append({"name": variant["name"], "classification": variant["classification"], "status": "rejected_by_exact_assertion",
                        "execution_profile": profile["name"],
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
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/button-controls-characterization")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--profile", choices=PROFILE_NAMES, default="linux-text-subset",
                        help="Default: ten Linux text/constructor/lifetime cases; full retains all twelve cases for a suitable verified backend")
    parser.add_argument("--skip-mutations", action="store_true", help="Development only; verification_complete remains false")
    args = parser.parse_args()
    profile = profile_contract(args.profile)
    build = args.build_dir.resolve()
    if build.exists() and any(build.iterdir()):
        raise RuntimeError("Build directory must be new or empty; refusing to overwrite evidence")
    build.mkdir(parents=True, exist_ok=True)
    result = {"schema_version": 2, "suite": "button_controls", "status": "failed", "source_commit": PIN,
        "platform": sys.platform, "coverage_mode": "gcov", "eligible_for_rebase": False,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "external_environment_dependencies": [],
        "mutation_checks_skipped": args.skip_mutations, "verification_complete": False,
        "execution_profile": profile["name"], "selected_profile_complete": False,
        "full_fixture_complete": False, "full_fixture_scenarios_executed": False,
        "verification_scope": "Only the explicitly selected execution profile; pending original obligations receive no credit",
        "original_scenario_names": list(CASES), "original_control_names": [item["name"] for item in VARIANTS],
        "planned_scenario_names": list(profile["cases"]),
        "planned_control_names": [item["name"] for item in profile["variants"]],
        "pending_scenarios": profile["pending_scenarios"], "pending_controls": profile["pending_controls"],
        "scope_notes": [
            "The complete original FFButton.cpp compiles from its original source path with the unchanged original FFButton.hpp, real wx/GTK headers and no include overlay or dead-section removal.",
            "The default Linux text subset executes the original first nine scenarios and final destruction scenario. FFButton text pixels, layout, native/soft enable, bound text events and queued commands are observed; FFPushButton constructor asset requests and lifetime are included.",
            "Both original icon visual scenarios and all thirty-three controls remain in source. The Linux profile leaves the last two icon scenarios and last four controls explicitly UNEXECUTED and uncredited because its native wxButton backend has no ordinary wxEVT_PAINT route.",
            "A passing selected profile does not complete the full fixture. Every original file, all forty-three inventoried bodies and all raw compiler branches remain in the measurement denominators; unused FFPushButton::OnPaint and FFButton::updateState remain uncovered.",
            "The sole external production collaborator is the original global create_scaled_bitmap signature. It records arguments and returns real opaque wxBitmap objects. Application icon loading and actual image assets are outside this boundary.",
            "Constructed marked wxMouseEvent, wxFocusEvent and wxEraseEvent objects dispatch through the actual bound handlers. Explicit propagation reaches a real parent. This does not establish physical pointer or keyboard hardware delivery.",
            "Screen captures use real wxScreenDC/wxMemoryDC under X11 with the reviewed Cairo target flush and dirty notification before reading externally changed display pixels. Text pixel expectations, metric lifetime and event-loop settling are unchanged.",
            "FFButton::updateState has no call site in the original source. It remains independently inventoried and uncovered; no private access change or invented call path is introduced.",
            "The invalid null-parent guard and failed graphics-context branch are not manufactured. All raw compiler branch alternatives including exception edges remain reported without exclusions.",
            "Two alternate behaviors are policy changes: suppressing queued releases while soft-disabled, and clearing icon-button press state on leave. The current source permits the former and retains the latter.",
            "Every applicable control is a separate uninstrumented complete-source variant with its original exact assertion and completed-scenario prefix. Original raw profiles remain unchanged; pending controls are never counted as rejected."],
        "source_findings": [
            "FFButton SetEnable only changes its custom visual enable flag. Native IsEnabled remains unchanged and synthetic release still queues wxEVT_BUTTON.",
            "FFButton posts wxEVT_BUTTON asynchronously for every dispatched left-up, even without a preceding press. Event object and id identify the original control.",
            "Text button leave clears both hover and press; icon button leave clears only hover, so press remains until release.",
            "FFButton layout setters assign minimum dimensions. Explicit-padding overload uses supplied pixel padding, unlike the default FromDIP padding.",
            "FFButton updateState is defined but never called in this original translation unit. No complete source-coverage claim follows from emitted line coverage."],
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
        fixture_name = str((HERE / "test_button_controls.cpp").relative_to(ROOT))
        if {item["path"] for item in syntax} != {fixture_name, str((HERE / "icons.cpp").relative_to(ROOT))} or any(item["source_sha256"] != digest(ROOT / item["path"]) for item in syntax):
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
        fixture_files = [path for path in HERE.rglob("*") if path.is_file() and path.suffix in (".cpp", ".hpp", ".py", ".md")]
        fixture_files += [inventory_path, HERE.parent / "commands/build_support.py", HERE.parent / "multicom/run.py"]
        result["test_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in sorted(fixture_files)}
        flags, libraries, env = configuration(args.deps_prefix.resolve() if args.deps_prefix else None)
        env["BUTTON_TEST_PROFILE"] = profile["name"]
        result["fixture_profile_environment"] = {"BUTTON_TEST_PROFILE": profile["name"]}
        env["BUTTON_CAPTURE_DIR"] = str(build / "screenshots")
        memory_flags = ["--param=ggc-min-expand=10", "--param=ggc-min-heapsize=16384"]
        flags += memory_flags
        result["compiler_memory_parameters"] = memory_flags
        env["GCOV_ERROR_FILE"] = str(build / "gcov-runtime-errors.log")
        env["GCOV_EXIT_AT_ERROR"] = "1"
        result["compiler"] = subprocess.check_output([args.cxx, "--version"], text=True).splitlines()[0]
        result["gcov_version"] = subprocess.check_output([args.gcov, "--version"], text=True).splitlines()[0]
        result["cairo_version"] = subprocess.check_output(["pkg-config", "--modversion", "cairo"], text=True).strip()
        cxx, gcov = Path(shutil.which(args.cxx)).resolve(), Path(shutil.which(args.gcov)).resolve()
        backend = Path(subprocess.check_output([args.cxx, "-print-prog-name=cc1plus"], text=True).strip()).resolve()
        libgcov = Path(subprocess.check_output([args.cxx, "-print-file-name=libgcov.a"], text=True).strip()).resolve()
        result["external_environment_dependencies"] += [external_identity(path, role) for path, role in (
            (cxx,"cxx_driver"),(gcov,"gcov_reader"),(backend,"compiler_backend"),(libgcov,"static_coverage_runtime"))]
        for command, role in (("Xvfb","display_server"),("xvfb-run","display_launcher"),("xauth","display_auth_tool"),
                              ("pkg-config","cairo_dependency_configuration")):
            path = shutil.which(command)
            if not path:
                raise RuntimeError("Required real display tool is missing: " + command)
            result["external_environment_dependencies"].append(external_identity(path,role))
        result["display_configuration"] = {"backend": "x11", "gdk_scale": "1", "gdk_dpi_scale": "1", "locale": "C.UTF-8",
            "native_display_probe": "NATIVE_ENV line in retained run.log", "authentication_cookie_files_captured": False,
            "screenshots": str(build / "screenshots"), "pixel_oracles": "unchanged opaque region equality and at least twelve near-color text pixels",
            "capture_cache_contract": "native Cairo target flush and dirty notification before genuine screen-to-memory Blit"}
        for pattern in ("*.gcno", "*.gcda", "*.gcov.json.gz", "gcov-runtime-errors.log"):
            for path in build.glob(pattern): path.unlink()
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        sources = [(path,True) for path in UNITS] + [(HERE / "test_button_controls.cpp",True),(HERE / "icons.cpp",False)]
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
        binary = build / "test_button_controls"
        command = [args.cxx,*flags,*instrument,*map(str,objects),*libraries,"-o",str(binary)]
        result["link_command"] = command
        helpers.execute(command,build / "link.log",env=env)
        result["external_environment_dependencies"] += runtime_libraries(binary,env,build)
        output = helpers.execute([str(binary)],build / "run.log",env=env,timeout=55)
        check_framework_output(output)
        check_profile_output(output, profile)
        if completed_cases(output) != profile["cases"]:
            raise RuntimeError("Missing or reordered native GUI scenarios")
        passes = re.findall(r"^PASS button_controls cases=([1-9][0-9]*) assertions=([1-9][0-9]*)$",output,re.MULTILINE)
        if len(passes) != 1 or int(passes[0][0]) != len(profile["cases"]) or "FAIL button_controls:" in output:
            raise RuntimeError("Missing complete native GUI result")
        result["cases_passed"],result["assertions_passed"] = map(int,passes[0])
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
        result["mutation_controls"] = [] if args.skip_mutations else mutations(build,args.cxx,flags,libraries,env,profile)
        for name,expected in profiles.items():
            if digest(build / name) != expected: raise RuntimeError("A mutation changed original profiles: " + name)
        for name,expected in {**result["original_dependencies_sha256"],**result["test_sha256"]}.items():
            if digest(ROOT / name) != expected: raise RuntimeError("An original source or fixture changed during the run: " + name)
        result["status"] = "passed"
        result["verification_complete"] = not args.skip_mutations
        result["selected_profile_complete"] = not args.skip_mutations
        result["full_fixture_scenarios_executed"] = profile["name"] == "full"
        result["full_fixture_complete"] = profile["name"] == "full" and not args.skip_mutations
    except (OSError,RuntimeError,subprocess.SubprocessError,KeyError,TypeError,ValueError) as error:
        result["error"] = str(error)
    result["artifact_sha256"] = {str(path.relative_to(build)):digest(path) for path in sorted(build.rglob("*"))
                                 if path.is_file() and path.name != "results.json"}
    (build / "results.json").write_text(json.dumps(result,indent=2) + "\n")
    brief = {name:result.get(name) for name in ("suite","status","execution_profile","selected_profile_complete",
             "full_fixture_complete","cases_passed","assertions_passed","verification_complete",
             "pending_scenarios","pending_controls","error")}
    brief["coverage"] = {path:{key:value for key,value in data.items() if key not in ("function_records","uncovered_branch_records","body_observations")}
                         for path,data in result.get("coverage",{}).items()}
    print(json.dumps(brief,indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
