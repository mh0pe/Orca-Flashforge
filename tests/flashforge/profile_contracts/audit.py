#!/usr/bin/env python3
"""Validate bundled preset declarations against the actual public resource bytes.

This is an offline integration audit, not native line/branch coverage or a claim
that every configuration value has been accepted by DynamicPrintConfig.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import struct
import subprocess
import xml.etree.ElementTree as ET
import zlib

ROOT = Path(__file__).resolve().parents[3]
LISTS = ("machine_model_list", "process_list", "filament_list", "machine_list")
LIBRARY = "OrcaFilamentLibrary"


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON member {key!r}")
        result[key] = value
    return result


def load_json(raw):
    value = json.loads(raw, object_pairs_hook=unique_members,
                       parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    if not isinstance(value, dict):
        raise ValueError("profile document must be an object")
    return value


def cstyle_list(value):
    """The semicolon/string grammar in Config.cpp::unescape_strings_cstyle."""
    if not isinstance(value, str):
        raise ValueError("expected semicolon-separated string")
    result, pos = [], 0
    while pos < len(value):
        while pos < len(value) and value[pos] in " \t":
            pos += 1
        if pos == len(value):
            return result
        word = []
        if value[pos] == '"':
            pos += 1
            while pos < len(value) and value[pos] != '"':
                char = value[pos]
                if char == "\\":
                    pos += 1
                    if pos == len(value):
                        raise ValueError("unterminated escape")
                    char = {"r": "\r", "n": "\n"}.get(value[pos], value[pos])
                word.append(char)
                pos += 1
            if pos == len(value):
                raise ValueError("unterminated quote")
            pos += 1
        else:
            while pos < len(value) and value[pos] != ";":
                word.append(value[pos])
                pos += 1
        result.append("".join(word))
        while pos < len(value) and value[pos] in " \t":
            pos += 1
        if pos == len(value):
            return result
        if value[pos] != ";":
            raise ValueError("expected semicolon after quoted string")
        pos += 1
        if pos == len(value):
            result.append("")
    return result


def relative_path(value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("expected nonempty relative POSIX path")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or ":" in value or str(path) != value:
        raise ValueError(f"nonportable relative path {value!r}")
    return path


def inspect_asset(path, raw):
    """Check complete PNG chunks, finite STL triangles, SVG XML or helper syntax."""
    suffix = path.suffix.lower()
    if suffix == ".png":
        if raw[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("invalid PNG signature")
        pos, chunks, compressed, header = 8, [], bytearray(), None
        while pos < len(raw):
            if pos + 12 > len(raw):
                raise ValueError("truncated PNG chunk")
            length = struct.unpack_from(">I", raw, pos)[0]
            tag = raw[pos + 4:pos + 8]
            end = pos + 12 + length
            if end > len(raw):
                raise ValueError("truncated PNG data")
            data = raw[pos + 8:pos + 8 + length]
            crc = struct.unpack_from(">I", raw, pos + 8 + length)[0]
            if zlib.crc32(tag + data) & 0xffffffff != crc:
                raise ValueError("PNG chunk CRC mismatch")
            if tag == b"IHDR":
                if header is not None or chunks or length != 13:
                    raise ValueError("invalid PNG IHDR")
                header = struct.unpack(">IIBBBBB", data)
            if tag == b"IDAT":
                compressed.extend(data)
            chunks.append(tag)
            pos = end
            if tag == b"IEND":
                if length or pos != len(raw):
                    raise ValueError("unexpected PNG data after IEND")
                break
        if not header or not chunks or chunks[-1] != b"IEND" or not compressed:
            raise ValueError("incomplete PNG")
        width, height, depth, color, compression, filtering, interlace = header
        if not width or not height or width * height > 100_000_000:
            raise ValueError("invalid PNG dimensions")
        channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color)
        valid_depths = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8},
                        4: {8, 16}, 6: {8, 16}}
        if channels is None or depth not in valid_depths[color] or compression or filtering:
            raise ValueError("invalid PNG encoding")
        if interlace not in {0, 1}:
            raise ValueError("invalid PNG interlace")
        passes = [(0, 0, 1, 1)] if not interlace else [
            (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
            (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]
        rows = []
        for x, y, dx, dy in passes:
            w = max(0, (width - x + dx - 1) // dx)
            h = max(0, (height - y + dy - 1) // dy)
            if w and h:
                rows.extend([1 + (w * channels * depth + 7) // 8] * h)
        expected = sum(rows)
        decoder = zlib.decompressobj()
        decoded = decoder.decompress(compressed, expected + 1)
        if len(decoded) != expected or not decoder.eof or decoder.unused_data:
            raise ValueError("PNG inflated size does not match image")
        offset = 0
        for length in rows:
            if decoded[offset] > 4:
                raise ValueError("invalid PNG row filter")
            offset += length
        return {"format": "PNG", "width": width, "height": height,
                "chunks": len(chunks), "inflated_bytes": len(decoded)}
    if suffix == ".stl":
        if len(raw) >= 84:
            count = struct.unpack_from("<I", raw, 80)[0]
            if count and 84 + count * 50 == len(raw):
                for offset in range(84, len(raw), 50):
                    if not all(math.isfinite(v) for v in struct.unpack_from("<12f", raw, offset)):
                        raise ValueError("nonfinite STL normal/vertex")
                return {"format": "binary STL", "triangles": count}
        text = raw.decode("ascii")
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines or not lines[0].startswith("solid") or not lines[-1].startswith("endsolid"):
            raise ValueError("invalid STL byte length/header")
        count = 0
        body = lines[1:-1]
        if len(body) % 7:
            raise ValueError("invalid ASCII STL facet length")
        for pos in range(0, len(body), 7):
            facet = body[pos:pos + 7]
            if not (facet[0].startswith("facet normal ") and facet[1] == "outer loop"
                    and facet[5] == "endloop" and facet[6] == "endfacet"):
                raise ValueError("invalid ASCII STL facet")
            vectors = [facet[0].split()[2:]]
            for line in facet[2:5]:
                if not line.startswith("vertex "):
                    raise ValueError("missing STL vertex")
                vectors.append(line.split()[1:])
            if any(len(v) != 3 or not all(math.isfinite(float(n)) for n in v) for v in vectors):
                raise ValueError("invalid ASCII STL vector")
            count += 1
        if not count:
            raise ValueError("empty STL")
        return {"format": "ASCII STL", "triangles": count}
    if suffix == ".svg":
        node = ET.fromstring(raw)
        if node.tag.rsplit("}", 1)[-1] != "svg":
            raise ValueError("missing SVG document element")
        return {"format": "SVG XML"}
    if suffix == ".py":
        ast.parse(raw, filename=str(path))
        return {"format": "Python source", "executed": False}
    raise ValueError(f"unclassified resource suffix {suffix!r}")


class Auditor:
    def __init__(self, root):
        self.root = Path(root)
        self.folder = self.root / "resources/profiles"
        self.documents, self.rows, self.issues, self.references = {}, {}, [], []
        self.manifests, self.declared, self.effective = {}, {}, {}
        self.all_paths = {p.relative_to(self.root).as_posix() for p in self.folder.rglob("*") if p.is_file()}

    def issue(self, level, code, path, **details):
        self.issues.append({"level": level, "code": code, "path": str(path), **details})

    def reference(self, source, relation, target, exists, **details):
        self.references.append({"source": source, "relation": relation, "target": target,
                                "resolved": exists, **details})
        if not exists:
            self.issue("error", "missing-" + relation, source, target=target)

    def read(self):
        for path in sorted(self.all_paths):
            raw = (self.root / path).read_bytes()
            self.rows[path] = {"path": path, "bytes": len(raw), "sha256": sha256(raw), "kind": "invalid-resource"}
            try:
                if path.endswith(".json"):
                    value = load_json(raw)
                    self.documents[path] = value
                    self.rows[path]["kind"] = "json"
                else:
                    self.rows[path].update(kind="asset-or-helper", validation=inspect_asset(Path(path), raw))
            except (ValueError, UnicodeError, SyntaxError, ET.ParseError, zlib.error) as exc:
                self.issue("error", "invalid-resource", path, reason=str(exc))

    def declarations(self):
        for path, doc in self.documents.items():
            if PurePosixPath(path).parent != PurePosixPath("resources/profiles"):
                continue
            if not any(key in doc for key in LISTS):
                self.rows[path]["kind"] = "auxiliary-json"
                continue
            vendor = PurePosixPath(path).stem
            self.manifests[vendor] = doc
            self.rows[path]["kind"] = "vendor-manifest"
            for key in LISTS:
                entries = doc.get(key, [])
                if not isinstance(entries, list):
                    self.issue("error", "invalid-manifest-list", path, key=key)
                    continue
                names, paths = set(), set()
                for ordinal, entry in enumerate(entries):
                    if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"]:
                        self.issue("error", "invalid-manifest-entry", path, key=key, ordinal=ordinal)
                        continue
                    try:
                        subpath = relative_path(entry.get("sub_path"))
                    except ValueError as exc:
                        self.issue("error", "invalid-manifest-path", path, key=key, ordinal=ordinal, reason=str(exc))
                        continue
                    target = str(PurePosixPath("resources/profiles") / vendor / subpath)
                    self.reference(path, "manifest-file", target, target in self.documents)
                    if entry["name"] in names or target in paths:
                        self.issue("error", "duplicate-manifest-entry", path, key=key, name=entry["name"])
                    names.add(entry["name"])
                    paths.add(target)
                    if target not in self.documents:
                        continue
                    child = self.documents[target]
                    if child.get("name") != entry["name"]:
                        self.issue("error", "manifest-name-mismatch", target,
                                   manifest_name=entry["name"], document_name=child.get("name"))
                    if target in self.declared:
                        self.issue("error", "duplicate-profile-file", target)
                    self.declared[target] = (vendor, key, ordinal)
                    self.rows[target].update(kind="declared-profile", vendor=vendor,
                                             list=key, ordinal=ordinal, name=child.get("name"))
        for path in self.documents.keys() - self.declared.keys():
            if PurePosixPath(path).parent != PurePosixPath("resources/profiles"):
                self.rows[path]["kind"] = "dormant-profile"

    def load_order(self):
        global_configs = {}
        vendors = sorted(self.manifests, key=lambda v: (v != LIBRARY, v))
        for vendor in vendors:
            for key in LISTS:
                if key == "machine_model_list":
                    continue
                configs = {}
                rows = sorted(((info[2], path) for path, info in self.declared.items()
                               if info[:2] == (vendor, key)))
                for _, path in rows:
                    doc = self.documents[path]
                    name = doc.get("name")
                    if not isinstance(name, str) or not name:
                        self.issue("error", "invalid-profile-name", path)
                        continue
                    if doc.get("instantiation") not in ("true", "false"):
                        self.issue("error", "invalid-instantiation", path, value=doc.get("instantiation"))
                    if name in configs:
                        self.issue("error", "duplicate-config-name", path, name=name)
                        continue
                    parent, parent_path, chain = {}, None, []
                    if "inherits" in doc:
                        inherited = doc["inherits"]
                        if not isinstance(inherited, str) or not inherited:
                            self.issue("error", "invalid-inherits", path, value=inherited)
                            continue
                        previous = configs.get(inherited, global_configs.get(inherited))
                        if previous is None:
                            self.issue("error", "missing-or-late-parent", path, parent=inherited)
                            continue
                        parent_path, parent, chain = previous
                        self.reference(path, "parent", parent_path, True)
                    combined = dict(parent)
                    combined.update(doc)
                    chain = [*chain, path]
                    configs[name] = (path, combined, chain)
                    self.effective[path] = combined
                    self.rows[path]["inheritance_chain"] = chain
                    if key == "filament_list" and doc.get("instantiation") == "true" and not combined.get("filament_id"):
                        self.issue("error", "missing-filament-id", path)
                if vendor == LIBRARY and key == "filament_list":
                    global_configs = configs

    def name_table(self, vendor, key, instantiated=False):
        result = {}
        for path, (owner, kind, _) in self.declared.items():
            if owner == vendor and kind == key and path in self.effective:
                if not instantiated or self.documents[path].get("instantiation") == "true":
                    result[self.documents[path]["name"]] = path
        return result

    def dormant_chains(self):
        tables = {}
        for path, doc in self.documents.items():
            parts = PurePosixPath(path).parts
            if len(parts) < 5 or parts[3] not in {"process", "filament", "machine"}:
                continue
            name = doc.get("name")
            if isinstance(name, str) and name:
                tables.setdefault((parts[2], parts[3]), {})[name] = path

        def visit(path, seen):
            if path in seen:
                raise ValueError("dormant inheritance cycle")
            doc = self.documents[path]
            if "inherits" not in doc:
                return [path]
            name = doc["inherits"]
            if not isinstance(name, str) or not name:
                raise ValueError("invalid dormant parent name")
            parts = PurePosixPath(path).parts
            local = tables.get((parts[2], parts[3]), {})
            parent = local.get(name, tables.get((LIBRARY, "filament"), {}).get(name))
            if parent is None:
                raise ValueError(f"missing dormant parent {name!r}")
            return [*visit(parent, {*seen, path}), path]

        for path, row in self.rows.items():
            if row["kind"] == "dormant-profile":
                try:
                    row["dormant_dependency_chain"] = visit(path, set())
                except ValueError as exc:
                    self.issue("error", "invalid-dormant-chain", path, reason=str(exc))

    def list_value(self, path, key, value):
        if not isinstance(value, list) or any(not isinstance(v, str) or not v for v in value):
            self.issue("error", "invalid-reference-list", path, key=key)
            return []
        return value

    def links(self):
        for vendor, manifest in self.manifests.items():
            machines = self.name_table(vendor, "machine_list", True)
            processes = self.name_table(vendor, "process_list", True)
            filaments = {**self.name_table(LIBRARY, "filament_list", True),
                         **self.name_table(vendor, "filament_list", True)}
            filament_templates = {**self.name_table(LIBRARY, "filament_list"),
                                  **self.name_table(vendor, "filament_list")}
            models = {}
            for path, (owner, key, _) in self.declared.items():
                if owner != vendor or key != "machine_model_list":
                    continue
                doc = self.documents[path]
                models[doc["name"]] = (path, doc)
                try:
                    variants = cstyle_list(doc.get("nozzle_diameter"))
                    if not variants or any(not v for v in variants) or len(set(variants)) != len(variants):
                        raise ValueError("empty/duplicate variant")
                    self.rows[path]["variants"] = variants
                except ValueError as exc:
                    self.issue("error", "invalid-model-variants", path, reason=str(exc))
                for key in ("bed_model", "bed_texture", "hotend_model"):
                    asset = doc.get(key, "")
                    if not asset:
                        if key != "hotend_model":
                            continue
                        target = "resources/profiles/hotend.stl"
                    else:
                        try:
                            target = str(PurePosixPath("resources/profiles") / vendor / relative_path(asset))
                        except ValueError as exc:
                            self.issue("error", "invalid-asset-path", path, key=key, reason=str(exc))
                            continue
                    self.reference(path, key, target, target in self.all_paths)
                cover = f"resources/profiles/{vendor}/{doc['name']}_cover.png"
                fallback = f"resources/web/image/printer/{doc['name']}_cover.png"
                if cover in self.all_paths:
                    self.reference(path, "cover", cover, True)
                elif (self.root / fallback).is_file():
                    self.reference(path, "cover", fallback, True)
                else:
                    # Cover images are optional in custom printer declarations.
                    self.issue("observation", "missing-optional-cover", path, attempted=[cover, fallback])
                try:
                    materials = sorted(set(cstyle_list(doc.get("default_materials", ""))))
                    for name in (v for v in materials if v):
                        target = filaments.get(name, filament_templates.get(name))
                        self.reference(path, "model-default-material", target or name, target is not None,
                                       declared_name=name, instantiated=name in filaments)
                        if target and name not in filaments:
                            self.issue("native-review", "default-material-is-template", path,
                                       name=name, template=target)
                        elif target:
                            compatible = self.effective[target].get("compatible_printers", [])
                            model_machines = {name for name, machine_path in machines.items()
                                              if self.effective[machine_path].get("printer_model") == doc["name"]}
                            if compatible and not model_machines.intersection(compatible):
                                self.issue("error", "model-default-incompatible", path,
                                           name=name, target=target)
                except ValueError as exc:
                    self.issue("error", "invalid-default-materials", path, reason=str(exc))
            for path, (owner, key, _) in self.declared.items():
                if owner != vendor or path not in self.effective:
                    continue
                doc, effective = self.documents[path], self.effective[path]
                if doc.get("instantiation") != "true":
                    continue
                if key in {"filament_list", "process_list"}:
                    values = self.list_value(path, "compatible_printers", effective.get("compatible_printers", []))
                    for name in values:
                        self.reference(path, "compatible-printer", machines.get(name, name), name in machines)
                    if key == "filament_list" and values and "compatible_printers" not in doc:
                        self.issue("native-review", "guide-compatibility-is-inherited", path,
                                   effective_printers=values)
                if key != "machine_list":
                    continue
                model = effective.get("printer_model")
                variant = effective.get("printer_variant")
                self.reference(path, "printer-model", models[model][0] if model in models else str(model), model in models)
                if model in models and variant not in self.rows[models[model][0]].get("variants", []):
                    self.issue("error", "unknown-model-variant", path, variant=variant)
                targets = [("default_print_profile", processes), ("default_filament_profile", filaments)]
                for field, table in targets:
                    values = effective.get(field, "" if field == "default_print_profile" else [])
                    if field == "default_print_profile":
                        if not isinstance(values, str):
                            self.issue("error", "invalid-process-default", path)
                            continue
                        values = [values] if values else []
                    else:
                        values = self.list_value(path, field, values)
                    for name in values:
                        self.reference(path, field, table.get(name, name), name in table)
                        if name in table:
                            compatible = self.effective[table[name]].get("compatible_printers", [])
                            if compatible and doc["name"] not in compatible:
                                self.issue("error", "incompatible-default", path, field=field, target=table[name])

    def result(self, scope_path=None):
        if scope_path and Path(scope_path).is_file():
            scope = json.loads(Path(scope_path).read_text(encoding="utf-8"))
            selected = [row for row in scope["files"] if row["category"] == "printer_profile" and row["after"]]
            expected = {row["path"] for row in selected}
            for path in expected - self.rows.keys():
                self.issue("error", "missing-scope-file", path)
            for path, row in self.rows.items():
                row["surviving_custom_obligation"] = path in expected
            scope_count = len(expected)
        else:
            scope_count = None
        issues = sorted(self.issues, key=lambda x: (x["level"], x["code"], x["path"]))
        error_count = sum(row["level"] == "error" for row in issues)
        candidates = []
        for issue in issues:
            if issue["code"] != "default-material-is-template":
                continue
            model = self.documents[issue["path"]]["name"]
            printer_names = {doc["name"] for path, doc in self.effective.items()
                             if self.declared[path][1] == "machine_list"
                             and doc.get("printer_model") == model
                             and self.documents[path].get("instantiation") == "true"}
            descendants = []
            for path, doc in self.effective.items():
                if (self.declared[path][1] != "filament_list"
                        or self.documents[path].get("instantiation") != "true"
                        or issue["template"] not in self.rows[path]["inheritance_chain"]):
                    continue
                compatible = sorted(printer_names.intersection(doc.get("compatible_printers", [])))
                if compatible:
                    descendants.append({"path": path, "name": doc["name"],
                                        "compatible_model_printers": compatible,
                                        "inheritance_chain": self.rows[path]["inheritance_chain"]})
            candidates.append({**issue, "model_name": model,
                               "compatible_instantiated_descendants": descendants})
        return {
            "schema": "orca.public-profile-integration.v1",
            "native_execution_coverage": False,
            "all_configuration_values_semantically_validated": False,
            "scope_paths_expected": scope_count,
            "scope_paths_inspected": sum(row.get("surviving_custom_obligation", False) for row in self.rows.values()),
            "counts": {"files": len(self.rows), "json_documents": len(self.documents),
                       "declared_profiles": len(self.declared), "vendor_manifests": len(self.manifests),
                       "resolved_inheritance_profiles": len(self.effective), "references": len(self.references),
                       "kinds": dict(Counter(row["kind"] for row in self.rows.values())),
                       "issues": dict(Counter(row["level"] for row in issues)),
                       "issue_codes": dict(Counter(row["code"] for row in issues))},
            "structural_errors": error_count, "structural_pass": error_count == 0,
            "rows": sorted(self.rows.values(), key=lambda row: row["path"]),
            "references": self.references, "issues": issues,
            "template_default_descendant_candidates": candidates,
            "limits": ["No native PresetBundle/GUI execution is claimed by this offline audit.",
                       "No G-code execution, printing, backend delivery or hardware calibration is validated.",
                       "Dormant JSON files are parsed and hashed but are not enrolled in vendor manifests.",
                       "A structurally resolved profile does not prove print quality or every ConfigDef constraint."],
        }

    def run(self, scope_path=None):
        self.read()
        self.declarations()
        self.load_order()
        self.dormant_chains()
        self.links()
        return self.result(scope_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = Auditor(args.repo).run(args.repo / "tests/flashforge/scope.json")
    try:
        result["git_head"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=args.repo, text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        result["git_head"] = None
    result["source_contracts"] = {
        name: sha256((args.repo / name).read_bytes()) for name in [
            "src/libslic3r/PresetBundle.cpp", "src/libslic3r/Preset.cpp",
            "src/libslic3r/Config.cpp", "src/slic3r/GUI/WebGuideDialog.cpp",
            "CMakeLists.txt", "src/CMakeLists.txt", "build_release_macos.sh"]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ["counts", "scope_paths_expected",
          "scope_paths_inspected", "structural_errors", "structural_pass"]}, indent=2))
    return 0 if result["structural_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
