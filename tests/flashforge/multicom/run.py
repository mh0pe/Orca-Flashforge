#!/usr/bin/env python3
"""Shared original-source native test execution helpers, recovered after reset."""
from __future__ import annotations
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "src/slic3r/GUI/FlashForge"


def execute(command, log, *, cwd, env, timeout=180, expected_code=0):
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w") as stream:
        stream.write(shlex.join(list(map(str, command))) + "\n")
        stream.flush()
        try:
            result = subprocess.run(command, cwd=cwd, env=env, text=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    timeout=timeout, check=False)
        except subprocess.TimeoutExpired as error:
            if error.stdout:
                stream.write(error.stdout.decode(errors="replace") if isinstance(error.stdout, bytes) else error.stdout)
            stream.write(f"\nTIMEOUT after {timeout} seconds\n")
            raise
        stream.write(result.stdout)
    if result.returncode != expected_code:
        raise RuntimeError(f"Command returned {result.returncode}; see {log}:\n{result.stdout[-6000:]}")
    return result.stdout


def wx_flags(prefix=None):
    if prefix is not None:
        prefix = Path(prefix)
        include = prefix / "usr/include/wx-3.2"
        configs = sorted((prefix / "usr/lib").glob("*/wx/include/gtk*-unicode-3.2"))
        if not include.exists() or len(configs) != 1:
            raise RuntimeError(f"Expected real wxWidgets headers and one GTK config under {prefix}")
        return [f"-I{include}", f"-I{configs[0]}", "-D__WXGTK__"], ["-lwx_baseu-3.2", "-lwx_gtk3u_core-3.2"]
    config = shutil.which("wx-config")
    if config is None: raise RuntimeError("wx-config or --deps-prefix with actual wxWidgets packages is required")
    return (shlex.split(subprocess.check_output([config, "--cxxflags"], text=True)),
            shlex.split(subprocess.check_output([config, "--libs", "base,core"], text=True)))


def initialization(build):
    header = (SOURCE / "FlashNetworkIntfc.h").read_text()
    fields = re.findall(r"decltype\(&fnet_\w+\)\s+(\w+)\s*;", header)
    if not fields or len(fields) != len(set(fields)): raise RuntimeError("Network pointer declaration inventory is invalid")
    text = ": " + ",\n  ".join(f"{field}(nullptr)" for field in fields)
    (Path(build) / "network_initializers.inc").write_text(text + ",\n  m_isOk(true)\n")


def coverage_summary(report):
    with gzip.open(report, "rt") as stream: data = json.load(stream)
    files = [f for f in data["files"] if Path(f["file"]).resolve() == SOURCE / "MultiComUtils.cpp"]
    if len(files) != 1: raise RuntimeError("Expected original MultiComUtils coverage record")
    lines = {}
    for line in files[0]["lines"]: lines[line["line_number"]] = lines.get(line["line_number"], 0) + line["count"]
    branches = [b for l in files[0]["lines"] for b in l.get("branches", [])]
    return {"lines": len(lines), "covered_lines": sum(c > 0 for c in lines.values()),
            "branches": len(branches), "covered_branches": sum(b["count"] > 0 for b in branches),
            "uncovered_lines": [n for n,c in lines.items() if not c], "branch_exclusions": []}


if __name__ == "__main__":
    raise SystemExit("The previous MultiComUtils suite needs reconstruction; helpers alone do not establish a coverage result.")
