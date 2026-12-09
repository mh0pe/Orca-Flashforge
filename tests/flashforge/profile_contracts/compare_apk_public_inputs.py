#!/usr/bin/env python3
"""Compare current bundled files with recovered PUBLIC profile input blobs.

Reads only the reconstruction recipe and public-input-blobs members from the
specified evidence archive. APK target profiles, policies and overrides are not
inputs to current profile generation or validation.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
EVIDENCE_SHA256 = "af3ddde18f62c063cf33dcf12785f213a36ac57cc1dc453b22600688b3da73ae"
PREFIX = "flashstudio_orca_closure/profiles/reconstruction/"
SPEC = importlib.util.spec_from_file_location("profile_audit", HERE / "audit.py")
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    archive_hash = hashlib.sha256(args.archive.read_bytes()).hexdigest()
    if archive_hash != EVIDENCE_SHA256:
        raise ValueError("source-closure archive identity differs from the reviewed artifact")
    report = audit.Auditor(args.repo).run(args.repo / "tests/flashforge/scope.json")
    current = {row["path"]: row for row in report["rows"]}
    with zipfile.ZipFile(args.archive) as archive:
        recipe = json.loads(archive.read(PREFIX + "profile-reconstruction-recipe.json"))
        origins, leaf_matches, chains = {}, {}, {}
        for row in recipe["rows"]:
            for item in row["public_chain"]:
                identity = item["commit"], item["path"]
                origins.setdefault(item["sha256"], {})[identity] = {
                    key: item[key] for key in ("commit", "path", "source") if key in item}
            leaf = row["public_chain"][-1]
            path = leaf["path"]
            if path not in current or current[path]["sha256"] != leaf["sha256"]:
                continue
            leaf_matches[path] = leaf_matches.get(path, 0) + 1
            current_chain = current[path].get("inheritance_chain", current[path].get("dormant_dependency_chain"))
            if current_chain and [current[p]["sha256"] for p in current_chain] == row["content_chain"]:
                chains[path] = chains.get(path, 0) + 1
        matches = []
        for path, row in sorted(current.items()):
            digest = row["sha256"]
            if digest not in origins:
                continue
            raw = archive.read(PREFIX + "public-input-blobs/" + digest + ".json")
            if hashlib.sha256(raw).hexdigest() != digest or raw != (args.repo / path).read_bytes():
                raise ValueError("public input blob identity mismatch")
            matches.append({"path": path, "sha256": digest, "bytes": len(raw),
                "in_custom_scope": row.get("surviving_custom_obligation", False),
                "public_origins": list(origins[digest].values()),
                "matching_recipe_leaf_instances": leaf_matches.get(path, 0),
                "matching_complete_chain_instances": chains.get(path, 0)})
    result = {"schema": "orca.apk-public-input-correspondence.v1",
        "archive": args.archive.name, "archive_sha256": archive_hash,
        "current_matches": len(matches), "custom_scope_matches": sum(row["in_custom_scope"] for row in matches),
        "same_leaf_profile_paths": len(leaf_matches), "same_complete_public_inheritance_chains": len(chains),
        "matching_recipe_instances": sum(chains.values()),
        "policy": "Only exact public source payload equality is credited; no target APK profile, recipe override, or native result is imported.",
        "chain_policy": "Equality compares only ordered public input SHA-256 values before every APK recipe policy, target override, or normalization projection.",
        "rows": matches}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=2))


if __name__ == "__main__":
    main()
