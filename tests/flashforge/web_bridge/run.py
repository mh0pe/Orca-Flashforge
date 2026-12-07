#!/usr/bin/env python3
"""Execute the frozen whole globalapi.js and preserve raw V8 observations."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
SUITE = ROOT / "tests/flashforge/web_bridge"
PIN = "c45cc8216c184574c36873314ae7caea67c7a1ad"
ORIGINAL = "resources/web/orca/js/globalapi.js"
HOMEPAGE = "resources/web/orca/js/home.js"
FIXTURES = ["run.py", "harness.cjs", "collaborators.cjs", "inventory.cjs"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def frozen_source(original):
    payload = git("show", PIN + ":" + original)
    blob = git("rev-parse", PIN + ":" + original).decode().strip()
    actual_blob = hashlib.sha1(b"blob " + str(len(payload)).encode() + b"\0" + payload).hexdigest()
    require(actual_blob == blob, "Frozen git blob does not bind complete source bytes: " + original)
    return payload, blob


def coverage_observations(raw, inventory, url, source_units):
    require(isinstance(raw, dict) and isinstance(raw.get("result"), list), "Malformed Inspector precise coverage result")
    candidates = [item for item in raw["result"] if item.get("url") == url]
    require(len(candidates) == 1, "Expected exactly one unchanged whole-script coverage entry")
    target = candidates[0]
    require(isinstance(target.get("functions"), list) and target["functions"], "Missing whole-file V8 functions")
    ranges = []
    for function in target["functions"]:
        require(isinstance(function.get("functionName"), str), "Malformed V8 function name")
        require(function.get("isBlockCoverage") is True, "Detailed V8 coverage is unavailable for an emitted function")
        require(isinstance(function.get("ranges"), list) and function["ranges"], "Missing V8 ranges")
        outer = function["ranges"][0]
        for item in function["ranges"]:
            for field in ["startOffset", "endOffset", "count"]:
                require(type(item.get(field)) is int, "Non-integral V8 offset or count")
            require(0 <= item["startOffset"] < item["endOffset"] <= source_units and item["count"] >= 0, "Out-of-source V8 range")
            require(outer["startOffset"] <= item["startOffset"] < item["endOffset"] <= outer["endOffset"], "V8 range is outside its function extent")
            ranges.append({"function_name": function["functionName"], **item})
    joined = []
    matched_indexes = set()
    for entry in inventory["functions"]:
        matches = [(index, function) for index, function in enumerate(target["functions"])
                   if function["ranges"][0]["startOffset"] == entry["start_offset"]
                   and function["ranges"][0]["endOffset"] == entry["end_offset"]]
        require(len(matches) == 1, "Function inventory does not have an exact unique V8 extent: " + entry["name"])
        index, function = matches[0]
        require(index not in matched_indexes, "Duplicate AST-to-V8 body mapping")
        matched_indexes.add(index)
        joined.append({**entry, "v8_function_name": function["functionName"], "v8_function_index": index,
                       "join": "exact UTF-16 definition start and exclusive end offsets",
                       "execution_count": function["ranges"][0]["count"],
                       "raw_v8_ranges": function["ranges"]})
    unmatched = [{"index": index, **function} for index, function in enumerate(target["functions"]) if index not in matched_indexes]
    require(len(unmatched) == 1 and unmatched[0]["ranges"][0]["startOffset"] == 0
            and unmatched[0]["ranges"][0]["endOffset"] == source_units, "Unexpected unmatched V8 function beyond the whole-script entry")
    return {
        "schema_version": 1, "coverage_kind": "v8_precise", "source_url": url,
        "offset_unit": "UTF-16 code units", "offsets_end_exclusive": True,
        "source_script_id": target["scriptId"], "raw_script_entries_retained": len(raw["result"]),
        "source_v8_function_records": len(target["functions"]),
        "explicit_ast_function_bodies": len(joined),
        "explicit_bodies_with_positive_execution_count": sum(item["execution_count"] > 0 for item in joined),
        "unexecuted_explicit_bodies": [item["name"] for item in joined if item["execution_count"] == 0],
        "observed_v8_range_records": len(ranges),
        "observed_v8_range_records_with_positive_count": sum(item["count"] > 0 for item in ranges),
        "zero_count_v8_range_records": [item for item in ranges if item["count"] == 0],
        "functions": joined, "whole_script_records": unmatched,
        "range_counts_are_cfg_branch_coverage": False,
        "range_counts_are_line_or_statement_coverage": False,
        "whole_custom_source_inventory_complete": False,
    }


MUTATIONS = [
    ("missing_month_padding", "if( nmonth<10 )", "if( nmonth<1 )", 1, "today_padded"),
    ("array_substring_membership", "let skey=','+e+',';", "let skey=''+e;", 1, "array_element_boundaries"),
    ("query_decoding_removed", "return unescape(r[2]);", "return r[2];", 1, "query_percent_decoding"),
    ("json_failure_becomes_object", "catch(exception)\n\t{\n\t    return null;", "catch(exception)\n\t{\n\t    return {};", 1, "json_invalid_is_null"),
    ("get_forwards_unexpected_payload", "$.get(url,callbackfunc);", "$.get(url,data,callbackfunc);", 1, "get_forwards_only_url_and_callback"),
    ("cookie_seconds_treated_as_milliseconds", "time * 1000", "time * 1", 2, "cookie_expiry_and_path"),
    ("wx_guard_reversed", "if(bCheck!=null)", "if(bCheck==null)", 1, "wx_without_slicer_logs_but_does_not_dispatch"),
    ("css_removal_skips_last_match", "n<nTotal;n++", "n<nTotal-1;n++", 1, "remove_multiple_css_links"),
    ("dark_mode_duplicates_links", "if(nNow==0)", "if(nNow>=0)", 1, "dark_mode_idempotent"),
    ("light_mode_keeps_dark_stylesheet", "if(nNow>0)", "if(nNow<0)", 1, "light_mode_removes_matching_links"),
    ("theme_poll_interval_halved", "DarkCssPath+\"')\",1000);", "DarkCssPath+\"')\",500);", 1, "startup_light_theme_and_interval"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", default="build/web-bridge", help="A new empty evidence directory")
    parser.add_argument("--node", default=os.environ.get("CODEX_PRIMARY_RUNTIME_NODE") or shutil.which("node"))
    args = parser.parse_args()
    build = Path(args.build_dir)
    if not build.is_absolute():
        build = ROOT / build
    build = build.resolve()
    require(not build.exists() or not any(build.iterdir()), "Evidence directory must be new or empty")
    require(args.node is not None, "Supply a real Node executable with --node")
    supplied_node = Path(args.node).resolve(strict=True)
    require(supplied_node.is_file() and os.access(supplied_node, os.X_OK), "Node is not an executable regular file")
    baseline = json.loads((ROOT / "tests/flashforge/baseline.json").read_text())
    require(baseline["fork_commit"] == PIN, "The suite must use the frozen original fork pin")
    build.mkdir(parents=True, exist_ok=True)
    source_dir = build / "source"
    source_dir.mkdir()
    fixture_dir = build / "fixture-snapshot"
    fixture_dir.mkdir()
    steps = []
    result = {"schema_version": 1, "suite": "flashforge_web_bridge", "status": "running", "coverage_kind": "v8_precise",
              "source_commit": PIN, "fork_commit": PIN, "platform": sys.platform,
              "started_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "steps": steps,
              "eligible_for_rebase": False, "whole_custom_source_inventory_complete": False,
              "whole_custom_source_100_percent_coverage": False, "universal_javascript_equivalence_proved": False}
    env = dict(os.environ)
    env["TZ"] = "UTC"
    for key in ["NODE_OPTIONS", "NODE_V8_COVERAGE"]:
        env.pop(key, None)

    def invoke(name, command, expected_exit=0):
        stdout, stderr = build / (name + ".stdout"), build / (name + ".stderr")
        with stdout.open("wb") as out, stderr.open("wb") as err:
            completed = subprocess.run([str(value) for value in command], cwd=ROOT, env=env,
                                       stdout=out, stderr=err, timeout=45, check=False)
        steps.append({"name": name, "command": [str(value) for value in command], "returncode": completed.returncode,
                      "stdout": stdout.name, "stdout_sha256": digest(stdout), "stderr": stderr.name, "stderr_sha256": digest(stderr)})
        require(completed.returncode == expected_exit, f"{name} exit {completed.returncode}, expected {expected_exit}; see retained stdout/stderr")
        return completed.returncode

    try:
        node = build / "node-runtime"
        expected_node_digest = digest(supplied_node)
        try:
            os.link(supplied_node, node)
            preservation_method = "hardlink to supplied regular executable; no symlink"
        except OSError:
            shutil.copy2(supplied_node, node)
            preservation_method = "byte-for-byte copy of supplied executable"
        require(digest(node) == expected_node_digest, "Preserved Node executable bytes differ")
        payload, blob = frozen_source(ORIGINAL)
        source = source_dir / "globalapi.js"
        source.write_bytes(payload)
        source_text = payload.decode("utf-8")
        source_units = len(source_text.encode("utf-16-le")) // 2
        homepage, homepage_blob = frozen_source(HOMEPAGE)
        (source_dir / "home.js").write_bytes(homepage)
        for filename in FIXTURES:
            shutil.copyfile(SUITE / filename, fixture_dir / filename)
        shutil.copyfile(ROOT / "tests/flashforge/baseline.json", fixture_dir / "baseline.json")
        fixture_hashes = {"fixture-snapshot/" + filename: digest(fixture_dir / filename) for filename in [*FIXTURES, "baseline.json"]}
        source_url = "flashforge-frozen://" + PIN + "/" + ORIGINAL
        result.update({
            "source": "source/globalapi.js", "source_sha256": digest(source),
            "source_binding": {"original_path": ORIGINAL, "git_blob": blob, "bytes": len(payload), "utf16_code_units": source_units,
                               "whole_original_file_loaded": True, "custom_functions_replaced": False},
            "fixture_files_sha256": fixture_hashes,
            "unexecuted_sources": [{"original_path": HOMEPAGE, "git_blob": homepage_blob,
                                    "source": "source/home.js", "source_sha256": digest(source_dir / "home.js"), "executed": False}],
        })
        inventory_path, parser_snapshot = build / "source-body-inventory.json", build / "parser-source.cjs"
        invoke("inventory", [node, fixture_dir / "inventory.cjs", source, inventory_path, parser_snapshot])
        inventory = json.loads(inventory_path.read_text())
        require(inventory["source_sha256"] == digest(source) and inventory["source_utf16_units"] == source_units,
                "Inventory is not bound to the original complete source")
        require(len(inventory["functions"]) == 22, "Frozen globalapi explicit-function inventory changed")
        positive_path, raw_path = build / "positive-result.json", build / "v8-precise-raw.json"
        invoke("positive", [node, fixture_dir / "harness.cjs", "--source", source, "--source-url", source_url,
                            "--result", positive_path, "--raw-coverage", raw_path])
        positive = json.loads(positive_path.read_text())
        require(positive["status"] == "passed" and not positive["failures"] and not positive.get("load_or_collection_error")
                and not positive.get("coverage_error"), "Positive source execution failed")
        require(positive["source_sha256"] == digest(source) and positive["source_url"] == source_url,
                "Positive execution source does not match the frozen whole file")
        require(positive["runtime"]["executable"] == str(node) and positive["runtime"]["flags"] == []
                and positive["runtime"]["timezone"] == "UTC", "Unexpected Node execution profile")
        raw = json.loads(raw_path.read_text())
        observations = coverage_observations(raw, inventory, source_url, source_units)
        write_json(build / "coverage-observations.json", observations)
        require(not observations["unexecuted_explicit_bodies"], "Some independently inventoried explicit function bodies did not execute")
        result["runtime"] = {**positive["runtime"], "executable": "node-runtime", "executable_sha256": digest(node),
                             "preservation_method": preservation_method, "original_supplied_executable": str(supplied_node)}
        result["parser"] = inventory["parser"]
        result["independent_inventory"] = {"path": inventory_path.name, "sha256": digest(inventory_path),
                                           "explicit_function_bodies": len(inventory["functions"]),
                                           "complete_explicit_function_inventory_for_this_file": True,
                                           "includes_dynamic_generated_functions": False}
        result["positive_execution"] = {"path": positive_path.name, "sha256": digest(positive_path),
                                        "cases": positive["cases_run"], "cases_passed": positive["cases_passed"],
                                        "assertions_passed": positive["assertions_passed"]}
        result["coverage"] = {"format": "Node Inspector Profiler.takePreciseCoverage raw protocol result", "target_source_url": source_url,
                              "raw": raw_path.name, "raw_sha256": digest(raw_path),
                              "observations": "coverage-observations.json", "observations_sha256": digest(build / "coverage-observations.json"),
                              **{key: value for key, value in observations.items() if key in [
                                  "source_v8_function_records", "explicit_ast_function_bodies", "explicit_bodies_with_positive_execution_count",
                                  "observed_v8_range_records", "observed_v8_range_records_with_positive_count", "zero_count_v8_range_records",
                                  "unexecuted_explicit_bodies", "range_counts_are_cfg_branch_coverage", "range_counts_are_line_or_statement_coverage"]}}
        controls = []
        result["mutation_controls"] = controls
        mutant_dir = build / "mutants"
        mutant_dir.mkdir()
        for name, before, after, count, case in MUTATIONS:
            require(source_text.count(before) == count, "Mutation anchor count changed: " + name)
            mutant = mutant_dir / (name + ".js")
            mutant.write_bytes(source_text.replace(before, after).encode("utf-8"))
            mutant_result = mutant_dir / (name + ".json")
            invoke("mutant-" + name, [node, fixture_dir / "harness.cjs", "--source", mutant,
                    "--source-url", "flashforge-mutant://" + name, "--result", mutant_result], expected_exit=1)
            outcome = json.loads(mutant_result.read_text())
            require(outcome["status"] == "failed" and not outcome.get("load_or_collection_error") and not outcome.get("coverage_error")
                    and outcome["source_sha256"] == digest(mutant) and outcome["coverage_requested"] is False,
                    "Mutation failed through something other than the intended executable semantics: " + name)
            expected_failure = [item for item in outcome["failures"] if item["name"] == case and item["code"] == "ERR_ASSERTION"]
            require(len(expected_failure) == 1, "Expected semantic assertion did not reject mutation: " + name)
            controls.append({"name": name, "before": before, "after": after, "replacement_count": count,
                             "source": mutant.relative_to(build).as_posix(), "source_sha256": digest(mutant),
                             "result": mutant_result.relative_to(build).as_posix(), "result_sha256": digest(mutant_result),
                             "expected_failing_case": case, "expected_assertion_observed": True,
                             "rejected": True, "exit_code": 1, "counts_toward_positive_coverage": False})
        require(digest(node) == expected_node_digest, "Executed Node changed during the run")
        require(frozen_source(ORIGINAL) == (payload, blob) and source.read_bytes() == payload, "Original source changed during the run")
        for filename in FIXTURES:
            require(digest(SUITE / filename) == fixture_hashes["fixture-snapshot/" + filename], "Fixture changed during the run: " + filename)
        result["scope"] = {
            "whole_file_executed": ORIGINAL, "positive_execution_uses_unmodified_original_bytes": True,
            "profile": "Node isolated VM; UTC controlled clock; manually dispatched captured string timers",
            "external_collaborator_doubles": ["DOM head/link operations", "literal jQuery selector collection and HTTP methods",
                                               "navigator userAgent", "WX postMessage", "cookie header getter and write recorder", "clock and timer registration"],
            "actual_dependencies_used": ["Node V8", "Node vm and inspector", "real ECMAScript Date operations with controlled no-argument time",
                                         "real RegExp, JSON, arrays, strings, escape/unescape/decodeURI", "Node URL for supplied location values"],
            "not_measured": ["actual browser DOM or layout", "jQuery implementation and selector escaping", "real HTTP/network",
                             "native WX host", "browser cookie persistence, path rules and expiry", "real timer scheduling or CSP",
                             "non-UTC date profiles", "homepage home.js", "other custom JavaScript", "Windows and macOS"],
            "no_line_statement_or_cfg_branch_percentage_claim": True,
            "no_formal_javascript_import_or_equivalence_claim": True,
        }
        result["status"] = "passed"
    except Exception as error:
        result["status"] = "failed"
        result["error"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        result["finished_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
        result["artifact_sha256"] = {path.relative_to(build).as_posix(): digest(path) for path in sorted(build.rglob("*"))
                                     if path.is_file() and path.name != "RESULT.json"}
        write_json(build / "RESULT.json", result)
        print(json.dumps({"status": result["status"], "report": str(build / "RESULT.json"),
                          "positive_execution": result.get("positive_execution"),
                          "mutation_controls_rejected": sum(item["rejected"] for item in result.get("mutation_controls", [])),
                          "error": result.get("error")}, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
