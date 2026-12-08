#!/usr/bin/env python3
"""Compile selected complete production TUs using an application's emitted flags.

This Linux object-only check accepts an isolated source checkout, copies the
generated headers it needs, rewrites source/build paths, and keeps every output
inside a fresh evidence directory. It does not configure, link, run, or mutate
the parent application build.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import time


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--compdb", type=Path, required=True)
    parser.add_argument("--original-source", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2, choices=[1, 2])
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--targets", nargs="+", default=["WebGuideDialog.cpp", "PresetBundle.cpp", "FFTextCtrl.cpp", "ModelApiDialog.cpp"])
    args = parser.parse_args()
    if os.name != "posix":
        raise SystemExit("This emitted-GCC-command evidence runner requires Linux/POSIX; native CMake CI is separate")
    compdb, original, source, out = (value.resolve() for value in [args.compdb, args.original_source, args.source, args.out])
    if source == original or original in source.parents:
        raise SystemExit("Provide a separate source checkout outside the parent source tree")
    if out.exists():
        raise SystemExit(f"Evidence directory already exists: {out}")
    out.mkdir(parents=True)
    database_bytes = compdb.read_bytes()
    database_digest = hashlib.sha256(database_bytes).hexdigest()
    database = json.loads(database_bytes)
    records = []
    for target in args.targets:
        found = [entry for entry in database if Path(entry["file"]).name == target]
        if len(found) != 1:
            raise RuntimeError(f"Expected one emitted command for {target}, got {len(found)}")
        records.append(found[0])
    (out / "original-commands.json").write_text(json.dumps(records, indent=2) + "\n")
    generated_root = out / "generated"
    original_build = compdb.parent
    generated = {}
    for entry in records:
        argv = entry.get("arguments") or shlex.split(entry["command"])
        if "-include" in argv or any("cmake_pch" in value for value in argv):
            raise RuntimeError("A forced precompiled header needs explicit source isolation before this runner can use it")
        for value in argv:
            include = value[2:] if value.startswith("-I") else value
            if include.startswith(str(original_build)):
                directory = Path(include)
                if not directory.is_dir():
                    continue
                for header in directory.rglob("*"):
                    if header.is_file() and header.suffix in {".h", ".hpp", ".hxx", ".inc"}:
                        relative = header.relative_to(original_build)
                        destination = generated_root / relative
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(header, destination)
                        generated[str(relative)] = digest(destination)
                (generated_root / directory.relative_to(original_build)).mkdir(parents=True, exist_ok=True)

    def compile_one(entry: dict) -> dict:
        target = Path(entry["file"]).name
        relative = Path(entry["file"]).relative_to(original)
        translation_unit = source / relative
        source_before = digest(translation_unit)
        obj = out / (target + ".o")
        dependencies = out / (target + ".d")
        argv = entry.get("arguments") or shlex.split(entry["command"])
        argv = [value.replace(str(original), str(source)).replace(str(original_build), str(generated_root)) for value in argv]
        argv[argv.index("-o") + 1] = str(obj)
        # Dependency output changes no preprocessing or compilation semantics.
        # It makes source-root isolation and consumed header bytes reviewable.
        argv += ["-MMD", "-MF", str(dependencies)]
        started = time.monotonic()
        timed_out = False
        with (out / (target + ".log")).open("w") as log:
            process = subprocess.Popen(argv, cwd=out, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                returncode = process.wait(timeout=args.timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    returncode = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    returncode = process.wait()
        consumed = {}
        if dependencies.exists():
            text = dependencies.read_text().replace("\\\n", " ")
            for filename in shlex.split(text.split(":", 1)[1]):
                header = Path(filename)
                if not header.is_absolute():
                    header = out / header
                if header.is_file():
                    consumed[str(header.resolve())] = digest(header)
        leaked = [name for name in consumed if Path(name) == original or original in Path(name).parents]
        source_unchanged = digest(translation_unit) == source_before
        result = {
            "target": str(relative), "status": "pass" if returncode == 0 and source_unchanged and not leaked else "fail",
            "returncode": returncode, "timed_out": timed_out, "elapsed_seconds": round(time.monotonic() - started, 3),
            "argv": argv, "cwd": str(out), "source_sha256": source_before, "source_unchanged": source_unchanged,
            "parent_source_dependencies": leaked, "dependency_sha256": consumed,
            "object_sha256": digest(obj) if obj.exists() else None,
        }
        (out / (target + ".result.json")).write_text(json.dumps(result, indent=2) + "\n")
        return result

    with ThreadPoolExecutor(max_workers=args.jobs) as workers:
        results = list(workers.map(compile_one, records))
    report = {
        "schema": "orca.complete-production-tu-compilation.v1", "status": "pass" if all(row["status"] == "pass" for row in results) else "fail",
        "compile_database_sha256": database_digest, "compile_database_unchanged": digest(compdb) == database_digest,
        "original_source": str(original), "isolated_source": str(source),
        "generated_header_sha256": generated, "added_flags": ["-MMD", "-MF <owned dependency file>"],
        "jobs": args.jobs, "results": results,
        "limitations": ["Object compilation only, without linking or application execution.", "Linux native toolchain only; Windows and macOS are separate CI jobs."],
    }
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "targets": [{key: row[key] for key in ["target", "status", "returncode", "elapsed_seconds"]} for row in results]}))
    raise SystemExit(0 if report["status"] == "pass" else 1)


if __name__ == "__main__":
    main()
