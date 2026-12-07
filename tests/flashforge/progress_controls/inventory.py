#!/usr/bin/env python3
"""Inventory original progress-control bodies and preserve inactive platform and unsafe-input obligations."""
from __future__ import annotations
import argparse
import importlib.metadata
import json
from pathlib import Path
import re
import subprocess
import sys
sys.dont_write_bytecode = True
from clang import cindex
from support import ROOT, HERE, PIN, UNITS, TARGETS, configuration, digest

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


def original_span(path, extent):
    lines = path.read_text().splitlines(keepends=True)
    def offset(value):
        return sum(map(len, lines[:value.line - 1])) + value.column - 1
    return "".join(lines)[offset(extent.start):offset(extent.end)]


def inactive_platform_obligations():
    path = ROOT / "src/slic3r/GUI/Widgets/ProgressBar.cpp"
    source = path.read_text()
    anchor = "#ifdef __WXMSW__"
    if source.count(anchor) != 1:
        raise RuntimeError("Ambiguous original Windows rendering branch")
    start = source.index(anchor)
    stop = source.index("#else", start)
    return [{"path": str(path.relative_to(ROOT)), "source_sha256": digest(path),
             "name": "ProgressBar::render Windows memory/GCDC path", "kind": "inactive_conditional_branch_within_active_definition",
             "guard": "__WXMSW__", "enclosing_definition": "ProgressBar::render(wxDC &)",
             "source_extent": {"start": {"line": source.count("\n", 0, start) + 1, "column": 1},
                               "end": {"line": source.count("\n", 0, stop) + 1, "column": 1}},
             "inventory_method": "lexical original-source preprocessor branch",
             "platform_sdk_parsed": False, "active_in_linux_profile": False, "execution_credit": False}]


def unforced_paths():
    path = ROOT / "src/slic3r/GUI/Widgets/ProgressBar.cpp"
    source = path.read_text()
    entries = [
        ("wxWindow::Create(parent, id, pos, size);", 1,
         "A real native child requires a non-null valid parent; null native construction is not used."),
        ("float(this->m_step) / float(this->m_max)", 2,
         "The fixture uses positive constructor ranges. Nonpositive maximum values can produce nonfinite or negative drawing geometry; they are not manufactured for coverage."),
        ("space * 2 >= m_miniHeight", 1,
         "The fixture checks accepted, rejected, exact-boundary and bounded negative offsets. Values whose doubling overflows signed int are not executed."),
    ]
    records = []
    for anchor, count, reason in entries:
        if source.count(anchor) != count:
            raise RuntimeError("Unforced input anchor changed: " + anchor)
        offsets = [match.start() for match in re.finditer(re.escape(anchor), source)]
        records.append({"path": str(path.relative_to(ROOT)), "source_sha256": digest(path),
                        "lines": [source.count("\n", 0, offset) + 1 for offset in offsets],
                        "anchor": anchor, "reason": reason,
                        "excluded_from_raw_coverage": False, "execution_credit": False})
    return records


def unimplemented_declarations():
    path = ROOT / "src/slic3r/GUI/Widgets/ProgressBar.hpp"
    source = path.read_text()
    anchor = "    ProgressBar();"
    if source.count(anchor) != 1:
        raise RuntimeError("Default constructor declaration changed")
    return [{"path": str(path.relative_to(ROOT)), "source_sha256": digest(path),
             "name": "ProgressBar::ProgressBar()", "line": source.count("\n", 0, source.index(anchor)) + 1,
             "status": "declaration_without_definition_in_original_translation_unit", "execution_credit": False}]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps-prefix", type=Path)
    parser.add_argument("--resource-dir", type=Path, required=True)
    parser.add_argument("--syntax-check-fixture", action="store_true")
    args = parser.parse_args()
    subprocess.run(["git", "diff", "--quiet", PIN, "--", "src"], cwd=ROOT, check=True)
    resource = args.resource_dir.resolve()
    if not (resource / "include/stddef.h").is_file():
        raise RuntimeError("Missing actual Clang resource headers")
    flags, _, _ = configuration(args.deps_prefix.resolve() if args.deps_prefix else None)
    flags = ["-x", "c++", f"-resource-dir={resource}", *flags]
    records, diagnostics, dependencies = {path: [] for path in TARGETS}, {path: [] for path in TARGETS}, set(TARGETS)
    macro_generated = []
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
                    # Distinct macro-generated functions can share one original
                    # invocation span. Preserve their semantic identities as
                    # well as the source location when deduplicating cursors.
                    key = (location, cursor.extent.start.line, cursor.extent.start.column,
                           cursor.extent.end.line, cursor.extent.end.column,
                           cursor.kind.name, cursor.get_usr(),
                           "" if is_lambda else cursor.mangled_name, name)
                    if key not in seen:
                        seen.add(key)
                        item = {"name": name, "kind": cursor.kind.name, "usr": cursor.get_usr(),
                            "mangled_name": "" if is_lambda else cursor.mangled_name,
                            "definition_extent": {"start": point(cursor.extent.start), "end": point(cursor.extent.end)},
                            "body_extents": [{"start": point(body.extent.start), "end": point(body.extent.end)} for body in bodies]}
                        if all(original_span(location, body.extent).strip().startswith("{") for body in bodies):
                            item["body_origin"] = "explicit_original_source_body"
                            records[location].append(item)
                        else:
                            item.update(path=str(location.relative_to(ROOT)), source_sha256=digest(location),
                                        body_origin="definition_generated_by_original_macro_invocation",
                                        original_invocation=original_span(location, cursor.extent),
                                        execution_credit=False)
                            macro_generated.append(item)
                    current_owner = name
            for child in cursor.get_children():
                visit(child, current_owner)

        visit(tu.cursor)
    syntax = []
    if args.syntax_check_fixture:
        for name in ("test_progress_controls.cpp", "font.cpp"):
            tu = cindex.Index.create().parse(str(HERE / name), args=flags)
            messages = [{"severity": item.severity, "message": str(item)} for item in tu.diagnostics]
            if any(item["severity"] >= cindex.Diagnostic.Error for item in messages):
                raise RuntimeError(json.dumps(messages, indent=2))
            syntax.append({"path": str((HERE / name).relative_to(ROOT)), "source_sha256": digest(HERE / name),
                           "status": "syntax_parsed_only", "diagnostics": messages, "native_execution": False})
    result = {"schema_version": 1, "source_commit": PIN, "platform": "linux", "configuration": "C++17; real wx GTK Unicode; original application Unicode/I18N defines; no include overlay",
        "generator_sha256": digest(Path(__file__)), "libclang_package_version": importlib.metadata.version("libclang"),
        "resource_directory": str(resource), "arguments": flags, "complete_source_inventory": False, "eligible_for_rebase": False,
        "limitations": ["Only active explicit bodies in this Linux/C++17 configuration are inventoried.",
                       "Explicit original definitions and the inline SetHeight wrapper are inventoried. Macro-generated definitions are retained separately with original invocation spans and remain visible in raw compiler counts. The inactive Windows render branch is retained without foreign-SDK parsing or execution credit. The default constructor has a declaration but no definition in the original translation unit.",
                       "Source-span ABI matches are execution observations, not equivalence proofs. Inactive platform code and all template instantiations are not established."],
        "original_dependencies_sha256": {str(path.relative_to(ROOT)): digest(path) for path in sorted(dependencies)},
        "files": [{"path": str(path.relative_to(ROOT)), "source_sha256": digest(path), "parse_valid": True,
                   "diagnostics": diagnostics[path], "explicit_bodies": len(records[path]), "obligations": records[path]} for path in TARGETS],
        "fixture_syntax_preflight": syntax,
        "macro_generated_obligations": macro_generated,
        "inactive_platform_obligations": inactive_platform_obligations(),
        "unforced_paths": unforced_paths(), "unimplemented_declarations": unimplemented_declarations()}
    output = HERE / "source-obligations.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": "parsed_without_native_compilation_or_execution", "output": str(output), "sha256": digest(output),
                     "explicit_bodies": {str(path.relative_to(ROOT)): len(values) for path, values in records.items()}, "fixture_units_parsed": len(syntax)}, indent=2))


if __name__ == "__main__":
    main()
