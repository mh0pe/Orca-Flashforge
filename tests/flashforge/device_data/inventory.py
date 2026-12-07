#!/usr/bin/env python3
"""Inventory original explicit DeviceData bodies independently of gcov emission."""
from __future__ import annotations
import argparse
import importlib.metadata
import json
from pathlib import Path
import subprocess
from clang import cindex
from support import ROOT, HERE, PIN, TARGETS, configuration, digest

FUNCTIONS = {cindex.CursorKind.FUNCTION_DECL, cindex.CursorKind.CXX_METHOD, cindex.CursorKind.CONSTRUCTOR,
             cindex.CursorKind.DESTRUCTOR, cindex.CursorKind.CONVERSION_FUNCTION, cindex.CursorKind.FUNCTION_TEMPLATE}
BODIES = {cindex.CursorKind.COMPOUND_STMT, cindex.CursorKind.CXX_TRY_STMT}


def position(point):
    return {"line": point.line, "column": point.column}


def qualified(cursor):
    names = []
    while cursor and cursor.kind != cindex.CursorKind.TRANSLATION_UNIT:
        if cursor.displayname:
            names.append(cursor.displayname)
        cursor = cursor.semantic_parent
    return "::".join(reversed(names))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix", type=Path)
    parser.add_argument("--resource-dir", type=Path, required=True)
    args = parser.parse_args()
    subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
    resource = args.resource_dir.resolve()
    if not (resource / "include/stddef.h").is_file():
        raise RuntimeError("Missing actual Clang resource headers")
    flags, _, _ = configuration(args.deps_prefix.resolve() if args.deps_prefix else None)
    flags = ["-x", "c++", f"-resource-dir={resource}", *flags]
    tu = cindex.Index.create().parse(str(TARGETS[0]), args=flags)
    diagnostics = [{"severity": item.severity, "message": str(item)} for item in tu.diagnostics]
    if any(item["severity"] >= cindex.Diagnostic.Error for item in diagnostics):
        raise RuntimeError(json.dumps(diagnostics, indent=2))
    by_file = {target: [] for target in TARGETS}

    def visit(cursor):
        location = Path(cursor.location.file.name).resolve() if cursor.location.file else None
        if location and location not in by_file:
            return
        if location in by_file and cursor.kind in FUNCTIONS and cursor.is_definition():
            bodies = [child for child in cursor.get_children() if child.kind in BODIES]
            if bodies:
                by_file[location].append({"name": qualified(cursor), "kind": cursor.kind.name,
                    "usr": cursor.get_usr(), "mangled_name": cursor.mangled_name,
                    "definition_extent": {"start": position(cursor.extent.start), "end": position(cursor.extent.end)},
                    "body_extents": [{"start": position(body.extent.start), "end": position(body.extent.end)} for body in bodies]})
        for child in cursor.get_children():
            visit(child)

    visit(tu.cursor)
    report = {"schema_version": 1, "source_commit": PIN, "platform": "linux",
        "configuration": "C++17, actual wx GTK Unicode and original FlashForge headers; three GUI boundary adapters",
        "generator_sha256": digest(Path(__file__)), "libclang_package_version": importlib.metadata.version("libclang"),
        "resource_directory": str(resource), "arguments": flags, "complete_source_inventory": False,
        "eligible_for_rebase": False, "limitations": [
            "Only active explicit bodies in these two source files and this preprocessing configuration are inventoried.",
            "Implicit generated bodies, other platforms and all template instantiations are not established.",
            "A compiler source-span match is an observation, not proof of equivalence or assertion quality."],
        "files": [{"path": str(target.relative_to(ROOT)), "source_sha256": digest(target), "parse_valid": True,
                   "diagnostics": diagnostics, "explicit_bodies": len(by_file[target]), "obligations": by_file[target]} for target in TARGETS]}
    output = HERE / "source-obligations.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"output": str(output), "sha256": digest(output),
                      "explicit_bodies": {str(path.relative_to(ROOT)): len(bodies) for path, bodies in by_file.items()}}, indent=2))


if __name__ == "__main__":
    main()
