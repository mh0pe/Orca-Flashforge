"""Coverage helpers: frozen source binding, real commands and unfiltered gcov."""
from __future__ import annotations
import gzip
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BASELINE = json.loads((Path(__file__).parent / "baseline.json").read_text())


def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def bind_source(paths):
    hashes = {}
    for path in paths:
        path = Path(path).resolve()
        relative = str(path.relative_to(ROOT))
        frozen = subprocess.check_output(["git", "show", BASELINE["fork_commit"] + ":" + relative], cwd=ROOT)
        if frozen != path.read_bytes(): raise RuntimeError("Original source binding failed: " + relative)
        hashes[relative] = digest(path)
    return hashes


def run(argv, log, *, cwd=ROOT, env=None, timeout=240, expected_code=0):
    log = Path(log); log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w") as output:
        output.write(shlex.join(list(map(str, argv))) + "\n"); output.flush()
        try:
            result = subprocess.run(argv, cwd=cwd, env=env, text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            if error.stdout: output.write(error.stdout.decode(errors="replace") if isinstance(error.stdout, bytes) else error.stdout)
            raise
        output.write(result.stdout)
    if result.returncode != expected_code:
        raise RuntimeError(f"Command returned {result.returncode}; see {log}:\n{result.stdout[-4500:]}")
    return result.stdout


def changed_ranges(path):
    relative = str(Path(path).resolve().relative_to(ROOT))
    patch = subprocess.check_output(["git", "diff", "--no-ext-diff", "--no-renames", "--unified=0",
        BASELINE["content_reference"], BASELINE["fork_commit"], "--", relative], cwd=ROOT, text=True)
    return [(int(start), int(start) + int(count or 1) - 1)
            for start, count in re.findall(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", patch, re.M) if int(count or 1)]


def collect(build, objects, targets, gcov="gcov", ranges=None):
    build = Path(build).resolve(); targets = {str(Path(path).resolve()) for path in targets}
    files = {}
    for obj in objects:
        run([gcov, "--json-format", "--branch-probabilities", "--branch-counts", str(obj)], build / (Path(obj).stem + "-gcov.log"), cwd=build)
        raw = json.loads(gzip.decompress((build / (Path(obj).stem + ".gcov.json.gz")).read_bytes()))
        for file in raw["files"]:
            path = Path(file["file"])
            if not path.is_absolute(): path = ROOT / path
            path = path.resolve()
            if str(path) not in targets: continue
            entry = files.setdefault(str(path.relative_to(ROOT)), {"lines": {}, "branches": [], "functions": {}})
            for line in file["lines"]:
                n = line["line_number"]
                if ranges is not None and not any(a <= n <= b for a,b in ranges): continue
                entry["lines"][n] = entry["lines"].get(n,0) + line["count"]
                entry["branches"].extend(dict(branch,line=n) for branch in line.get("branches",[]))
            for function in file.get("functions",[]):
                if ranges is not None and not any(function["start_line"] <= b and function["end_line"] >= a for a,b in ranges): continue
                key=function["name"];entry["functions"][key]=entry["functions"].get(key,0)+function["execution_count"]
    metrics = {}
    for path,entry in files.items():
        metrics[path] = {"lines":len(entry["lines"]),"covered_lines":sum(c>0 for c in entry["lines"].values()),
            "uncovered_lines":sorted(n for n,c in entry["lines"].items() if not c),
            "branches":len(entry["branches"]),"covered_branches":sum(b["count"]>0 for b in entry["branches"]),
            "uncovered_throw_branches":sum(not b["count"] and b.get("throw",False) for b in entry["branches"]),
            "uncovered_branches":[b for b in entry["branches"] if not b["count"]],
            "functions":len(entry["functions"]),"covered_functions":sum(c>0 for c in entry["functions"].values())}
    totals = {key:sum(v[key] for v in metrics.values()) for key in
              ("lines","covered_lines","branches","covered_branches","uncovered_throw_branches","functions","covered_functions")}
    artifacts = {p.name:digest(p) for p in build.glob("*") if p.suffix in (".gcno",".gcda") or p.name.endswith(".gcov.json.gz")}
    return {"files":metrics,"totals":totals,"raw_artifacts":artifacts}
