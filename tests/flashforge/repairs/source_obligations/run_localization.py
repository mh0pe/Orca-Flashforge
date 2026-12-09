#!/usr/bin/env python3
"""Measure repaired localization code without modifying frozen baseline evidence."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import coverage
import et_xmlfile
import openpyxl
import polib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASE = "4b84d2ceaae6958d71c82ad85572c92e63fdf8d3"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    args = parser.parse_args()
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=False)
    source = ROOT / "localization/tools"
    before = {p.name: sha(p) for p in source.glob("*.py")}
    os.environ["FF_TEST_TMP"] = str(build)
    os.environ["FF_LOCALIZATION_SOURCE"] = str(source)
    sys.dont_write_bytecode = True
    cov = coverage.Coverage(branch=True, source=[str(source)],
                            data_file=str(build / ".coverage"), config_file=False)
    cov.start()
    spec = importlib.util.spec_from_file_location("repair_localization_tests", HERE / "test_localization_repairs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(module))
    cov.stop()
    cov.save()
    (build / "tests.log").write_text(log.getvalue())
    cov.json_report(outfile=str(build / "coverage.json"), pretty_print=True)
    with (build / "coverage.txt").open("w") as output:
        cov.report(file=output, show_missing=True)
    measured = json.loads((build / "coverage.json").read_text())
    controls = []
    for name, filename, testname, expected_failure, required_xml_backend in [
        ("restore-blank-source-defect", "convertXlsxToMultiPo.py",
         "test_multi_language_blank_source_is_skipped_before_decoding", "AttributeError", None),
        ("restore-nonprogress-loop", "AutoMergeXlsx.py",
         "test_long_word_uses_one_continuation_line", "DeadlineExceeded", None),
        ("restore-po-export-cr-loss", "convertPoToXlsx.py",
         "test_po_export_preserves_control_characters_in_cell_text",
         "PO export changed worksheet cell text", "et_xmlfile.xmlfile"),
        ("restore-unfinished-export-cr-loss", "AutoGetUnfinishedXlsx.py",
         "test_unfinished_export_preserves_control_characters_in_cell_text",
         "Unfinished export changed worksheet cell text", "et_xmlfile.xmlfile"),
    ]:
        directory = build / "controls" / name
        candidate = directory / "source"
        shutil.copytree(source, candidate, ignore=shutil.ignore_patterns("__pycache__"))
        original = subprocess.check_output(["git", "show", BASE + ":localization/tools/" + filename], cwd=ROOT)
        (candidate / filename).write_bytes(original)
        env = dict(os.environ, FF_LOCALIZATION_SOURCE=str(candidate))
        if required_xml_backend == "et_xmlfile.xmlfile":
            env["OPENPYXL_LXML"] = "False"
        command = [sys.executable, "-W", "ignore::ResourceWarning", str(HERE / "test_localization_repairs.py"),
                   "RepairedLocalizationTests." + testname]
        execution = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, timeout=30)
        (directory / "test.log").write_text(execution.stdout)
        backend = next((line.split("=", 1)[1] for line in execution.stdout.splitlines()
                        if line.startswith("FF_LOCALIZATION_XML_BACKEND=")), None)
        controls.append({"name": name, "command": command, "returncode": execution.returncode,
                         "expected_failure": expected_failure,
                         "xml_backend": backend, "required_xml_backend": required_xml_backend,
                         "rejected": execution.returncode == 1 and expected_failure in execution.stdout
                                     and (required_xml_backend is None or backend == required_xml_backend),
                         "source_sha256": sha(candidate / filename), "log_sha256": sha(directory / "test.log")})
    assert before == {p.name: sha(p) for p in source.glob("*.py")}, "Tests modified production files"
    versions = {"python": sys.version, "coverage": coverage.__version__,
                "openpyxl": openpyxl.__version__, "polib": polib.__version__,
                "et_xmlfile": et_xmlfile.__version__}
    if openpyxl.LXML:
        import lxml
        versions["lxml"] = lxml.__version__
    report = {
        "schema_version": 1,
        "status": "passed" if result.wasSuccessful() and all(c["rejected"] for c in controls) else "failed",
        "source_kind": "repaired_production", "historical_base": BASE,
        "checkout_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "source_sha256": before,
        "test_sha256": {str(p.relative_to(ROOT)): sha(p) for p in [
            Path(__file__), HERE / "test_localization_repairs.py",
            ROOT / "tests/flashforge/localization/test_localization.py"]},
        "versions": versions,
        "xml_backend": {"lxml_enabled": openpyxl.LXML,
                        "xmlfile_module": openpyxl.xml.functions.xmlfile.__module__,
                        "defusedxml_enabled": openpyxl.DEFUSEDXML,
                        "OPENPYXL_LXML": os.environ.get("OPENPYXL_LXML")},
        "cases": result.testsRun,
        "failures": [str(t) + ": " + detail for t, detail in result.failures],
        "errors": [str(t) + ": " + detail for t, detail in result.errors],
        "coverage": measured["totals"],
        "files": {name: {"summary": data["summary"], "missing_lines": data["missing_lines"],
                         "missing_branches": data["missing_branches"], "excluded_lines": data["excluded_lines"]}
                  for name, data in measured["files"].items()},
        "controls": controls,
        "historical_coverage_credited": False,
        "whole_custom_source_coverage_complete": False,
        "eligible_for_rebase": False,
        "limitations": [
            "This is a new measurement of repaired source, not coverage earned by the frozen original source.",
            "The retained characterization suite still records unrelated original localization defects.",
            "Only the two repaired behavioral expectations are superseded in the new derived suite.",
            "Fixture worksheet XML encodes CR as a character reference with either openpyxl writer; the exact production escaping expectation is unchanged.",
            "Opening the fixture directory as a file must raise the native precise error: PermissionError/EACCES on Windows, IsADirectoryError/EISDIR on POSIX; destination bytes remain unchanged.",
            "The repaired measurement includes the shared XlsxWriter module and exporter regressions; its 13-file source denominator is separate from retained 12-file 587-statement/272-arc snapshots.",
            "Both original exporter controls explicitly require the stdlib XML backend where CR loss was demonstrated, independent of the positive run's selected backend.",
            "ResourceWarning diagnostics from historical unclosed streams are not application stderr failures; mutation subprocesses explicitly retain Python's usual ignore policy for that warning category.",
        ],
    }
    report["artifact_sha256"] = {name: sha(build / name) for name in [".coverage", "coverage.json", "coverage.txt", "tests.log"]}
    (build / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ["status", "cases", "failures", "errors", "versions", "xml_backend", "coverage", "controls"]}, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
