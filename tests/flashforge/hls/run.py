#!/usr/bin/env python3
"""Characterize the two altered HLS functions without rewriting production code."""
from __future__ import annotations

import argparse
import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FROZEN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
SOURCE = "resources/web/orca/js/hls.js"
NODE_SHA256 = "acbe4b8d9153b841ed0697cbfc4f93e767386620edb745ab9358306c0a6f31aa"


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n")


def require(value, message):
    if not value:
        raise RuntimeError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--node", type=Path,
                        default=ROOT / "build/web-bridge-final/node-runtime")
    args = parser.parse_args()
    build = args.build_dir.resolve()
    require(not build.exists() or not any(build.iterdir()), "Use an empty build directory")
    build.mkdir(parents=True, exist_ok=True)
    state = {
        "schema_version": 1, "suite": "flashforge-hls-characterization",
        "status": "running", "coverage_kind": "v8_precise",
        "source_commit": FROZEN, "fork_commit": FROZEN, "platform": platform.system().lower(),
        "started_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "steps": [],
        "eligible_for_rebase": False, "whole_custom_source_inventory_complete": False,
        "whole_custom_source_100_percent_coverage": False,
        "universal_javascript_equivalence_proved": False,
    }
    environment = dict(os.environ, TZ="UTC")

    def relative(path):
        return Path(path).relative_to(build).as_posix()

    def step(name, argv, expected=0):
        started = time.monotonic()
        result = subprocess.run(list(map(str, argv)), cwd=ROOT, env=environment,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=300)
        stdout, stderr = build / (name + ".stdout"), build / (name + ".stderr")
        stdout.write_bytes(result.stdout)
        stderr.write_bytes(result.stderr)
        state["steps"].append({"name": name, "command": list(map(str, argv)),
                               "exit_code": result.returncode, "expected_exit_code": expected,
                               "seconds": round(time.monotonic() - started, 3),
                               "stdout": relative(stdout), "stdout_sha256": digest(stdout),
                               "stderr": relative(stderr), "stderr_sha256": digest(stderr)})
        require(result.returncode == expected, name + " exited " + str(result.returncode))
        return result.stdout

    try:
        snapshot = build / "fixture-snapshot"
        fixtures = ["run.py", "harness.cjs", "inventory.cjs", "fixtures/cases.json",
                    "fixtures/provenance.json", "fixtures/hls-1.5.6.min.js", "fixtures/LICENSE.hls.js"]
        fixture_hashes = {}
        for name in fixtures:
            source, target = HERE / name, snapshot / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            fixture_hashes[(Path("tests/flashforge/hls") / name).as_posix()] = digest(source)
        state["fixture_files_sha256"] = fixture_hashes
        provenance = json.loads((snapshot / "fixtures/provenance.json").read_text())
        require(provenance["fork_commit"] == FROZEN and provenance["source"] == SOURCE,
                "Wrong provenance baseline")
        original = subprocess.check_output(["git", "show", FROZEN + ":" + SOURCE], cwd=ROOT)
        blob = hashlib.sha1(b"blob " + str(len(original)).encode() + b"\0" + original).hexdigest()
        require(blob == provenance["fork_blob"] and hashlib.sha256(original).hexdigest() == provenance["fork_sha256"],
                "Fork bytes differ from the frozen source")
        if (ROOT / SOURCE).exists():
            require((ROOT / SOURCE).read_bytes() == original, "Worktree production bytes changed")
        (build / "source").mkdir()
        source = build / "source/hls.js"
        source.write_bytes(original)
        canonical = (snapshot / "fixtures/hls-1.5.6.min.js").read_bytes()
        require(hashlib.sha256(canonical).hexdigest() == provenance["canonical_sha256"], "Canonical package fixture changed")
        reconstructed = canonical
        for change in sorted(provenance["exact_delta"], key=lambda item: item["start_byte"], reverse=True):
            start, end = change["start_byte"], change["end_byte"]
            require(reconstructed[start:end] == change["deleted_ascii"].encode(), "Delta no longer applies")
            reconstructed = reconstructed[:start] + change["inserted_ascii"].encode() + reconstructed[end:]
        require(reconstructed == original, "Vendor comparison does not reconstruct every fork byte")
        state.update(source=relative(source), source_sha256=digest(source), source_binding={
            "original_path": SOURCE, "git_blob": blob, "bytes": len(original),
            "whole_original_file_loaded": True, "custom_functions_replaced": False})
        node_source = args.node.resolve()
        require(node_source.is_file() and digest(node_source) == NODE_SHA256, "Supply the pinned, verified Node runtime")
        node = build / "node-runtime"
        try:
            os.link(node_source, node)
            preservation = "hardlink to supplied regular executable; no symlink"
        except OSError:
            require(shutil.disk_usage(build).free > node_source.stat().st_size + 32 * 1024**2,
                    "Insufficient room to preserve the actual runtime")
            shutil.copyfile(node_source, node)
            node.chmod(0o700)
            preservation = "byte-identical regular executable copy"
        runtime = json.loads(step("runtime", [node, "-e",
            "console.log(JSON.stringify({node:process.version,v8:process.versions.v8,versions:process.versions,platform:process.platform,arch:process.arch}))"]))
        require(runtime["node"] == "v24.22.3", "Unexpected Node version")
        state["runtime"] = dict(runtime, executable=relative(node), executable_sha256=digest(node),
                                preservation_method=preservation, flags=["--expose-gc"], timezone="UTC")
        inventory_file, parser_file = build / "inventory.json", build / "parser-source.cjs"
        step("inventory", [node, snapshot / "inventory.cjs", source,
                           snapshot / "fixtures/hls-1.5.6.min.js", inventory_file, parser_file])
        inventory = json.loads(inventory_file.read_text())
        require(inventory["sources"]["fork"]["source_sha256"] == digest(source), "Inventory belongs to other source")
        state["parser"] = dict(inventory["parser"], source=relative(parser_file))
        state["independent_inventory"] = {"path": relative(inventory_file), "sha256": digest(inventory_file),
            "affected_explicit_function_bodies": 2,
            "whole_vendor_function_inventory": inventory["sources"]["fork"]["explicit_function_bodies_in_vendor_bundle"]}

        def replace_once(payload, before, after):
            require(payload.count(before) == 1, "Mutation/restoration is not unique")
            return payload.replace(before, after, 1)

        n_before, n_after = b'{cause:i});}var ls="Bare Item"', b'{cause:i});var n}var ls="Bare Item"'
        e_before, e_after = b'String,e))+":");}function ys', b'String,e))+":");var e}function ys'
        restore_n = replace_once(original, n_before, n_after)
        restore_e = replace_once(original, e_before, e_after)
        restore_both = replace_once(restore_n, e_before, e_after)
        require(restore_both + b"\n" == canonical, "Combined restoration differs from the canonical bundle")
        variants = {"fork": original, "canonical": canonical, "restore_n": restore_n,
                    "restore_e": restore_e, "restore_both": restore_both}
        results = {}
        (build / "variants").mkdir()
        for name, payload in variants.items():
            target = source if name == "fork" else build / "variants" / (name + ".js")
            if name != "fork":
                target.write_bytes(payload)
            output = build / (name + ".json")
            command = [node, "--expose-gc", snapshot / "harness.cjs", target,
                       snapshot / "fixtures/cases.json", output, name]
            if name == "fork":
                command += ["", build / "v8-precise-raw.json.gz"]
            step("execute-" + name, command)
            result = json.loads(output.read_text())
            require(result["status"] == "passed" and not result["failed_assertions"] and not result["execution_failure"],
                    name + " did not pass assertions")
            require(result["source_sha256"] == digest(target), "Execution source binding differs")
            results[name] = result
        positive = results["fork"]
        state["source_binding"]["utf16_code_units"] = positive["source_utf16_units"]
        state["positive_execution"] = {"path": "fork.json", "sha256": digest(build / "fork.json"),
            "cases": positive["cases"], "operations": positive["operations"], "assertions": positive["assertions"],
            "expected_known_defect_cases": positive["expected_known_defect_cases"]}
        cases = {c["id"]: c for c in json.loads((snapshot / "fixtures/cases.json").read_text())["cases"]}
        comparisons = []
        for name in ["canonical", "restore_n", "restore_e", "restore_both"]:
            reference = results[name]
            require(len(positive["observations"]) == len(reference["observations"]), "Observation count differs")
            differences = []
            for original_row, reference_row in zip(positive["observations"], reference["observations"]):
                require((original_row["case"], original_row["operation"]) ==
                        (reference_row["case"], reference_row["operation"]), "Comparison corpus order differs")
                left, right = dict(original_row["result"]), dict(reference_row["result"])
                left_after, right_after = left.pop("subsequent"), right.pop("subsequent")
                require(left == right, "Unexpected divergence outside subsequent shared-helper behavior")
                expected_difference = name != "restore_e" and cases[original_row["case"]]["defect"] != "none"
                require((left_after != right_after) == expected_difference, "Unexpected restoration outcome")
                if expected_difference:
                    differences.append({"case": original_row["case"], "operation": original_row["operation"]})
            comparisons.append({"variant": name, "result": name + ".json", "sha256": digest(build / (name + ".json")),
                "comparisons": len(reference["observations"]), "expected_known_defect_differences": differences,
                "unexpected_differences": 0, "assertions": reference["assertions"],
                "counts_toward_original_source_coverage": False})
        state["differential_controls"] = comparisons
        state["finite_differential_comparisons"] = sum(item["comparisons"] for item in comparisons)
        raw_path = build / "v8-precise-raw.json.gz"
        raw = json.loads(gzip.decompress(raw_path.read_bytes()))
        scripts = [item for item in raw["result"] if item["url"] == positive["profile"]["script_url"]]
        require(len(scripts) == 1, "Expected the one compiled original-source script")
        functions = scripts[0]["functions"]
        matches = []
        for target in inventory["sources"]["fork"]["affected_function_bodies"]:
            matching = [f for f in functions if f["ranges"] and f["ranges"][0]["startOffset"] == target["start_offset"]
                        and f["ranges"][0]["endOffset"] == target["end_offset"]]
            require(len(matching) == 1 and matching[0]["ranges"][0]["count"] > 0,
                    "Affected original function was not actually executed")
            matches.append({"inventory": target, "v8": matching[0]})
        write(build / "coverage-observations.json", matches)
        ranges = [r for item in matches for r in item["v8"]["ranges"]]
        state["coverage"] = {"format": "Node Inspector Profiler.takePreciseCoverage raw protocol result",
            "raw": relative(raw_path), "raw_sha256": digest(raw_path), "compression": "gzip",
            "target_source_url": positive["profile"]["script_url"],
            "observations": "coverage-observations.json", "observations_sha256": digest(build / "coverage-observations.json"),
            "source_v8_function_records": len(functions), "affected_ast_function_bodies": len(matches),
            "affected_bodies_with_positive_execution_count": len(matches),
            "observed_v8_range_records_in_affected_functions": len(ranges),
            "observed_v8_range_records_with_positive_count": sum(r["count"] > 0 for r in ranges),
            "range_counts_are_cfg_branch_coverage": False, "range_counts_are_line_or_statement_coverage": False}
        mutants = [
            ("byte_delimiter", b'return":"+(e=t,btoa', b'return"!"+(e=t,btoa', "ascii-bytes-query"),
            ("byte_guard_inverted", b'if(!1===ArrayBuffer.isView(t))throw ms(t,hs);',
             b'if(!0===ArrayBuffer.isView(t))throw ms(t,hs);', "ascii-bytes-query"),
            ("error_class_changed", b'function os(t,e,r,i){return new Error(',
             b'function os(t,e,r,i){return new TypeError(', "control-string-query"),
        ]
        (build / "mutants").mkdir()
        controls = []
        for name, before, after, case in mutants:
            target, output = build / "mutants" / (name + ".js"), build / "mutants" / (name + ".json")
            target.write_bytes(replace_once(original, before, after))
            step("mutant-" + name, [node, "--expose-gc", snapshot / "harness.cjs", target,
                 snapshot / "fixtures/cases.json", output, "fork", case], expected=1)
            record = json.loads(output.read_text())
            require(record["status"] == "failed" and record["failed_assertions"] and not record["execution_failure"],
                    "Control failed for a reason other than an observed assertion")
            require(record["source_sha256"] == digest(target) and
                    any(f["id"].startswith(case + "/") for f in record["failed_assertions"]), "Wrong control failure")
            controls.append({"name": name, "before": before.decode(), "after": after.decode(),
                "replacement_count": 1, "source": relative(target), "source_sha256": digest(target),
                "result": relative(output), "result_sha256": digest(output), "expected_failing_case": case,
                "expected_assertion_observed": True, "rejected": True, "exit_code": 1,
                "counts_toward_positive_coverage": False})
        state["mutation_controls"] = controls
        state["scope"] = {
            "affected_functions": ["os: throwError/format", "ps: serializeByteSequence/base64encode"],
            "original_bundle_bytes_unchanged": True, "production_edits": [],
            "real_runtime_features": ["Node VM", "V8 precise coverage", "Array/Map/Set/BigInt/Symbol/Date/Uint8Array/Proxy",
                                      "Node btoa/atob", "HLS CMCD classes and loader wrappers", "Error handling"],
            "external_collaborators": ["in-memory self global", "fixed performance.now", "no-op console",
                                       "hls event registration boundary", "underlying transport loader recorder",
                                       "one explicit btoa failure injection"],
            "not_exercised": ["browser DOM/media pipeline", "network transport", "native WX bridge", "worker/transmux execution",
                              "full vendor feature set", "Windows/macOS profiles"],
            "application_default_cmcd_enabled": False,
            "application_trigger_established": False,
            "normal_camera_path_limit": provenance["application_observation"],
            "ps_observable_regression_demonstrated": False,
            "known_defect": "CMCD serialization errors overwrite the shared property-key helper after local var n was removed; subsequent controller construction throws or silently loses getters.",
        }
        for name in fixtures:
            require(digest(HERE / name) == fixture_hashes[(Path("tests/flashforge/hls") / name).as_posix()],
                    "Fixture changed during execution: " + name)
        require(digest(node) == NODE_SHA256 and digest(source) == provenance["fork_sha256"], "Runtime/source drift")
        state["status"] = "passed"
    except Exception as error:
        state["status"] = "failed"
        state["error"] = type(error).__name__ + ": " + str(error)
    finally:
        state["finished_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        state["artifact_sha256"] = {relative(p): digest(p) for p in sorted(build.rglob("*"))
                                    if p.is_file() and p.name != "RESULT.json"}
        write(build / "RESULT.json", state)
    print(json.dumps({"status": state["status"], "report": str(build / "RESULT.json"),
                      "positive_execution": state.get("positive_execution"), "coverage": state.get("coverage"),
                      "error": state.get("error")}, indent=2))
    return 0 if state["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
