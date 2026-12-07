#!/usr/bin/env python3
"""Execute the frozen original homepage corpus and preserve independently inspectable evidence."""
import argparse
import base64
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile

NODE_SHA256 = "acbe4b8d9153b841ed0697cbfc4f93e767386620edb745ab9358306c0a6f31aa"
PARSER_SHA256 = "fc3ed7b81e58464715d0291402892f22c3d86ea75302645a330390f85d8015c9"
FORK = "c45cc8216c184574c36873314ae7caea67c7a1ad"
BASE = "70931e5321fa66966a5bfb251efca0e82307d427"
HOME = "resources/web/homepage/js/home.js"
TEXT = "resources/web/homepage/js/text.js"
HTML = "resources/web/homepage/index.html"

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha(data): return hashlib.sha256(data).hexdigest()
def hash_file(path): return sha(Path(path).read_bytes())
def read_json(path): return json.loads(Path(path).read_text())
def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")

def preserve(source, destination):
    source, destination = Path(source).resolve(), Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        require(source.read_bytes() == destination.read_bytes(), "Existing preserved bytes differ: " + str(destination))
        return "already_identical"
    try:
        os.link(source, destination)
        return "hardlink"
    except OSError:
        shutil.copyfile(source, destination)
        return "copy"

def files(root):
    return {p.relative_to(root).as_posix(): hash_file(p) for p in sorted(Path(root).rglob("*")) if p.is_file()}

def links(root): return {p.relative_to(root).as_posix(): os.readlink(p) for p in sorted(Path(root).rglob("*")) if p.is_symlink()}

def verify_dependencies(build, fixture_dir):
    installed = build / "dependencies"
    for name, fixture in [("package.json", "dom-package.json"), ("package-lock.json", "dom-package-lock.json")]:
        require((installed / name).read_bytes() == (fixture_dir / fixture).read_bytes(), "DOM package/lock differs")
    lock = read_json(installed / "package-lock.json")
    metadata = read_json(fixture_dir / "jsdom-metadata.json")
    packages = []
    for package_path, item in lock["packages"].items():
        if not package_path:
            continue
        require(item["resolved"].startswith("https://registry.npmjs.org/"), "Dependency is not from the pinned primary registry")
        archive = build / "dependency-archives" / (package_path.replace("/", "__") + "-" + item["version"] + ".tgz")
        data = archive.read_bytes()
        algorithm, value = item["integrity"].split("-", 1)
        require(algorithm in {"sha512", "sha1"} and hashlib.new(algorithm, data).digest() == base64.b64decode(value, validate=True), "Dependency integrity mismatch")
        members = []
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                if not member.isfile():
                    continue
                parts = PurePosixPath(member.name).parts
                require(len(parts) > 1 and ".." not in parts, "Invalid dependency member")
                target = installed / package_path / str(PurePosixPath(*parts[1:]))
                require(target.is_file() and not target.is_symlink(), "Missing installed dependency member")
                raw = tar.extractfile(member).read()
                require(raw == target.read_bytes(), "Installed code differs from its locked archive")
                members.append({"member": member.name, "installed": target.relative_to(build).as_posix(), "bytes": len(raw), "sha256": sha(raw)})
        if package_path == "node_modules/jsdom":
            require(metadata["name"] == "jsdom" and metadata["version"] == "26.1.0", "DOM version mismatch")
            require(item["integrity"] == metadata["dist"]["integrity"] and item["resolved"] == metadata["dist"]["tarball"], "DOM primary metadata mismatch")
            require(hashlib.sha1(data).hexdigest() == metadata["dist"]["shasum"], "DOM primary shasum mismatch")
        packages.append({"package_path": package_path, "version": item["version"], "archive": archive.relative_to(build).as_posix(), "archive_sha256": sha(data), "registry_url": item["resolved"], "integrity": item["integrity"], "files": members})
    for relative in links(installed):
        require((installed / relative).resolve().is_relative_to(installed.resolve()), "Dependency link escapes evidence tree")
    return {"schema_version": 1, "status": "passed", "package_count": len(packages), "archive_file_members_verified": sum(len(p["files"]) for p in packages), "package_lock_sha256": hash_file(installed / "package-lock.json"), "primary_jsdom_metadata_sha256": hash_file(fixture_dir / "jsdom-metadata.json"), "packages": packages, "signature_verification_claimed": False}

def verify_vendors(build, fixture_dir, repo):
    specification = read_json(fixture_dir / "vendor-provenance.json")
    packages = {}
    for name in specification["packages"]:
        directory = build / "vendor-provenance/packages" / name
        metadata = read_json(directory / "metadata.json")
        raw = (directory / "package.tgz").read_bytes()
        algorithm, value = metadata["dist"]["integrity"].split("-", 1)
        require(hashlib.new(algorithm, raw).digest() == base64.b64decode(value, validate=True), "Vendor integrity mismatch")
        require(hashlib.sha1(raw).hexdigest() == metadata["dist"]["shasum"], "Vendor shasum mismatch")
        require(metadata["name"] + "-" + metadata["version"] == name, "Vendor release identity mismatch")
        packages[name] = {"metadata": (directory / "metadata.json").relative_to(build).as_posix(), "metadata_sha256": hash_file(directory / "metadata.json"), "archive": (directory / "package.tgz").relative_to(build).as_posix(), "archive_sha256": sha(raw), "registry_url": metadata["dist"]["tarball"], "integrity": metadata["dist"]["integrity"]}
    comparisons = []
    for item in specification["files"]:
        actual = (build / "source" / item["path"]).read_bytes()
        require(sha(actual) == item["sha256"], "Vendor source hash differs")
        if item["classification"] == "vendor_payload_with_one_final_lf_removed":
            name = item["package"] + "-" + item["version"]
            with tarfile.open(build / packages[name]["archive"], "r:gz") as tar:
                canonical = tar.extractfile(item["package_member"]).read()
            require(sha(canonical) == item["canonical_sha256"] and canonical[-1:] == b"\n" and canonical[:-1] == actual, "Vendor one-byte normalization does not reproduce fork")
            comparisons.append({"resource": item["path"], "kind": "delete_exactly_one_final_LF", "archive": packages[name]["archive"], "member": item["package_member"], "canonical_sha256": sha(canonical), "source_sha256": sha(actual)})
        elif item["classification"] == "exact_upstream_blob_reuse":
            for source in item["proof"]["upstream_paths"]:
                canonical = subprocess.check_output(["git", "show", BASE + ":" + source], cwd=repo)
                require(canonical == actual, "Exact upstream payload reuse differs")
            comparisons.append({"resource": item["path"], "kind": "exact_upstream_Git_blob_reuse", "upstream_commit": BASE, "upstream_paths": item["proof"]["upstream_paths"], "source_sha256": sha(actual)})
        else:
            raise RuntimeError("Unexpected vendor classification")
    with tarfile.open(build / packages["jquery-2.1.1"]["archive"], "r:gz") as tar:
        canonical = tar.extractfile("package/dist/jquery.min.js").read()
    suffix = b"//# sourceMappingURL=jquery.min.map"
    require(canonical.endswith(suffix), "Pinned jQuery source map suffix differs")
    transformed = b"\xef\xbb\xbf" + canonical[:-len(suffix)]
    require(transformed == (build / "source/resources/web/include/jquery-2.1.1.min.js").read_bytes(), "Exact jQuery BOM/source-map transform failed")
    return {"schema_version": 1, "status": "passed", "packages": packages, "comparisons": comparisons, "jquery2_exact_transform_verified": True, "coverage_credit_from_provenance": False}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--node", type=Path, required=True)
    parser.add_argument("--reuse-evidence", type=Path, help="Existing homepage evidence for offline hardlink reuse of DOM and vendor archives")
    args = parser.parse_args()
    suite = Path(__file__).resolve().parent
    repo = suite.parents[2]
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=True)
    require(not (build / "RESULT.json").exists() and not (build / "runs").exists(), "Refusing to overwrite prior execution evidence")
    env = os.environ.copy()
    env["TZ"] = "UTC"
    report = {"schema_version": 1, "suite": "flashforge_homepage_characterization", "status": "running", "source_commit": FORK, "content_reference": BASE, "started_at_utc": datetime.now(timezone.utc).isoformat(), "steps": [], "eligible_for_rebase": False, "whole_custom_source_100_percent_coverage": False, "universal_javascript_equivalence_proved": False}

    def run_step(name, command, accepted=(0,)):
        directory = build / "runs"
        directory.mkdir(exist_ok=True)
        process = subprocess.run([str(c) for c in command], cwd=repo, env=env, capture_output=True, timeout=420)
        stdout, stderr = directory / (name + ".stdout"), directory / (name + ".stderr")
        stdout.write_bytes(process.stdout)
        stderr.write_bytes(process.stderr)
        report["steps"].append({"name": name, "command": [str(c) for c in command], "returncode": process.returncode, "stdout": stdout.relative_to(build).as_posix(), "stdout_sha256": sha(process.stdout), "stderr": stderr.relative_to(build).as_posix(), "stderr_sha256": sha(process.stderr)})
        require(process.returncode in accepted, name + " failed; inspect retained process streams")
        return process

    try:
        require(hash_file(args.node) == NODE_SHA256, "Node pin mismatch")
        preserve(args.node, build / "node-runtime")
        node = build / "node-runtime"
        if args.reuse_evidence:
            previous = args.reuse_evidence.resolve()
            for directory in ["dependencies", "dependency-archives", "vendor-provenance"]:
                for relative in files(previous / directory):
                    source, target = previous / directory / relative, build / directory / relative
                    if source.is_symlink():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if not target.exists(): os.symlink(os.readlink(source), target)
                        require(target.is_symlink() and os.readlink(target) == os.readlink(source), "Dependency symlink mismatch")
                    else: preserve(source, target)
        runtime = json.loads(run_step("runtime-identity", [node, "-e", "process.stdout.write(JSON.stringify({node:process.version,v8:process.versions.v8,versions:process.versions,platform:process.platform,arch:process.arch}))"]).stdout)
        report["runtime"] = dict(runtime, executable_sha256=NODE_SHA256, flags=["--expose-gc"], timezone="UTC")
        require(runtime["node"] == "v24.22.3", "Node version mismatch")
        snapshot = build / "fixtures/tests/flashforge/homepage"
        fixture_names = ["run.py", "runtime.cjs", "harness.cjs", "inventory.cjs", "fixtures/sources.json", "fixtures/vendor-provenance.json", "fixtures/cases.json", "fixtures/build_cases.py", "fixtures/variants.json", "fixtures/dom-package.json", "fixtures/dom-package-lock.json", "fixtures/jsdom-metadata.json", "fixtures/legacy-panels.html", "fixtures/translation-probes.html"]
        report["fixture_files_sha256"] = {}
        for filename in fixture_names:
            original, target = suite / filename, snapshot / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original.read_bytes())
            report["fixture_files_sha256"][original.relative_to(repo).as_posix()] = hash_file(original)
        fixture_dir = snapshot / "fixtures"
        deps = verify_dependencies(build, fixture_dir)
        write_json(build / "dependency-provenance.json", deps)
        dependency_hashes, dependency_links = files(build / "dependencies"), links(build / "dependencies")
        write_json(build / "dependency-files.json", dependency_hashes)
        write_json(build / "dependency-links.json", dependency_links)
        report["dom_implementation"] = {"name": "jsdom", "version": "26.1.0", "package_count": deps["package_count"], "locked_archive_members_verified": deps["archive_file_members_verified"], "provenance": "dependency-provenance.json", "renders_layout": False}
        specification = read_json(fixture_dir / "sources.json")
        require(specification["fork_commit"] == FORK and specification["content_reference"] == BASE, "Source pins changed")
        report["source_bindings"] = {}
        for resource, wanted in specification["files"].items():
            raw = subprocess.check_output(["git", "show", FORK + ":" + resource], cwd=repo)
            blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            require(sha(raw) == wanted["sha256"] and len(raw) == wanted["bytes"] and blob == wanted["blob"], "Frozen source pin mismatch")
            target = build / "source" / resource
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists(): require(target.read_bytes() == raw, "Existing snapshot differs")
            else: target.write_bytes(raw)
            if (repo / resource).exists(): require((repo / resource).read_bytes() == raw, "Working original bytes differ from snapshot")
            report["source_bindings"][resource] = dict(wanted, snapshot=target.relative_to(build).as_posix())
        write_json(build / "vendor-verification.json", verify_vendors(build, fixture_dir, repo))
        upstream = build / "upstream" / HOME
        upstream.parent.mkdir(parents=True, exist_ok=True)
        upstream.write_bytes(subprocess.check_output(["git", "show", BASE + ":" + HOME], cwd=repo))
        inventory_config = {"source_root": str(build / "source"), "upstream_root": str(build / "upstream"), "dom_install": str(build / "dependencies")}
        write_json(build / "inventory-config.json", inventory_config)
        run_step("inventory", [node, snapshot / "inventory.cjs", build / "inventory-config.json", build / "inventory.json", build / "parser-source.cjs"])
        inventory = read_json(build / "inventory.json")
        require(hash_file(build / "parser-source.cjs") == PARSER_SHA256 and inventory["parser"]["version"] == "8.18.0", "Actual parser pin differs")
        report["parser"] = inventory["parser"]

        def run_harness(name, override=None, cases=None, profile=False, oracle=None, accepted=(0,)):
            configuration = {"label": name, "source_root": str(build / "source"), "dom_install": str(build / "dependencies"), "cases": str(fixture_dir / "cases.json"), "fixture_dir": str(fixture_dir), "output": str(build / "runs" / (name + ".json"))}
            if override: configuration["override_root"] = str(override)
            if cases: configuration["case_filter"] = cases
            if oracle: configuration["oracle_variant"] = oracle
            if profile: configuration["profile"] = str(build / "v8-precise-raw.json.gz")
            location = build / "runs" / (name + "-config.json")
            write_json(location, configuration)
            process = run_step(name, [node, "--expose-gc", snapshot / "harness.cjs", location], accepted)
            return read_json(configuration["output"]), process

        positive, _ = run_harness("fork", profile=True)
        require(positive["status"] == "passed" and positive["assertion_failures"] == 0 and not positive["execution_errors"], "Original assertions failed")
        require(positive["runtime"]["executable_sha256"] == NODE_SHA256, "Executed runtime differs")
        report["positive_execution"] = {key: positive[key] for key in ["cases", "operations", "phase_observations", "assertions", "assertion_failures"]}
        report["positive_execution"].update(report="runs/fork.json", report_sha256=hash_file(build / "runs/fork.json"), known_defect_cases=sum(bool(c["known_defect"]) for c in positive["results"]))
        evaluated = {item["resource"]: item for item in positive["evaluated_sources"] if "resource" in item}
        profile = json.loads(gzip.decompress((build / "v8-precise-raw.json.gz").read_bytes()))
        joins = []
        for target in inventory["targets"]:
            resource = target["resource"]
            require(evaluated[resource]["sha256"] == target["source_sha256"], "Executed source and parser bytes differ")
            url = "orca-homepage/fork/" + resource
            scripts = [script for script in profile["result"] if script["url"] == url]
            require(len(scripts) == 1, "Target must bind exactly one original compiled script")
            matches = []
            for function in scripts[0]["functions"]:
                if not function["ranges"]: continue
                body = function["ranges"][0]
                for extent in target["exact_syntactic_extents"]:
                    if body["startOffset"] == extent["start_offset"] and body["endOffset"] == extent["end_offset"]:
                        matches.append((function, extent))
            require(len(matches) == 1, "No unique exact AST-to-V8 join for " + target["qualified_name"])
            function, extent = matches[0]
            require(function["ranges"][0]["count"] > 0, "Custom body not executed: " + target["qualified_name"])
            joins.append({"target": target, "matched_extent": extent, "script_id": scripts[0]["scriptId"], "url": url, "v8_function": function, "observed_ranges": len(function["ranges"]), "positive_observed_ranges": sum(r["count"] > 0 for r in function["ranges"])})
        coverage = {"schema_version": 1, "metric": "observed_V8_ranges_joined_to_exact_original_AST_definitions", "offset_unit": "UTF-16 code units", "custom_function_bodies_executed": len(joins), "observed_ranges": sum(j["observed_ranges"] for j in joins), "positive_observed_ranges": sum(j["positive_observed_ranges"] for j in joins), "joins": joins, "is_CFG_branch_line_or_statement_coverage": False, "whole_source_100_percent_claimed": False}
        write_json(build / "coverage-observations.json", coverage)
        report["coverage"] = {key: value for key, value in coverage.items() if key != "joins"}
        report["coverage"]["report"] = "coverage-observations.json"

        variants = read_json(fixture_dir / "variants.json")
        mutation_results, control_results, comparisons = [], [], []
        originals = {c["case_id"]: c for c in positive["results"]}
        for variant in variants["variants"]:
            original = (build / "source" / variant["resource"]).read_bytes()
            old, new = variant["old_utf8"].encode(), variant["new_utf8"].encode()
            require(original.count(old) == variant.get("expected_occurrences", 1), "Variant patch count differs: " + variant["name"])
            occurrence = variant.get("occurrence", 0)
            offsets, start = [], 0
            while (position := original.find(old, start)) >= 0:
                offsets.append(position); start = position + len(old)
            offset = offsets[occurrence]
            changed = original[:offset] + new + original[offset + len(old):]
            directory = build / ("controls" if variant["kind"] == "restoration_control" else "mutations") / variant["name"]
            target = directory / variant["resource"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(changed)
            details = dict(variant, source=target.relative_to(build).as_posix(), start_byte=offset, original_sha256=sha(original), modified_sha256=sha(changed))
            if variant["kind"] == "restoration_control":
                outcome, process = run_harness(variant["name"], directory, variant["cases"], oracle=variant["name"])
                require(outcome["status"] == "passed" and not outcome["execution_errors"], "Restoration assertions failed")
                for case in outcome["results"]:
                    original_case = originals[case["case_id"]]
                    require(len(case["observations"]) == len(original_case["observations"]), "Control phase count differs")
                    for before, after in zip(original_case["observations"], case["observations"]):
                        fields = ["native_events", "state", "error", "flush_error", "dom", "diagnostics", "unhandled_rejections", "host_deliveries", "expressions"]
                        observed = [field for field in fields if before["actual"][field] != after["actual"][field]]
                        wanted = variant["expected_different_fields"].get(after["phase_id"], [])
                        require(observed == wanted, "Unexpected restoration differences")
                        comparisons.append({"control": variant["name"], "case_id": case["case_id"], "phase_id": after["phase_id"], "same_declared_inputs": True, "same_concrete_host_inputs": before["actual"]["host_deliveries"] == after["actual"]["host_deliveries"], "fields_compared": fields, "expected_different_fields": wanted, "observed_different_fields": observed, "passed": True})
                control_results.append(dict(details, status="passed", report="runs/" + variant["name"] + ".json", additional_original_coverage_credit=False))
            else:
                outcome, process = run_harness(variant["name"], directory, variant["cases"], accepted=(1,))
                failures = [a for a in outcome["assertion_results"] if not a["passed"]]
                require(outcome["status"] == "assertion_failed" and not outcome["execution_errors"] and failures, "Mutant did not fail real assertions")
                require(any(variant["required_assertion_fragment"] in a["id"] for a in failures), "Intended mutant semantic assertion did not fail")
                mutation_results.append(dict(details, rejected=True, returncode=process.returncode, failed_assertions=len(failures), failures=failures, report="runs/" + variant["name"] + ".json"))
        write_json(build / "mutation-controls.json", {"schema_version": 1, "mutants": mutation_results, "meaningful_mutants_rejected": len(mutation_results), "additional_original_coverage_credit": False})
        write_json(build / "restoration-controls.json", {"schema_version": 1, "controls": control_results, "repairs_are_not_defect_injecting_mutations": True, "production_edited": False})
        write_json(build / "finite-comparisons.json", {"schema_version": 1, "comparisons": comparisons, "count": len(comparisons), "universal_equivalence_claimed": False, "additional_original_coverage_credit": False})
        report["mutation_controls"] = {"meaningful_mutants_rejected": len(mutation_results), "all_rejected_by_assertions": True, "report": "mutation-controls.json"}
        report["restoration_controls"] = {"controls_passed": len(control_results), "finite_comparisons": len(comparisons), "report": "restoration-controls.json", "comparisons": "finite-comparisons.json"}
        require(hash_file(node) == NODE_SHA256 and files(build / "dependencies") == dependency_hashes and links(build / "dependencies") == dependency_links, "Runtime or dependency drift")
        for resource, binding in report["source_bindings"].items(): require(hash_file(build / binding["snapshot"]) == binding["sha256"], "Original source drift")
        for relative, wanted in report["fixture_files_sha256"].items(): require(hash_file(repo / relative) == wanted == hash_file(build / "fixtures" / relative), "Executed test fixture drift")
        report["scope"] = {"custom_explicit_function_bodies": 34, "actual_complete_original_scripts": True, "actual_original_HTML_CSS_Vue_I18n_ElementPlus_jQuery_Swiper": True, "boundary_doubles": positive["boundary_doubles"], "real_Vue_mount_updates_and_unmount": True, "modeled_Vue_or_computed_behavior": False, "browser_layout_or_native_integration_claimed": False, "TurboLean_refinement_proof_claimed": False, "uncredited_development_runs_excluded": True, "deleted_behavior_template_handlers_and_locale_data_remain_separate_obligations": True}
        report["status"] = "passed"
    except Exception as error:
        report["status"] = "failed"
        report["failure"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        report["artifact_sha256"] = {}
        for directory in ["dependencies", "dependency-archives", "vendor-provenance", "source", "upstream", "fixtures", "runs", "controls", "mutations"]:
            report["artifact_sha256"].update({directory + "/" + relative: value for relative, value in files(build / directory).items()})
        for name in ["node-runtime", "dependency-provenance.json", "dependency-files.json", "dependency-links.json", "vendor-verification.json", "inventory-config.json", "inventory.json", "parser-source.cjs", "v8-precise-raw.json.gz", "coverage-observations.json", "mutation-controls.json", "restoration-controls.json", "finite-comparisons.json"]:
            if (build / name).is_file(): report["artifact_sha256"][name] = hash_file(build / name)
        write_json(build / "RESULT.json", report)
        print(json.dumps({"status": report["status"], "report": str(build / "RESULT.json"), "report_sha256": hash_file(build / "RESULT.json"), "positive_execution": report.get("positive_execution"), "coverage": report.get("coverage"), "mutation_controls": report.get("mutation_controls"), "restoration_controls": report.get("restoration_controls"), "failure": report.get("failure")}))
    return 0 if report["status"] == "passed" else 1

if __name__ == "__main__": sys.exit(main())
