#!/usr/bin/env python3
"""Join immutable Git entries without merging, rebasing, or selecting resolutions.

Reads only Git commit/tree/index/ref metadata plus the frozen scope and retained
preflight receipt. Original profile/source blob bodies are not read or changed.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PINS = {"base": "70931e5321fa66966a5bfb251efca0e82307d427",
        "fork": "c45cc8216c184574c36873314ae7caea67c7a1ad",
        "target": "cb660ecfa5cd3913dcda7a73f892801bf3359d31"}
RELATIONS = (
    "target_unchanged_from_base", "already_identical_to_fork", "both_absent",
    "new_path_collision", "divergent_modification", "fork_modified_target_deleted",
    "fork_deleted_target_modified")
COMMON_DEPENDENCIES = ("original_source_completion_gate", "later_repair_overlay",
                       "consumer_and_resource_integration", "native_platform_validation")
RELATION_DEPENDENCIES = {
    "target_unchanged_from_base": ["original_delta_intent_review"],
    "already_identical_to_fork": ["integration_equivalence_review"],
    "both_absent": ["deletion_intent_and_relocation_review"],
    "new_path_collision": ["new_path_ownership_and_semantic_review"],
    "divergent_modification": ["semantic_hunk_and_interface_integration"],
    "fork_modified_target_deleted": ["upstream_removal_or_relocation_decision"],
    "fork_deleted_target_modified": ["deletion_intent_versus_upstream_changes"]}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(repo, *args):
    environment = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
    return subprocess.check_output(["git", *args], cwd=repo, env=environment)


def parse_tree(raw):
    result = {}
    for record in raw.split(b"\0"):
        if not record:
            continue
        metadata, raw_path = record.split(b"\t", 1)
        mode, kind, oid = metadata.decode("ascii").split()
        path = raw_path.decode("utf-8", "surrogateescape")
        if path in result:
            raise ValueError("duplicate Git tree path: " + repr(path))
        if kind not in {"blob", "commit"}:
            raise ValueError("recursive leaf listing unexpectedly contains a tree")
        result[path] = {"mode": mode, "kind": kind, "blob": oid}
    return result


def identity(entry):
    return None if entry is None else (entry["mode"], entry["kind"], entry["blob"])


def relation(base, fork, target):
    b, f, t = map(identity, (base, fork, target))
    if b == f:
        raise ValueError("not an original contribution or deletion")
    if f is None and t is None:
        return "both_absent"
    if t == f:
        return "already_identical_to_fork"
    if t == b:
        return "target_unchanged_from_base"
    if b is None:
        return "new_path_collision"
    if f is None:
        return "fork_deleted_target_modified"
    if t is None:
        return "fork_modified_target_deleted"
    return "divergent_modification"


def scope_status(base, fork):
    if base is None and fork is not None:
        return "A"
    if base is not None and fork is None:
        return "D"
    if identity(base) != identity(fork):
        return "M"
    raise ValueError("scope entry is unchanged")


def validate_scope(scope, trees):
    baseline = scope["baseline"]
    for key, role in (("content_reference", "base"), ("fork_commit", "fork"),
                      ("upstream_commit", "target")):
        if baseline[key] != PINS[role]:
            raise ValueError("scope does not use the pinned " + role)
    selected = {}
    for item in scope["files"]:
        path = item["path"]
        if path in selected:
            raise ValueError("duplicate scope path: " + path)
        before, after = trees["base"].get(path), trees["fork"].get(path)
        if item["before"] != before or item["after"] != after:
            raise ValueError("scope identity differs from immutable trees: " + path)
        if item["status"] != scope_status(before, after):
            raise ValueError("scope status differs from immutable trees: " + path)
        if not item["behavior_or_integration_obligation"]:
            raise ValueError("scope obligation was disabled: " + path)
        selected[path] = item
    actual = {path for path in trees["base"].keys() | trees["fork"].keys()
              if identity(trees["base"].get(path)) != identity(trees["fork"].get(path))}
    if selected.keys() != actual:
        raise ValueError("scope is not the complete base-to-fork leaf delta")
    if dict(Counter(item["status"] for item in selected.values())) != scope["status_counts"]:
        raise ValueError("scope status totals differ")
    return selected


def validate_preflight(preflight):
    for key, role in (("base", "base"), ("fork", "fork"), ("upstream", "target")):
        if preflight[key] != PINS[role]:
            raise ValueError("preflight does not use the pinned " + role)
    paths = preflight["conflict_paths"]
    if len(set(paths)) != len(paths) or len(paths) != preflight["unmerged_path_count"]:
        raise ValueError("preflight path count is inconsistent")
    if sum(preflight["conflict_classes"].values()) != preflight["conflict_message_count"]:
        raise ValueError("preflight message count is inconsistent")
    if preflight["rebase_performed"] or preflight["branch_modified"]:
        raise ValueError("input is not the retained read-only preflight")
    return set(paths)


def indexes(trees):
    by_identity, directories, casefolded = {}, {}, {}
    for role, tree in trees.items():
        objects, dirs, names = defaultdict(list), defaultdict(list), defaultdict(list)
        for path, entry in sorted(tree.items()):
            objects[identity(entry)].append(path)
            names[path.casefold()].append(path)
            for parent in PurePosixPath(path).parents:
                if str(parent) != ".":
                    dirs[str(parent)].append(path)
        by_identity[role], directories[role], casefolded[role] = objects, dirs, names
    return by_identity, directories, casefolded


def correspondence_hints(path, trees, by_identity):
    result = []
    for origin, destination in (("base", "fork"), ("base", "target"),
                                 ("fork", "base"), ("fork", "target")):
        entry = trees[origin].get(path)
        if entry is None:
            continue
        key = identity(entry)
        others = [name for name in by_identity[destination].get(key, []) if name != path]
        if not others:
            continue
        source_paths = by_identity[origin][key]
        destination_paths = by_identity[destination][key]
        result.append({"origin": origin, "destination": destination,
            "identity": entry, "other_paths": others,
            "origin_identity_multiplicity": len(source_paths),
            "destination_identity_multiplicity": len(destination_paths),
            "same_path_retains_identity": identity(trees[destination].get(path)) == key,
            "duplicate_identity_ambiguity": len(source_paths) > 1 or len(destination_paths) > 1,
            "rename_or_copy_proven": False})
    return result


def namespace_hints(path, target, directories, casefolded):
    return {
        "target_descendant_leaves": directories.get(path, []),
        "target_file_ancestors": [{"path": str(parent), "entry": target[str(parent)]}
            for parent in PurePosixPath(path).parents if str(parent) in target],
        "target_casefold_peers": [{"path": name, "entry": target[name]}
            for name in casefolded.get(path.casefold(), []) if name != path]}


def git_state(repo):
    # No status/refresh, checkout, reset, update-index, merge-tree or ref writes.
    return {"head": git(repo, "rev-parse", "HEAD"),
        "refs": git(repo, "for-each-ref", "--format=%(refname) %(objectname)"),
        "index": git(repo, "ls-files", "--stage", "-z")}


def build_report(repo, scope_path, preflight_path):
    before = git_state(repo)
    scope_raw = scope_path.read_bytes()
    preflight_stored = preflight_path.read_bytes()
    preflight_raw = gzip.decompress(preflight_stored) if preflight_path.suffix == ".gz" else preflight_stored
    scope, preflight = json.loads(scope_raw), json.loads(preflight_raw)
    trees, tree_metadata = {}, {}
    for role, commit in PINS.items():
        resolved = git(repo, "rev-parse", commit + "^{commit}").decode().strip()
        if resolved != commit:
            raise ValueError("commit identity differs")
        raw = git(repo, "ls-tree", "-r", "-z", commit)
        trees[role] = parse_tree(raw)
        tree_metadata[role] = {"commit": commit,
            "tree": git(repo, "rev-parse", commit + "^{tree}").decode().strip(),
            "leaf_entries": len(trees[role]), "nul_listing_sha256": sha(raw),
            "mode_kind_counts": dict(sorted(Counter(
                entry["mode"] + " " + entry["kind"] for entry in trees[role].values()).items()))}
    selected = validate_scope(scope, trees)
    conflict_paths = validate_preflight(preflight)
    by_identity, directories, casefolded = indexes(trees)
    rows = []
    for path, item in sorted(selected.items()):
        entries = {role: trees[role].get(path) for role in PINS}
        classification = relation(entries["base"], entries["fork"], entries["target"])
        hints = correspondence_hints(path, trees, by_identity)
        namespace = namespace_hints(path, trees["target"], directories["target"], casefolded["target"])
        present = [entry for entry in entries.values() if entry is not None]
        metadata_changed = len({(e["mode"], e["kind"]) for e in present}) > 1
        dependencies = list(RELATION_DEPENDENCIES[classification])
        if item["status"] == "D" and "deletion_intent_and_relocation_review" not in dependencies:
            dependencies.append("deletion_intent_and_relocation_review")
        if hints:
            dependencies.append("rename_copy_lineage_review")
        if any(namespace.values()):
            dependencies.append("path_namespace_and_case_review")
        if metadata_changed:
            dependencies.append("file_mode_or_kind_review")
        if path in conflict_paths:
            dependencies.append("retained_preflight_conflict_reconciliation")
        rows.append({"path": path, "original_status": item["status"], "category": item["category"],
            "entries": entries, "target_relationship": classification,
            "same_path_delta_mechanically_separable": classification == "target_unchanged_from_base",
            "same_path_preflight_unmerged": path in conflict_paths,
            "mode_or_kind_changes_present": metadata_changed,
            "rename_copy_correspondence_hints": hints, "namespace_hints": namespace,
            "additional_decision_dependencies": dependencies, "resolution_selected": False})

    outside = sorted(conflict_paths - selected.keys())
    outside_rows = [{"path": path, "entries": {role: trees[role].get(path) for role in PINS},
        "reason": "Retained preflight path lies outside the exact original base-to-fork leaf delta; rename/collision context remains unresolved."}
        for path in outside]
    counts = {"all_obligations": len(rows), "deletions": sum(r["original_status"] == "D" for r in rows),
        "surviving_original_paths": sum(r["original_status"] != "D" for r in rows),
        "target_relationships": dict(sorted(Counter(r["target_relationship"] for r in rows).items())),
        "by_original_status": {}, "by_category": {}, "surviving_by_category": {},
        "same_path_preflight_unmerged_by_relationship": dict(sorted(Counter(
            r["target_relationship"] for r in rows if r["same_path_preflight_unmerged"]).items())),
        "obligations_with_correspondence_hints": sum(bool(r["rename_copy_correspondence_hints"]) for r in rows),
        "obligations_with_duplicate_identity_ambiguity": sum(any(h["duplicate_identity_ambiguity"]
            for h in r["rename_copy_correspondence_hints"]) for r in rows),
        "correspondence_hint_groups": sum(len(r["rename_copy_correspondence_hints"]) for r in rows),
        "duplicate_identity_hint_groups": sum(h["duplicate_identity_ambiguity"]
            for r in rows for h in r["rename_copy_correspondence_hints"]),
        "target_casefold_peer_obligations": sum(bool(r["namespace_hints"]["target_casefold_peers"]) for r in rows),
        "target_file_directory_overlap_obligations": sum(bool(r["namespace_hints"]["target_descendant_leaves"]
            or r["namespace_hints"]["target_file_ancestors"]) for r in rows),
        "mode_or_kind_change_obligations": sum(r["mode_or_kind_changes_present"] for r in rows),
        "same_path_separable_with_namespace_hints": sum(r["same_path_delta_mechanically_separable"]
            and any(r["namespace_hints"].values()) for r in rows),
        "same_path_separable_with_correspondence_hints": sum(r["same_path_delta_mechanically_separable"]
            and bool(r["rename_copy_correspondence_hints"]) for r in rows),
        "preflight_paths_in_original_scope": len(conflict_paths & selected.keys()),
        "preflight_paths_outside_original_scope": len(outside)}
    for status in ("A", "M", "D"):
        counts["by_original_status"][status] = dict(sorted(Counter(
            r["target_relationship"] for r in rows if r["original_status"] == status).items()))
    for category in sorted({r["category"] for r in rows}):
        counts["by_category"][category] = dict(sorted(Counter(
            r["target_relationship"] for r in rows if r["category"] == category).items()))
        counts["surviving_by_category"][category] = sum(
            r["category"] == category and r["original_status"] != "D" for r in rows)
    after = git_state(repo)
    if before != after:
        raise RuntimeError("Git HEAD/refs/index changed during this metadata-only analysis")
    if scope_path.read_bytes() != scope_raw or preflight_path.read_bytes() != preflight_stored:
        raise RuntimeError("input report bytes changed during analysis")
    return {"schema": "orca.immutable-tree-migration-map.v1", "trees": tree_metadata,
        "scope_sha256": sha(scope_raw), "mapper_sha256": sha(Path(__file__).read_bytes()),
        "scope_method": scope["scope_method"],
        "identity_policy": "Complete Git leaf-entry identity: mode, object kind and object OID. The scope's legacy field name blob also stores a gitlink commit OID when present.",
        "path_policy": "Relations use exact case-sensitive paths and leaf entries. Directory/ancestor and casefold peers are separate review hints; no filesystem normalization or rename heuristic changes the partition.",
        "common_decision_dependencies": list(COMMON_DEPENDENCIES), "counts": counts,
        "preflight": {key: preflight[key] for key in ("command", "exit_code", "conflict_message_count",
            "unmerged_path_count", "conflict_classes", "unmerged_path_categories", "log_sha256")}
            | {"receipt_sha256": sha(preflight_raw), "receipt_stored_sha256": sha(preflight_stored),
               "command_executed_by_this_mapper": False},
        "rows": rows, "preflight_context_outside_scope": outside_rows,
        "invariants": {"scope_is_exact_complete_base_to_fork_delta": True,
            "scope_before_after_match_all_entries": True, "head_refs_and_index_unchanged": True,
            "scope_and_preflight_bytes_unchanged": True, "one_relationship_per_obligation": True,
            "every_deletion_retained": True, "renames_or_copies_proven": 0,
            "resolutions_selected": 0, "rebase_performed": False, "execution_coverage_added": 0},
        "limits": ["Same-path separability is an identity observation, not permission to apply, delete, overwrite or resolve a conflict.",
            "Twenty-two same-path-separable obligations are still unmerged in the retained rename-aware preflight; leaf identity does not replace merge analysis.",
            "Exact objects at other paths are possible rename/copy correspondences, not lineage proof; duplicate identities make correspondence nonunique.",
            "No similarity-based or directory rename inference is run, and changed-content renames may have no exact-identity hint.",
            "Casefold peers are advisory; native filesystem case/Unicode behavior is not executed.",
            "Absence on both sides does not prove that deletion semantics or consumer references are safe.",
            "The content reference is the frozen coherent-snapshot comparison, not a claim that these imports form independently replayable commits.",
            "This map covers the original fork snapshot only. Later production repairs, tests and packaging changes need an explicitly tracked overlay after original-source obligations and integration decisions are resolved."]}


def compressed_json(value):
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as out:
        out.write(raw)
    return raw, buffer.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--scope", type=Path)
    parser.add_argument("--preflight", type=Path, default=HERE / "preflight-input.json.gz")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    report = build_report(args.repo.resolve(), args.scope or args.repo / "tests/flashforge/scope.json", args.preflight)
    raw, packed = compressed_json(report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(packed)
    summary = {key: value for key, value in report.items() if key not in {"rows", "preflight_context_outside_scope"}}
    summary["report"] = {"file": args.output.name, "uncompressed_bytes": len(raw),
        "gzip_bytes": len(packed), "uncompressed_sha256": sha(raw), "gzip_sha256": sha(packed)}
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"counts": report["counts"], "invariants": report["invariants"],
                      "report": summary["report"]}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
