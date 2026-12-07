#!/usr/bin/env python3
"""Independently inventory original active GUI bodies, including bound lambdas and inline input handlers."""
from __future__ import annotations
import argparse
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode = True
from clang import cindex
from support import ROOT, HERE, PIN, UNITS, TARGETS, configuration, digest, repository_name

FUNCTIONS = {cindex.CursorKind.FUNCTION_DECL, cindex.CursorKind.CXX_METHOD, cindex.CursorKind.CONSTRUCTOR,
             cindex.CursorKind.DESTRUCTOR, cindex.CursorKind.CONVERSION_FUNCTION, cindex.CursorKind.FUNCTION_TEMPLATE,
             cindex.CursorKind.LAMBDA_EXPR}
BODIES = {cindex.CursorKind.COMPOUND_STMT, cindex.CursorKind.CXX_TRY_STMT}


def point(value):
    return {"line": value.line, "column": value.column}


def qualified(cursor):
    values = []
    while cursor and cursor.kind != cindex.CursorKind.TRANSLATION_UNIT:
        if cursor.displayname:
            values.append(cursor.displayname)
        cursor = cursor.semantic_parent
    return "::".join(reversed(values))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix", type=Path)
    parser.add_argument("--resource-dir", type=Path, required=True)
    parser.add_argument("--cairo-prefix", type=Path,
                        help="Source-only prefix containing independently retained genuine Cairo headers")
    parser.add_argument("--syntax-check-fixture", action="store_true")
    args = parser.parse_args()
    subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
    resource = args.resource_dir.resolve()
    if not (resource / "include/stddef.h").is_file():
        raise RuntimeError("Missing actual Clang resource headers")
    flags, _, _ = configuration(args.deps_prefix.resolve() if args.deps_prefix else None,
                                cairo_prefix=args.cairo_prefix.resolve() if args.cairo_prefix else None)
    flags = ["-x", "c++", f"-resource-dir={resource}", *flags]
    records, diagnostics, dependencies = {path: [] for path in TARGETS}, {path: [] for path in TARGETS}, set(TARGETS)
    seen = set()
    for unit in UNITS:
        tu = cindex.Index.create().parse(str(unit), args=flags)
        messages = [{"severity": item.severity, "message": str(item)} for item in tu.diagnostics]
        if any(item["severity"] >= cindex.Diagnostic.Error for item in messages):
            raise RuntimeError(json.dumps(messages, indent=2))
        diagnostics[unit] = messages
        for item in tu.get_includes():
            path = Path(item.include.name).resolve()
            if path.is_relative_to(ROOT / "src"):
                dependencies.add(path)

        def visit(cursor, owner=""):
            location = Path(cursor.location.file.name).resolve() if cursor.location.file else None
            if location and location not in records:
                return
            current_owner = owner
            is_lambda = cursor.kind == cindex.CursorKind.LAMBDA_EXPR
            if location in records and cursor.kind in FUNCTIONS and (is_lambda or cursor.is_definition()):
                bodies = [child for child in cursor.get_children() if child.kind in BODIES]
                if bodies:
                    name = owner + "::<lambda@" + str(cursor.location.line) + ":" + str(cursor.location.column) + ">" if is_lambda else qualified(cursor)
                    key = (location, cursor.extent.start.line, cursor.extent.start.column, cursor.extent.end.line, cursor.extent.end.column,
                           cursor.kind.name, cursor.get_usr(), "" if is_lambda else cursor.mangled_name, name)
                    if key not in seen:
                        seen.add(key)
                        records[location].append({"name": name, "kind": cursor.kind.name, "usr": cursor.get_usr(),
                            "mangled_name": "" if is_lambda else cursor.mangled_name,
                            "definition_extent": {"start": point(cursor.extent.start), "end": point(cursor.extent.end)},
                            "body_extents": [{"start": point(body.extent.start), "end": point(body.extent.end)} for body in bodies]})
                    current_owner = name
            for child in cursor.get_children():
                visit(child, current_owner)

        visit(tu.cursor)
    syntax = []
    if args.syntax_check_fixture:
        for name in ("test_scroll_controls.cpp", "icons.cpp"):
            tu = cindex.Index.create().parse(str(HERE / name), args=flags)
            messages = [{"severity": item.severity, "message": str(item)} for item in tu.diagnostics]
            if any(item["severity"] >= cindex.Diagnostic.Error for item in messages):
                raise RuntimeError(json.dumps(messages, indent=2))
            syntax.append({"path": repository_name(HERE / name), "source_sha256": digest(HERE / name),
                           "status": "syntax_parsed_only", "diagnostics": messages, "native_execution": False})
    result = {"schema_version": 1, "source_commit": PIN, "platform": "linux", "configuration": "C++17; real wx GTK Unicode; original application Unicode/I18N defines; no include overlay",
        "generator_sha256": digest(Path(__file__)), "libclang_package_version": importlib.metadata.version("libclang"),
        "resource_directory": str(resource), "arguments": flags, "complete_source_inventory": False, "eligible_for_rebase": False,
        "limitations": ["Only active explicit bodies in this Linux/C++17 configuration are inventoried.",
                       "The original constructor does not initialize m_should_scroll; execution before the public SetLabel initialization remains UNEXECUTED.",
                       "The null-timer destruction branch, failed graphics-context allocation and Windows/macOS execution remain explicit unforced or platform obligations.",
                       "All eight scroll definitions and every explicit base-button body are retained independently. Empty declaration-only headers keep their integration obligation; generated or uninstantiated bodies receive no inferred credit.",
                       "Source-span ABI matches are execution observations, not equivalence proofs. Inactive platform code and all template instantiations are not established."],
        "original_dependencies_sha256": {str(path.relative_to(ROOT)): digest(path) for path in sorted(dependencies)},
        "files": [{"path": str(path.relative_to(ROOT)), "source_sha256": digest(path), "parse_valid": True,
                   "diagnostics": diagnostics[path], "explicit_bodies": len(records[path]), "obligations": records[path]} for path in TARGETS],
        "fixture_syntax_preflight": syntax,
        "unexecuted_state_obligations": [{"name": "constructor_state_before_public_SetLabel", "source": "src/slic3r/GUI/Widgets/FFScrollButton.hpp", "reason": "m_should_scroll has no in-class or constructor initializer", "status": "UNEXECUTED", "coverage_credit": False}],
        "unforced_paths": ["FFScrollButton destructor null-timer alternative", "FFButton::render failed graphics-context alternative", "FFButton null-parent constructor alternative"],
        "required_platforms_missing": ["windows", "macos"],
        "cairo_header_preflight": {"source_only": True, "native_execution": False,
            "prefix": str(args.cairo_prefix.resolve()) if args.cairo_prefix else None,
            "headers_sha256": {str(path.resolve()): digest(path)
                for path in sorted((args.cairo_prefix / "usr/include/cairo").glob("*.h"))} if args.cairo_prefix else {},
            "native_runtime_uses_pkg_config": True}}
    output = HERE / "source-obligations.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": "parsed_without_native_compilation_or_execution", "output": str(output), "sha256": digest(output),
                     "explicit_bodies": {str(path.relative_to(ROOT)): len(values) for path, values in records.items()}, "fixture_units_parsed": len(syntax)}, indent=2))


if __name__ == "__main__":
    main()
