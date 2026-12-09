#!/usr/bin/env python3
"""Read-only search for settings-preserving replacements of invalid defaults.

This compares public JSON after ordered inheritance. It does not execute native
ConfigDef normalization, evaluate compatibility expressions, select a material,
or change any resource. An equal-settings product list can remain ambiguous.
"""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SPEC = importlib.util.spec_from_file_location("profile_audit", HERE.parent / "audit.py")
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)

# ConfigBase::load_from_json routes these fields to its metadata map.
METADATA = frozenset({"version", "is_custom_defined", "name", "url", "type",
    "setting_id", "filament_id", "from", "description", "instantiation",
    "inherits", "renamed_from"})
# Exact exclusion list in Preset.cpp::profile_print_params_same.
UI_FIELDS = frozenset({"compatible_prints", "compatible_prints_condition",
    "compatible_printers", "compatible_printers_condition", "inherits",
    "print_settings_id", "filament_settings_id", "sla_print_settings_id",
    "sla_material_settings_id", "printer_settings_id", "printer_model",
    "printer_variant", "default_print_profile", "default_filament_profile",
    "default_sla_print_profile", "default_sla_material_profile"})
PREFERRED_WITNESSES = ("layer_height", "infill_wall_overlap", "only_one_wall_top",
    "wall_loops", "nozzle_temperature", "filament_max_volumetric_speed",
    "pressure_advance", "filament_flow_ratio", "outer_wall_speed",
    "sparse_infill_speed", "support_top_z_distance")
ARCHIVE_SHA256 = "af3ddde18f62c063cf33dcf12785f213a36ac57cc1dc453b22600688b3da73ae"
ARCHIVE_PREFIX = "flashstudio_orca_closure/profiles/reconstruction/"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode("utf-8")).hexdigest()


def settings(document):
    return {key: value for key, value in document.items()
            if key not in METADATA and key not in UI_FIELDS}


def differences(before, after):
    """Preserve missing-versus-present and JSON type distinctions."""
    return [{"key": key, "before_present": key in before,
             "after_present": key in after, "before": before.get(key),
             "after": after.get(key)}
            for key in sorted(before.keys() | after.keys())
            if key not in before or key not in after
            or digest(before[key]) != digest(after[key])]


def compatible(document, machine_name):
    values = document.get("compatible_printers", [])
    if values:
        return "explicit-member" if machine_name in values else "incompatible-list"
    if document.get("compatible_printers_condition", ""):
        return "expression-not-evaluated"
    return "unrestricted-list"


def classify(kind, equal_candidates):
    if not equal_candidates:
        return "no-equal-settings-candidate"
    if len(equal_candidates) > 1:
        return "ambiguous-equal-settings-products" if kind == "filament" else "ambiguous-equal-settings-presets"
    # A single differently named product is not proof of intended material.
    if kind == "filament":
        return "material-identity-requires-evidence"
    candidate = equal_candidates[0]
    if not candidate["same_class_and_layer_height"]:
        return "process-class-or-layer-height-differs"
    if not candidate["same_nozzle_variant_as_old_default"]:
        return "process-nozzle-variant-differs"
    return "unique-settings-preserving-process-candidate"


def public_correspondence(archive_path, auditor, relevant_paths):
    raw_hash = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    if raw_hash != ARCHIVE_SHA256:
        raise ValueError("unexpected recovered source-closure archive")
    origins, leaves, chains = {}, Counter(), Counter()
    with zipfile.ZipFile(archive_path) as archive:
        recipe = json.loads(archive.read(ARCHIVE_PREFIX + "profile-reconstruction-recipe.json"))
        for row in recipe["rows"]:
            for item in row["public_chain"]:
                identity = (item["commit"], item["path"])
                origins.setdefault(item["sha256"], {})[identity] = {
                    key: item[key] for key in ("commit", "path", "source") if key in item}
            leaf = row["public_chain"][-1]
            path = leaf["path"]
            if path not in relevant_paths or auditor.rows[path]["sha256"] != leaf["sha256"]:
                continue
            leaves[path] += 1
            current_chain = auditor.rows[path].get("inheritance_chain", [])
            if [auditor.rows[p]["sha256"] for p in current_chain] == row["content_chain"]:
                chains[path] += 1
        result = {}
        for path in sorted(relevant_paths):
            sha = auditor.rows[path]["sha256"]
            if sha not in origins:
                continue
            raw = archive.read(ARCHIVE_PREFIX + "public-input-blobs/" + sha + ".json")
            if hashlib.sha256(raw).hexdigest() != sha or raw != (auditor.root / path).read_bytes():
                raise ValueError("recovered public input bytes do not match current source")
            result[path] = {"sha256": sha,
                "public_origins": [origins[sha][key] for key in sorted(origins[sha])],
                "matching_recipe_leaf_instances": leaves[path],
                "matching_complete_ordered_chain_instances": chains[path]}
    return {"archive": archive_path.name, "archive_sha256": raw_hash,
        "matching_current_payloads": len(result),
        "matching_recipe_leaf_paths": len(leaves),
        "matching_complete_chain_paths": len(chains),
        "policy": "Read only recipe public-chain provenance and public-input-blobs. No APK target payload, target override, mobile policy, or native result is used.",
        "rows": result}


def build_report(repo, archive_path=None):
    auditor = audit.Auditor(repo)
    full = auditor.run(repo / "tests/flashforge/scope.json")
    contracts = {path: hashlib.sha256((repo / path).read_bytes()).hexdigest() for path in (
        "src/libslic3r/Preset.hpp", "src/libslic3r/Preset.cpp",
        "src/libslic3r/PresetBundle.cpp", "src/libslic3r/Config.cpp",
        "src/libslic3r/PrintConfig.cpp")}
    print_source = (repo / "src/libslic3r/PrintConfig.cpp").read_text(encoding="utf-8")
    known_options = set(re.findall(r'this->add\("([^"\n]+)"', print_source))
    preset_source = (repo / "src/libslic3r/Preset.cpp").read_text(encoding="utf-8")
    native_equal = preset_source.split("static bool profile_print_params_same(", 1)[1].split("return diff.empty();", 1)[0]
    native_ui = set(re.findall(r'"([a-z_]+)"', native_equal))
    if native_ui != UI_FIELDS:
        raise ValueError("native equality exclusions changed; review the projection")

    pools = {kind: sorted(path for path, (_, category, _) in auditor.declared.items()
                         if category == kind and path in auditor.effective
                         and auditor.documents[path].get("instantiation") == "true")
             for kind in ("process_list", "filament_list")}
    machine_names = {value["name"]: value for path, value in auditor.effective.items()
                     if auditor.declared[path][1] == "machine_list"
                     and auditor.documents[path].get("instantiation") == "true"}
    relevant, rows = set(), []
    for issue in full["issues"]:
        code = issue["code"]
        if code == "incompatible-default" and issue["field"] == "default_print_profile":
            kind, category, old_path = "process", "process_list", issue["target"]
        elif code == "missing-default_filament_profile":
            kind, category = "filament", "filament_list"
            vendor = auditor.declared[issue["path"]][0]
            table = {**auditor.name_table(audit.LIBRARY, category),
                     **auditor.name_table(vendor, category)}
            old_path = table.get(issue["target"])
            if old_path is None or auditor.documents[old_path].get("instantiation") != "false":
                continue
        else:
            continue
        machine_path = issue["path"]
        machine, old = auditor.effective[machine_path], auditor.effective[old_path]
        old_settings = settings(old)
        old_variants = sorted({machine_names[n].get("printer_variant", "")
            for n in old.get("compatible_printers", []) if n in machine_names})
        relevant.update((machine_path, old_path))
        candidates, eligibility = [], Counter()
        for path in pools[category]:
            candidate = auditor.effective[path]
            eligibility_status = compatible(candidate, machine["name"])
            eligibility[eligibility_status] += 1
            if eligibility_status not in {"explicit-member", "unrestricted-list"}:
                continue
            relevant.add(path)
            new_settings = settings(candidate)
            diff = differences(old_settings, new_settings)
            concrete = [d for d in diff if d["before_present"] and d["after_present"]
                        and d["key"] in known_options]
            concrete.sort(key=lambda d: (PREFERRED_WITNESSES.index(d["key"])
                if d["key"] in PREFERRED_WITNESSES else len(PREFERRED_WITNESSES), d["key"]))
            same_class = candidate["name"].split("@", 1)[0].strip() == old["name"].split("@", 1)[0].strip()
            same_height = candidate.get("layer_height") == old.get("layer_height")
            row = {"path": path, "name": candidate["name"], "compatibility": eligibility_status,
                "same_class_and_layer_height": kind == "process" and same_class and same_height,
                "same_nozzle_variant_as_old_default": machine.get("printer_variant") in old_variants,
                "same_filament_id": kind == "filament" and candidate.get("filament_id") == old.get("filament_id"),
                "descends_from_old_default": old_path in auditor.rows[path]["inheritance_chain"],
                "settings_sha256": digest(new_settings), "different_settings_count": len(diff),
                "different_setting_keys": [d["key"] for d in diff],
                "concrete_configdef_witnesses": concrete[:3]}
            if kind == "process" and row["same_class_and_layer_height"]:
                row["all_setting_differences"] = diff
            candidates.append(row)
        equal = [candidate for candidate in candidates if candidate["different_settings_count"] == 0]
        row = {"kind": kind, "machine_path": machine_path, "machine_name": machine["name"],
            "printer_model": machine.get("printer_model"), "printer_variant": machine.get("printer_variant"),
            "machine_nozzle_diameter": machine.get("nozzle_diameter"),
            "old_default_name": old["name"], "old_default_path": old_path,
            "old_instantiation": auditor.documents[old_path]["instantiation"],
            "old_compatible_printer_variants": old_variants,
            "old_settings_sha256": digest(old_settings), "candidate_eligibility": dict(eligibility),
            "equal_settings_candidates": [candidate["path"] for candidate in equal],
            "classification": classify(kind, equal), "candidates": candidates}
        rows.append(row)

    rows.sort(key=lambda r: (r["kind"], r["machine_name"]))
    for path in list(relevant):
        relevant.update(auditor.rows[path].get("inheritance_chain", []))
    profile_index = [{"path": path, "sha256": auditor.rows[path]["sha256"],
        "name": auditor.documents[path].get("name"),
        "instantiation": auditor.documents[path].get("instantiation"),
        "inheritance_chain": auditor.rows[path].get("inheritance_chain", [])}
        for path in sorted(relevant)]
    file_identity = [{"path": r["path"], "sha256": r["sha256"]} for r in full["rows"]]
    counts = Counter(r["classification"] for r in rows)
    report = {"schema": "orca.default-pointer-census.v1", "native_application_coverage": False,
        "source_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip(),
        "resources_changed": False, "declared_profiles": full["counts"]["declared_profiles"],
        "census_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "inheritance_auditor_sha256": hashlib.sha256((HERE.parent / "audit.py").read_bytes()).hexdigest(),
        "dormant_profiles": full["counts"]["kinds"]["dormant-profile"],
        "bundled_files": len(file_identity), "bundled_paths_and_sha256_digest": digest(file_identity),
        "custom_scope_paths": full["scope_paths_inspected"], "source_contracts": contracts,
        "projection": {"metadata_fields": sorted(METADATA), "native_ui_fields": sorted(UI_FIELDS),
            "comparison": "Exact JSON value/type equality after full ordered public inheritance, with missing fields distinct from explicit values. Native ConfigDef defaults, substitutions and numeric normalization are not executed."},
        "candidate_policy": "All manifest-declared instantiated process/filament profiles from all three bundled vendors. System-machine explicit-list membership or empty unrestricted lists. Expressions are reported unevaluated. No dormant enrollment, compatibility widening, material substitution or nearest-setting choice.",
        "counts": {"process_references": sum(r["kind"] == "process" for r in rows),
            "filament_references": sum(r["kind"] == "filament" for r in rows),
            "instantiated_process_pool": len(pools["process_list"]),
            "instantiated_filament_pool": len(pools["filament_list"]),
            "eligible_candidate_comparisons": sum(len(r["candidates"]) for r in rows),
            "classifications": dict(counts),
            "unique_settings_preserving_process_candidates": counts["unique-settings-preserving-process-candidate"]},
        "rows": rows, "profile_index": profile_index,
        "limits": ["Equal settings do not identify which commercial material the user intends to load.",
            "Inherited filament_id is not a unique product identifier in this bundle.",
            "Generic global-library entries are conservatively included for comparison; vendor-specific runtime exclusions may reject more candidates.",
            "Concrete witnesses are differing explicitly present values of options declared by this source's PrintConfigDef; this is source inspection and JSON comparison, not native execution.",
            "No raw profile bytes, numerical settings, compatible_printers arrays, manifests, or original sixteen-witness reports are changed."]}
    if archive_path:
        report["recovered_public_input_correspondence"] = public_correspondence(archive_path, auditor, relevant)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    report = build_report(args.repo.resolve(), args.archive)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    args.output.write_bytes(gzip.compress(raw, mtime=0) if args.output.suffix == ".gz" else raw)
    summary = {"schema": "orca.default-pointer-census-summary.v1",
        "source_head": report["source_head"], "counts": report["counts"], "resources_changed": False,
        "bundled_paths_and_sha256_digest": report["bundled_paths_and_sha256_digest"],
        "public_input_summary": {key: value for key, value in report.get("recovered_public_input_correspondence", {}).items()
                                 if key not in {"rows", "policy"}},
        "full_report_sha256": hashlib.sha256(args.output.read_bytes()).hexdigest()}
    if args.summary:
        summary["rows"] = [{key: value for key, value in row.items() if key != "candidates"}
                           for row in report["rows"]]
        for row, full_row in zip(summary["rows"], report["rows"]):
            row["same_class_and_layer_height_candidates"] = [{
                "name": c["name"], "different_settings_count": c["different_settings_count"],
                "concrete_configdef_witnesses": c["concrete_configdef_witnesses"]}
                for c in full_row["candidates"] if c["same_class_and_layer_height"]]
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in summary.items() if key != "rows"}, indent=2))


if __name__ == "__main__":
    main()
