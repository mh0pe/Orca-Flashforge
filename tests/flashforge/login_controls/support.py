"""Original-source GUI coverage helpers; no native execution occurs on import."""
from __future__ import annotations
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "src/slic3r/GUI/FlashForge"
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
NAMES = ["UserNameCtrl", "PasswordCtrl", "VerifyCodeCtrl"]
UNITS = [SOURCE / (name + ".cpp") for name in NAMES]
TARGETS = [SOURCE / (name + suffix) for name in NAMES for suffix in (".cpp", ".hpp")]
_spec = importlib.util.spec_from_file_location("login_original_helpers", HERE.parent / "commands/build_support.py")
helpers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(helpers)


def digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            result.update(chunk)
    return result.hexdigest()


def configuration(prefix):
    includes, libraries = helpers.shared.wx_flags(prefix)
    # These four defines are the original application's CMake definitions.
    flags = ["-std=c++17", "-O0", "-g0", "-pthread", "-DwxUSE_UNICODE", "-D_UNICODE", "-DUNICODE",
             "-DWXINTL_NO_GETTEXT_MACRO", f"-I{HERE}", f"-I{SOURCE}", f"-I{ROOT / 'src'}", *includes,
             "-include", str(HERE / "prelude.hpp")]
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
    return flags, libraries, env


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
        # PasswordCtrl.hpp declares methods but defines no explicit bodies. A
        # missing compiler record for it is not a 0/0 -> 100% coverage result.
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
