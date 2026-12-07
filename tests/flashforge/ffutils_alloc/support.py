"""Strict future-run helpers for the original FFUtils allocation-failure supplement.

Importing this module never compiles, executes native code or contacts a network.
"""
from __future__ import annotations
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
SOURCE = ROOT / "src/slic3r/GUI/FFUtils.cpp"
HEADER = ROOT / "src/slic3r/GUI/FFUtils.hpp"
TARGETS = (SOURCE, HEADER)
PROFILE_SUFFIXES = (".gcda", ".gcno", ".gcov.json.gz", ".profraw", ".profdata", ".coverage")


def digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024): result.update(chunk)
    return result.hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n")


def terminate_owned_group(process):
    """Reap the command and kill surviving group members even if its leader exits."""
    try: os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError: pass
    try: process.wait(timeout=2)
    except subprocess.TimeoutExpired: pass
    try: os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError: pass
    return process.wait()


def execute(command, log, *, env, cwd=ROOT, timeout=900):
    """Retain logs and clean the owned group on timeout or catchable interruption.

    SIGKILL cannot be caught. The parent must still establish process cleanup
    before treating evidence from a forcibly killed runner as immutable.
    """
    command = [str(item) for item in command]
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    timed_out = False
    interrupted = None
    handlers = {}
    def request_interruption(signum, frame):
        raise InterruptedError("Runner received signal " + str(signum))
    with log.open("w") as output:
        output.write(shlex.join(command) + "\n"); output.flush()
        with subprocess.Popen(command, cwd=cwd, env=env, stdout=output, stderr=subprocess.STDOUT,
                              start_new_session=True) as process:
            try:
                for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
                    handlers[signum] = signal.getsignal(signum)
                    signal.signal(signum, request_interruption)
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                for signum in handlers: signal.signal(signum, signal.SIG_IGN)
                code = terminate_owned_group(process)
            except BaseException as error:
                interrupted = type(error).__name__ + ": " + str(error)
                for signum in handlers: signal.signal(signum, signal.SIG_IGN)
                code = terminate_owned_group(process)
                output.write("\nINTERRUPTED " + interrupted + "; owned process group terminated\n")
            finally:
                for signum, handler in handlers.items(): signal.signal(signum, handler)
    receipt = {"command": command, "cwd": str(cwd), "returncode": code, "timed_out": timed_out,
               "interrupted": interrupted, "owned_process_group_cleanup_performed": bool(timed_out or interrupted),
               "owned_process_group_cleanup_complete": True if timed_out or interrupted else None,
               "duration_seconds": round(time.monotonic() - started, 6), "log": str(log), "log_sha256": digest(log)}
    write_json(log.with_name(log.name + ".command.json"), receipt)
    return receipt, log.read_text(errors="replace")


def require_command(command, log, *, env, cwd=ROOT, timeout=900):
    receipt, output = execute(command, log, env=env, cwd=cwd, timeout=timeout)
    if receipt["timed_out"] or receipt["interrupted"] or receipt["returncode"] != 0:
        raise RuntimeError("Command failed; retained log: " + str(log))
    return output


def linker_trace_paths(output, command):
    """Separate the exact command and retained diagnostics from GNU file traces.

    Actual input existence and hashes are checked by the caller. No compiler
    command or diagnostic text is submitted to a filesystem stat operation.
    """
    lines = output.splitlines()
    if not lines or lines[0] != shlex.join([str(item) for item in command]):
        raise RuntimeError("Link trace does not start with its exact executed command")
    diagnostic = re.compile(r"^(?:/[^:\n]*/)?(?:[A-Za-z0-9_+-]+-)?(?:ld(?:\.[A-Za-z0-9_+-]+)?|collect2): ")
    paths, diagnostics = [], []
    for line in lines[1:]:
        if not line:
            continue
        if diagnostic.match(line):
            diagnostics.append(line)
            continue
        path = Path(line)
        if line != line.strip() or not path.is_absolute():
            raise RuntimeError("Unrecognized linker file-trace line: " + line)
        paths.append(path)
    if not paths:
        raise RuntimeError("Link trace contains no actual input paths")
    return paths, diagnostics


def configuration(prefix, generated_header):
    env = os.environ.copy()
    for name in list(env):
        if name.startswith(("GCOV_", "LLVM_PROFILE_")) or name.lower() in {"http_proxy", "https_proxy", "all_proxy", "no_proxy"}:
            env.pop(name)
    env.update(LC_ALL="C.UTF-8", GDK_BACKEND="x11", GDK_SCALE="1", GDK_DPI_SCALE="1",
               NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    if prefix:
        config = sorted((prefix / "usr/lib").glob("*/wx/include/gtk*-unicode-3.2"))
        if len(config) != 1 or not (prefix / "usr/include/wx-3.2/wx/wx.h").is_file():
            raise RuntimeError("The supplied prefix needs one genuine wxGTK 3.2 configuration")
        wx_flags = [f"-I{prefix / 'usr/include/wx-3.2'}", f"-I{config[0]}", "-D__WXGTK__", "-pthread"]
        library = prefix / "usr/lib/x86_64-linux-gnu"
        wx_libs = [f"-L{library}", f"-Wl,-rpath,{library}", "-lwx_gtk3u_core-3.2", "-lwx_baseu-3.2"]
        env["LD_LIBRARY_PATH"] = str(library) + os.pathsep + env.get("LD_LIBRARY_PATH", "")
        pkg_dirs = [prefix / "usr/lib/x86_64-linux-gnu/pkgconfig", prefix / "usr/share/pkgconfig"]
        env["PKG_CONFIG_PATH"] = os.pathsep.join(map(str, pkg_dirs)) + os.pathsep + env.get("PKG_CONFIG_PATH", "")
        extra = [f"-I{prefix / 'usr/include'}", f"-I{prefix / 'usr/include/x86_64-linux-gnu'}", f"-I{prefix / 'usr/include/eigen3'}"]
    else:
        wx_flags = shlex.split(subprocess.check_output(["wx-config", "--cxxflags"], env=env, text=True))
        wx_libs = shlex.split(subprocess.check_output(["wx-config", "--libs", "base,core"], env=env, text=True))
        extra = ["-I/usr/include/eigen3"]
    curl_flags = shlex.split(subprocess.check_output(["pkg-config", "--cflags", "libcurl"], env=env, text=True))
    curl_libs = shlex.split(subprocess.check_output(["pkg-config", "--libs", "libcurl"], env=env, text=True))
    gtk_flags = shlex.split(subprocess.check_output(["pkg-config", "--cflags", "gtk+-3.0"], env=env, text=True))
    paths = [ROOT / "src", ROOT / "src/slic3r", ROOT / "src/slic3r/Utils", ROOT / "src/libslic3r",
             ROOT / "src/libigl", ROOT / "src/libnest2d/include", ROOT / "src/miniz",
             ROOT / "src/glu-libtess/include", ROOT / "src/clipper2/Clipper2Lib/include", generated_header.parent]
    flags = ["-std=c++17", "-O0", "-g0", "-pthread", "-DNDEBUG", "-DwxUSE_UNICODE", "-D_UNICODE", "-DUNICODE",
             "-DWXINTL_NO_GETTEXT_MACRO", "-DSLIC3R_CURRENTLY_COMPILING_GUI_MODULE", "-DUSE_TBB", "-DTBB_USE_CAPTURED_EXCEPTION=0",
             "-ffunction-sections", "-fdata-sections", "--param=ggc-min-expand=10", "--param=ggc-min-heapsize=16384",
             *[f"-I{path}" for path in paths], *extra, *wx_flags, *curl_flags, *gtk_flags,
             "-include", str(ROOT / "src/slic3r/pchheader.hpp")]
    # The complete original application PCH supplies real prerequisite headers.
    # No target/application declaration is replaced and no ABI macro is forged.
    return flags, [*wx_libs, *curl_libs], env


def original_dependencies(build):
    original, external = set(), set()
    for depfile in sorted(Path(build).glob("*.d")):
        for token in shlex.split(depfile.read_text().replace("\\\n", " ").partition(":")[2]):
            path = Path(token).resolve()
            if not path.is_file(): raise RuntimeError("Missing compiler dependency: " + str(path))
            if path.is_relative_to(ROOT / "src"): original.add(path)
            elif not path.is_relative_to(HERE): external.add(path)
    if not set(TARGETS).issubset(original):
        raise RuntimeError("Original FFUtils source/header missing from actual compiler dependencies")
    return sorted(original), sorted(external)


def profile_bindings(build):
    return {str(path.relative_to(build)): digest(path) for path in sorted(Path(build).rglob("*"))
            if path.is_file() and path.name.endswith(PROFILE_SUFFIXES) and "mutants" not in path.relative_to(build).parts}


def assert_bindings(root, bindings, label):
    for relative, expected in bindings.items():
        path = Path(root) / relative
        if not path.is_file() or digest(path) != expected:
            raise RuntimeError(label + " changed: " + relative)


def validate_raw(build):
    """Never repair, clamp, ignore or discard negative GCC counts."""
    reports = sorted(Path(build).glob("*.gcov.json.gz"))
    errors, counts = [], Counter()
    for report in reports:
        with gzip.open(report, "rt") as stream: data = json.load(stream)
        if not isinstance(data.get("files"), list): raise ValueError("Invalid GCC files array")
        for file in data["files"]:
            for kind, values, field in (("line", file["lines"], "count"), ("function", file["functions"], "execution_count")):
                for index, item in enumerate(values):
                    value = item[field]; counts[kind] += 1
                    if type(value) is not int or value < 0:
                        errors.append({"report": report.name, "file": file["file"], "kind": kind, "record_index": index,
                                       "line": item.get("line_number", item.get("start_line")), "field": field, "value": value})
                    if kind == "line":
                        for branch_index, branch in enumerate(item.get("branches", [])):
                            value = branch["count"]; counts["branch"] += 1
                            if type(value) is not int or value < 0:
                                errors.append({"report": report.name, "file": file["file"], "kind": "branch", "record_index": index,
                                               "branch_index": branch_index, "line": item["line_number"], "field": "count", "value": value})
    result = {"status": "passed" if reports and not errors else "failed", "reports": {path.name: digest(path) for path in reports},
              "record_counts": dict(counts), "errors": errors, "raw_bytes_changed": False,
              "negative_counts_ignored": False, "coverage_credit": False}
    write_json(Path(build) / "raw-counter-validation.json", result)
    if not reports: raise RuntimeError("No retained GCC JSON reports")
    if errors: raise RuntimeError("Invalid or negative raw GCC counts; retained unchanged and uncredited")
    return result


def collect_coverage(build, inventory):
    """Keep all original records and all 35 obligations, including no-emission bodies."""
    outputs = {}
    for target in TARGETS:
        lines, functions, records = {}, {}, []
        for report in sorted(Path(build).glob("*.gcov.json.gz")):
            with gzip.open(report, "rt") as stream: data = json.load(stream)
            for file in data["files"]:
                if Path(file["file"]).resolve() != target: continue
                for item in file["lines"]:
                    records.append(dict(item, raw_report=report.name))
                    number = item["line_number"]; lines[number] = lines.get(number, 0) + item["count"]
                for item in file["functions"]:
                    key = tuple(item[name] for name in ("name", "start_line", "start_column", "end_line", "end_column"))
                    if key in functions: functions[key]["execution_count"] += item["execution_count"]
                    else: functions[key] = dict(item)
        relative = str(target.relative_to(ROOT))
        source = next(file for file in inventory["files"] if file["path"] == relative)
        observations = []
        for item in source["obligations"]:
            extent = item["definition_extent"]
            begin = (extent["start"]["line"], extent["start"]["column"])
            end = (extent["end"]["line"], extent["end"]["column"])
            candidates = [fn for fn in functions.values() if begin <= (fn["start_line"], fn["start_column"]) <=
                          (fn["end_line"], fn["end_column"]) <= end]
            executed = any(fn["execution_count"] > 0 for fn in candidates)
            status = "executed_source_span_candidate" if executed else "emitted_without_execution" if candidates else "no_emitted_function_candidate"
            observations.append({"name": item["name"], "definition_extent": extent, "planned_lane": item["planned_lane"],
                                 "status": status, "candidates": candidates})
        branches = [branch for line in records for branch in line.get("branches", [])]
        outputs[relative] = {
            "measurement_status": "original_source_records_observed" if lines else "no_emitted_source_records",
            "line_denominator_available": bool(lines), "physical_lines": len(lines),
            "covered_physical_lines": sum(value > 0 for value in lines.values()),
            "uncovered_physical_lines": [line for line, count in sorted(lines.items()) if count == 0],
            "raw_branches": len(branches), "covered_raw_branches": sum(branch["count"] > 0 for branch in branches),
            "uncovered_throw_branches": sum(branch["count"] == 0 and branch.get("throw", False) for branch in branches),
            "uncovered_branch_records": [dict(branch, line=line["line_number"], function=line.get("function_name"), raw_report=line["raw_report"])
                                         for line in records for branch in line.get("branches", []) if branch["count"] == 0],
            "emitted_functions": len(functions), "executed_functions": sum(item["execution_count"] > 0 for item in functions.values()),
            "function_records": list(functions.values()), "branch_exclusions": [],
            "source_inventory_available": True, "source_inventory_kind": inventory["inventory_kind"],
            "explicit_body_count": len(observations), "body_observations": observations,
            "body_observation_counts": dict(Counter(item["status"] for item in observations)),
            "empty_denominator_is_coverage_success": False,
        }
    return outputs


def check_framework_output(output):
    if re.search(r"WX_ASSERT:|HARNESS_ERROR ffutils_alloc:|(?:Gtk|Gdk|GLib(?:-GObject)?)-CRITICAL|Segmentation fault|AddressSanitizer|UndefinedBehaviorSanitizer|runtime error:", output):
        raise RuntimeError("A framework/harness failure is not an accepted semantic result")


def completed_cases(output):
    return [line[5:] for line in output.splitlines() if line.startswith("CASE ")]
