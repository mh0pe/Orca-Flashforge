#!/usr/bin/env python3
"""Read-only integrity checks for native localization artifact retention."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import coverage


BASE = "4b84d2ceaae6958d71c82ad85572c92e63fdf8d3"
CONTROL_FILES = {
    "restore-blank-source-defect": "convertXlsxToMultiPo.py",
    "restore-nonprogress-loop": "AutoMergeXlsx.py",
    "restore-po-export-cr-loss": "convertPoToXlsx.py",
    "restore-unfinished-export-cr-loss": "AutoGetUnfinishedXlsx.py",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def basename(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def verify(directory: Path, repo: Path) -> dict:
    source = repo / "localization/tools"
    report = json.loads((directory / "results.json").read_text())
    exported = json.loads((directory / "coverage.json").read_text())
    assert report["status"] == "passed" and report["cases"] == 45
    assert coverage.__version__ == report["versions"]["coverage"]
    assert len(report["source_sha256"]) == 13
    for name, expected in report["source_sha256"].items():
        assert sha(source / name) == expected, name
    for name, expected in report["artifact_sha256"].items():
        assert sha(directory / name) == expected, name

    database = directory / ".coverage"
    database_before = sha(database)
    original_data = coverage.CoverageData(basename=str(database))
    original_data.read()
    measured = list(original_data.measured_files())
    assert len(measured) == 13
    assert {basename(name) for name in measured} == set(report["source_sha256"])

    # Use coverage's own parser to normalize physical multiline arcs, rather
    # than comparing its raw database arcs with normalized JSON arcs directly.
    with tempfile.TemporaryDirectory(prefix="orca-native-coverage-reanalysis-") as tmp:
        cov = coverage.Coverage(
            data_file=str(Path(tmp) / "mapped.coverage"),
            config_file=False,
            branch=True,
            source=[str(source)],
        )
        cov.get_data().update(
            original_data, map_path=lambda name: str(source / basename(name))
        )
        destination = Path(tmp) / "reexport.json"
        cov.json_report(outfile=str(destination))
        actual = json.loads(destination.read_text())
    expected_files = {basename(k): v for k, v in exported["files"].items()}
    actual_files = {basename(k): v for k, v in actual["files"].items()}
    assert expected_files.keys() == actual_files.keys()
    for name in expected_files:
        for key in (
            "executed_lines", "missing_lines", "excluded_lines",
            "executed_branches", "missing_branches", "summary",
        ):
            assert expected_files[name][key] == actual_files[name][key], (name, key)
    assert exported["totals"] == actual["totals"] == report["coverage"]
    assert sha(database) == database_before

    controls = []
    assert {row["name"] for row in report["controls"]} == set(CONTROL_FILES)
    for row in report["controls"]:
        assert row["rejected"] and row["returncode"] == 1
        changed = CONTROL_FILES[row["name"]]
        original = subprocess.check_output(
            ["git", "show", BASE + ":localization/tools/" + changed], cwd=repo
        )
        original_sha = hashlib.sha256(original).hexdigest()
        assert original_sha == row["source_sha256"]
        control = directory / "controls" / row["name"]
        assert sha(control / "test.log") == row["log_sha256"]
        copies = {p.name: sha(p) for p in (control / "source").glob("*.py")}
        assert copies.keys() == report["source_sha256"].keys()
        expected = dict(report["source_sha256"], **{changed: original_sha})
        assert copies == expected, row["name"]
        controls.append({
            "name": row["name"],
            "verified_python_files": len(copies),
            "restored_file": changed,
            "restored_source_sha256": original_sha,
            "log_sha256": row["log_sha256"],
        })

    return {
        "status": "passed",
        "artifact_directory": str(directory),
        "report_sha256": sha(directory / "results.json"),
        "coverage_database_sha256": database_before,
        "coverage_version": coverage.__version__,
        "database_reanalysis_matches_all_file_lines_and_arcs": True,
        "database_bytes_unchanged": True,
        "source_files": len(measured),
        "covered_statements": actual["totals"]["covered_lines"],
        "statement_denominator": actual["totals"]["num_statements"],
        "covered_branch_arcs": actual["totals"]["covered_branches"],
        "branch_arc_denominator": actual["totals"]["num_branches"],
        "control_source_copies_verified": sum(x["verified_python_files"] for x in controls),
        "controls": controls,
        "historical_coverage_credited": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    receipt = verify(args.artifact.resolve(), args.repo.resolve())
    receipt["verifier_sha256"] = sha(Path(__file__))
    with args.output.open("x") as output:
        json.dump(receipt, output, indent=2)
        output.write("\n")
    print(json.dumps({
        "status": receipt["status"],
        "artifact": str(args.artifact),
        "source_files": receipt["source_files"],
        "control_source_copies_verified": receipt["control_source_copies_verified"],
    }))


if __name__ == "__main__":
    main()
