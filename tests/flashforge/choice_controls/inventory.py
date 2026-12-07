#!/usr/bin/env python3
"""Independently inventory original active GUI bodies, including bound lambdas, inline enable wrappers and inactive platform definitions."""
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


def inactive_platform_obligations():
    """Retain inactive definitions as lexical records, without a foreign-SDK claim."""
    path = ROOT / "src/slic3r/GUI/Widgets/FFCheckBox.cpp"
    source = path.read_text()
    token_pattern = r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\x27(?:\\.|[^\x27\\])*\x27'
    masked = re.sub(token_pattern, lambda m: "".join("\n" if x == "\n" else " " for x in m.group()), source)
    expected = {"GetNormalState": "__WXMSW__", "Enable": "__WXOSX__",
                "DoGetBitmap": "__WXOSX__", "updateBitmap": "__WXOSX__"}
    result = []
    def location(offset):
        return {"line": source.count("\n", 0, offset) + 1,
                "column": offset - source.rfind("\n", 0, offset)}
    for name, guard in expected.items():
        pattern = r"(?:FFCheckBox::State|bool|wxBitmap|void)\s+FFCheckBox::" + name + r"\s*\("
        matches = list(re.finditer(pattern, masked))
        if len(matches) != 1:
            raise RuntimeError("Missing or ambiguous inactive definition: " + name)
        start = matches[0].start()
        guards = []
        for line in source[:start].splitlines():
            match = re.match(r"\s*#\s*(ifdef|ifndef|if|endif)\b(.*)", line)
            if match:
                if match[1] == "endif":
                    guards.pop()
                else:
                    guards.append((match[1], match[2].strip()))
        if ("ifdef", guard) not in guards:
            raise RuntimeError("Inactive definition guard changed: " + name)
        opening = masked.index("{", start)
        depth = 0
        stop = None
        for offset in range(opening, len(masked)):
            depth += (masked[offset] == "{") - (masked[offset] == "}")
            if depth == 0:
                stop = offset + 1
                break
        if stop is None:
            raise RuntimeError("Unbalanced inactive definition: " + name)
        result.append({"path": str(path.relative_to(ROOT)), "source_sha256": digest(path),
            "name": "FFCheckBox::" + name, "kind": "inactive_explicit_definition", "guard": guard,
            "definition_extent": {"start": location(start), "end": location(stop)},
            "body_extents": [{"start": location(opening), "end": location(stop)}],
            "inventory_method": "lexical original-source definition and preprocessor guard",
            "platform_sdk_parsed": False, "active_in_linux_profile": False, "execution_credit": False})
    return result


def unforced_paths():
    result = []
    for filename, anchor, reason in (
        ("FFCheckBox.cpp", "if (parent)", "A native child control requires a parent; the null-parent alternative is not a valid fixture construction."),
        ("RadioBox.cpp", "if (parent)", "A native child control requires a parent; the null-parent alternative is not a valid fixture construction."),
        ("RadioBox.cpp", "default: break;", "The private PaintMode has only Normal and Hover reachable through construction and public event dispatch. No invalid enum state is manufactured."),
    ):
        path = ROOT / "src/slic3r/GUI/Widgets" / filename
        source = path.read_text()
        if source.count(anchor) != 1:
            raise RuntimeError("Ambiguous unforced path anchor: " + filename + ":" + anchor)
        result.append({"path": str(path.relative_to(ROOT)), "source_sha256": digest(path),
                       "line": source.count("\n", 0, source.index(anchor)) + 1, "anchor": anchor,
                       "reason": reason, "excluded_from_raw_coverage": False, "execution_credit": False})
    return result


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
                    key = (location, cursor.extent.start.line, cursor.extent.start.column, cursor.extent.end.line, cursor.extent.end.column)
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
        for name in ("test_choice_controls.cpp", "assets.cpp"):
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
                       "Every active bound lambda and inline enable wrapper is an independent explicit body. Inactive FFCheckBox definitions are separately retained as lexical obligations, not SDK-parsed bodies. Generated or uninstantiated methods are not credited from declarations.",
                       "Source-span ABI matches are execution observations, not equivalence proofs. Inactive platform code and all template instantiations are not established."],
        "original_dependencies_sha256": {str(path.relative_to(ROOT)): digest(path) for path in sorted(dependencies)},
        "files": [{"path": str(path.relative_to(ROOT)), "source_sha256": digest(path), "parse_valid": True,
                   "diagnostics": diagnostics[path], "explicit_bodies": len(records[path]), "obligations": records[path]} for path in TARGETS],
        "fixture_syntax_preflight": syntax,
        "inactive_platform_obligations": inactive_platform_obligations(),
        "unforced_paths": unforced_paths()}
    output = HERE / "source-obligations.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": "parsed_without_native_compilation_or_execution", "output": str(output), "sha256": digest(output),
                     "explicit_bodies": {str(path.relative_to(ROOT)): len(values) for path, values in records.items()}, "fixture_units_parsed": len(syntax)}, indent=2))


if __name__ == "__main__":
    main()
