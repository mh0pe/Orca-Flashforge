#!/usr/bin/env python3
"""Fresh TurboLean contracts and original-C++ protocol comparison, without coverage exclusions."""
from __future__ import annotations

import argparse
import gzip
import json
import os
from pathlib import Path
import random
import re
import shlex
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from native_support import BASELINE, ROOT, bind_source, collect, digest

PROJECT = HERE / "lean"
SOURCE = ROOT / "src/slic3r/GUI/FlashForge"
PIN = json.loads((HERE / "TOOLCHAIN_PIN.json").read_text())
THEOREMS = ["errorCode_bounded", "success_iff", "never_unsupported", "negative_is_error", "above_range_is_error"]
ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def wx_flags(prefix):
    if prefix:
        configs = sorted((prefix / "usr/lib").glob("*/wx/include/gtk*-unicode-3.2"))
        require((prefix / "usr/include/wx-3.2").is_dir() and len(configs) == 1,
                "Actual wx 3.2 headers and one GTK configuration are required")
        return [f"-I{prefix / 'usr/include'}", f"-I{prefix / 'usr/include/wx-3.2'}",
                f"-I{configs[0]}", "-D__WXGTK__"]
    config = shutil.which("wx-config")
    require(config, "Install actual wx development headers or supply --deps-prefix")
    return shlex.split(subprocess.check_output([config, "--cxxflags"], text=True))


def corpus_values():
    generator = random.Random(0x464C415348)
    values = set(range(-4096, 4097))
    values.update((-2147483648, -2147483647, 2147483646, 2147483647))
    values.update(generator.randint(-2147483648, 2147483647) for _ in range(4096))
    return sorted(values)


def axiom_dependencies(stdout):
    found = {name: [item.strip() for item in values.split(",") if item.strip()]
             for name, values in re.findall(r"'FlashForgeContracts\.(\w+)' depends on axioms: \[([^\]]*)\]", stdout)}
    for name in re.findall(r"'FlashForgeContracts\.(\w+)' does not depend on any axioms", stdout):
        require(name not in found, "Duplicate axiom-audit record: " + name)
        found[name] = []
    require(set(found) == set(THEOREMS), "Independent axiom audit must identify all five declarations")
    require(all(set(values) <= ALLOWED_AXIOMS for values in found.values()), "Unapproved theorem axiom")
    return found


def target_coverage(path):
    raw = json.loads(gzip.decompress(path.read_bytes()))
    files = [file for file in raw["files"] if Path(file["file"]).resolve() == SOURCE / "MultiComUtils.cpp"]
    require(len(files) == 1, "Expected exact original translation unit in gcov")
    functions = [function for function in files[0]["functions"]
                 if function["demangled_name"] == "Slic3r::GUI::MultiComUtils::fnetRet2ComErrno(int)"]
    require(len(functions) == 1, "Expected exact original protocol function in gcov")
    function = functions[0]
    rows = [line for line in files[0]["lines"] if line.get("function_name") == function["name"]]
    counts = {}
    for line in rows:
        counts[line["line_number"]] = counts.get(line["line_number"], 0) + line["count"]
    branches = [branch for line in rows for branch in line.get("branches", [])]
    return {"function": function["demangled_name"], "mangled_name": function["name"],
            "lines": len(counts), "covered_lines": sum(count > 0 for count in counts.values()),
            "branches": len(branches), "covered_branches": sum(branch["count"] > 0 for branch in branches),
            "start_line": function["start_line"], "end_line": function["end_line"],
            "executions": function["execution_count"], "scope": "This function only; full translation-unit data is retained separately."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--turbo-lean", type=Path, required=True)
    parser.add_argument("--turbo-source", type=Path, required=True)
    parser.add_argument("--expected-turbo-sha256", help="Optional executable digest in addition to the mandatory clean source pin")
    parser.add_argument("--deps-prefix", "--dependency-prefix", dest="deps_prefix", type=Path)
    parser.add_argument("--lean", default="lean")
    parser.add_argument("--lake", default="lake")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "g++"))
    parser.add_argument("--gcov", default="gcov")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    require(not build.exists() or not any(build.iterdir()), "Use a fresh empty result directory")
    build.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TURBO_LEAN_HOME=str(build / "turbo-cas"), TURBO_LEAN_TELEMETRY="off", DO_NOT_TRACK="1")
    result = {"schema_version": 1, "status": "running", "platform": sys.platform, "fork_commit": BASELINE["fork_commit"],
              "source_commit": BASELINE["fork_commit"], "kernel_engine": "standard", "theorems": [], "steps": [],
              "eligible_for_rebase": False, "complete_source_inventory": False,
              "universal_cpp_refinement_proved": False, "branch_exclusions": [], "source_exclusions": [],
              "scope": "Five independent Lean error-mapping properties plus a finite original-C++ comparison.",
              "recovery": "Reconstructed from retained descriptions after workspace loss. Every reported result is freshly executed.",
              "limits": ["Kernel theorems concern the Lean definition, not automatically imported C++.",
                         "Native comparison is finite over signed 32-bit inputs; it is not a universal equivalence proof.",
                         "Only the target function is linked into the native oracle; full original translation-unit gcov data is retained.",
                         "Uncalled functions and other custom files remain coverage obligations.",
                         "Mutants and deliberate invalid-proof controls never contribute positive coverage."]}

    def save():
        (build / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n")

    def step(name, command, *, cwd=PROJECT, input=None, timeout=240):
        command = list(map(str, command))
        out, err = build / (name + ".stdout"), build / (name + ".stderr")
        started = time.monotonic()
        with out.open("w") as stdout, err.open("w") as stderr:
            completed = subprocess.run(command, cwd=cwd, env=env, text=True, input=input,
                                       stdout=stdout, stderr=stderr, timeout=timeout)
        record = {"name": name, "command": command, "cwd": str(cwd), "exit_code": completed.returncode,
                  "seconds": round(time.monotonic() - started, 3), "stdout_sha256": digest(out), "stderr_sha256": digest(err)}
        result["steps"].append(record)
        save()
        print(json.dumps({key: record[key] for key in ("name", "exit_code", "seconds")}), flush=True)
        return completed.returncode, out.read_text(), err.read_text()

    def checked(name, command, **options):
        code, stdout, stderr = step(name, command, **options)
        require(code == 0, name + " failed: " + (stdout + stderr)[-3000:])
        return stdout

    try:
        require(sys.platform == "linux", "This native/linker profile is tested on Linux only")
        turbo, turbo_source = args.turbo_lean.resolve(), args.turbo_source.resolve()
        revision = checked("turbo-source-revision", ["git", "rev-parse", "HEAD"], cwd=turbo_source).strip()
        require(revision == PIN["turbo_lean_commit"], "TurboLean source pin differs")
        require(not checked("turbo-source-state", ["git", "status", "--porcelain", "--untracked-files=no"], cwd=turbo_source).strip(),
                "TurboLean tracked source is modified")
        if args.expected_turbo_sha256:
            require(digest(turbo) == args.expected_turbo_sha256, "TurboLean executable differs from the requested binary pin")
        lean_version = checked("lean-version", [args.lean, "--version"]).strip()
        require("version 4.35.0," in lean_version, "Lean version differs")
        result.update(turbo_lean_commit=revision, turbo_lean_binary_sha256=digest(turbo), lean_version=lean_version)
        result["expected_turbo_lean_binary_sha256"] = args.expected_turbo_sha256
        result["turbo_lean_version"] = checked("turbo-version", [turbo, "--version"]).strip()
        checked("turbo-help", [turbo, "--help"])
        result["compiler"] = checked("cxx-version", [args.cxx, "--version"], cwd=ROOT).splitlines()[0]
        paths = [SOURCE / name for name in ("MultiComUtils.cpp", "MultiComUtils.hpp", "MultiComDef.hpp", "FlashNetwork.h")]
        result["source_sha256"] = bind_source(paths)
        proof_files = [*PROJECT.glob("*.lean"), PROJECT / "lakefile.toml", PROJECT / "lake-manifest.json", PROJECT / "lean-toolchain",
                       HERE / "TOOLCHAIN_PIN.json", HERE / "native_error_oracle.cpp", Path(__file__), HERE.parent / "native_support.py"]
        result["fixture_files_sha256"] = {str(path.relative_to(ROOT)): digest(path) for path in proof_files}
        archive = build / "source-snapshot"
        archive.mkdir()
        for path in proof_files:
            shutil.copy2(path, archive / path.name)
        checked("lake-build", [args.lake, "build"])
        audit = checked("axiom-audit", [args.lake, "env", args.lean, "FlashForgeContracts.lean"])
        result["axiom_audit"] = {"allowed_axioms": sorted(ALLOWED_AXIOMS), "declarations": axiom_dependencies(audit),
                                  "sorry_absent": True, "independent_kernel_invocation": True}
        for name in THEOREMS:
            declaration = "FlashForgeContracts." + name
            raw = checked("theorem-" + name, [turbo, "--json", "--no-daemon",
                "check", "FlashForgeContracts.lean", "--decl", declaration, "--project-dir", PROJECT,
                "--kernel", "standard", "--timeout", "180"])
            report = json.loads(raw)
            require(report.get("status") == "theorem_verified", "Fresh theorem verification required: " + declaration)
            require(report.get("decl") == declaration and report.get("kernel_engine") == "standard", "Wrong declaration or kernel")
            require(report.get("kernel_requested", "standard") == "standard", "Wrong requested kernel")
            require(report.get("lean_toolchain") == PIN["lean_toolchain"], "Wrong theorem toolchain")
            # This tool's strict verified path omits these optional fields.
            # Their absence is independently checked by #print axioms above.
            require(report.get("used_sorry", False) is False and report.get("sorry_count", 0) == 0,
                    "An explicitly admitted proof was reported")
            result["theorems"].append(report)
            save()
        result["turbo_lean_executed"] = True
        result["kernel_checked"] = True

        admitted = build / "AdmittedControl.lean"
        admitted.write_text("import FlashForgeContracts\nnamespace ProtocolNegativeControl\ntheorem unproved : False := by sorry\nend ProtocolNegativeControl\n")
        code, stdout, stderr = step("admitted-proof-control", [turbo, "--json", "--no-daemon", "check", admitted,
            "--decl", "ProtocolNegativeControl.unproved", "--project-dir", PROJECT, "--kernel", "standard", "--timeout", "180"])
        message = (stdout + stderr).lower()
        require(code != 0 and "sorry" in message and "soundness hygiene violation" in message,
                "TurboLean did not reject the deliberately admitted proof for its admitted step")
        result["admitted_proof_rejected"] = True
        false = build / "FalseMapping.lean"
        false.write_text("import FlashForgeContracts\nexample : FlashForgeContracts.errorCode 0 = 1 := by decide\n")
        code, stdout, stderr = step("false-mapping-control", [args.lake, "env", args.lean, false])
        message = (stdout + stderr).lower()
        require(code != 0 and "false" in message and "decide" in message, "Lean did not reject the false mapping")
        result["false_theorem_rejected"] = True

        prefix = args.deps_prefix.resolve() if args.deps_prefix else None
        flags = ["-std=c++17", "-O0", "-g", "-ffunction-sections", "-fdata-sections", "-include", "wx/string.h",
                 f"-I{ROOT / 'src'}", f"-I{SOURCE}", *wx_flags(prefix)]
        product, driver, binary = build / "MultiComUtils.o", build / "driver.o", build / "native-error-oracle"
        checked("compile-product", [args.cxx, *flags, "--coverage", "-fprofile-abs-path", "-fprofile-update=atomic",
            "-MMD", "-MF", build / "MultiComUtils.d", "-c", SOURCE / "MultiComUtils.cpp", "-o", product], cwd=ROOT)
        dependencies = shlex.split((build / "MultiComUtils.d").read_text().replace("\\\n", " ").split(":", 1)[1])
        paths = sorted({Path(path).resolve() for path in dependencies if Path(path).resolve().is_relative_to(ROOT / "src")})
        result["source_sha256"] = bind_source(paths)
        checked("compile-driver", [args.cxx, *flags, "-c", HERE / "native_error_oracle.cpp", "-o", driver], cwd=ROOT)
        checked("link-product", [args.cxx, "--coverage", "-Wl,--gc-sections", product, driver, "-o", binary], cwd=ROOT)
        result["binary"], result["binary_sha256"] = str(binary), digest(binary)
        values = corpus_values()
        corpus = "".join(str(value) + "\n" for value in values)
        (build / "inputs.txt").write_text(corpus)
        model = checked("lean-oracle", [PROJECT / ".lake/build/bin/protocol-oracle"], input=corpus)
        native = checked("native-oracle", [binary], cwd=ROOT, input=corpus)
        rows = [line.split() for line in native.splitlines()]
        require(len(rows) == len(values) and all(len(row) == 2 for row in rows), "Unexpected native output dimensions")
        require([int(row[0]) for row in rows] == values, "Native corpus identity differs")
        require(native == model, "Original native protocol output differs from the Lean oracle")
        result["cases"] = len(values)
        result["differential"] = {"comparisons": len(values), "mismatches": 0, "corpus_sha256": digest(build / "inputs.txt"),
            "native_stdout_sha256": digest(build / "native-oracle.stdout"), "lean_stdout_sha256": digest(build / "lean-oracle.stdout"),
            "generation": {"dense_range": [-4096, 4096], "int32_boundary_neighbors": [-2147483648, -2147483647, 2147483646, 2147483647],
                           "random_samples_before_deduplication": 4096, "random_seed": "0x464C415348"}}
        result["coverage"] = collect(build, [product], [SOURCE / "MultiComUtils.cpp"], args.gcov)
        result["target_coverage"] = target_coverage(build / "MultiComUtils.gcov.json.gz")
        measured = result["target_coverage"]
        require(measured["lines"] > 0 and measured["lines"] == measured["covered_lines"], "Target executable lines not fully executed")
        require(measured["branches"] > 0 and measured["branches"] == measured["covered_branches"], "Target compiler branches not fully executed")

        original = (SOURCE / "MultiComUtils.cpp").read_text()
        old = "    case FNET_OK:\n        return COM_OK;"
        require(original.count(old) == 1, "Unique original success-mapping mutation anchor missing")
        mutant = build / "mutant"
        mutant.mkdir()
        changed = mutant / "MultiComUtils.cpp"
        changed.write_text(original.replace(old, "    case FNET_OK:\n        return COM_ERROR;", 1))
        checked("compile-mutant", [args.cxx, *flags, "-c", changed, "-o", mutant / "MultiComUtils.o"], cwd=ROOT)
        checked("link-mutant", [args.cxx, "-Wl,--gc-sections", mutant / "MultiComUtils.o", driver, "-o", mutant / "oracle"], cwd=ROOT)
        altered = checked("mutant-oracle", [mutant / "oracle"], cwd=ROOT, input=corpus)
        altered_rows = altered.splitlines()
        require(len(altered_rows) == len(values), "Mutation control did not execute the same corpus")
        mismatches = sum(actual != expected for actual, expected in zip(altered_rows, model.splitlines()))
        require(mismatches > 0, "Changed success mapping survived the differential test")
        result["mutations"] = [{"name": "success_returns_error", "status": "rejected", "rejected": True,
            "instrumented": False, "mismatches": mismatches, "assertion": "Native mutant output must equal the independently compiled Lean oracle",
            "source_sha256": digest(changed), "stdout_sha256": digest(build / "mutant-oracle.stdout")}]
        require(not list(mutant.glob("*.gcno")) and not list(mutant.glob("*.gcda")), "Mutants must not generate positive coverage")
        require(result["source_sha256"] == bind_source(paths), "Production source changed during verification")
        result["status"] = "passed"
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result["status"] = "failed"
        result["error"] = str(error)
    save()
    print(json.dumps({"status": result["status"], "theorems": len(result["theorems"]),
        "differential": result.get("differential"), "target_coverage": result.get("target_coverage"), "error": result.get("error")}, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
