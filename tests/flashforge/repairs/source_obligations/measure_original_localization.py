#!/usr/bin/env python3
"""Re-measure exact original tools on the current interpreter for comparison."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import coverage

ROOT = Path(__file__).resolve().parents[4]
BASE = "4b84d2ceaae6958d71c82ad85572c92e63fdf8d3"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    build = parser.parse_args().build_dir.resolve()
    build.mkdir(parents=True, exist_ok=False)
    source = build / "source"
    source.mkdir()
    paths = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", BASE, "--", "localization/tools"],
        cwd=ROOT, text=True).splitlines()
    for path in paths:
        if path.endswith(".py"):
            (source / Path(path).name).write_bytes(subprocess.check_output(
                ["git", "show", BASE + ":" + path], cwd=ROOT))
    assert len(list(source.glob("*.py"))) == 12
    os.environ["FF_LOCALIZATION_SOURCE"] = str(source)
    os.environ["FF_TEST_TMP"] = str(build)
    sys.dont_write_bytecode = True
    cov = coverage.Coverage(data_file=str(build / ".coverage"), branch=True,
                            source=[str(source)], config_file=False)
    cov.start()
    fixture = ROOT / "tests/flashforge/localization/test_localization.py"
    spec = importlib.util.spec_from_file_location("original_localization_remeasurement", fixture)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(module))
    cov.stop()
    cov.save()
    cov.json_report(outfile=str(build / "coverage.json"), pretty_print=True)
    (build / "tests.log").write_text(log.getvalue())
    measured = json.loads((build / "coverage.json").read_text())
    def sha(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    report = {
        "status": "passed" if result.wasSuccessful() else "failed",
        "base": BASE, "cases": result.testsRun,
        "python": sys.version, "coverage_version": coverage.__version__,
        "coverage": measured["totals"],
        "source_sha256": {p.name: sha(p) for p in source.glob("*.py")},
        "fixture_sha256": sha(fixture), "runner_sha256": sha(__file__),
        "purpose": "Paired current-interpreter measurement only; does not replace historical accepted reports",
        "missing": {Path(name).name: {"lines": data["missing_lines"], "branches": data["missing_branches"]}
                    for name, data in measured["files"].items() if data["missing_lines"] or data["missing_branches"]},
    }
    (build / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
