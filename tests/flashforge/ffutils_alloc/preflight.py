#!/usr/bin/env python3
"""Focused synthetic protocol checks. This never compiles or runs native code."""
from __future__ import annotations
import argparse
import copy
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import sys
sys.dont_write_bytecode = True

from controls import CASES, ASSERTIONS_PER_CASE, VARIANTS, mutated_source
from inventory import build_inventory, TARGET_HASHES
from support import ROOT, HERE, SOURCE, digest
from trace import validate_data, validate_file, PHASES
import run


def synthetic_trace(variant=None):
    """Construct protocol-only records, explicitly not libcurl/native evidence."""
    events, phases, live = [], [], set()
    last = 0
    def phase(name, operations):
        nonlocal last
        record = {"name": name, "begin": len(events), "allocation_base": last,
                  "live_before": sorted(live), "aborted": False}
        for kind, n, size, old, injected in operations:
            new = 0
            if kind == "free":
                if old: live.remove(old)
            elif not injected:
                last += 1; new = last
                if old: live.remove(old)
                live.add(new)
            events.append({"kind": kind, "n": n, "size": size, "old_id": old,
                           "new_id": new, "injected": injected, "phase": len(phases) + 1})
        record.update(end=len(events), live_after=sorted(live))
        phases.append(record)
    def create():
        phase("probe_create", [("calloc", 1, 128, 0, False), ("strdup", 1, 12, 0, False), ("free", 0, 0, 0, False)])
    def successful(name):
        base = last
        phase(name, [("calloc", 1, 128, 0, False), ("strdup", 1, 12, 0, False), ("free", 0, 0, 0, False),
                     ("malloc", 1, 9, 0, False), ("free", 0, 0, base + 3, False),
                     ("free", 0, 0, base + 2, False), ("free", 0, 0, base + 1, False), ("free", 0, 0, 0, False)])
    phase("global_init", [("malloc", 1, 16, 0, False)])
    phase("version_profile", [])
    create()
    phase("probe_decode", [("malloc", 1, 9, 0, False)])
    phase("probe_free_decoded", [("free", 0, 0, 4, False)])
    phase("probe_cleanup", [("free", 0, 0, 3, False), ("free", 0, 0, 2, False), ("free", 0, 0, 0, False)])
    selected = PHASES[6:-1]
    if variant:
        selected = selected[:selected.index(variant["failure_phase"]) + 1]
    for name in selected:
        if name in {"url_handle_failure", "http_handle_failure"}:
            phase(name, [("calloc", 1, 128, 0, True)])
        elif name == "url_decode_failure":
            base = last
            phase(name, [("calloc", 1, 128, 0, False), ("strdup", 1, 12, 0, False), ("free", 0, 0, 0, False),
                         ("malloc", 1, 9, 0, True), ("free", 0, 0, base + 2, False),
                         ("free", 0, 0, base + 1, False), ("free", 0, 0, 0, False)])
        else:
            successful(name)
    phase("global_cleanup", [("free", 0, 0, 1, False)])
    count = variant["completed_cases"] if variant else 3
    return {"synthetic_protocol_only": True, "schema_version": 1, "suite": "ffutils_alloc",
            "status": "semantic_failure" if variant else "passed", "callback_error": "",
            "error": "123: " + variant["expected_assertion"] if variant else "",
            "curl_version_number": 0x080500, "curl_version": "8.5.0", "wx_initialization": "none",
            "global_initialized": True, "global_cleanup_completed": True,
            "event_capacity": 65536, "allocation_capacity": 8192,
            "cases": count, "assertions": sum(ASSERTIONS_PER_CASE[:count]) + int(bool(variant)),
            "injected_failures": count + 1 if variant else 3,
            "http_no_pending_connection": "http_handle_failure" in selected,
            "http_requests": int("http_handle_restored" in selected), "events": events, "phases": phases}


def log_text(variant=None):
    count = variant["completed_cases"] if variant else 3
    output = ["/synthetic/not-executed/test_ffutils_alloc",
              "NATIVE_ENV curl=8.5.0 version_num=525568 wx_sdk=wxGTK wx_initialization=none allocator=curl_global_init_mem"]
    total = 0
    for name, assertions in zip(CASES[:count], ASSERTIONS_PER_CASE[:count]):
        total += assertions
        output += ["CASE " + name, f"CASE_ASSERTIONS {name} count={assertions} total={total}"]
    output.append("FAIL ffutils_alloc: 123: " + variant["expected_assertion"] if variant else
                  f"PASS ffutils_alloc cases={count} assertions={total}")
    return "\n".join(output) + "\n"


def reject(function):
    try: function()
    except (RuntimeError, ValueError, KeyError, TypeError): return
    raise AssertionError("Expected an admission rejection")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--assessor", type=Path, help="Optional exact unchanged shared assessor; only its pure log reader is called")
    args = parser.parse_args()
    checks = []
    def check(name, function):
        function(); checks.append({"name": name, "status": "passed", "native_execution": False})
    positive = synthetic_trace()
    check("synthetic_callback_ledger_and_selected_sequences", lambda: validate_data(positive, completed_cases=3))
    for variant in VARIANTS:
        check("synthetic_control_prefix_" + variant["name"],
              lambda variant=variant: validate_data(synthetic_trace(variant), completed_cases=variant["completed_cases"], variant=variant))
    def corrupted(label, edit):
        data = copy.deepcopy(positive); edit(data)
        check(label, lambda: reject(lambda: validate_data(data, completed_cases=3)))
    corrupted("different_sdk_rejected", lambda data: data.update(curl_version_number=0x080600))
    corrupted("callback_admission_error_rejected", lambda data: data.update(callback_error="synthetic unsupported sequence"))
    corrupted("wrong_failure_size_rejected", lambda data: data["events"][data["phases"][6]["begin"]].update(size=129))
    corrupted("unknown_free_rejected", lambda data: data["events"][-1].update(old_id=999999))
    corrupted("incomplete_cleanup_rejected", lambda data: data.update(global_cleanup_completed=False))
    corrupted("extra_callback_occurrence_rejected", lambda data: data["events"].append(dict(data["events"][-1])))
    corrupted("connection_on_failed_handle_rejected", lambda data: data.update(http_no_pending_connection=False))
    corrupted("extra_restoration_request_rejected", lambda data: data.update(http_requests=2))
    good = {"returncode": 0, "timed_out": False, "interrupted": None}
    check("synthetic_positive_assertion_census", lambda: run.validate_positive(log_text(), good))
    for variant in VARIANTS:
        receipt = dict(good, returncode=1)
        check("synthetic_exact_failure_" + variant["name"], lambda variant=variant, receipt=receipt:
              run.validate_mutation(log_text(variant), receipt, variant))
    check("admission_exit_cannot_kill_control", lambda: reject(lambda:
          run.validate_mutation(log_text(VARIANTS[0]), dict(good, returncode=4), VARIANTS[0])))
    check("interrupt_cannot_kill_control", lambda: reject(lambda:
          run.validate_mutation(log_text(VARIANTS[0]), dict(good, returncode=1, interrupted="synthetic"), VARIANTS[0])))
    check("wrong_assertion_cannot_kill_control", lambda: reject(lambda:
          run.validate_mutation(log_text(VARIANTS[0]).replace("init_failure_result == encoded", "unrelated"), dict(good, returncode=1), VARIANTS[0])))
    with tempfile.TemporaryDirectory(prefix="ffutils-alloc-synthetic-") as temporary:
        folder = Path(temporary)
        duplicate = folder / "duplicate.json"
        duplicate.write_text('{"schema_version":1,"schema_version":1}')
        check("duplicate_trace_json_key_rejected", lambda: reject(lambda: validate_file(duplicate, completed_cases=3)))
        raw = {"files": [{"file": str(SOURCE), "lines": [{"line_number": line, "count": 1} for line in (479, 485, 520)],
                          "functions": [{"start_line": 475, "execution_count": 4}, {"start_line": 491, "execution_count": 2}]}]}
        raw_path = folder / "synthetic.gcov.json.gz"
        with gzip.open(raw_path, "wt") as stream: json.dump(raw, stream)
        check("synthetic_selected_guard_counter_contract", lambda: run.require_guard_lines(folder))
        raw["files"][0]["lines"][1]["count"] = 0
        with gzip.open(raw_path, "wt") as stream: json.dump(raw, stream)
        check("unexecuted_decode_guard_rejected", lambda: reject(lambda: run.require_guard_lines(folder)))
        if args.assessor:
            spec = importlib.util.spec_from_file_location("unchanged_shared_assessor", args.assessor.resolve())
            assessor = importlib.util.module_from_spec(spec); spec.loader.exec_module(assessor)
            log = folder / "synthetic-bare.log"; log.write_text(log_text())
            check("unchanged_shared_bare_command_parser_accepts_synthetic_protocol",
                  lambda: assessor.exact_log(log, "/synthetic/not-executed/test_ffutils_alloc", "synthetic ffutils_alloc"))
            log.write_text(log_text().replace("/synthetic/not-executed/test_ffutils_alloc\n", "/synthetic/not-executed/test_ffutils_alloc --invalid-argument\n", 1))
            check("unchanged_shared_parser_rejects_extra_actual_argument", lambda: reject(lambda:
                  assessor.exact_log(log, "/synthetic/not-executed/test_ffutils_alloc", "synthetic ffutils_alloc")))
    original = SOURCE.read_bytes().decode("utf-8")
    def anchors():
        for variant in VARIANTS:
            changed = mutated_source(original, variant)
            if changed.replace(variant["after"], variant["before"], 1) != original:
                raise AssertionError("Control changed more than its exact anchor")
    check("three_unique_reversible_whole_source_anchors", anchors)
    def inventory():
        actual = json.loads((HERE / "source-obligations.json").read_text())
        if actual != build_inventory() or actual["explicit_body_census"]["total"] != 35:
            raise AssertionError("Original inventory lost obligations")
        for name, expected in TARGET_HASHES.items():
            if digest(ROOT / name) != expected: raise AssertionError("Original source changed")
    check("all_35_original_body_obligations_retained", inventory)
    report = {"schema_version": 1, "status": "passed", "scope": "synthetic_protocol_and_source_checks_only",
              "native_compilation": False, "native_execution": False, "coverage_credit": False,
              "checks": checks, "check_count": len(checks),
              "suite_inputs_sha256": {str(path.relative_to(ROOT)): digest(path) for path in sorted(HERE.rglob("*"))
                                       if path.is_file() and "__pycache__" not in path.parts},
              "shared_assessor": {"path": str(args.assessor.resolve()), "sha256": digest(args.assessor)} if args.assessor else None}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": "passed", "synthetic_checks": len(checks), "native_execution": False}))


if __name__ == "__main__":
    main()
