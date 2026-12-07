"""Bound existing execution helpers and transparent original-source GCC aggregation."""
from __future__ import annotations
from collections import Counter
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
SOURCE = ROOT / "src/slic3r/GUI/FlashForge"
UNITS = [SOURCE / "DeviceFilterPopup.cpp", ROOT / "src/slic3r/GUI/FFUtils.cpp", ROOT / "src/slic3r/GUI/Widgets/PopupWindow.cpp"]
TARGETS = [source.with_suffix(suffix) for source in UNITS for suffix in (".cpp", ".hpp")]
HEADER_SHA256 = "45bcb9fba6aa95bc764bddea6738ba05cd5823b11e8f88401a15b7b88baa276b"


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block := stream.read(1024 * 1024): value.update(block)
    return value.hexdigest()


def load_helpers(expected):
    path = ROOT / "tests/flashforge/ffutils/support.py"
    if digest(path) != expected: raise RuntimeError("The immutable existing execution helper changed")
    spec = importlib.util.spec_from_file_location("device_filter_execution_support", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    if module.ROOT != ROOT: raise RuntimeError("Execution helper identifies another checkout")
    return module


def collect_coverage(build, inventory):
    """Retain all raw branches and every lexical or generated source obligation."""
    outputs = {}
    for target in TARGETS:
        lines, functions, records, raw_functions = {}, {}, [], []
        for report in sorted(Path(build).glob("*.gcov.json.gz")):
            with gzip.open(report, "rt") as stream: data = json.load(stream)
            for file in data["files"]:
                if Path(file["file"]).resolve() != target: continue
                for item in file["lines"]:
                    records.append(dict(item, raw_report=report.name))
                    number = item["line_number"]; lines[number] = lines.get(number, 0) + item["count"]
                for item in file["functions"]:
                    raw_functions.append(dict(item, raw_report=report.name))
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
            status = ("executed_source_span_candidate" if any(fn["execution_count"] > 0 for fn in candidates)
                      else "emitted_without_execution" if candidates else "no_emitted_function_candidate")
            observations.append({"name": item["name"], "definition_extent": extent, "planned_lane": item["planned_lane"],
                                 "status": status, "candidates": candidates})
        generated = []
        for obligation in source["generated_obligations"]:
            candidates = [fn for fn in functions.values()
                if fn.get("demangled_name", "").startswith(obligation["name"] + "(")]
            generated.append(dict(obligation, observed_function_candidates=candidates,
                status="executed_compiler_symbol_candidate" if any(fn["execution_count"] > 0 for fn in candidates)
                    else "emitted_without_execution" if candidates else "no_emitted_function_candidate"))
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
            "function_records": list(functions.values()), "raw_function_records": raw_functions,
            "merged_block_fields_are_not_aggregate_block_coverage": True, "branch_exclusions": [],
            "source_inventory_available": True, "source_inventory_kind": inventory["inventory_kind"],
            "explicit_body_count": len(observations), "body_observations": observations,
            "body_observation_counts": dict(Counter(item["status"] for item in observations)),
            "generated_obligation_count": len(generated), "generated_function_observations": generated,
            "custom_scope_candidate": source["custom_scope_candidate"], "empty_denominator_is_coverage_success": False,
        }
    return outputs
