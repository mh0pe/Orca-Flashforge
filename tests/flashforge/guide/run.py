#!/usr/bin/env python3
"""Run the guide customization characterization with exact source and runtime bindings."""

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
import urllib.request


NODE_SHA256 = "acbe4b8d9153b841ed0697cbfc4f93e767386620edb745ab9358306c0a6f31aa"
PARSER_SHA256 = "fc3ed7b81e58464715d0291402892f22c3d86ea75302645a330390f85d8015c9"
FORK = "c45cc8216c184574c36873314ae7caea67c7a1ad"
BASE = "70931e5321fa66966a5bfb251efca0e82307d427"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def hash_file(path):
    return sha(Path(path).read_bytes())


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, indent=2) + "\n")


def read_json(path):
    return json.loads(Path(path).read_text())


def preserve(source, destination):
    source, destination = Path(source).resolve(), Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        require(source.read_bytes() == destination.read_bytes(), f"Existing preserved file differs: {destination}")
        return "already_identical"
    try:
        os.link(source, destination)
        return "hardlink"
    except OSError:
        shutil.copyfile(source, destination)
        return "copy"


def tree_hashes(root):
    hashes = {}
    for path in sorted(Path(root).rglob("*")):
        if path.is_file():
            if path.is_symlink():
                require(path.resolve().is_relative_to(Path(root).resolve()), f"Evidence link escapes its root: {path}")
            hashes[path.relative_to(root).as_posix()] = hash_file(path)
    return hashes


def tree_links(root):
    return {p.relative_to(root).as_posix(): os.readlink(p) for p in sorted(Path(root).rglob("*")) if p.is_symlink()}


def verify_dependencies(build, fixture_dir):
    """Bind the installed DOM code to every locked npm archive member."""
    dependencies = build / "dependencies"
    for installed, fixture in [("package.json", "dom-package.json"), ("package-lock.json", "dom-package-lock.json")]:
        require((dependencies / installed).read_bytes() == (fixture_dir / fixture).read_bytes(), "DOM lock/package bytes differ")
    lock = read_json(dependencies / "package-lock.json")
    metadata = read_json(fixture_dir / "jsdom-metadata.json")
    require(metadata["name"] == "jsdom" and metadata["version"] == "26.1.0", "Unexpected DOM release")
    require(lock["packages"]["node_modules/jsdom"]["integrity"] == metadata["dist"]["integrity"], "DOM metadata integrity binding failed")
    archives = build / "dependency-archives"
    archives.mkdir(exist_ok=True)
    packages = []
    for package_path, info in lock["packages"].items():
        if not package_path:
            continue
        require(info["resolved"].startswith("https://registry.npmjs.org/"), "Only locked primary registry archives are accepted")
        algorithm, encoded = info["integrity"].split("-", 1)
        require(algorithm in {"sha512", "sha1"}, "Unexpected npm integrity algorithm")
        wanted = base64.b64decode(encoded, validate=True).hex()
        archive = archives / (package_path.replace("/", "__") + "-" + info["version"] + ".tgz")
        if not archive.exists():
            cache = build / "npm-cache/_cacache/content-v2" / algorithm / wanted[:2] / wanted[2:4] / wanted[4:]
            if cache.is_file():
                preserve(cache, archive)
            else:
                with urllib.request.urlopen(info["resolved"], timeout=30) as response:
                    data = response.read(16 * 1024 * 1024 + 1)
                require(len(data) <= 16 * 1024 * 1024, "Dependency archive exceeds limit")
                require(hashlib.new(algorithm, data).hexdigest() == wanted, "Downloaded dependency archive integrity failed")
                archive.write_bytes(data)
        data = archive.read_bytes()
        require(hashlib.new(algorithm, data).hexdigest() == wanted, "Dependency archive integrity failed")
        members = []
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                if not member.isfile():
                    continue
                pieces = PurePosixPath(member.name).parts
                require(len(pieces) > 1, "Unexpected archive layout")
                relative = PurePosixPath(*pieces[1:])
                require(not relative.is_absolute() and ".." not in relative.parts, "Unsafe archive member")
                installed = dependencies / package_path / str(relative)
                require(installed.is_file() and not installed.is_symlink(), "Installed DOM dependency member missing")
                contents = tar.extractfile(member).read()
                require(contents == installed.read_bytes(), "Installed DOM dependency differs from locked archive")
                members.append({"member": member.name, "installed": installed.relative_to(build).as_posix(), "bytes": len(contents), "sha256": sha(contents)})
        if package_path == "node_modules/jsdom":
            require(hashlib.sha1(data).hexdigest() == metadata["dist"]["shasum"], "DOM primary metadata SHA1 mismatch")
            require(info["resolved"] == metadata["dist"]["tarball"], "DOM primary tarball URL mismatch")
        packages.append({"package_path": package_path, "version": info["version"], "registry_url": info["resolved"], "archive": archive.relative_to(build).as_posix(), "archive_sha256": sha(data), "integrity": info["integrity"], "files": members})
    return {"schema_version": 1, "status": "passed", "package_lock_sha256": hash_file(dependencies / "package-lock.json"), "primary_jsdom_metadata_sha256": hash_file(fixture_dir / "jsdom-metadata.json"), "packages": packages, "package_count": len(packages), "archive_file_members_verified": sum(len(p["files"]) for p in packages), "signature_verification_claimed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--node", type=Path, required=True)
    parser.add_argument("--dependency-evidence", type=Path, help="Existing guide evidence containing dependencies and archives, for an offline rerun")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[3]
    suite = Path(__file__).resolve().parent
    fixture_dir = suite / "fixtures"
    build = args.build_dir.resolve()
    build.mkdir(parents=True, exist_ok=True)
    require(not (build / "RESULT.json").exists(), "Refusing to overwrite a prior report")
    require(not (build / "runs").exists(), "Use a fresh execution output directory")
    report = {"schema_version": 1, "suite": "flashforge_guide_customization_characterization", "status": "running", "source_commit": FORK, "content_reference": BASE, "started_at_utc": datetime.now(timezone.utc).isoformat(), "steps": [], "eligible_for_rebase": False, "whole_custom_source_100_percent_coverage": False, "universal_javascript_equivalence_proved": False, "coverage_kind": "original_complete_scripts_in_jsdom_with_V8_function_range_observations"}
    env = os.environ.copy()
    env["TZ"] = "UTC"

    def run_step(name, command, accepted=(0,)):
        run_dir = build / "runs"
        run_dir.mkdir(exist_ok=True)
        process = subprocess.run([str(c) for c in command], cwd=repo, env=env, capture_output=True, timeout=300)
        stdout, stderr = run_dir / (name + ".stdout"), run_dir / (name + ".stderr")
        stdout.write_bytes(process.stdout)
        stderr.write_bytes(process.stderr)
        step = {"name": name, "command": [str(c) for c in command], "returncode": process.returncode, "stdout": stdout.relative_to(build).as_posix(), "stdout_sha256": sha(process.stdout), "stderr": stderr.relative_to(build).as_posix(), "stderr_sha256": sha(process.stderr)}
        report["steps"].append(step)
        require(process.returncode in accepted, f"{name} failed with exit {process.returncode}; inspect retained streams")
        return process

    try:
        require(hash_file(args.node) == NODE_SHA256, "Pinned Node executable hash mismatch")
        preservation = preserve(args.node, build / "node-runtime")
        node = build / "node-runtime"
        identity = run_step("runtime-identity", [node, "-e", "process.stdout.write(JSON.stringify({node:process.version,v8:process.versions.v8,versions:process.versions,platform:process.platform,arch:process.arch,executable:process.execPath}))"])
        runtime = json.loads(identity.stdout)
        require(runtime["node"] == "v24.22.3", "Unexpected pinned Node version")
        report["runtime"] = {**runtime, "executable_sha256": NODE_SHA256, "preservation_method": preservation, "flags": ["--expose-gc"], "timezone": "UTC"}
        if args.dependency_evidence:
            previous = args.dependency_evidence.resolve()
            for directory in ["dependencies", "dependency-archives"]:
                for relative in tree_hashes(previous / directory):
                    source = previous / directory / relative
                    destination = build / directory / relative
                    if source.is_symlink():
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        if not destination.exists():
                            os.symlink(os.readlink(source), destination)
                        require(destination.is_symlink() and os.readlink(destination) == os.readlink(source), "Dependency symlink changed")
                    else:
                        preserve(source, destination)
        report["fixture_files_sha256"] = {}
        for filename in ["run.py", "harness.cjs", "inventory.cjs", "fixtures/sources.json", "fixtures/cases.json", "fixtures/dom-package.json", "fixtures/dom-package-lock.json", "fixtures/jsdom-metadata.json"]:
            original = suite / filename
            relative = original.relative_to(repo).as_posix()
            report["fixture_files_sha256"][relative] = hash_file(original)
            snapshot = build / "fixtures" / relative
            snapshot.parent.mkdir(parents=True, exist_ok=True)
            snapshot.write_bytes(original.read_bytes())
        dependency_provenance = verify_dependencies(build, fixture_dir)
        write_json(build / "dependency-provenance.json", dependency_provenance)
        dependency_hashes = tree_hashes(build / "dependencies")
        dependency_links = tree_links(build / "dependencies")
        write_json(build / "dependency-files.json", dependency_hashes)
        write_json(build / "dependency-links.json", dependency_links)
        report["dom_implementation"] = {"name": "jsdom", "version": "26.1.0", "package_count": dependency_provenance["package_count"], "locked_archive_members_verified": dependency_provenance["archive_file_members_verified"], "provenance": "dependency-provenance.json", "provenance_sha256": hash_file(build / "dependency-provenance.json"), "dependency_inventory": "dependency-files.json", "dependency_inventory_sha256": hash_file(build / "dependency-files.json"), "dependency_symlinks": dependency_links, "renders_layout": False}

        source_spec = read_json(fixture_dir / "sources.json")
        require(source_spec["fork_commit"] == FORK and source_spec["content_reference"] == BASE, "Source pins changed")
        source_bindings = {}
        for resource, specification in source_spec["files"].items():
            data = subprocess.check_output(["git", "show", FORK + ":" + resource], cwd=repo)
            blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            require(sha(data) == specification["sha256"] and blob == specification["blob"] and len(data) == specification["bytes"], "Frozen source identity mismatch")
            working = repo / resource
            if working.exists():
                require(working.read_bytes() == data, "Working production source differs from the frozen source")
            destination = build / "source" / resource
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                require(destination.read_bytes() == data, "Existing source snapshot differs")
            else:
                destination.write_bytes(data)
            source_bindings[resource] = {**specification, "snapshot": destination.relative_to(build).as_posix()}
        report["source_bindings"] = source_bindings

        variants = {"fork": {"pages": {}}, "canonical": {"pages": {}}, "restored": {"pages": {}}}
        restorations = []
        for page in ["21", "24"]:
            resource = f"resources/web/guide/{page}/{page}.js"
            source = (build / "source" / resource).read_bytes()
            canonical = subprocess.check_output(["git", "show", BASE + ":" + resource], cwd=repo)
            require(sha(canonical) == source_spec["files"][resource]["upstream"]["sha256"], "Upstream source pin mismatch")
            canonical_path = build / "upstream" / resource
            canonical_path.parent.mkdir(parents=True, exist_ok=True)
            if canonical_path.exists():
                require(canonical_path.read_bytes() == canonical, "Existing upstream snapshot differs")
            else:
                canonical_path.write_bytes(canonical)
            old, new = (b"\t//let nChoose=OnExitFilter();\n\tlet nChoose=OnExit();", b"\tlet nChoose=OnExitFilter();\n\t") if page == "21" else (b"let nChoose=OnExit();", b"let nChoose=OnExitFilter();")
            require(source.count(old) == 1, "Restoration location is ambiguous")
            restored = source.replace(old, new)
            require(restored == canonical.replace(b"\r\n", b"\n"), "Restoration does not exactly match upstream after CRLF-only normalization")
            restored_path = build / "controls/restored" / resource
            restored_path.parent.mkdir(parents=True, exist_ok=True)
            if restored_path.exists():
                require(restored_path.read_bytes() == restored, "Existing restoration differs")
            else:
                restored_path.write_bytes(restored)
            restorations.append({"page": page, "fork_sha256": sha(source), "canonical_sha256": sha(canonical), "restored_sha256": sha(restored), "start_byte": source.index(old), "old_utf8": old.decode(), "new_utf8": new.decode(), "upstream_CRLF_to_LF_exact_match": True})
            variants["fork"]["pages"][page] = str(build / "source" / resource)
            variants["canonical"]["pages"][page] = str(canonical_path)
            variants["restored"]["pages"][page] = str(restored_path)
        write_json(build / "restoration-controls.json", restorations)

        mutants = []
        for page in ["21", "24"]:
            resource = f"resources/web/guide/{page}/{page}.js"
            original = (build / "source" / resource).read_bytes()
            for kind, case, old, new, required_failure in [
                ("guard_nonnegative", "unselected-profile", b"if(nChoose>0)", b"if(nChoose>=0)", "/ordered-effects"),
                ("exit_returns_zero", "selected-single", b"    return nTotal;", b"    return 0;", "/return-value"),
                ("includes_unchecked", "unselected-profile", b'let ModelSelect=$("input:checked");', b'let ModelSelect=$("input[type=checkbox]");', "/ordered-effects"),
                ("nozzle_comma", "multiple-nozzles", b"';'+strNozzel", b"','+strNozzel", "/ordered-effects"),
            ]:
                require(original.count(old) == 1, f"Mutation {kind} is ambiguous")
                changed = original.replace(old, new)
                name = kind + "_" + page
                root = build / "mutations" / name
                target = root / resource
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(changed)
                variants[name] = {"pages": dict(variants["fork"]["pages"])}
                variants[name]["pages"][page] = str(target)
                mutants.append({"name": name, "page": page, "case": case, "root": root, "required_failure_suffix": required_failure, "source": target.relative_to(build).as_posix(), "source_sha256": sha(changed), "start_byte": original.index(old), "old_utf8": old.decode(), "new_utf8": new.decode()})

        inventory_config = {"variants": variants, "helpers": {resource: str(build / "source" / resource) for resource in ["resources/web/guide/js/globalapi.js", "resources/web/data/text.js"]}}
        write_json(build / "inventory-config.json", inventory_config)
        snapshot_suite = build / "fixtures/tests/flashforge/guide"
        run_step("inventory", [node, snapshot_suite / "inventory.cjs", build / "inventory-config.json", build / "inventory.json", build / "parser-source.cjs"])
        inventory = read_json(build / "inventory.json")
        require(hash_file(build / "parser-source.cjs") == PARSER_SHA256 and inventory["parser"]["version"] == "8.18.0", "Bundled parser pin mismatch")
        report["parser"] = inventory["parser"]
        for page in ["21", "24"]:
            require(inventory["variants"]["fork"]["pages"][page]["entrypoint_selection_call"]["name"] == "OnExit", "Fork call did not resolve to OnExit")
            for control in ["canonical", "restored"]:
                require(inventory["variants"][control]["pages"][page]["entrypoint_selection_call"]["name"] == "OnExitFilter", "Control call did not resolve to OnExitFilter")

        def run_harness(name, expectation, override=None, profile=False, case_filter=None, accepted=(0,)):
            config = {"label": name, "expectation": expectation, "inventory_variant": name, "source_root": str(build / "source"), "dom_install": str(build / "dependencies"), "cases": str(snapshot_suite / "fixtures/cases.json"), "inventory": str(build / "inventory.json"), "output": str(build / "runs" / (name + ".json"))}
            if override:
                config["override_root"] = str(override)
            if case_filter:
                config["case_filter"] = case_filter
            if profile:
                config["profile"] = str(build / "v8-precise-raw.json.gz")
            config_path = build / "runs" / (name + "-config.json")
            write_json(config_path, config)
            process = run_step(name, [node, "--expose-gc", snapshot_suite / "harness.cjs", config_path], accepted=accepted)
            return read_json(config["output"]), process

        positive, _ = run_harness("fork", "fork", profile=True)
        require(positive["status"] == "passed" and not positive["execution_errors"] and positive["assertion_failures"] == 0, "Original-source assertions failed")
        require(positive["runtime"]["executable_sha256"] == NODE_SHA256, "Executed runtime identity differs")
        report["positive_execution"] = {key: positive[key] for key in ["logical_cases_executed", "page_cases_executed", "operations", "phase_observations", "assertions", "assertion_failures"]}
        report["positive_execution"].update({"report": "runs/fork.json", "report_sha256": hash_file(build / "runs/fork.json")})

        profile = json.loads(gzip.decompress((build / "v8-precise-raw.json.gz").read_bytes()))
        joins = []
        for page in ["21", "24"]:
            resource = f"resources/web/guide/{page}/{page}.js"
            url = "orca-guide/fork/" + resource
            scripts = [s for s in profile["result"] if s["url"] == url]
            require(len(scripts) == 1, "Expected one compiled original-source script per guide page")
            parsed = inventory["variants"]["fork"]["pages"][page]
            names = [parsed["custom_entrypoint"], "OnExit", "ShowNotice"]
            for name in names:
                definitions = [f for f in parsed["functions"] if f["name"] == name and f["top_level"]]
                require(len(definitions) == 1, "Ambiguous original function definition")
                definition = definitions[0]
                matches = [f for f in scripts[0]["functions"] if f["ranges"] and f["ranges"][0]["startOffset"] == definition["start_offset"] and f["ranges"][0]["endOffset"] == definition["end_offset"]]
                require(len(matches) == 1 and matches[0]["ranges"][0]["count"] > 0, "Original function did not join an executed V8 definition")
                ranges = matches[0]["ranges"]
                joins.append({"page": page, "resource": resource, "role": "changed_entrypoint" if name == parsed["custom_entrypoint"] else "required_original_dependency", "name": name, "source_sha256": parsed["source_sha256"], "script_id": scripts[0]["scriptId"], "url": url, "definition": definition, "v8_function": matches[0], "observed_ranges": len(ranges), "positive_observed_ranges": sum(r["count"] > 0 for r in ranges)})
        coverage = {"schema_version": 1, "metric": "observed_V8_ranges_joined_to_exact_original_AST_definitions", "offset_unit": "UTF-16 code units", "changed_entrypoints_executed": sum(j["role"] == "changed_entrypoint" for j in joins), "required_dependency_functions_executed": sum(j["role"] == "required_original_dependency" for j in joins), "observed_ranges": sum(j["observed_ranges"] for j in joins), "positive_observed_ranges": sum(j["positive_observed_ranges"] for j in joins), "joins": joins, "is_CFG_branch_line_or_statement_coverage": False, "whole_source_100_percent_claimed": False}
        write_json(build / "coverage-observations.json", coverage)
        report["coverage"] = {key: value for key, value in coverage.items() if key != "joins"}
        report["coverage"]["report"] = "coverage-observations.json"

        comparisons = []
        original_results = {case["case_id"]: case for case in positive["results"]}
        for name, override in [("canonical", build / "upstream"), ("restored", build / "controls/restored")]:
            control, _ = run_harness(name, "restored", override)
            require(control["status"] == "passed" and not control["execution_errors"], "Control assertions failed")
            for case in control["results"]:
                original_case = original_results[case["case_id"]]
                require(len(case["observations"]) == len(original_case["observations"]), "Control observation count mismatch")
                for original, actual in zip(original_case["observations"], case["observations"]):
                    fields = ["events", "returned", "error", "notice_display"]
                    expected_differences = [field for field in fields if original["expected"][field] != actual["expected"][field]]
                    observed_differences = [field for field in fields if original["actual"][field] != actual["actual"][field]]
                    require(expected_differences == observed_differences, "Differential results differ outside explicitly expected fields")
                    comparisons.append({"control": name, "case_id": case["case_id"], "phase_index": actual["phase_index"], "expected_different_fields": expected_differences, "observed_different_fields": observed_differences, "passed": True})
        write_json(build / "finite-comparisons.json", {"schema_version": 1, "comparisons": comparisons, "count": len(comparisons), "universal_equivalence_claimed": False, "additional_original_source_coverage_credit": False})
        report["finite_differential_comparisons"] = {"count": len(comparisons), "all_passed": True, "controls": {name: {"comparisons": sum(c["control"] == name for c in comparisons), "expected_differences": sum(c["control"] == name and bool(c["observed_different_fields"]) for c in comparisons)} for name in ["canonical", "restored"]}, "report": "finite-comparisons.json"}

        mutation_results = []
        for mutant in mutants:
            outcome, process = run_harness(mutant["name"], "fork", mutant["root"], case_filter={"id": mutant["case"], "page": mutant["page"]}, accepted=(1,))
            failures = [a for a in outcome["assertion_results"] if not a["passed"]]
            require(outcome["status"] == "assertion_failed" and not outcome["execution_errors"] and failures, "Mutation did not fail through real assertions")
            require(any(f["id"].endswith(mutant["required_failure_suffix"]) for f in failures), "Mutation did not fail its intended semantic assertion")
            mutation_results.append({key: value for key, value in mutant.items() if key != "root"} | {"rejected": True, "returncode": process.returncode, "failed_assertions": len(failures), "failures": failures, "report": "runs/" + mutant["name"] + ".json"})
        write_json(build / "mutation-controls.json", {"schema_version": 1, "mutants": mutation_results, "rejected": len(mutation_results), "additional_original_source_coverage_credit": False})
        report["mutation_controls"] = {"meaningful_mutants_rejected": len(mutation_results), "all_rejected_by_assertions": True, "report": "mutation-controls.json"}

        require(hash_file(node) == NODE_SHA256, "Runtime drifted during execution")
        require(tree_hashes(build / "dependencies") == dependency_hashes, "DOM dependency bytes drifted during execution")
        require(tree_links(build / "dependencies") == dependency_links, "DOM dependency links drifted during execution")
        for relative, wanted in report["fixture_files_sha256"].items():
            require(hash_file(repo / relative) == wanted == hash_file(build / "fixtures" / relative), "Test fixture drifted during execution")
        for resource, binding in source_bindings.items():
            require(hash_file(build / binding["snapshot"]) == binding["sha256"], "Original source drifted during execution")
        report["scope"] = {"changed_functions": ["guide/21/21.js:GotoFilamentPage", "guide/24/24.js:ConfirmSelect"], "real_OnExit_executed": True, "real_SendWXMessage_executed": True, "original_HTML_CSS_and_jQuery_executed": True, "explicit_boundary_doubles": positive["boundary_doubles"], "upstream_comparator_uses_same_frozen_fork_helpers": True, "upstream_whole_application_reproduction_claimed": False, "browser_layout_or_native_WX_persistence_claimed": False, "TurboLean_refinement_proof_claimed": False, "platforms_executed": [runtime["platform"]], "unfinished_or_preflight_runs_credited": False}
        report["status"] = "passed"
    except Exception as error:
        report["status"] = "failed"
        report["failure"] = {"type": type(error).__name__, "message": str(error)}
    finally:
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        artifacts = {}
        for directory in ["dependencies", "dependency-archives", "fixtures", "source", "upstream", "controls", "mutations", "runs"]:
            for relative, digest in tree_hashes(build / directory).items():
                artifacts[directory + "/" + relative] = digest
        for filename in ["node-runtime", "dependency-provenance.json", "dependency-files.json", "dependency-links.json", "inventory-config.json", "inventory.json", "parser-source.cjs", "restoration-controls.json", "v8-precise-raw.json.gz", "coverage-observations.json", "finite-comparisons.json", "mutation-controls.json"]:
            if (build / filename).is_file():
                artifacts[filename] = hash_file(build / filename)
        report["artifact_sha256"] = artifacts
        write_json(build / "RESULT.json", report)
        print(json.dumps({"status": report["status"], "report": str(build / "RESULT.json"), "report_sha256": hash_file(build / "RESULT.json"), "positive_execution": report.get("positive_execution"), "finite_differential_comparisons": report.get("finite_differential_comparisons"), "mutation_controls": report.get("mutation_controls"), "failure": report.get("failure")}))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
