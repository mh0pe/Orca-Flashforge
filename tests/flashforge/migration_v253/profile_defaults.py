#!/usr/bin/env python3
"""Reproduce the bounded profile-default migration from pinned public source.

This checks inherited JSON and explicit system-printer compatibility lists. It
does not evaluate ConfigDef defaults, variant-array resizing, expressions, or
hardware behavior. Those remain native profile-validator and slicing checks.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

UPSTREAM = "40c05129f566f3aef354ef4f9a6b3761fc678365"
ORIGINAL = "c45cc8216c184574c36873314ae7caea67c7a1ad"
EVIDENCE = "abe6cd69595bebb6c908a35686d95058d6a9139b"
ORIGINAL_DEFAULTS_SHA256 = "b80b5802c208e2ebd09e23e61a26ee5de0ce10ad39a8a727031c1c40c6705e8d"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INPUT = HERE / "inputs/original-unresolved-defaults.json"
LEDGER = HERE / "profile-default-decisions.json"
KINDS = ("machine_model", "machine", "process", "filament")
LIBRARY = "OrcaFilamentLibrary"


def parse_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique)


def identity(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "git_blob": hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()}


class Reader:
    def __init__(self, root, ref=None):
        self.root, self.ref, self.inputs = Path(root), ref, {}

    def __call__(self, path):
        if path not in self.inputs:
            if self.ref:
                raw = subprocess.check_output(
                    ["git", "show", f"{self.ref}:{path}"], cwd=self.root)
            else:
                raw = (self.root / path).read_bytes()
            self.inputs[path] = raw
        return self.inputs[path]


class Catalog:
    """Only explicit declared names and the relevant JSON fields are resolved."""
    def __init__(self, reader):
        self.read = reader
        self.index, self.documents, self.resolved = {}, {}, {}
        for vendor in (LIBRARY, "Custom", "Flashforge"):
            manifest = parse_json(reader(f"resources/profiles/{vendor}.json"))
            index = self.index[vendor] = {}
            for kind in KINDS:
                for entry in manifest.get(kind + "_list", []):
                    name, subpath = entry["name"], PurePosixPath(entry["sub_path"])
                    if subpath.is_absolute() or ".." in subpath.parts:
                        raise ValueError(f"Invalid declared profile path: {subpath}")
                    if name in index:
                        raise ValueError(f"Duplicate declared name in {vendor}: {name}")
                    index[name] = (kind, f"resources/profiles/{vendor}/{subpath}")

    def locate(self, vendor, name, kind=None):
        entry = self.index[vendor].get(name)
        if entry is None and kind == "filament" and vendor != LIBRARY:
            vendor, entry = LIBRARY, self.index[LIBRARY].get(name)
        if entry is None or (kind and entry[0] != kind):
            raise ValueError(f"Missing declared {kind or 'profile'}: {vendor}:{name}")
        return vendor, entry[0], entry[1]

    def raw(self, vendor, name, kind=None):
        vendor, kind, path = self.locate(vendor, name, kind)
        if path not in self.documents:
            value = parse_json(self.read(path))
            if value.get("name") != name or value.get("type") != kind:
                raise ValueError(f"Manifest identity differs from profile: {path}")
            self.documents[path] = value
        return self.documents[path]

    def resolve(self, vendor, name, kind=None, seen=frozenset()):
        vendor, kind, path = self.locate(vendor, name, kind)
        if path in seen:
            raise ValueError(f"Inheritance cycle: {path}")
        if path not in self.resolved:
            raw = self.raw(vendor, name, kind)
            # Native include composition omits keys equal to built-in defaults.
            # Do not approximate that behavior in a source-only compatibility check.
            if raw.get("include"):
                raise ValueError(f"Native include composition needs qualification: {path}")
            value = {}
            if "inherits" in raw:
                value.update(self.resolve(vendor, raw["inherits"], kind, seen | {path}))
            value.update(raw)
            self.resolved[path] = value
        return self.resolved[path]

    def selectable(self, vendor, name, kind):
        return self.raw(vendor, name, kind).get("instantiation") == "true"

    def compatible(self, vendor, name, kind, printer):
        if not self.selectable(vendor, name, kind):
            return False
        document = self.resolve(vendor, name, kind)
        printers = document.get("compatible_printers", [])
        if not isinstance(printers, list) or not all(isinstance(x, str) for x in printers):
            raise ValueError(f"Invalid compatible_printers: {name}")
        if printers:
            return printer in printers
        if document.get("compatible_printers_condition"):
            raise ValueError(f"Compatibility expression requires native evaluation: {name}")
        location, _, _ = self.locate(vendor, name, kind)
        if location == LIBRARY:
            raise ValueError(f"Unrestricted library alias exclusions need native evaluation: {name}")
        return True

    def variants(self, vendor, model):
        result = []
        declared = self.raw(vendor, model, "machine_model")["nozzle_diameter"].split(";")
        for name, (kind, _) in self.index[vendor].items():
            if kind == "machine" and self.selectable(vendor, name, kind):
                value = self.resolve(vendor, name, kind)
                if value.get("printer_model") == model:
                    if value.get("printer_variant") not in declared:
                        raise ValueError(f"Model does not declare variant: {name}")
                    result.append(name)
        if not result:
            raise ValueError(f"No declared selectable variants: {model}")
        return result

    def source(self, vendor, name, kind=None):
        _, _, path = self.locate(vendor, name, kind)
        return {"path": path, **identity(self.read(path))}


def default_names(document, field):
    value = document.get(field)
    if field == "default_materials":
        return value.split(";") if value else []
    if field == "default_print_profile":
        return [value] if value else []
    if not isinstance(value, list):
        raise ValueError(f"Invalid {field} in {document.get('name')}")
    return value


def declared_aliases(document):
    value = document.get("renamed_from", "")
    if not isinstance(value, str):
        raise ValueError("renamed_from must be a string")
    return value.split(";") if value else []


def join_original(catalog, original):
    vendor, owner, field = (original[key] for key in ("vendor", "owner", "field"))
    owner_kind = "machine_model" if field == "default_materials" else "machine"
    target_kind = "process" if field == "default_print_profile" else "filament"
    names = default_names(catalog.resolve(vendor, owner, owner_kind), field)
    if field == "default_materials":
        names = [name for name in names if name == original["name"] or
                 original["name"] in declared_aliases(catalog.raw(vendor, name, target_kind))]
    if len(names) != 1:
        raise ValueError(f"Original reference has {len(names)} target matches: {original}")
    name = names[0]
    variants = catalog.variants(vendor, owner) if owner_kind == "machine_model" else [owner]
    compatible = [printer for printer in variants
                  if catalog.compatible(vendor, name, target_kind, printer)]
    return {"name": name, "kind": target_kind, "owner": catalog.source(vendor, owner, owner_kind),
            "preset": catalog.source(vendor, name, target_kind), "compatible_variants": compatible}


def unique_model_material(catalog, vendor, printer, requested):
    machine = catalog.resolve(vendor, printer, "machine")
    model = machine["printer_model"]
    desired = catalog.resolve(vendor, requested, "filament")["filament_type"]
    candidates = [name for name in default_names(catalog.raw(vendor, model, "machine_model"), "default_materials")
                  if catalog.compatible(vendor, name, "filament", printer)
                  and catalog.resolve(vendor, name, "filament").get("filament_type") == desired]
    if len(candidates) != 1:
        raise ValueError(f"Expected one model-declared compatible material family for {printer}: {candidates}")
    return candidates[0], model


def derive_plan(catalog, originals):
    rows, changes = [], {}
    for number, original in enumerate(originals, 1):
        target = join_original(catalog, original)
        vendor, owner, field = (original[key] for key in ("vendor", "owner", "field"))
        path = target["owner"]["path"]
        decision, selected, reason = "adopt_upstream_mapping", target["name"], "Pinned upstream declares a selectable compatible preset."
        extra = {}
        if not target["compatible_variants"]:
            update = changes.setdefault(path, {})
            if field == "default_materials":
                decision, selected = "remove_incompatible_model_default", None
                reason = "No declared model variant is compatible. Keep the preset and its compatibility unchanged; remove only the unusable setup-default reference."
                current = update.get(field, catalog.raw(vendor, owner, "machine_model")[field])
                update[field] = ";".join(name for name in current.split(";") if name != target["name"])
            elif field == "default_filament_profile":
                decision = "align_with_declared_model_material"
                selected, model = unique_model_material(catalog, vendor, owner, target["name"])
                reason = "Use the unique compatible material of the same family explicitly declared by the upstream model. This is target-default alignment, not old-settings equivalence."
                update[field] = [selected]
                extra = {"model": catalog.source(vendor, model, "machine_model"),
                         "selected_preset": catalog.source(vendor, selected, "filament"),
                         "old_vendor": catalog.resolve(vendor, target["name"], "filament").get("filament_vendor"),
                         "selected_vendor": catalog.resolve(vendor, selected, "filament").get("filament_vendor")}
            elif vendor == "Custom" and owner in ("MyKlipper 0.2 nozzle", "MyToolChanger 0.2 nozzle"):
                decision, selected = "leave_process_unspecified", None
                reason = "The inherited Standard process is incompatible. Several quality tiers are valid and source supplies no unique replacement. An explicit empty leaf override retains host compatibility selection without inventing a process default."
                update[field] = ""
            else:
                raise ValueError(f"Unreviewed invalid default: {original}")
        rows.append({"id": f"D{number:03d}", "original": original, "upstream": target,
                     "decision": decision, "selected_name": selected, "reason": reason, **extra})
    expected = {"adopt_upstream_mapping": 76, "align_with_declared_model_material": 8,
                "remove_incompatible_model_default": 33, "leave_process_unspecified": 2}
    if dict(Counter(row["decision"] for row in rows)) != expected or len(changes) != 13:
        raise ValueError("Pinned profile decision inventory changed")
    for vendor in ("Custom", "Flashforge"):
        path = f"resources/profiles/{vendor}.json"
        before = parse_json(catalog.read(path))["version"]
        numbers = [int(part) for part in before.split(".")]
        numbers[-1] += 1
        if numbers[-1] > 99:
            numbers[-2], numbers[-1] = numbers[-2] + 1, 0
        changes[path] = {"version": ".".join(f"{number:02d}" for number in numbers)}
    return rows, changes


def replace_field(text, field, value):
    """Replace one JSON value without reformatting unrelated keys or strings."""
    matches = list(re.finditer(r'(?m)^([ \t]*)"' + re.escape(field) + r'"\s*:\s*', text))
    encoded = json.dumps(value, ensure_ascii=False)
    if matches:
        if len(matches) != 1:
            raise ValueError(f"Ambiguous JSON field: {field}")
        match = matches[0]
        _, length = json.JSONDecoder().raw_decode(text[match.end():])
        return text[:match.end()] + encoded + text[match.end() + length:]
    indent = re.search(r'(?m)^([ \t]+)"', text).group(1)
    closing = text.rfind("}")
    prefix = text[:closing].rstrip()
    newline = "\r\n" if "\r\n" in text else "\n"
    return prefix + "," + newline + indent + json.dumps(field) + ": " + encoded + newline + text[closing:]


def apply_plan(root, upstream, changes):
    for path, fields in changes.items():
        destination = root / path
        raw = destination.read_bytes()
        before, current = parse_json(upstream(path)), parse_json(raw)
        expected = {**before, **fields}
        if current not in (before, expected):
            raise ValueError(f"Refusing to overwrite independent profile edits: {path}")
        if current == expected:
            continue
        text = raw.decode("utf-8")
        for field, value in fields.items():
            text = replace_field(text, field, value)
        if parse_json(text) != expected:
            raise ValueError(f"Unexpected profile rewrite: {path}")
        destination.write_bytes(text.encode("utf-8"))


def verify_worktree(root, upstream, rows, changes):
    current = Catalog(Reader(root))
    for path, fields in changes.items():
        before = parse_json(upstream(path))
        if parse_json(current.read(path)) != {**before, **fields}:
            raise ValueError(f"Profile differs from the bounded migration: {path}")
    for row in rows:
        source, selected = row["original"], row["selected_name"]
        vendor, owner, field = (source[key] for key in ("vendor", "owner", "field"))
        kind = "machine_model" if field == "default_materials" else "machine"
        names = default_names(current.resolve(vendor, owner, kind), field)
        if selected is None:
            if row["decision"] == "leave_process_unspecified" and names:
                raise ValueError(f"Unspecified process gained a default: {owner}")
            if row["decision"] == "remove_incompatible_model_default" and row["upstream"]["name"] in names:
                raise ValueError(f"Incompatible model default remains: {owner}")
        elif selected not in names:
            raise ValueError(f"Selected target default missing: {owner}:{selected}")
    owners = sorted({(row["original"]["vendor"], row["original"]["owner"]) for row in rows})
    valid, unspecified = 0, 0
    for vendor, owner in owners:
        document = current.resolve(vendor, owner)
        is_model = document["type"] == "machine_model"
        variants = current.variants(vendor, owner) if is_model else [owner]
        fields = sorted({row["original"]["field"] for row in rows
                         if (row["original"]["vendor"], row["original"]["owner"]) == (vendor, owner)})
        material_covered = set()
        for field in fields:
            names = default_names(document, field)
            if field == "default_print_profile" and not names:
                unspecified += 1
            for name in names:
                kind = "process" if field == "default_print_profile" else "filament"
                compatible = {printer for printer in variants if current.compatible(vendor, name, kind, printer)}
                if not compatible:
                    raise ValueError(f"Unusable migrated default: {owner}:{name}")
                valid += 1
                if is_model:
                    material_covered.update(compatible)
        if is_model and material_covered != set(variants):
            raise ValueError(f"Model variant lost all setup materials: {owner}")
    # Selection must not hide an unrelated change to the selected material or
    # any parent used by these decisions. Check the complete read dependency
    # set, not only the thirteen edited owner documents.
    for path, raw in upstream.inputs.items():
        expected = {**parse_json(raw), **changes.get(path, {})}
        if parse_json(current.read(path)) != expected:
            raise ValueError(f"Profile dependency differs from the pinned migration: {path}")
    return {"affected_owners": len(owners), "valid_scoped_default_references": valid,
            "unspecified_process_defaults": unspecified, "invalid_scoped_default_references": 0,
            "bound_profile_inputs": len(upstream.inputs)}


def build_report(root, apply=False):
    raw = INPUT.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ORIGINAL_DEFAULTS_SHA256:
        raise ValueError("Original unresolved-default evidence changed")
    originals = parse_json(raw)
    if originals["count"] != 119 or len(originals["rows"]) != 119:
        raise ValueError("Original default denominator changed")
    upstream = Reader(root, UPSTREAM)
    rows, changes = derive_plan(Catalog(upstream), originals["rows"])
    if apply:
        apply_plan(root, upstream, changes)
    validation = verify_worktree(root, upstream, rows, changes)
    sources = {path: identity(value) for path, value in sorted(upstream.inputs.items())}
    native = {path: identity(upstream(path)) for path in
              ("src/libslic3r/Preset.cpp", "src/libslic3r/PresetBundle.cpp")}
    return {"schema": "orca.v253-profile-default-decisions.v1", "upstream_commit": UPSTREAM,
            "original_fork_commit": ORIGINAL, "evidence_commit": EVIDENCE,
            "original_corpus_commit": originals["corpus_commit"], "original_input": identity(raw),
            "original_obligations": 119, "original_evidence_modified": False,
            "original_source_eligibility_changed": False, "settings_equivalence_claimed": False,
            "native_execution_claimed": False, "hardware_validation_claimed": False,
            "counts": dict(sorted(Counter(row["decision"] for row in rows).items())),
            "validation": validation, "changes": changes, "upstream_inputs": sources,
            "native_contract_sources": native, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--write-ledger", action="store_true")
    args = parser.parse_args()
    report = build_report(args.repo.resolve(), args.apply)
    encoded = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.write_ledger:
        LEDGER.write_text(encoded, encoding="utf-8")
    elif LEDGER.read_text(encoding="utf-8") != encoded:
        raise SystemExit("Profile decision ledger differs from pinned source or the worktree")
    print(json.dumps({"counts": report["counts"], "validation": report["validation"]}, indent=2))


if __name__ == "__main__":
    main()
