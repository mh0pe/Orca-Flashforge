#!/usr/bin/env python3
"""Python-only admission/evidence tests; never compile or execute native FFUtils.

Synthetic compiler records and process logs below exercise rejection rules.
They are not native observations and cannot earn source coverage credit.
"""
from __future__ import annotations
import argparse
import ast
import copy
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
sys.dont_write_bytecode = True

from controls import CASES, ASSERTIONS_PER_CASE, VARIANTS, mutated_source
from inventory import ROOT, HERE, TARGET_HASHES, build_inventory, mask_noncode, close_brace
from support import digest, validate_raw, collect_coverage, assert_bindings, profile_bindings
from run import validate_positive, validate_mutation


def case_log(count):
    lines, total = [], 0
    for name, assertions in zip(CASES[:count], ASSERTIONS_PER_CASE[:count]):
        total += assertions
        lines += ["CASE " + name, f"CASE_ASSERTIONS {name} count={assertions} total={total}"]
    return "\n".join(lines) + ("\n" if lines else "")


def positive_log():
    return ("NATIVE_ENV wx=synthetic-profile port=wxGTK curl=synthetic-profile locale=C.UTF-8\n" +
            "DOMAIN capability_pid_values=65536 predicate_comparisons=262144\n" + case_log(len(CASES)) +
            f"PASS ffutils cases={len(CASES)} assertions={sum(ASSERTIONS_PER_CASE)}\n")


def raw_data():
    return {"files": [{"file": str(ROOT / "src/slic3r/GUI/FFUtils.cpp"),
                        "lines": [{"line_number": 35, "count": 1, "branches": [{"count": 1, "fallthrough": True}, {"count": 0, "throw": True}]}],
                        "functions": [{"name": "synthetic-not-native", "start_line": 32, "start_column": 1,
                                       "end_line": 38, "end_column": 2, "execution_count": 1}]}]}


def put_raw(folder, data):
    path = folder / "synthetic.gcov.json.gz"
    with gzip.open(path, "wt") as stream: json.dump(data, stream)
    return path


class PreparationChecks(unittest.TestCase):
    def test_python_sources_parse_without_execution(self):
        for path in HERE.glob("*.py"): ast.parse(path.read_text(), filename=str(path))

    def test_target_identities_match_frozen_production(self):
        assert_bindings(ROOT, TARGET_HASHES, "original")

    def test_serialized_inventory_reproduces_exactly(self):
        self.assertEqual(json.loads((HERE / "source-obligations.json").read_text()), build_inventory())

    def test_all_35_bodies_and_seven_unlinked_methods_remain(self):
        inventory = build_inventory()
        bodies = [item for file in inventory["files"] for item in file["obligations"]]
        self.assertEqual(len(bodies), 35)
        self.assertEqual(sum(item["kind"] == "LAMBDA" for item in bodies), 3)
        self.assertEqual(sum(item["kind"] == "INLINE_CONSTRUCTOR" for item in bodies), 2)
        self.assertEqual(sum(item["planned_lane"] == "explicit_unmeasured_application_or_platform_obligation" for item in bodies), 7)
        self.assertEqual({item.get("platform") for item in inventory["platform_obligations"] if "platform" in item},
                         {"windows", "macos", "linux_other"})
        self.assertFalse(inventory["native_execution"])
        self.assertFalse(inventory["complete_source_inventory"])
        self.assertTrue(all(file["parse_valid"] is None for file in inventory["files"]))

    def test_body_hashes_and_full_extent_braces_are_bound(self):
        for file in build_inventory()["files"]:
            source = (ROOT / file["path"]).read_text()
            rows = source.splitlines(keepends=True)
            for item in file["obligations"]:
                for field, expected in (("definition_extent", "definition_sha256"), ("body_extents", "body_sha256")):
                    extent = item[field][0] if field == "body_extents" else item[field]
                    offsets = [sum(map(len, rows[:point["line"]-1])) + point["column"] - 1 for point in (extent["start"], extent["end"])]
                    text = source[slice(*offsets)]
                    self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), item[expected])
                    if field == "body_extents":
                        self.assertEqual(close_brace(mask_noncode(text), 0), len(text))

    def test_comments_and_strings_cannot_add_body_braces(self):
        text = '{ "}"; \'{\'; /* } */ // {\n {} }'
        self.assertEqual(close_brace(mask_noncode(text), 0), len(text))

    def test_fixture_case_census_is_literal_and_ordered(self):
        fixture = (HERE / "test_ffutils.cpp").read_text()
        self.assertEqual(re.findall(r'finish\("([^"\n]+)"\);', fixture), CASES)
        self.assertEqual(len(CASES), 27)
        self.assertEqual(len(ASSERTIONS_PER_CASE), 27)
        self.assertEqual(sum(ASSERTIONS_PER_CASE), 262365)

    def test_controls_are_ten_unique_exact_source_edits(self):
        source = (ROOT / "src/slic3r/GUI/FFUtils.cpp").read_text()
        self.assertEqual(len(VARIANTS), 10)
        self.assertEqual(len({item["name"] for item in VARIANTS}), 10)
        for item in VARIANTS:
            changed = mutated_source(source, item)
            self.assertNotEqual(changed, source)
            self.assertEqual(changed.replace(item["after"], item["before"], 1), source)

    def test_nonunique_and_missing_control_anchors_reject(self):
        with self.assertRaises(ValueError): mutated_source("aa", {"before": "a", "after": "b", "name": "synthetic"})
        with self.assertRaises(ValueError): mutated_source("aa", {"before": "z", "after": "b", "name": "synthetic"})

    def test_every_expected_assertion_is_in_actual_fixture(self):
        fixture = (HERE / "test_ffutils.cpp").read_text()
        for item in VARIANTS: self.assertIn("CHECK(" + item["expected_assertion"] + ");", fixture)

    def test_complete_positive_log_schema_is_accepted_only_as_synthetic_check(self):
        self.assertEqual(validate_positive(positive_log(), {"returncode": 0, "timed_out": False}), (27, 262365))

    def test_changed_assertion_census_rejects(self):
        output = positive_log().replace("count=262144", "count=262143")
        with self.assertRaises(RuntimeError): validate_positive(output, {"returncode": 0, "timed_out": False})

    def test_reordered_cases_reject(self):
        output = positive_log().replace("CASE printer_catalog", "CASE wrong_case")
        with self.assertRaises(RuntimeError): validate_positive(output, {"returncode": 0, "timed_out": False})

    def test_positive_timeout_and_framework_failure_reject(self):
        with self.assertRaises(RuntimeError): validate_positive(positive_log(), {"returncode": 0, "timed_out": True})
        with self.assertRaises(RuntimeError): validate_positive(positive_log() + "Gtk-CRITICAL: synthetic\n", {"returncode": 0, "timed_out": False})

    def test_mutation_requires_exact_assertion_and_case_prefix(self):
        item = VARIANTS[8]
        output = case_log(item["completed_cases"]) + "FAIL ffutils: 123: " + item["expected_assertion"] + "\n"
        self.assertEqual(validate_mutation(output, {"returncode": 1, "timed_out": False}, item), output.splitlines()[-1])
        with self.assertRaises(RuntimeError): validate_mutation(output.replace(item["expected_assertion"], "wrong assertion"), {"returncode": 1, "timed_out": False}, item)
        with self.assertRaises(RuntimeError): validate_mutation(output.replace("CASE printer_catalog", "CASE different"), {"returncode": 1, "timed_out": False}, item)

    def test_mutation_harness_failure_and_wrong_exit_reject(self):
        item = VARIANTS[0]
        output = case_log(item["completed_cases"]) + "FAIL ffutils: 123: " + item["expected_assertion"] + "\n"
        with self.assertRaises(RuntimeError): validate_mutation(output, {"returncode": 3, "timed_out": False}, item)
        with self.assertRaises(RuntimeError): validate_mutation(output + "HARNESS_ERROR ffutils: synthetic\n", {"returncode": 1, "timed_out": False}, item)

    def test_valid_raw_keeps_exception_branch_and_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); raw = put_raw(folder, raw_data()); before = digest(raw)
            receipt = validate_raw(folder)
            self.assertEqual(receipt["status"], "passed")
            observed = collect_coverage(folder, build_inventory())
            item = observed["src/slic3r/GUI/FFUtils.cpp"]
            self.assertEqual(item["raw_branches"], 2)
            self.assertEqual(item["uncovered_throw_branches"], 1)
            self.assertEqual(item["branch_exclusions"], [])
            self.assertEqual(digest(raw), before)

    def test_negative_line_function_and_branch_each_fail_without_rewriting(self):
        for kind in ("line", "function", "branch"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                data = raw_data(); file = data["files"][0]
                if kind == "line": file["lines"][0]["count"] = -1
                elif kind == "function": file["functions"][0]["execution_count"] = -1
                else: file["lines"][0]["branches"][0]["count"] = -1
                folder = Path(tmp); raw = put_raw(folder, data); before = digest(raw)
                with self.assertRaises(RuntimeError): validate_raw(folder)
                self.assertEqual(digest(raw), before)
                receipt = json.loads((folder / "raw-counter-validation.json").read_text())
                self.assertEqual(receipt["status"], "failed")
                self.assertFalse(receipt["negative_counts_ignored"])

    def test_boolean_and_noninteger_counter_values_reject(self):
        for value in (True, 1.5, "1"):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                data = raw_data(); data["files"][0]["lines"][0]["count"] = value
                folder = Path(tmp); put_raw(folder, data)
                with self.assertRaises(RuntimeError): validate_raw(folder)

    def test_no_raw_evidence_cannot_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError): validate_raw(Path(tmp))

    def test_missing_emission_retains_both_header_bodies(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); put_raw(folder, raw_data())
            output = collect_coverage(folder, build_inventory())
            header = output["src/slic3r/GUI/FFUtils.hpp"]
            self.assertEqual(header["explicit_body_count"], 2)
            self.assertEqual(header["body_observation_counts"], {"no_emitted_function_candidate": 2})
            self.assertFalse(header["line_denominator_available"])
            self.assertFalse(header["empty_denominator_is_coverage_success"])

    def test_all_unlinked_bodies_remain_in_observation_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); put_raw(folder, raw_data())
            output = collect_coverage(folder, build_inventory())
            self.assertEqual(sum(item["explicit_body_count"] for item in output.values()), 35)
            bodies = output["src/slic3r/GUI/FFUtils.cpp"]["body_observations"]
            unlinked = [item for item in bodies if item["planned_lane"] == "explicit_unmeasured_application_or_platform_obligation"]
            self.assertEqual(len(unlinked), 7)
            self.assertTrue(all(item["status"] == "no_emitted_function_candidate" for item in unlinked))

    def test_source_binding_drift_rejects(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); path = folder / "source.cpp"; path.write_bytes(b"original")
            bindings = {path.name: digest(path)}
            assert_bindings(folder, bindings, "synthetic")
            path.write_bytes(b"changed")
            with self.assertRaises(RuntimeError): assert_bindings(folder, bindings, "synthetic")

    def test_raw_profile_inventory_detects_added_positive_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp); (folder / "original.gcda").write_bytes(b"synthetic")
            before = profile_bindings(folder)
            (folder / "extra.gcda").write_bytes(b"synthetic")
            self.assertNotEqual(profile_bindings(folder), before)
            (folder / "mutants").mkdir(); (folder / "mutants/control.gcda").write_bytes(b"synthetic")
            self.assertNotIn("mutants/control.gcda", profile_bindings(folder))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PreparationChecks)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    receipt = {
        "schema_version": 1, "status": "passed" if result.wasSuccessful() else "failed",
        "scope": "Python-only source/admission/evidence preparation checks",
        "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
        "native_compilation": False, "native_execution": False, "source_coverage_credit": False,
        "synthetic_counter_and_log_examples_are_native_evidence": False,
        "source_sha256": dict(TARGET_HASHES),
        "suite_sha256": {str(path.relative_to(HERE)): digest(path) for path in sorted(HERE.rglob("*"))
                         if path.is_file() and "__pycache__" not in path.relative_to(HERE).parts},
        "check_ids": unittest.defaultTestLoader.getTestCaseNames(PreparationChecks),
        "failure_details": [{"test": str(test), "traceback": detail} for test, detail in [*result.failures, *result.errors]],
    }
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    args.receipt.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({key: receipt[key] for key in ("status", "tests_run", "failures", "errors", "native_execution", "source_coverage_credit")}, indent=2))
    return int(not result.wasSuccessful())


if __name__ == "__main__":
    raise SystemExit(main())
