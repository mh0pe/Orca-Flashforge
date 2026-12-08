#!/usr/bin/env python3
"""Run focused native/DOM regressions and isolated negative controls.

Detailed native instrumentation uses GCC on Linux. The standalone CMake target
and Node harness are separately portable to Linux, macOS and Windows.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[4])
    parser.add_argument("--build", required=True, type=Path)
    parser.add_argument("--dom-install", required=True, type=Path)
    parser.add_argument("--corpus-root", type=Path)
    args = parser.parse_args()
    repo, build, dom = args.repo.resolve(), args.build.resolve(), args.dom_install.resolve()
    corpus = (args.corpus_root or repo).resolve()
    if build.exists():
        raise SystemExit(f"Refusing to reuse an evidence directory: {build}")
    build.mkdir(parents=True)
    fixture = repo / "tests/flashforge/repairs/profile_metadata"
    header = repo / "src/libslic3r/ProfileMetadata.hpp"
    source = header.read_text()
    source_digest = digest(header)
    commands: list[dict] = []

    def run(argv: list[str], name: str, cwd: Path = build, expected: int | None = 0) -> subprocess.CompletedProcess:
        result = subprocess.run([str(value) for value in argv], cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (build / (name + ".log")).write_text(result.stdout)
        commands.append({"name": name, "argv": [str(value) for value in argv], "cwd": str(cwd), "returncode": result.returncode})
        if expected is not None and result.returncode != expected:
            raise RuntimeError(f"{name}: exit {result.returncode}, expected {expected}\n{result.stdout[-5000:]}")
        return result

    compiler = os.environ.get("CXX", "g++")
    compiler_version = run([compiler, "--version"], "compiler-version").stdout.splitlines()[0]
    common = [compiler, "-std=c++17", "-O0", "-g", "-Wall", "-Wextra", "-pedantic", "-D_GLIBCXX_ASSERTIONS",
              "-fsanitize=undefined", "-fno-sanitize-recover=undefined"]
    positive = build / "positive"
    positive.mkdir()
    obj, binary = positive / "profiles.o", positive / "test_profile_metadata"
    run(common + ["--coverage", "-I", str(repo / "src"), "-c", str(fixture / "test_profile_metadata.cpp"), "-o", str(obj)], "native-compile")
    run([compiler, "-fsanitize=undefined", "--coverage", str(obj), "-o", str(binary)], "native-link")
    run([str(binary), str(corpus), str(positive / "native-results.json")], "native-tests")
    native = json.loads((positive / "native-results.json").read_text())
    profile_digests = {str(path.relative_to(positive)): digest(path) for path in positive.glob("*.gc*")}
    run(["gcov", "--json-format", "--branch-probabilities", "--branch-counts", str(obj)], "native-gcov", positive)
    header_coverage = []
    for path in positive.glob("*.gcov.json.gz"):
        gcov = json.loads(gzip.decompress(path.read_bytes()))
        header_coverage.extend(item for item in gcov["files"] if Path(item["file"]).name == "ProfileMetadata.hpp")
    if not header_coverage:
        raise RuntimeError("No production header coverage was produced")
    (build / "production-header-coverage.json").write_text(json.dumps(header_coverage, indent=2) + "\n")

    mutation_specs = [
        ("discard-parent-fields", "result.value.update(**it);", "result.value = **it;", "inherited metadata survives"),
        ("cross-vendor-library-shadow", "while (!current.empty()) {", "while (!current.empty()) {\n        if (local.find(current) != local.end()) in_library = false;", "library parent cannot be shadowed by vendor parent"),
        ("keep-parent-on-empty-child", "result.value.update(**it);", "for (auto field = (*it)->begin(); field != (*it)->end(); ++field) { if (!field->is_array() || !field->empty()) result.value[field.key()] = field.value(); }", "explicit empty child list overrides parent"),
        ("accept-empty-parent", 'if (parent->get<std::string>().empty())', 'if (false && parent->get<std::string>().empty())', "explicit empty parent rejected like native PresetBundle"),
        ("unknown-printers-become-global", 'return {"", "no instantiated printer matches compatible_printers"};', 'return {"", ""};', "unknown explicit printer list must not become global"),
        ("allow-template-default", "if (!instantiated(*preset)) {", "if (false && !instantiated(*preset)) {", "template rejected even with a unique descendant"),
        ("allow-incompatible-default", "if (!compatible(*preset)) {", "if (false && !compatible(*preset)) {", "incompatible default rejected"),
    ]
    controls = []
    for name, old, new, nominated in mutation_specs:
        if source.count(old) != 1:
            raise RuntimeError(f"Mutation anchor is not unique: {name}")
        control = build / "controls" / name
        override = control / "src/libslic3r"
        override.mkdir(parents=True)
        patched = override / header.name
        patched.write_text(source.replace(old, new))
        exe = control / "test_profile_metadata"
        run(common + ["-I", str(control / "src"), "-I", str(repo / "src"), str(fixture / "test_profile_metadata.cpp"), "-o", str(exe)], name + "-compile")
        result = run([str(exe)], name + "-tests", expected=1)
        rejected = nominated in result.stdout
        controls.append({"name": name, "source_sha256": digest(patched), "binary_sha256": digest(exe), "returncode": result.returncode,
                         "nominated_assertion": nominated, "rejected_at_nominated_assertion": rejected})
        if not rejected:
            raise RuntimeError(f"Control failed at the wrong assertion: {name}\n{result.stdout}")

    run(["node", str(fixture / "test_guide_defaults.cjs"), str(repo), str(dom), str(build / "js-positive")], "js-tests")
    original = build / "controls/original-22.js"
    restored = subprocess.check_output(["git", "show", "c45cc8216c184574c36873314ae7caea67c7a1ad:resources/web/guide/22/22.js"], cwd=repo)
    original.write_bytes(restored)
    run(["node", str(fixture / "test_guide_defaults.cjs"), str(repo), str(dom), str(build / "js-original"), str(original)], "js-original-control", expected=1)
    js = json.loads((build / "js-positive/js-results.json").read_text())
    original_result = json.loads((build / "js-original/js-results.json").read_text())
    rejection = any(not check["passed"] and check["case"] == "exact-second-member" and check["name"] == "automatic-exact-default-picks"
                    for check in original_result["checks"])
    if not rejection:
        raise RuntimeError("Original JavaScript was not rejected by the exact second-member regression")
    controls.append({"name": "restore-original-guide-default-truncation", "source_commit": "c45cc8216c184574c36873314ae7caea67c7a1ad",
                     "source_sha256": digest(original), "returncode": 1, "nominated_assertion": "exact-second-member/automatic-exact-default-picks",
                     "rejected_at_nominated_assertion": rejection})
    filter_control = build / "controls/substring-variant-22.js"
    target_js = (repo / "resources/web/guide/22/22.js").read_text()
    exact_token = '''let nowModel= '['+OneName+"++"+NozzleArray[b]+']';'''
    if target_js.count(exact_token) != 1:
        raise RuntimeError("Exact model variant mutation anchor is not unique")
    filter_control.write_text(target_js.replace(exact_token, '''let nowModel= OneName+"++"+NozzleArray[b];'''))
    run(["node", str(fixture / "test_guide_defaults.cjs"), str(repo), str(dom), str(build / "js-substring-variant"), str(filter_control)], "js-substring-variant-control", expected=1)
    filter_result = json.loads((build / "js-substring-variant/js-results.json").read_text())
    rejection = any(not check["passed"] and check["case"] == "standard-0.4-excludes-HF" and check["name"] == "exact-model-variant-groups"
                    for check in filter_result["checks"])
    if not rejection:
        raise RuntimeError("Substring variant control was not rejected by the standard/HF regression")
    controls.append({"name": "restore-guide-substring-variant-filter", "source_sha256": digest(filter_control), "returncode": 1,
                     "nominated_assertion": "standard-0.4-excludes-HF/exact-model-variant-groups", "rejected_at_nominated_assertion": rejection})
    if digest(header) != source_digest:
        raise RuntimeError("Production header changed during measurement")
    if profile_digests != {str(path.relative_to(positive)): digest(path) for path in positive.glob("*.gc*") if not path.name.endswith(".json.gz")}:
        raise RuntimeError("Negative controls contaminated positive native coverage")
    source_paths = ["src/libslic3r/ProfileMetadata.hpp", "src/libslic3r/PresetBundle.cpp", "src/slic3r/GUI/WebGuideDialog.cpp",
                    "src/slic3r/GUI/WebGuideDialog.hpp", "resources/web/guide/22/22.js"]
    report = {
        "schema": "orca.profile-integration-repair-evidence.v1", "status": "pass", "source_mode": "repaired_source",
        "full_application_executed": False, "original_full_source_gate_changed": False,
        "compiler": compiler_version, "platform": platform.platform(),
        "native_cases": native["cases"], "native_assertions": native["assertions"], "js_cases": js["cases"], "js_assertions": js["assertions"],
        "resolved_public_profiles": native["corpus"]["resolved_profiles"], "inherited_guide_filaments": len(native["corpus"]["inherited_guide_filaments"]),
        "unresolved_default_references": len(native["corpus"]["unresolved_defaults"]),
        "source_sha256": {name: digest(repo / name) for name in source_paths},
        "test_sha256": {path.name: digest(path) for path in fixture.iterdir() if path.is_file() and path.suffix in {".cpp", ".py", ".cjs"}},
        "corpus_sha256": {name: digest(corpus / name) for name in native["corpus"]["files"]},
        "binary_sha256": digest(binary), "positive_profile_sha256": profile_digests, "negative_controls": controls, "commands": commands,
        "limitations": ["Full GuideFrame and PresetBundle are not linked by this focused target.",
                        "The DOM suite replaces native messaging and scheduling, and does not run wxWebView.",
                        "Invalid resource defaults are diagnosed and suppressed; no replacement print settings are synthesized.",
                        "Observed helper/header execution does not establish full application or original reference-source coverage."],
    }
    (build / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ["status", "native_cases", "native_assertions", "js_cases", "js_assertions", "inherited_guide_filaments", "unresolved_default_references"]}))


if __name__ == "__main__":
    main()
