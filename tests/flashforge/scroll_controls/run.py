#!/usr/bin/env python3
"""Execute original scroll/base controls with genuine wxGTK, Xvfb and native timers."""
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
from support import (ROOT, HERE, SOURCE, PIN, UNITS, TARGETS, configuration, digest,
                     repository_name, collect_coverage, strict_raw_counts, execute, EXECUTIONS)
from controls import CASES, ASSERTIONS_BY_CASE, PROFILE, PROFILE_LINE, VARIANTS, mutated_source


def external_identity(path, role):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size,
            "role": role, "artifact_retained": False, "coverage_credit": False}


def clean_output(output):
    if re.search(r"HARNESS scroll_controls:|WX_ASSERT:|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL|failed with error|Segmentation fault|core dumped|(?:^|\n)Aborted\b|terminate called|PROCESS_INTERRUPTED|AddressSanitizer|UndefinedBehaviorSanitizer|runtime error:", output):
        raise RuntimeError("Framework, environment or process failure cannot count as a semantic rejection")


def completed_cases(output):
    return [line[5:] for line in output.splitlines() if line.startswith("CASE ")]


def check_common_output(output, expected_cases):
    clean_output(output)
    if [line for line in output.splitlines() if line.startswith("PROFILE ")] != [PROFILE_LINE]:
        raise RuntimeError("Wrong or missing native timer profile")
    if completed_cases(output) != expected_cases:
        raise RuntimeError("Native scenario order or prefix differs")
    actual = re.findall(r"^CASE_ASSERTIONS ([A-Za-z0-9_]+) ([1-9][0-9]*)$", output, re.MULTILINE)
    expected = list(zip(expected_cases, map(str, ASSERTIONS_BY_CASE[:len(expected_cases)])))
    if actual != expected:
        raise RuntimeError("Observed per-case assertion census differs")


def runtime_libraries(binary, env, build):
    output = execute(["ldd", str(binary)], build / "runtime-libraries.log", env=env)
    if "not found" in output:
        raise RuntimeError("Missing real shared library")
    paths = set()
    for line in output.splitlines():
        match = re.search(r"(?:=>\s+)?(/[^\s]+)\s+\(0x", line)
        if match:
            paths.add(Path(match.group(1)).resolve())
    if not paths:
        raise RuntimeError("No runtime library identities")
    return [external_identity(path, "loaded_shared_library") for path in sorted(paths)]


def mutations(build, cxx, flags, libraries, env):
    base = build / "mutants/base"
    base.mkdir(parents=True)
    objects = []
    for source in (SOURCE / "FFButton.cpp", HERE / "test_scroll_controls.cpp", HERE / "icons.cpp"):
        obj = base / (source.stem + ".o")
        execute([cxx, *flags, "-c", str(source), "-o", str(obj)], base / (source.stem + ".compile.log"), env=env)
        objects.append(obj)
    original = (SOURCE / "FFScrollButton.cpp").read_text()
    results = []
    for variant in VARIANTS:
        folder = build / "mutants" / variant["name"]
        folder.mkdir(parents=True)
        source, obj, binary = folder / "FFScrollButton.cpp", folder / "FFScrollButton.o", folder / "test_scroll_controls"
        source.write_text(mutated_source(original, variant))
        execute([cxx, *flags, "-c", str(source), "-o", str(obj)], folder / "compile.log", env=env)
        execute([cxx, *flags, str(obj), *map(str, objects), *libraries, "-o", str(binary)], folder / "link.log", env=env)
        control_env = dict(env, BUTTON_CAPTURE_DIR=str(folder / "screenshots"))
        output = execute([str(binary)], folder / "run.log", env=control_env, timeout=90, expected_code=1)
        check_common_output(output, CASES[:variant["completed_cases"]])
        failures = [line for line in output.splitlines() if line.startswith("FAIL scroll_controls:")]
        if len(failures) != 1 or not re.fullmatch(r"FAIL scroll_controls: [1-9][0-9]*: " + re.escape(variant["expected_assertion"]), failures[0]):
            raise RuntimeError("Control failed outside its designated exact assertion: " + variant["name"])
        if "PASS scroll_controls" in output:
            raise RuntimeError("Rejected control contains a pass")
        results.append({"name": variant["name"], "classification": variant["classification"],
                        "status": "rejected_by_exact_assertion", "execution_profile": PROFILE, "exit_code": 1,
                        "expected_assertion": variant["expected_assertion"], "completed_cases_before_rejection": variant["completed_cases"],
                        "reason": failures[0], "instrumented": False, "source": str(source), "source_sha256": digest(source),
                        "binary": str(binary), "binary_sha256": digest(binary), "run_log": str(folder / "run.log"),
                        "run_log_sha256": digest(folder / "run.log"),
                        "edit": {key: variant[key] for key in ("scope", "before", "after")}})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build/flashforge-scroll-controls")
    parser.add_argument("--deps-prefix", type=Path)
    parser.add_argument("--cxx", default="g++")
    parser.add_argument("--gcov", default="gcov")
    parser.add_argument("--skip-mutations", action="store_true")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    if build.exists():
        raise RuntimeError("A fresh, absent output directory is required; preserve prior evidence")
    build.mkdir(parents=True)
    result = {
        "schema_version": 2, "suite": "scroll_controls", "status": "failed", "source_commit": PIN,
        "platform": sys.platform, "coverage_mode": "gcov", "eligible_for_rebase": False,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "external_environment_dependencies": [],
        "mutation_checks_skipped": args.skip_mutations, "verification_complete": False,
        "execution_profile": PROFILE, "selected_profile_complete": False, "full_source_state_coverage_complete": False,
        "planned_scenario_names": CASES, "planned_assertions_by_case": ASSERTIONS_BY_CASE,
        "pixel_oracle": {"version": "padded-native-font-reference-v2", "exact_rgb_comparison": True,
            "reference_padding": 32, "reference_labels": ["original", "short", "doubled"],
            "planned_target_captures": 28, "planned_reference_captures": 3, "planned_total_captures": 31},
        "planned_control_names": [item["name"] for item in VARIANTS],
        "constructor_state_before_public_SetLabel": {"status": "UNEXECUTED", "coverage_credit": False,
            "excluded_from_source_or_branch_denominator": False, "reason": "Original m_should_scroll is not initialized until CheckIfScrollNeeded; the fixture immediately calls public SetLabel before pumping."},
        "unforced_paths": ["null timer alternative in destruction", "failed graphics-context allocation", "null-parent base constructor"],
        "required_platforms_missing": ["windows", "macos"],
        "scope_notes": [
            "Complete unchanged FFScrollButton.cpp and FFButton.cpp compile against genuine wxGTK/Cairo and repository headers. All 51 active explicit scroll/base bodies remain in the inventory.",
            "The native timer is observed through actual wxTimerEvent deliveries. An observer stops its real timer at the selected delivery count and calls Skip so the unchanged target receives the delivered event. No target field, synthetic timer event or direct paint call is used.",
            "Requested deliveries, actual delivered count and witnessed native paints are separate observations. Stable screenshots require the observed timer stopped and no additional deliveries before or after capture.",
            "Text-width admission uses genuine native font metrics and an even measured width to reach the exact strict wrap equality. The next-tick image distinguishes '<' from '<=' despite periodic image equality at the boundary.",
            "Each exact original, short and doubled label is independently captured on a genuine wxWindow font-reference surface with native wxPaintDC and a fixed 32-pixel padded origin. Logical width is not treated as an ink boundary. Every target RGB pixel is compared exactly against retained native ink translated to the declared offsets and 20-pixel gaps. Native reference ink must fit inside blank guards and keep the two copies disjoint. All PNGs, reference identities and oracle parameters are retained. Font-color states use the unchanged near-color threshold from the button fixture.",
            "The original button asset-link boundary is copied byte-for-byte; it returns genuine wxBitmap objects if used. The scrolling fixture constructs no FFPushButton, and requires zero asset-boundary calls.",
            "Constructed mouse events exercise actual bound base handlers and explicit parent propagation, not physical input devices.",
            "All original and control sources, binaries, objects, notes, counters and raw GCC JSON remain mandatory artifacts. No negative counts or exception alternatives are excluded.",
        ],
        "environment_reconstruction": {"hermetic": False, "complete_sdk_preserved": False,
            "limits": ["Compiler, display, Cairo and SDK/library records identify external runtime files without retaining a complete SDK.",
                       "System headers omitted by -MMD, fonts, GTK theme and operating-system bytes are not snapshotted; source-only preparation does not prove native compilation or runtime behavior."]},
    }
    try:
        if sys.platform != "linux" or not os.environ.get("DISPLAY"):
            raise RuntimeError("Run inside the parent-owned real Linux Xvfb display")
        if HERE != ROOT / "tests/flashforge/scroll_controls":
            raise RuntimeError("The prepared fixture must be installed at its declared repository path before native execution")
        subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
        if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT):
            raise RuntimeError("Untracked production source prevents frozen-source admission")
        result["production_source_modified"] = False
        result["checkout_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        result["source_sha256"] = {repository_name(path): digest(path) for path in TARGETS}
        for path in TARGETS:
            if subprocess.check_output(["git", "show", PIN + ":" + repository_name(path)], cwd=ROOT) != path.read_bytes():
                raise RuntimeError("Original source differs from frozen Git: " + str(path))
        inventory_path = HERE / "source-obligations.json"
        inventory = json.loads(inventory_path.read_text())
        if inventory["source_commit"] != PIN or {item["path"] for item in inventory["files"]} != set(result["source_sha256"]):
            raise RuntimeError("Source inventory scope differs")
        if inventory["generator_sha256"] != digest(HERE / "inventory.py"):
            raise RuntimeError("Source inventory generator changed")
        expected_fixtures = {repository_name(HERE / name) for name in ("test_scroll_controls.cpp", "icons.cpp")}
        if {item["path"] for item in inventory["fixture_syntax_preflight"]} != expected_fixtures:
            raise RuntimeError("Source-only fixture parse census differs")
        for item in inventory["fixture_syntax_preflight"]:
            if item["status"] != "syntax_parsed_only" or item["native_execution"] is not False or digest(ROOT / item["path"]) != item["source_sha256"]:
                raise RuntimeError("Fixture differs from its source-only preflight")
        for item in inventory["files"]:
            if item["parse_valid"] is not True or digest(ROOT / item["path"]) != item["source_sha256"]:
                raise RuntimeError("Original inventoried source changed")
        for name, expected in inventory["original_dependencies_sha256"].items():
            if digest(ROOT / name) != expected:
                raise RuntimeError("Original inventory dependency changed")
        result["source_obligations"] = {"path": str(inventory_path), "sha256": digest(inventory_path)}
        fixtures = [path for path in HERE.iterdir() if path.is_file() and path.suffix in (".cpp", ".hpp", ".py", ".md")]
        fixtures += [inventory_path, ROOT / "tests/flashforge/commands/build_support.py", ROOT / "tests/flashforge/multicom/run.py"]
        result["test_sha256"] = {repository_name(path): digest(path) for path in sorted(fixtures)}
        flags, libraries, env = configuration(args.deps_prefix.resolve() if args.deps_prefix else None)
        env.update(SCROLL_TEST_PROFILE=PROFILE, BUTTON_CAPTURE_DIR=str(build / "screenshots"),
                   GCOV_ERROR_FILE=str(build / "gcov-runtime-errors.log"), GCOV_EXIT_AT_ERROR="1")
        result["fixture_profile_environment"] = {"SCROLL_TEST_PROFILE": PROFILE}
        flags += ["--param=ggc-min-expand=10", "--param=ggc-min-heapsize=16384"]
        result["compiler_memory_parameters"] = flags[-2:]
        result["compiler"] = subprocess.check_output([args.cxx, "--version"], text=True).splitlines()[0]
        result["gcov_version"] = subprocess.check_output([args.gcov, "--version"], text=True).splitlines()[0]
        result["cairo_version"] = subprocess.check_output(["pkg-config", "--modversion", "cairo"], text=True).strip()
        cxx, gcov = Path(shutil.which(args.cxx)).resolve(), Path(shutil.which(args.gcov)).resolve()
        backend = Path(subprocess.check_output([args.cxx, "-print-prog-name=cc1plus"], text=True).strip()).resolve()
        coverage_runtime = Path(subprocess.check_output([args.cxx, "-print-file-name=libgcov.a"], text=True).strip()).resolve()
        result["external_environment_dependencies"] += [external_identity(path, role) for path, role in
            ((cxx,"cxx_driver"),(gcov,"gcov_reader"),(backend,"compiler_backend"),(coverage_runtime,"static_coverage_runtime"))]
        for command, role in (("Xvfb","display_server"),("xvfb-run","display_launcher"),("xauth","display_auth_tool"),("pkg-config","cairo_dependency_configuration")):
            path = shutil.which(command)
            if path is None:
                raise RuntimeError("Missing real runtime tool: " + command)
            result["external_environment_dependencies"].append(external_identity(path, role))
        result["display_configuration"] = {"backend": "x11", "gdk_scale": "1", "gdk_dpi_scale": "1", "locale": "C.UTF-8",
            "capture_cache_contract": "native Cairo target flush then dirty notification before genuine screen-to-memory Blit",
            "authentication_cookie_files_captured": False, "screenshots": str(build / "screenshots")}
        instrument = ["--coverage", "-fprofile-abs-path", "-fprofile-update=atomic"]
        sources = [(path,True) for path in UNITS] + [(HERE / "test_scroll_controls.cpp",True),(HERE / "icons.cpp",False)]
        objects = []
        result["compilation_units"] = []
        for source, measured in sources:
            obj = build / (source.stem + ".o")
            command = [args.cxx,*flags,*(instrument if measured else []),"-MMD","-MF",str(obj.with_suffix(".d")),"-c",str(source),"-o",str(obj)]
            execute(command, build / (source.stem + ".compile.log"), env=env)
            objects.append(obj)
            result["compilation_units"].append({"source": str(source), "instrumented": measured, "command": command})
        original, external = set(), set()
        for path in build.glob("*.d"):
            for token in shlex.split(path.read_text().replace("\\\n", " ").partition(":")[2]):
                dependency = Path(token).resolve()
                if dependency.is_relative_to(ROOT / "src"):
                    original.add(dependency)
                elif not dependency.is_relative_to(HERE):
                    external.add(dependency)
        if not set(TARGETS).issubset(original):
            raise RuntimeError("Actual compiler dependency records omit original targets")
        result["original_dependencies_sha256"] = {repository_name(path): digest(path) for path in sorted(original)}
        result["external_environment_dependencies"] += [external_identity(path,"third_party_compile_dependency") for path in sorted(external)]
        for paths, prefix in ((sorted(original),"source"),(fixtures,"fixture")):
            for path in paths:
                destination = build / prefix / repository_name(path)
                destination.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(path,destination)
        binary = build / "test_scroll_controls"
        command = [args.cxx,*flags,*instrument,*map(str,objects),*libraries,"-o",str(binary)]
        result["link_command"] = command
        execute(command, build / "link.log", env=env)
        result["external_environment_dependencies"] += runtime_libraries(binary, env, build)
        result["binary"], result["binary_sha256"] = str(binary), digest(binary)
        output = execute([str(binary)], build / "run.log", env=env, timeout=90)
        check_common_output(output, CASES)
        expected_pass = f"PASS scroll_controls cases={len(CASES)} assertions={sum(ASSERTIONS_BY_CASE)}"
        if [line for line in output.splitlines() if line.startswith("PASS ")] != [expected_pass] or "FAIL scroll_controls:" in output:
            raise RuntimeError("Native positive result is incomplete")
        result["cases_passed"], result["assertions_passed"] = len(CASES), sum(ASSERTIONS_BY_CASE)
        result["observed_assertions_by_case"] = ASSERTIONS_BY_CASE
        if (build / "gcov-runtime-errors.log").exists() and (build / "gcov-runtime-errors.log").stat().st_size:
            raise RuntimeError("Native GCC profiling reported an error")
        for (source, measured), obj in zip(sources, objects):
            if measured:
                execute([args.gcov,"--json-format","--branch-probabilities","--branch-counts",str(obj)],
                        build / (source.stem + ".gcov.log"), env=env, cwd=build)
        # Raw output is already retained before validity or aggregation checks.
        profiles = {path.name:digest(path) for pattern in ("*.gcno","*.gcda","*.gcov.json.gz") for path in sorted(build.glob(pattern))}
        result["raw_coverage_artifacts_sha256"] = profiles
        result["raw_counter_validation"] = strict_raw_counts(build)
        result["coverage"] = collect_coverage(build, inventory)
        result["mutation_controls"] = [] if args.skip_mutations else mutations(build, args.cxx, flags, libraries, env)
        for name, expected in profiles.items():
            if digest(build / name) != expected:
                raise RuntimeError("A semantic control changed original raw profiles")
        for name, expected in {**result["original_dependencies_sha256"], **result["test_sha256"]}.items():
            if digest(ROOT / name) != expected:
                raise RuntimeError("An original dependency or fixture changed during native execution")
        result["status"] = "passed"
        result["verification_complete"] = not args.skip_mutations
        result["selected_profile_complete"] = not args.skip_mutations
    except BaseException as error:
        result["error"] = str(error)
        result["error_type"] = type(error).__name__
    result["processes"] = EXECUTIONS
    result["artifact_sha256"] = {str(path.relative_to(build)):digest(path) for path in sorted(build.rglob("*"))
                                 if path.is_file() and path.name != "results.json"}
    (build / "results.json").write_text(json.dumps(result,indent=2) + "\n")
    print(json.dumps({name:result.get(name) for name in ("suite","status","execution_profile","cases_passed","assertions_passed","verification_complete","selected_profile_complete","error")},indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
