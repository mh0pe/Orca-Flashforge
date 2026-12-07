#!/usr/bin/env python3
"""Prepare one original-TU constructor observation, outside accepted coverage suites.

This runner is intentionally uninstrumented. A diagnosed assertion, a signal,
an unexpected successful constructor and a build failure are distinct results.
None gives positive test, mutation, source-coverage or rebase credit.
"""
from __future__ import annotations
import argparse
import importlib.util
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
HEADER_SHA256 = "45bcb9fba6aa95bc764bddea6738ba05cd5823b11e8f88401a15b7b88baa276b"
UNIT_NAMES = ["src/slic3r/GUI/FlashForge/FFTextCtrl.cpp", *[
    "src/slic3r/GUI/Widgets/" + name + ".cpp"
    for name in ("Label", "StaticBox", "StateHandler", "StateColor")]]
PROFILE_SUFFIXES = (".gcno", ".gcda", ".gcov.json.gz", ".profraw", ".profdata")


def load_helpers():
    path = ROOT / "tests/flashforge/ffutils/support.py"
    spec = importlib.util.spec_from_file_location("constructor_execution_support", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if module.ROOT != ROOT:
        raise RuntimeError("The genuine execution helper identifies another repository")
    return module


def assertion_admissions_valid(output, mode):
    expected = ["after_app_init"] + (["before_fftextctrl_construct"] if mode == "fftextctrl" else [])
    rows = [line for line in output.splitlines() if line.startswith("ASSERTION_HANDLER_ADMITTED")]
    pattern = re.compile(r"ASSERTION_HANDLER_ADMITTED mode=" + re.escape(mode) +
        r" checkpoint=(after_app_init|before_fftextctrl_construct) wx_debug_level=([1-9][0-9]*) exact_handler=1")
    matches = [pattern.fullmatch(line) for line in rows]
    if (len(rows) != len(expected) or not all(matches)
            or [item.group(1) for item in matches] != expected
            or len({item.group(2) for item in matches}) != 1):
        return False
    ordered = ["STAGE mode=" + mode + " name=assertion_admission_after_app_init", rows[0],
               "STAGE mode=" + mode + " name=original_font_initialization",
               "STAGE mode=" + mode + " name=hidden_parent_ready"]
    if mode == "fftextctrl":
        ordered += ["STAGE mode=fftextctrl name=fftextctrl_construct", rows[1]]
    positions = [output.find(value + "\n") for value in ordered]
    return all(output.count(value + "\n") == 1 for value in ordered) and min(positions) >= 0 and positions == sorted(positions)


def classify_target(output, receipt):
    if receipt["timed_out"] or receipt.get("interrupted"):
        return "incomplete_target_process"
    marker = "STAGE mode=fftextctrl name=fftextctrl_construct\n"
    if re.search(r"DIAGNOSTIC_ERROR|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL", output):
        return "target_failure_does_not_match_the_predicted_assertion"
    expected = re.compile(r"^WX_ASSERT mode=fftextctrl stage=fftextctrl_construct file=.*[/\\]gtk[/\\]window\.cpp "
        r"line=[1-9][0-9]* function=[^\n]*AddChildGTK[^\n]* condition=m_wxwindow "
        r"message=Cannot add a child to a window without a client area$", re.M)
    assertions = [line for line in output.splitlines() if line.startswith("WX_ASSERT ")]
    admitted = assertion_admissions_valid(output, "fftextctrl")
    admission_end = output.find("ASSERTION_HANDLER_ADMITTED mode=fftextctrl checkpoint=before_fftextctrl_construct")
    if (receipt["returncode"] == 86 and marker in output and len(assertions) == 1
            and admitted and expected.fullmatch(assertions[0]) and admission_end < output.index(assertions[0])
            and "TARGET_CONSTRUCTOR_RETURNED" not in output):
        return "predicted_framework_assertion_observed_with_diagnostic_exit_86"
    if (receipt["returncode"] == 0 and marker in output and admitted
            and output.count("TARGET_CONSTRUCTOR_RETURNED public_limit_initialized=1 coverage_credit=0\n") == 1
            and output.count("DIAGNOSTIC_PROCESS_COMPLETED mode=fftextctrl coverage_credit=0\n") == 1
            and admission_end < output.index("TARGET_CONSTRUCTOR_RETURNED") < output.index("DIAGNOSTIC_PROCESS_COMPLETED mode=fftextctrl")
            and not assertions and "DIAGNOSTIC_ERROR" not in output):
        return "constructor_returned_source_prediction_not_confirmed"
    if receipt["returncode"] < 0:
        return "target_terminated_by_signal_without_proven_fault_location"
    return "target_failure_does_not_match_the_predicted_assertion"


def validate_control(output, receipt):
    if receipt["timed_out"] or receipt.get("interrupted") or receipt["returncode"] != 0:
        raise RuntimeError("The ordinary wxPanel + Label environment control did not complete")
    if re.search(r"WX_ASSERT |DIAGNOSTIC_ERROR|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL|Segmentation fault", output):
        raise RuntimeError("The ordinary environment control reported a framework error")
    if not assertion_admissions_valid(output, "panel_label"):
        raise RuntimeError("The ordinary control lacks actual, ordered wx assertion-handler admission")
    required = ["STAGE mode=panel_label name=hidden_parent_ready",
                "STAGE mode=panel_label name=panel_label_construct",
                "STAGE mode=panel_label name=panel_native_paint",
                "STAGE mode=panel_label name=original_window_destruction",
                "DIAGNOSTIC_PROCESS_COMPLETED mode=panel_label coverage_credit=0"]
    positions = [output.find(value + "\n") for value in required]
    if any(index < 0 for index in positions) or positions != sorted(positions):
        raise RuntimeError("The environment control's actual constructor/paint/lifecycle order differs")
    if len(re.findall(r"^CONTROL_NATIVE_OBSERVATIONS panel_paints=[1-9][0-9]* label_shown=1 label_value_retained=1$", output, re.M)) != 1:
        raise RuntimeError("The environment control did not witness real panel paint and Label visibility")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--job-work-root", type=Path, required=True)
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    work, build = args.job_work_root.resolve(), args.build_dir.resolve()
    if not ROOT.is_relative_to(work) or not build.is_relative_to(work) or build.exists():
        raise RuntimeError("The original checkout and a fresh absent output must be inside the owned work root")
    build.mkdir(parents=True)
    helpers = load_helpers()
    digest, write_json = helpers.digest, helpers.write_json
    result = {"schema_version": 1, "suite": "fftextctrl_constructor_diagnostic", "status": "diagnostic_failed",
        "source_commit": PIN, "coverage_mode": "none_uninstrumented_diagnostic", "coverage_credit": False,
        "verification_complete": False, "eligible_for_rebase": False, "registered_accepted_suite": False,
        "positive_cases_credited": 0, "positive_assertions_credited": 0, "mutations_credited": 0,
        "complete_application_instrumentation": False, "complete_source_inventory": False,
        "source_exclusions": [], "branch_exclusions": [], "commands": [],
        "external_environment_dependencies": [], "retained_job_dependencies": [],
        "configuration_tools": [], "linker_inputs": [], "target_observation": "not_executed",
        "limitations": [
            "This observes one constructor and one ordinary environment control, not edit, clipboard, rollback, caret or hint behavior.",
            "The exact original five translation units compile without replacements; function/data sections and linker garbage collection may discard unused original methods.",
            "Label::Body_14 and Body_10 are initialized through the real original Label::sysFont. Label::initSysFont and application resource initialization are not replaced or called.",
            "An assertion handler records actual framework failure and immediately exits 86; it never returns into the predicted null dereference.",
            "A signal without an exact framework assertion does not prove its fault location. An unexpectedly returning constructor does not become a positive regression case.",
            "Stock wxGTK3.2.4 is a declared diagnostic backend. The original build names an unpinned dependency fork and defaults to GTK2/debug0; its historical binary identity is unknown.",
            "Source bytes and compiler/read/link inputs are bound. Complete system SDK, OS, font and theme bytes are not preserved as a hermetic runtime.",
        ]}
    frozen, dependencies, protected = {}, {}, {}
    env = os.environ.copy()
    for name in list(env):
        if name.startswith(("GCOV_", "LLVM_PROFILE_")) or name in {"CPATH", "CPLUS_INCLUDE_PATH", "C_INCLUDE_PATH", "LIBRARY_PATH", "LD_PRELOAD"}:
            env.pop(name)
    env.update(LC_ALL="C.UTF-8", GDK_BACKEND="x11", GDK_SCALE="1", GDK_DPI_SCALE="1")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    result["process_profile"] = {"locale": "C.UTF-8", "gdk_backend": "x11", "gdk_scale": "1",
        "gdk_dpi_scale": "1", "core_dump_bytes_limit": 0, "display_authentication_cookies_recorded": False}

    def command(argv, log, *, cwd=ROOT, timeout=900, required=True, child_env=None):
        receipt, output = helpers.execute(argv, log, env=child_env or env, cwd=cwd, timeout=timeout)
        result["commands"].append(receipt)
        if required and (receipt["timed_out"] or receipt.get("interrupted") or receipt["returncode"] != 0):
            raise RuntimeError("Diagnostic command failed; complete log retained: " + str(log))
        return receipt, output

    def identity(path, role=None):
        path = Path(path).resolve()
        if not path.is_file(): raise RuntimeError("Missing real input: " + str(path))
        record = {"path": str(path), "sha256": digest(path), "bytes": path.stat().st_size,
                  "artifact_retained": path.is_relative_to(work), "coverage_credit": False}
        if role: record["role"] = role
        dependencies[str(path)] = record["sha256"]
        return record

    def dependency(path, role):
        record = identity(path, role)
        key = "retained_job_dependencies" if record["artifact_retained"] else "external_environment_dependencies"
        result[key].append(record)

    def clean_sources():
        subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
        if subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "--", "src"], cwd=ROOT):
            raise RuntimeError("Untracked production source prevents original-source admission")

    try:
        if sys.platform != "linux" or not os.environ.get("DISPLAY"):
            raise RuntimeError("A parent-owned real Linux Xvfb display is required")
        clean_sources()
        inputs_path = HERE / "inputs.json"
        inputs = json.loads(inputs_path.read_text())
        if inputs["source_commit"] != PIN or inputs["diagnostic_only"] is not True:
            raise RuntimeError("Wrong frozen diagnostic input manifest")
        frozen.update(inputs["source_sha256"])
        frozen.update(inputs["test_sha256"])
        frozen[str(inputs_path.relative_to(ROOT))] = digest(inputs_path)
        helpers.assert_bindings(ROOT, frozen, "Frozen diagnostic input")
        result["source_sha256"] = inputs["source_sha256"]
        result["test_sha256"] = {key: value for key, value in frozen.items() if key.startswith("tests/")}
        result["checkout_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        result["production_source_modified"] = False
        for name in result["test_sha256"]:
            destination = build / "fixture" / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, destination)
        generated = ROOT / "tests/flashforge/ffutils/inputs/libslic3r_version.h"
        if digest(generated) != HEADER_SHA256: raise RuntimeError("Genuine generated header identity differs")
        retained = build / "generated-input/libslic3r/libslic3r_version.h"
        retained.parent.mkdir(parents=True); shutil.copyfile(generated, retained)
        for spelling in ("libslic3r_version.h", "../libslic3r/libslic3r_version.h"):
            if (retained.parent / spelling).resolve() != retained or digest(retained.parent / spelling) != HEADER_SHA256:
                raise RuntimeError("Original version-header include route does not resolve")
        result["generated_build_input"] = {"selected_input": identity(generated), "compiled_input": identity(retained),
            "provenance": identity(ROOT / "tests/flashforge/ffutils/inputs/generated-header-origin.json"),
            "new_header_generation": False, "original_include_routes_verified": True}
        cxx_path = shutil.which(args.cxx)
        if not cxx_path: raise RuntimeError("Missing compiler")
        cxx = Path(cxx_path).resolve()
        dependency(cxx, "cxx_driver")
        for tool, role in (("Xvfb", "display_server"), ("xvfb-run", "display_launcher"), ("xauth", "display_auth_tool")):
            path = shutil.which(tool)
            if not path: raise RuntimeError("Missing genuine display tool: " + tool)
            dependency(path, role)
        for tool in ("wx-config", "pkg-config"):
            path = shutil.which(tool)
            if not path: raise RuntimeError("Missing genuine configuration tool: " + tool)
            result["configuration_tools"].append(identity(path))
        _, text = command([cxx, "--version"], build / "compiler-version.log")
        result["compiler_version_output"] = text.splitlines()[1:]
        _, text = command([cxx, "-print-prog-name=cc1plus"], build / "compiler-backend.log")
        dependency(text.splitlines()[1].strip(), "compiler_backend")
        config_outputs = {}
        for name, argv in (("wx-cxxflags", ["wx-config", "--cxxflags"]),
                           ("wx-libs", ["wx-config", "--libs", "base,core"]),
                           ("wx-version", ["wx-config", "--version"]),
                           ("gtk-cflags", ["pkg-config", "--cflags", "gtk+-3.0"])):
            _, output = command(argv, build / (name + ".log"))
            config_outputs[name] = "\n".join(output.splitlines()[1:]).strip()
        if config_outputs["wx-version"] != "3.2.4":
            raise RuntimeError("Source-reviewed diagnostic profile requires actual wx-config 3.2.4")
        include_paths = [ROOT / "src", ROOT / "src/slic3r", ROOT / "src/slic3r/Utils", ROOT / "src/libslic3r",
            ROOT / "src/libigl", ROOT / "src/libnest2d/include", ROOT / "src/miniz", ROOT / "src/glu-libtess/include",
            ROOT / "src/clipper2/Clipper2Lib/include", retained.parent]
        flags = ["-std=c++17", "-O0", "-g0", "-pthread", "-DNDEBUG", "-DwxUSE_UNICODE", "-D_UNICODE", "-DUNICODE",
            "-DWXINTL_NO_GETTEXT_MACRO", "-DSLIC3R_CURRENTLY_COMPILING_GUI_MODULE", "-DBOOST_LOG_DYN_LINK",
            "-DUSE_TBB", "-DTBB_USE_CAPTURED_EXCEPTION=0", "-ffunction-sections", "-fdata-sections",
            "--param=ggc-min-expand=10", "--param=ggc-min-heapsize=16384", "-I/usr/include/eigen3",
            *["-I" + str(path) for path in include_paths], *shlex.split(config_outputs["wx-cxxflags"]),
            *shlex.split(config_outputs["gtk-cflags"]), "-include", str(ROOT / "src/slic3r/pchheader.hpp")]
        libraries = [*shlex.split(config_outputs["wx-libs"]), "-lboost_log", "-lboost_thread"]
        result["compile_flags"], result["link_libraries"] = flags, libraries
        result["compilation_units"] = []
        objects = []
        for source in [*[ROOT / name for name in UNIT_NAMES], HERE / "witness.cpp"]:
            obj = build / (source.stem + ".o")
            argv = [cxx, *flags, "-MD", "-MF", obj.with_suffix(".d"), "-c", source, "-o", obj]
            command(argv, build / (source.stem + ".compile.log"))
            objects.append(obj)
            result["compilation_units"].append({"source": str(source), "source_sha256": digest(source),
                                               "object": str(obj), "object_sha256": digest(obj), "instrumented": False})
        compiler_inputs = set()
        for depfile in sorted(build.glob("*.d")):
            paths = [Path(token).resolve() for token in shlex.split(depfile.read_text().replace("\\\n", " ").partition(":")[2])]
            if not paths or not all(path.is_file() for path in paths): raise RuntimeError("Incomplete genuine compiler dependencies")
            compiler_inputs.update(paths)
        required_inputs = {ROOT / name for name in inputs["source_sha256"] if name.startswith("src/")}
        if not required_inputs.issubset(compiler_inputs) or retained not in compiler_inputs:
            raise RuntimeError("Actual compiler inputs omit original targets/PCH or the pinned generated header")
        result["original_dependencies_sha256"] = {}
        for path in sorted(compiler_inputs):
            if path.is_relative_to(ROOT / "src"):
                relative = str(path.relative_to(ROOT)); value = digest(path)
                if subprocess.check_output(["git", "show", PIN + ":" + relative], cwd=ROOT) != path.read_bytes():
                    raise RuntimeError("Compiler saw non-original source: " + relative)
                frozen[relative] = value; result["original_dependencies_sha256"][relative] = value
                destination = build / "source" / relative
                destination.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(path, destination)
            elif not path.is_relative_to(HERE):
                dependency(path, "third_party_compile_dependency")
        binary = build / "constructor_witness"
        link = [cxx, *flags, *objects, "-Wl,--gc-sections", "-Wl,--print-gc-sections", "-Wl,--trace", *libraries, "-o", binary]
        _, output = command(link, build / "link.log")
        paths, diagnostics = helpers.linker_trace_paths(output, link)
        result["link_trace"] = {"actual_input_path_count": len(paths), "retained_diagnostic_count": len(diagnostics),
                                "complete_log": {"path": str(build / "link.log"), "sha256": digest(build / "link.log")}}
        for path in paths:
            if not path.is_file(): raise RuntimeError("Linker input no longer exists: " + str(path))
            if not path.resolve().is_relative_to(build): result["linker_inputs"].append(identity(path))
        _, output = command(["ldd", binary], build / "runtime-libraries.log")
        if "not found" in output: raise RuntimeError("A real runtime library is missing")
        libraries_observed = {Path(match) for match in re.findall(r"(?:=>\s+)?(/[^\s]+)\s+\(0x", output)}
        if not libraries_observed: raise RuntimeError("No actual loaded-library identities")
        for path in sorted(libraries_observed): dependency(path, "loaded_shared_library")
        result["binary"], result["binary_sha256"] = str(binary), digest(binary)
        protected = {str(path.relative_to(build)): digest(path) for path in [binary, *objects]}
        result["native_processes"] = {}
        for mode in ("panel_label", "fftextctrl"):
            helpers.assert_bindings(ROOT, frozen, "Original input before diagnostic")
            helpers.assert_bindings(build, protected, "Compiled input before diagnostic")
            folder = build / mode; folder.mkdir()
            input_path = folder / "execution-input.json"
            write_json(input_path, {"binary": str(binary), "binary_sha256": digest(binary), "argv": [str(binary)],
                "environment": {"ORCA_TEXT_CONSTRUCTOR_MODE": mode}, "coverage_credit": False})
            child_env = dict(env, ORCA_TEXT_CONSTRUCTOR_MODE=mode)
            receipt, output = command([binary], folder / "run.log", timeout=30, required=False, child_env=child_env)
            result["native_processes"][mode] = {"execution": receipt,
                "execution_input": {"path": str(input_path), "sha256": digest(input_path)}}
            if mode == "panel_label":
                validate_control(output, receipt)
                result["environment_control_observed_complete"] = True
            else:
                result["target_observation"] = classify_target(output, receipt)
                if result["target_observation"] == "incomplete_target_process":
                    raise RuntimeError("The target process did not complete; no constructor conclusion")
        result["status"] = "diagnostic_complete"
    except (OSError, RuntimeError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as error:
        result["error"] = str(error)
    finally:
        errors = []
        for label, root, values in (("frozen original input", ROOT, frozen), ("compiled diagnostic", build, protected),
                                    ("observed genuine dependency", Path("/"), dependencies)):
            try: helpers.assert_bindings(root, values, label)
            except (OSError, RuntimeError) as error: errors.append(str(error))
        try: clean_sources()
        except (OSError, RuntimeError, subprocess.SubprocessError) as error: errors.append(str(error))
        if any(path.is_file() and path.name.endswith(PROFILE_SUFFIXES) for path in build.rglob("*")):
            errors.append("The uninstrumented diagnostic unexpectedly created coverage profiles")
        result["final_guard_errors"] = errors
        result["source_and_compiled_input_guards_passed"] = not errors
        if errors: result["status"] = "diagnostic_failed"
        result["artifact_sha256"] = {str(path.relative_to(build)): digest(path) for path in sorted(build.rglob("*"))
                                     if path.is_file() and path.name != "results.json"}
        write_json(build / "results.json", result)
    print(json.dumps({key: result.get(key) for key in ("status", "environment_control_observed_complete", "target_observation",
        "coverage_credit", "error", "final_guard_errors")}, indent=2))
    return int(result["status"] != "diagnostic_complete")


if __name__ == "__main__":
    raise SystemExit(main())
