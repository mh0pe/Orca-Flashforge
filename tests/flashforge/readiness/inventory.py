#!/usr/bin/env python3
"""Inventory explicit source bodies without granting execution coverage.

Preprocessor-generated definitions and Objective-C++ require a compiler-backed
inventory. Parse errors stay visible; they never become a zero-body exemption.
"""
import argparse
import collections
import gzip
import hashlib
import importlib.metadata
import json
from pathlib import Path
import subprocess

from tree_sitter import Language, Parser
import tree_sitter_cpp

ROOT = Path(__file__).resolve().parents[3]
PARSER = Parser(Language(tree_sitter_cpp.language()))


def walk(node):
    yield node
    for child in node.children:
        yield from walk(child)


def overlaps(start, end, ranges):
    return any(start <= hi and lo <= end for lo, hi in ranges)


def inspect_source(data, changed_ranges, path):
    root = PARSER.parse(data).root_node
    bodies = []
    errors = []
    for node in walk(root):
        lo, hi = node.start_point.row + 1, node.end_point.row + 1
        if node.type == "ERROR" or node.is_missing:
            errors.append({"start": lo, "end": hi, "kind": node.type,
                           "missing": node.is_missing})
        if node.type not in {"function_definition", "lambda_expression"}:
            continue
        body = node.child_by_field_name("body")
        # Explicitly defaulted/deleted functions have no implementation body.
        if body is None or body.type != "compound_statement":
            continue
        declarator = node.child_by_field_name("declarator")
        label = (data[declarator.start_byte:declarator.end_byte]
                 if declarator is not None else b"<lambda>")
        bodies.append({"kind": node.type, "start": lo, "end": hi,
                       "declaration": label.decode("utf-8", errors="replace"),
                       "body_sha256": hashlib.sha256(data[body.start_byte:body.end_byte]).hexdigest(),
                       "intersects_changed_lines": overlaps(lo, hi, changed_ranges),
                       "contains_parse_error": node.has_error})
    unsupported = path.endswith((".mm", ".m"))
    quality = "requires_objcxx_compiler" if unsupported else (
        "parse_errors_retained" if errors else "raw_syntax_parsed")
    return {"parser_quality": quality, "parse_errors": errors,
            "explicit_bodies": bodies,
            "no_explicit_body_in_clean_parse": not bodies and not errors and not unsupported,
            "macro_expansion_not_examined": True,
            "compiler_instantiations_not_enumerated": True}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def build_inventory():
    scope_path = ROOT / "tests/flashforge/scope.json"
    assessment_path = ROOT / "tests/flashforge/coverage-assessment.json"
    scope = json.loads(scope_path.read_text())
    assessment = json.loads(assessment_path.read_text())
    source_ref = scope["baseline"]["fork_commit"]
    files = {x["path"]: x for x in scope["files"]}
    records = []
    for measured in assessment["native"]["files"]:
        path = measured["path"]
        data = git("show", f"{source_ref}:{path}")
        digest = hashlib.sha256(data).hexdigest()
        original = files[path]
        if digest != original["source_sha256"]:
            raise ValueError(f"Source identity differs: {path}")
        item = {"path": path, "source_sha256": digest,
                "accepted_execution_status": measured["status"],
                "changed_line_ranges": original.get("changed_line_ranges", []),
                "deletion_only_hunks": original.get("deletion_only_hunks", [])}
        item.update(inspect_source(data, item["changed_line_ranges"], path))
        records.append(item)
    bodies = [body for item in records for body in item["explicit_bodies"]]
    return {
        "schema_version": 1,
        "source_commit": source_ref,
        "scope_sha256": hashlib.sha256(scope_path.read_bytes()).hexdigest(),
        "assessment_sha256": hashlib.sha256(assessment_path.read_bytes()).hexdigest(),
        "parser_versions": {name: importlib.metadata.version(name)
                            for name in ["tree-sitter", "tree-sitter-cpp"]},
        "summary": {
            "candidate_files_inspected": len(records),
            "raw_parser_quality": dict(collections.Counter(x["parser_quality"] for x in records)),
            "explicit_bodies_observed": len(bodies),
            "explicit_changed_bodies_observed": sum(b["intersects_changed_lines"] for b in bodies),
            "clean_files_without_explicit_bodies": sum(x["no_explicit_body_in_clean_parse"] for x in records),
            "unmeasured_clean_files_without_explicit_bodies": sum(
                x["no_explicit_body_in_clean_parse"] and x["accepted_execution_status"] == "unknown"
                for x in records),
        },
        "complete_function_body_inventory": False,
        "execution_coverage_added": 0,
        "eligible_for_rebase": False,
        "limitations": [
            "Counts are observed explicit definitions, not a complete compiler denominator.",
            "Raw syntax includes inactive preprocessor branches; expansion-generated bodies are unresolved.",
            "Objective-C++ files require their native compiler and SDK.",
            "Headers without explicit bodies retain caller, initialization and build obligations.",
            "Parse errors and deletion-only hunks remain obligations, never coverage exemptions.",
        ],
        "files": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--body-archive", type=Path,
                        help="Write full definitions as deterministic gzip and keep output compact")
    args = parser.parse_args()
    result = build_inventory()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(result, indent=2) + "\n").encode()
    if args.body_archive is not None:
        compressed = gzip.compress(raw, mtime=0)
        args.body_archive.parent.mkdir(parents=True, exist_ok=True)
        args.body_archive.write_bytes(compressed)
        result["inventory"] = {
            "file": args.body_archive.name,
            "uncompressed_sha256": hashlib.sha256(raw).hexdigest(),
            "gzip_sha256": hashlib.sha256(compressed).hexdigest(),
            "uncompressed_bytes": len(raw), "gzip_bytes": len(compressed)}
        result["files"] = [
            {k: v for k, v in item.items() if k not in {"explicit_bodies", "parse_errors"}} |
            {"explicit_body_count": len(item["explicit_bodies"]),
             "changed_body_count": sum(b["intersects_changed_lines"] for b in item["explicit_bodies"]),
             "parse_error_count": len(item["parse_errors"])}
            for item in result["files"]]
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
