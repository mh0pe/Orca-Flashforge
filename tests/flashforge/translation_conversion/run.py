#!/usr/bin/env python3
"""Run the original translation converter with statement/branch coverage and mutations."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = ROOT / "tools/convertionTrasnlate/convertion.py"
FROZEN = "c45cc8216c184574c36873314ae7caea67c7a1ad"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    args = parser.parse_args()
    build = args.build_dir.resolve()
    if build.exists() and any(build.iterdir()):
        raise RuntimeError("Use a fresh empty build directory")
    build.mkdir(parents=True, exist_ok=True)
    path = SOURCE.relative_to(ROOT).as_posix()
    pinned = subprocess.check_output(["git", "show", FROZEN + ":" + path], cwd=ROOT)
    if SOURCE.read_bytes() != pinned:
        raise RuntimeError("Original source differs from the frozen commit")
    fixture_hashes = {p.relative_to(ROOT).as_posix(): digest(p) for p in [HERE / "test_conversion.py", Path(__file__)]}
    result = {"schema_version": 1, "status": "running", "source_commit": FROZEN, "platform": sys.platform,
              "source_sha256": {path: digest(SOURCE)}, "fixture_files_sha256": fixture_hashes,
              "production_source_modified": False, "coverage_exclusions": [], "eligible_for_rebase": False,
              "steps": [], "mutations": [], "whole_source_complete": False}

    def step(name, command, *, env=None, expected=0):
        completed = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        log = build / (name + ".log")
        log.write_text(completed.stdout + completed.stderr)
        result["steps"].append({"name": name, "command": command, "exit_code": completed.returncode,
                                "log_sha256": digest(log)})
        if completed.returncode != expected:
            raise RuntimeError(name + " failed, see " + str(log))
        return log.read_text()

    try:
        output = step("tests", [sys.executable, "-m", "coverage", "run", "--rcfile=/dev/null", "--branch",
                                "--data-file", str(build / ".coverage"), "--include", str(SOURCE),
                                "-m", "unittest", "discover", "-s", str(HERE), "-p", "test_conversion.py", "-v"])
        match = re.search(r"Ran (\d+) tests", output)
        if not match:
            raise RuntimeError("Missing unittest summary")
        result["cases_run"] = int(match[1])
        step("coverage", [sys.executable, "-m", "coverage", "json", "--rcfile=/dev/null",
                          "--data-file", str(build / ".coverage"), "--include", str(SOURCE), "-o", str(build / "coverage.json")])
        coverage = json.loads((build / "coverage.json").read_text())
        if len(coverage["files"]) != 1 or path not in coverage["files"]:
            raise RuntimeError("Coverage must identify exactly the original source")
        result["coverage"] = coverage["totals"]
        result["files"] = coverage["files"]
        positive_hash = digest(build / ".coverage")
        changes = [
            ("obsolete-filter-inverted", "ctx.find('#~') == 0", "ctx.find('#~') != 0"),
            ("blank-translation-default", 'msgstr = ""', 'msgstr = "__unexpected_default__"'),
            ("first-data-row-skipped", "range(2, worksheet.max_row + 1)", "range(3, worksheet.max_row + 1)"),
            ("comment-replaced-with-translation", "column=3, value=entry.comment", "column=3, value=entry.msgstr")]
        for name, old, new in changes:
            folder = build / "mutants" / name
            folder.mkdir(parents=True)
            text = SOURCE.read_text()
            if text.count(old) != 1:
                raise RuntimeError("Mutation must match exactly once: " + name)
            mutant = folder / "convertion.py"
            mutant.write_text(text.replace(old, new))
            env = dict(os.environ, FLASHFORGE_TRANSLATION_SOURCE=str(mutant))
            output = step("mutant-" + name, [sys.executable, "-m", "unittest", "discover", "-s", str(HERE),
                                             "-p", "test_conversion.py", "-v"], env=env, expected=1)
            if "FAIL:" not in output or "AssertionError" not in output:
                raise RuntimeError("Mutation was not rejected by a behavioral assertion: " + name)
            result["mutations"].append({"name": name, "rejected": True, "source_sha256": digest(mutant),
                                        "log_sha256": digest(build / ("mutant-" + name + ".log"))})
        if digest(build / ".coverage") != positive_hash or SOURCE.read_bytes() != pinned:
            raise RuntimeError("Positive counters or original source changed")
        for name, expected in fixture_hashes.items():
            if digest(ROOT / name) != expected:
                raise RuntimeError("Fixture changed during execution: " + name)
        for source in [HERE / "test_conversion.py", Path(__file__)]:
            shutil.copy2(source, build / source.name)
        result["artifact_sha256"] = {p.relative_to(build).as_posix(): digest(p) for p in build.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        result["whole_source_complete"] = not (coverage["totals"]["missing_lines"] or coverage["totals"]["missing_branches"])
        result["status"] = "passed"
    except Exception as error:
        result["status"] = "failed"
        result["error"] = str(error)
    (build / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ["status", "cases_run", "coverage", "error"] if key in result}, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
