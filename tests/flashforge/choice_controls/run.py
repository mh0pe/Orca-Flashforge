#!/usr/bin/env python3
"""Run the complete original choice-control translation units on real wx/GTK under a supplied Xvfb display."""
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

from controls import CASES, VARIANTS, execution_profile, mutated_source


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
    markers = [line for line in output.splitlines() if line.startswith("PROFILE ")]
    if markers != ["PROFILE choice_controls=" + profile["name"]]:
        raise RuntimeError("Missing, duplicate or different native test profile")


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
    fixture = base / "test_choice_controls.o"
    helpers.execute([cxx, *flags, "-c", str(HERE / "test_choice_controls.cpp"), "-o", str(fixture)],
                    base / "fixture.compile.log", env=env)
    icons = base / "assets.o"
    helpers.execute([cxx, *flags, "-c", str(HERE / "assets.cpp"), "-o", str(icons)],
                    base / "icons.compile.log", env=env)
    unchanged = {}
    for unit in UNITS:
        obj = base / (unit.stem + ".o")
        helpers.execute([cxx, *flags, "-c", str(unit), "-o", str(obj)],
                        base / (unit.stem + ".compile.log"), env=env)
        unchanged[unit.name] = obj
    records = []
    originals = {unit.name: unit.read_text() for unit in UNITS}
    for variant in profile["controls"]:
        folder = build / "mutants" / variant["name"]
        folder.mkdir(parents=True)
        source = folder / variant["source"]
        source.write_text(mutated_source(originals[variant["source"]], variant))
        obj = folder / (source.stem + ".o")
        binary = folder / "test_choice_controls"
        helpers.execute([cxx, *flags, "-c", str(source), "-o", str(obj)], folder / "compile.log", env=env)
        objects = [obj if unit.name == variant["source"] else unchanged[unit.name] for unit in UNITS]
        helpers.execute([cxx, *flags, *map(str, objects), str(fixture), str(icons), *libraries, "-o", str(binary)], folder / "link.log", env=env)
        mutation_env = dict(env, CHOICE_CAPTURE_DIR=str(folder / "screenshots"))
        output = helpers.execute([str(binary)], folder / "run.log", env=mutation_env, timeout=50, expected_code=1)
        check_framework_output(output)
        check_profile_output(output, profile)
        failures = [line for line in output.splitlines() if line.startswith("FAIL choice_controls:")]
        if len(failures) != 1 or not re.fullmatch(r"FAIL choice_controls: [1-9][0-9]*: " + re.escape(variant["expected_assertion"]), failures[0]):
            raise RuntimeError("Mutation did not fail its specified assertion: " + variant["name"])
        if "PASS choice_controls" in output or completed_cases(output) != profile["cases"][:variant["completed_cases"]]:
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
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/choice-controls-characterization")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--skip-mutations", action="store_true", help="Development only; verification_complete remains false")
    parser.add_argument("--profile", choices=("linux-native-bitmap-subset", "full"), default="linux-native-bitmap-subset",
                        help="The Linux default keeps native radio painting outstanding; full needs a validated native paint backend")
    args = parser.parse_args()
    profile = execution_profile(args.profile)
    build = args.build_dir.resolve()
    if build.exists() and any(build.iterdir()):
        raise RuntimeError("Build directory must be new or empty; refusing to overwrite evidence")
    build.mkdir(parents=True, exist_ok=True)
    result = {"schema_version": 2, "suite": "choice_controls", "status": "failed", "source_commit": PIN,
        "platform": sys.platform, "coverage_mode": "gcov", "eligible_for_rebase": False,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "external_environment_dependencies": [],
        "mutation_checks_skipped": args.skip_mutations, "verification_complete": False,
        "verification_scope": "selected_test_profile", "full_fixture_complete": False,
        "test_profile": {"name": profile["name"], "positive_cases": profile["cases"],
                         "control_names": [item["name"] for item in profile["controls"]]},
        "unexecuted_platform_scenarios": [{"name": name, "status": "UNEXECUTED", "coverage_credit": False,
            "reason": "Native GTK toggle buttons have no ordinary wxPaintEvent bridge; a supported paint backend is required"}
            for name in profile["pending_cases"]],
        "unexecuted_platform_controls": [{**item, "status": "UNEXECUTED", "coverage_credit": False}
            for item in profile["pending_controls"]],
        "scope_notes": [
            "The selected Linux native-bitmap subset runs the first eight original scenarios and native destruction, with nineteen exact controls. Three original RadioButton visual scenarios and eight controls remain unexecuted. Their original source bodies and all raw branches remain in the denominator without exclusions.",
            "Both complete original FFCheckBox.cpp and RadioBox.cpp compile at their unchanged original paths with genuine original headers and real wxGTK; no include overlay or dead-section removal.",
            "The Linux subset uses public native bitmap getters, native toggle values, actual bound toggle dispatch and parent-owned lifetime. RadioButton screen captures and mouse-paint scenarios remain in the separate full fixture and receive no execution credit here.",
            "Only the external ScalableBitmap constructor, GetBmpSize and msw_rescale definitions are supplied by the asset collaborator. Its genuine original class declaration and inline bitmap accessor remain in use. This grants no coverage of wxExtensions.cpp or the real image pipeline.",
            "The collaborator records asset requests and rescale calls, returns genuine wxBitmap objects and changes opaque colors and dimensions by an explicitly controlled asset generation.",
            "The Linux active-body inventory is independent of GCC counters. Inactive macOS and Windows definitions are retained separately as lexical source obligations with no platform-SDK parse or execution claim.",
            "Null-parent alternatives, RadioButton's invalid-enum default and all raw exception alternatives remain unforced and unexcluded.",
            "Constructed marked native events test bound-handler dispatch and parent propagation or consumption. They do not establish physical pointer or keyboard delivery.",
            "All positive and control screenshots, sources, binaries, objects and original counters remain hash-bound artifacts. Every control requires its exact assertion and completed scenario prefix."],
        "source_findings": [
            "FFCheckBox sets its background to white, updates normal/disabled/pressed/current bitmaps from its native value, and propagates toggle commands after refreshing.",
            "RadioBox has no bound toggle-refresh handler in the original source. Qualified native base-value changes and subsequent toggle commands leave its stored bitmap unchanged until an explicit custom update path.",
            "FFCheckBox and RadioBox rescale each stored asset and update current size; their constructor-assigned minimum sizes are retained.",
            "Source inspection shows RadioButton's paint handler selects normal or hover assets from native GetValue; its enter/leave handlers consume events. The native GTK togglebutton has no ordinary wxPaintEvent bridge into that handler.",
            "Source inspection shows RadioButton's paint handler does not branch on enabled state. Its four paint alternatives remain unexecuted in the Linux native-bitmap subset."],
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
        fixture_name = str((HERE / "test_choice_controls.cpp").relative_to(ROOT))
        if {item["path"] for item in syntax} != {fixture_name, str((HERE / "assets.cpp").relative_to(ROOT))} or any(item["source_sha256"] != digest(ROOT / item["path"]) for item in syntax):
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
        result["inactive_platform_obligations"] = inventory["inactive_platform_obligations"]
        result["unforced_paths"] = inventory["unforced_paths"]
        fixture_files = [path for path in HERE.rglob("*") if path.is_file() and path.suffix in (".cpp", ".hpp", ".py", ".md")]
        fixture_files += [inventory_path, HERE.parent / "commands/build_support.py", HERE.parent / "multicom/run.py"]
        result["test_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in sorted(fixture_files)}
        flags, libraries, env = configuration(args.deps_prefix.resolve() if args.deps_prefix else None)
        env["CHOICE_CONTROLS_PROFILE"] = profile["name"]
        env["CHOICE_CAPTURE_DIR"] = str(build / "screenshots")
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
            "screenshots": str(build / "screenshots"), "pixel_oracles": "Native bitmap values are inspected through public getters. RadioButton screen oracles are retained but unexecuted in the Linux native-bitmap subset."}
        for pattern in ("*.gcno", "*.gcda", "*.gcov.json.gz", "gcov-runtime-errors.log"):
            for path in build.glob(pattern): path.unlink()
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        sources = [(path,True) for path in UNITS] + [(HERE / "test_choice_controls.cpp",True),(HERE / "assets.cpp",False)]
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
        binary = build / "test_choice_controls"
        command = [args.cxx,*flags,*instrument,*map(str,objects),*libraries,"-o",str(binary)]
        result["link_command"] = command
        helpers.execute(command,build / "link.log",env=env)
        result["external_environment_dependencies"] += runtime_libraries(binary,env,build)
        output = helpers.execute([str(binary)],build / "run.log",env=env,timeout=55)
        check_framework_output(output)
        check_profile_output(output, profile)
        if completed_cases(output) != profile["cases"]:
            raise RuntimeError("Missing or reordered native GUI scenarios")
        passes = re.findall(r"^PASS choice_controls cases=([1-9][0-9]*) assertions=([1-9][0-9]*)$",output,re.MULTILINE)
        if len(passes) != 1 or int(passes[0][0]) != len(profile["cases"]) or "FAIL choice_controls:" in output:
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
        result["full_fixture_complete"] = result["verification_complete"] and profile["name"] == "full"
    except (OSError,RuntimeError,subprocess.SubprocessError,KeyError,TypeError,ValueError) as error:
        result["error"] = str(error)
    result["artifact_sha256"] = {str(path.relative_to(build)):digest(path) for path in sorted(build.rglob("*"))
                                 if path.is_file() and path.name != "results.json"}
    (build / "results.json").write_text(json.dumps(result,indent=2) + "\n")
    brief = {name:result.get(name) for name in ("suite","status","cases_passed","assertions_passed","verification_complete","verification_scope","full_fixture_complete","test_profile","error")}
    brief["coverage"] = {path:{key:value for key,value in data.items() if key not in ("function_records","uncovered_branch_records","body_observations")}
                         for path,data in result.get("coverage",{}).items()}
    print(json.dumps(brief,indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
