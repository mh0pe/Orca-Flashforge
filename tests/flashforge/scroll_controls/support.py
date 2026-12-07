"""Real wx scrolling-button coverage helpers. Importing this module runs no native code."""
from __future__ import annotations
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("ORCA_SCROLL_SOURCE_ROOT", str(HERE.parents[2]))).resolve()
SOURCE = ROOT / "src/slic3r/GUI/Widgets"
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
UNITS = [SOURCE / "FFScrollButton.cpp", SOURCE / "FFButton.cpp"]
TARGETS = [SOURCE / name for name in ("FFScrollButton.cpp", "FFScrollButton.hpp", "FFButton.cpp", "FFButton.hpp")]
_spec = importlib.util.spec_from_file_location("scroll_original_helpers", ROOT / "tests/flashforge/commands/build_support.py")
helpers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(helpers)
EXECUTIONS = []


def execute(command, log, *, env, cwd=ROOT, timeout=180, expected_code=0):
    """Retain exact output and terminate only the owned process group on failure."""
    command = [str(value) for value in command]
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, start_new_session=True)
    output, interrupted = "", None
    try:
        output, _ = process.communicate(timeout=timeout)
    except BaseException as error:
        interrupted = type(error).__name__
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            output, _ = process.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            output, _ = process.communicate(timeout=3)
        finally:
            log.write_text(shlex.join(command) + "\n" + output +
                           f"\nPROCESS_INTERRUPTED {interrupted}\nPROCESS_EXIT_CODE {process.returncode}\n")
            EXECUTIONS.append({"command": command, "exit_code": process.returncode,
                               "interruption": interrupted, "log": str(log), "log_sha256": digest(log),
                               "seconds": round(time.monotonic()-started, 3), "owned_process_group_terminated": True})
        raise
    log.write_text(shlex.join(command) + "\n" + output + f"\nPROCESS_EXIT_CODE {process.returncode}\n")
    EXECUTIONS.append({"command": command, "exit_code": process.returncode,
                       "log": str(log), "log_sha256": digest(log),
                       "seconds": round(time.monotonic()-started, 3)})
    if process.returncode != expected_code:
        raise RuntimeError(f"Command returned {process.returncode}, expected {expected_code}; see {log}")
    return output


def digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            result.update(chunk)
    return result.hexdigest()


def configuration(prefix, *, cairo_prefix=None):
    includes, libraries = helpers.shared.wx_flags(prefix)
    # Same Unicode and I18N preprocessor definitions as the application.
    flags = ["-std=c++17", "-O0", "-g0", "-pthread", "-DwxUSE_UNICODE", "-D_UNICODE", "-DUNICODE",
             "-DWXINTL_NO_GETTEXT_MACRO", f"-I{HERE}", f"-I{SOURCE}", f"-I{ROOT / 'src'}", *includes, "-include", str(HERE / "prelude.hpp")]
    env = os.environ.copy()
    for name in ("GCOV_PREFIX", "GCOV_PREFIX_STRIP", "GCOV_ERROR_FILE", "GCOV_EXIT_AT_ERROR"):
        env.pop(name, None)
    env.update(LC_ALL="C.UTF-8", GDK_BACKEND="x11", GDK_SCALE="1", GDK_DPI_SCALE="1")
    if prefix:
        library = prefix / "usr/lib/x86_64-linux-gnu"
        flags += [f"-I{prefix / 'usr/include'}", f"-I{prefix / 'usr/include/eigen3'}"]
        libraries += [f"-L{library}", f"-Wl,-rpath,{library}"]
        env["LD_LIBRARY_PATH"] = str(library) + os.pathsep + env.get("LD_LIBRARY_PATH", "")
    else:
        flags.append("-I/usr/include/eigen3")
    if cairo_prefix:
        # Source-only parsing may use independently retained genuine headers.
        # This does not supply or claim a local Cairo library or native build.
        cairo_include = Path(cairo_prefix).resolve() / "usr/include/cairo"
        if not (cairo_include / "cairo.h").is_file() or not (cairo_include / "cairo-version.h").is_file():
            raise RuntimeError("Missing genuine Cairo source-preflight headers")
        flags.append("-I" + str(cairo_include))
        libraries.append("-lcairo")
    else:
        cairo_flags = shlex.split(subprocess.check_output(["pkg-config", "--cflags", "cairo"], text=True))
        cairo_libraries = shlex.split(subprocess.check_output(["pkg-config", "--libs", "cairo"], text=True))
        if "-lcairo" not in cairo_libraries:
            raise RuntimeError("Native Cairo pkg-config flags do not include -lcairo")
        flags += cairo_flags
        libraries += cairo_libraries
    return flags, libraries, env


def repository_name(path):
    path = Path(path).resolve()
    if path.is_relative_to(HERE):
        return "tests/flashforge/scroll_controls/" + str(path.relative_to(HERE))
    return str(path.relative_to(ROOT))


def strict_raw_counts(build):
    """Validate every retained GCC count before producing any coverage summary."""
    records = []
    for path in sorted(build.glob("*.gcov.json.gz")):
        with gzip.open(path, "rt") as stream:
            report = json.load(stream)
        if not isinstance(report.get("gcc_version"), str) or not isinstance(report.get("format_version"), str):
            raise RuntimeError("Raw GCC identity is missing")
        counts = {"files": len(report["files"]), "lines": 0, "branches": 0, "functions": 0}
        for source in report["files"]:
            for line in source["lines"]:
                if type(line["count"]) is not int or line["count"] < 0:
                    raise RuntimeError("Invalid raw line count in " + str(path))
                counts["lines"] += 1
                for branch in line["branches"]:
                    if type(branch["count"]) is not int or branch["count"] < 0:
                        raise RuntimeError("Invalid raw branch count in " + str(path))
                    counts["branches"] += 1
            for function in source["functions"]:
                for field in ("execution_count", "blocks", "blocks_executed"):
                    if type(function[field]) is not int or function[field] < 0:
                        raise RuntimeError("Invalid raw function count in " + str(path))
                counts["functions"] += 1
        records.append({"path": str(path), "sha256": digest(path), "counts": counts,
                        "gcc_version": report["gcc_version"], "format_version": report["format_version"]})
    if len(records) != 3:
        raise RuntimeError("Expected original scroll/base/fixture raw GCC groups")
    return records


def collect_coverage(build, inventory):
    emitted = set()
    for report in build.glob("*.gcov.json.gz"):
        with gzip.open(report, "rt") as stream:
            for item in json.load(stream)["files"]:
                if item["lines"]:
                    emitted.add(Path(item["file"]).resolve())
    result = helpers.coverage(build, [target for target in TARGETS if target in emitted], inventory)
    for target in TARGETS:
        relative = str(target.relative_to(ROOT))
        if relative in result:
            result[relative]["measurement_status"] = "original_source_records_observed"
            continue
        obligations = next(item["obligations"] for item in inventory["files"] if item["path"] == relative)
        observations = [{"name": item["name"], "status": "no_emitted_function_candidate",
                         "definition_extent": item["definition_extent"], "candidates": []} for item in obligations]
        result[relative] = {
            "measurement_status": "no_emitted_source_records", "line_denominator_available": False,
            "physical_lines": 0, "covered_physical_lines": 0, "uncovered_physical_lines": [],
            "raw_branches": 0, "covered_raw_branches": 0, "uncovered_throw_branches": 0,
            "uncovered_branch_records": [], "emitted_functions": 0, "executed_functions": 0,
            "function_records": [], "branch_exclusions": [], "source_inventory_available": True,
            "explicit_body_count": len(observations),
            "body_observation_counts": {"no_emitted_function_candidate": len(observations)} if observations else {},
            "body_observations": observations, "empty_denominator_is_coverage_success": False,
        }
    return result
