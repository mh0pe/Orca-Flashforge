#!/usr/bin/env python3
"""Run the complete original toggle-control TU on real wx/GTK under a supplied Xvfb display."""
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

from controls import CASES, VARIANTS, mutated_source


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


def mutations(build, cxx, flags, libraries, env):
    base = build / "mutants/base"
    base.mkdir(parents=True)
    fixture = base / "test_toggle_controls.o"
    helpers.execute([cxx, *flags, "-c", str(HERE / "test_toggle_controls.cpp"), "-o", str(fixture)],
                    base / "fixture.compile.log", env=env)
    records = []
    original = (SOURCE / "FFToggleButton.cpp").read_text()
    for variant in VARIANTS:
        folder = build / "mutants" / variant["name"]
        folder.mkdir(parents=True)
        source = folder / variant["source"]
        source.write_text(mutated_source(original, variant))
        obj = folder / "FFToggleButton.o"
        binary = folder / "test_toggle_controls"
        helpers.execute([cxx, *flags, "-c", str(source), "-o", str(obj)], folder / "compile.log", env=env)
        helpers.execute([cxx, *flags, str(obj), str(fixture), *libraries, "-o", str(binary)], folder / "link.log", env=env)
        output = helpers.execute([str(binary)], folder / "run.log", env=env, timeout=50, expected_code=1)
        check_framework_output(output)
        failures = [line for line in output.splitlines() if line.startswith("FAIL toggle_controls:")]
        if len(failures) != 1 or not re.fullmatch(r"FAIL toggle_controls: [1-9][0-9]*: " + re.escape(variant["expected_assertion"]), failures[0]):
            raise RuntimeError("Mutation did not fail its specified assertion: " + variant["name"])
        if "PASS toggle_controls" in output or completed_cases(output) != CASES[:variant["completed_cases"]]:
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
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/toggle-controls-characterization")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--skip-mutations", action="store_true", help="Development only; verification_complete remains false")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    if build.exists() and any(build.iterdir()):
        raise RuntimeError("Build directory must be new or empty; refusing to overwrite evidence")
    build.mkdir(parents=True, exist_ok=True)
    result = {"schema_version": 2, "suite": "toggle_controls", "status": "failed", "source_commit": PIN,
        "platform": sys.platform, "coverage_mode": "gcov", "eligible_for_rebase": False,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "external_environment_dependencies": [],
        "mutation_checks_skipped": args.skip_mutations, "verification_complete": False,
        "scope_notes": [
            "The complete original FFToggleButton.cpp compiles from its original source path with the unchanged original FFToggleButton.hpp, actual wx/GTK headers and no include overlay or dead-section removal.",
            "Both real native widget classes execute in a shown wxFrame. Public state, all ten bound mouse/toggle lambdas, propagated events, deferred setters and actual parent/child lifetime are asserted.",
            "No production collaborator is replaced. There is no target body copy in the positive build, private/protected access change, mock GUI or fabricated ownership state.",
            "Constructed real wxMouseEvent instances explicitly request propagation to the real parent to observe the original handler e.Skip. They do not establish physical pointer hardware delivery.",
            "The public qualified wxToggleButton base setter prepares native values before constructed command events. Opposite event payloads distinguish actual native state from payload state without modifying private target data.",
            "Public bitmap checks inspect two pixels and dimensions of opaque, real 13 by 9 wxBitmaps. Theme rendering pixels, hardware input, IME behavior and platform backends other than Linux wxGTK are outside this profile.",
            "Both false parent guards remain uncovered: constructing these native child controls with null parents is not a valid application state and is not manufactured for a coverage percentage.",
            "All raw compiler branches, including exception edges, remain reported without exclusions. No missing emission, inactive platform code or empty denominator receives invented coverage credit.",
            "The selected-press bitmap variant is a policy change: current source uses m_selectBitmap even after setSelectPressBitmap. Rejecting the alternative does not prove it defective.",
            "All mutation controls are separate uninstrumented whole-source variants, each requiring its exact assertion and completed-scenario prefix. Original raw profiles must remain unchanged."],
        "source_findings": [
            "The text constructor immediately refreshes its normal foreground color; the bitmap constructor leaves the normal bitmap invalid until a setter's stored value is activated by a later event or SetValue.",
            "All twelve custom color and bitmap setters only store a value. Their visible effects are deferred until the source invokes updateState.",
            "Both controls prioritize press over hover and clear both hover and press on leave. SetValue preserves those mouse flags.",
            "FFBitmapToggleButton selected press selects m_selectBitmap; m_selectPressBitmap is assigned by its setter but is not read by updateState.",
            "Both inline destructors are explicit source obligations. Coverage is credited only when the compiler emits and executes their original definitions."],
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
        fixture_name = str((HERE / "test_toggle_controls.cpp").relative_to(ROOT))
        if len(syntax) != 1 or syntax[0]["path"] != fixture_name or syntax[0]["source_sha256"] != digest(ROOT / fixture_name):
            raise RuntimeError("Fixture differs from the source-only syntax preflight")
        if syntax[0]["status"] != "syntax_parsed_only" or syntax[0]["native_execution"] is not False:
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
            "native_display_probe": "NATIVE_ENV line in retained run.log", "authentication_cookie_files_captured": False}
        for pattern in ("*.gcno", "*.gcda", "*.gcov.json.gz", "gcov-runtime-errors.log"):
            for path in build.glob(pattern): path.unlink()
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        sources = [(path,True) for path in UNITS] + [(HERE / "test_toggle_controls.cpp",True)]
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
        binary = build / "test_toggle_controls"
        command = [args.cxx,*flags,*instrument,*map(str,objects),*libraries,"-o",str(binary)]
        result["link_command"] = command
        helpers.execute(command,build / "link.log",env=env)
        result["external_environment_dependencies"] += runtime_libraries(binary,env,build)
        output = helpers.execute([str(binary)],build / "run.log",env=env,timeout=55)
        check_framework_output(output)
        if completed_cases(output) != CASES:
            raise RuntimeError("Missing or reordered native GUI scenarios")
        passes = re.findall(r"^PASS toggle_controls cases=([1-9][0-9]*) assertions=([1-9][0-9]*)$",output,re.MULTILINE)
        if len(passes) != 1 or int(passes[0][0]) != len(CASES) or "FAIL toggle_controls:" in output:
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
        result["mutation_controls"] = [] if args.skip_mutations else mutations(build,args.cxx,flags,libraries,env)
        for name,expected in profiles.items():
            if digest(build / name) != expected: raise RuntimeError("A mutation changed original profiles: " + name)
        for name,expected in {**result["original_dependencies_sha256"],**result["test_sha256"]}.items():
            if digest(ROOT / name) != expected: raise RuntimeError("An original source or fixture changed during the run: " + name)
        result["status"] = "passed"
        result["verification_complete"] = not args.skip_mutations
    except (OSError,RuntimeError,subprocess.SubprocessError,KeyError,TypeError,ValueError) as error:
        result["error"] = str(error)
    result["artifact_sha256"] = {str(path.relative_to(build)):digest(path) for path in sorted(build.rglob("*"))
                                 if path.is_file() and path.name != "results.json"}
    (build / "results.json").write_text(json.dumps(result,indent=2) + "\n")
    brief = {name:result.get(name) for name in ("suite","status","cases_passed","assertions_passed","verification_complete","error")}
    brief["coverage"] = {path:{key:value for key,value in data.items() if key not in ("function_records","uncovered_branch_records","body_observations")}
                         for path,data in result.get("coverage",{}).items()}
    print(json.dumps(brief,indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
